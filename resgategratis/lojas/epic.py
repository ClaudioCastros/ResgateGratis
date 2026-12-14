from __future__ import annotations

import re
import time
from datetime import datetime, timezone

from playwright.sync_api import Page

from .. import notificacao
from ..ui import restaurar_console
from .base import Loja, Oferta, Resultado, http_get, visivel

API = (
    "https://store-site-backend-static.ak.epicgames.com/freeGamesPromotions"
    "?locale=en-US&country={pais}&allowCountries={pais}"
)
LOJA = "https://store.epicgames.com/en-US/"

SUCESSO = re.compile(r"thanks for your order|order confirmed|thank you for buying", re.I)
NA_BIBLIOTECA = re.compile(r"in library|owned", re.I)
CTA = re.compile(r"^\s*(get|in library|owned|claim|purchase|buy now|pre-purchase)\s*$", re.I)
CAPTCHA = re.compile(
    r"verify you are (a )?human|help us verify|are you a robot|complete a security check", re.I
)
CAPTCHA_IFRAME = "[id^='h_captcha_challenge'] iframe, iframe[title*='hCaptcha challenge' i]"


def avisar_usuario() -> None:
    """Som de alerta do Windows: a janela precisa de você."""
    try:
        import winsound

        winsound.MessageBeep(winsound.MB_ICONEXCLAMATION)
    except Exception:
        pass


def agora() -> datetime:
    return datetime.now(timezone.utc)


def _data(txt: str | None) -> datetime | None:
    if not txt:
        return None
    return datetime.fromisoformat(txt.replace("Z", "+00:00"))


def _gratis(ofertas: list[dict], agora: datetime | None = None) -> dict | None:
    for o in ofertas:
        if (o.get("discountSetting") or {}).get("discountPercentage") != 0:
            continue
        ini, fim = _data(o.get("startDate")), _data(o.get("endDate"))
        if agora is None or ((ini is None or ini <= agora) and (fim is None or agora < fim)):
            return o
    return None


def _slug(e: dict) -> str | None:
    for m in (e.get("offerMappings") or []) + ((e.get("catalogNs") or {}).get("mappings") or []):
        if m.get("pageSlug"):
            return m["pageSlug"]
    for chave in ("productSlug", "urlSlug"):
        if e.get(chave):
            return e[chave].removesuffix("/home")
    return None


class Epic(Loja):
    chave = "epic"
    nome = "EPIC GAMES"
    cor = "#e6e6e6"
    url_login = "https://www.epicgames.com/id/login?redirectUrl=https%3A%2F%2Fstore.epicgames.com%2Fen-US%2F"
    cookies_url = "https://www.epicgames.com"
    cookies_sessao = ("EPIC_SSO", "EPIC_BEARER_TOKEN")

    # ------------------------------------------------------------------ busca
    def buscar_ofertas(self) -> list[Oferta]:
        dados = http_get(API.format(pais=self.cfg["pais"]))
        elementos = dados["data"]["Catalog"]["searchStore"]["elements"]
        momento = agora()
        ofertas, self.proximas = [], []
        for e in elementos:
            promo = e.get("promotions") or {}
            atuais = [o for g in promo.get("promotionalOffers") or [] for o in g.get("promotionalOffers", [])]
            futuras = [o for g in promo.get("upcomingPromotionalOffers") or [] for o in g.get("promotionalOffers", [])]

            ativa = _gratis(atuais, momento)
            if ativa and e["price"]["totalPrice"]["discountPrice"] == 0:
                slug = _slug(e)
                if not slug:
                    continue
                tipo = "bundles" if e.get("offerType") == "BUNDLE" else "p"
                ofertas.append(
                    Oferta(
                        loja=self.chave,
                        id=f"{e['namespace']}:{e['id']}",
                        titulo=e["title"],
                        url=f"{LOJA}{tipo}/{slug}",
                        termina=_data(ativa.get("endDate")),
                    )
                )
                continue
            futura = _gratis(futuras)
            if futura:
                self.proximas.append((e["title"], _data(futura.get("startDate"))))
        return ofertas

    # ------------------------------------------------------------------ login
    def verificar_login(self) -> tuple[bool, str | None]:
        p = self.pagina
        p.goto(LOJA, wait_until="domcontentloaded")
        self._cloudflare(p, None)
        nav = p.locator("egs-navigation")
        try:
            nav.wait_for(state="attached", timeout=20_000)
            if nav.get_attribute("isloggedin") == "true":
                return True, nav.get_attribute("displayname")
            return False, None
        except Exception:
            return self.sessao_ativa(), None

    # --------------------------------------------------------------- resgate
    def _cloudflare(self, p: Page, status) -> None:
        bloqueado = lambda: "just a moment" in p.title().lower()  # noqa: E731
        if not bloqueado():
            return
        p.wait_for_timeout(6000)  # muitas vezes passa sozinho
        if bloqueado() and status is not None:
            self.aguardar_humano(
                lambda: not bloqueado(), status, "Epic pediu verificação: confirme na janela do navegador"
            )

    def _cta(self, p: Page):
        """Botão principal da página do jogo (Get / In Library)."""
        return (
            p.locator('[data-testid="purchase-cta-button"]')
            .or_(p.locator("button").filter(has_text=CTA))
            .first
        )

    def _portao_idade(self, p: Page) -> None:
        """Tela 'Enter your date of birth to continue' dos jogos com classificação etária."""
        gate = p.locator('[data-testid="content-gate"]')
        try:
            gate.or_(self._cta(p)).first.wait_for(timeout=30_000)
        except Exception:
            return
        if not visivel(gate):
            return
        for rotulo, valor in (("Month", "01"), ("Day", "01"), ("Year", "1990")):
            gate.get_by_role("combobox", name=rotulo).click()
            p.get_by_role("option").filter(has_text=re.compile(rf"^\s*{valor}\s*$")).first.click()
        gate.get_by_role("button", name="Continue").click()
        gate.wait_for(state="hidden", timeout=15_000)

    def _abrir_jogo(self, p: Page, url: str, status) -> None:
        p.goto(url, wait_until="domcontentloaded")
        self._cloudflare(p, status)
        self._portao_idade(p)

    def _texto_cta(self, p: Page) -> str:
        cta = self._cta(p)
        cta.wait_for(timeout=30_000)
        for _ in range(20):
            texto = cta.inner_text().strip()
            if texto and "loading" not in texto.lower():
                return texto
            p.wait_for_timeout(500)
        return cta.inner_text().strip()

    def _clicar_se_visivel(self, *locators) -> bool:
        for loc in locators:
            if visivel(loc):
                try:
                    loc.first.click(timeout=5000)
                    return True
                except Exception:
                    pass
        return False

    @staticmethod
    def _em_frames(p: Page, achar):
        """Procura em todos os frames (o checkout da Epic já mudou entre página e iframe)."""
        for f in p.frames:
            try:
                loc = achar(f)
                if visivel(loc):
                    return loc.first
            except Exception:
                continue
        return None

    def _tem_captcha(self, p: Page) -> bool:
        # Hoje: hCaptcha num container "h_captcha_challenge_egs_quick_purchase_prod".
        # O iframe continua no DOM depois de resolvido, mas fica invisível.
        if visivel(p.locator(CAPTCHA_IFRAME)):
            return True
        return self._em_frames(p, lambda f: f.get_by_text(CAPTCHA)) is not None

    def _sucesso(self, p: Page) -> bool:
        if self._em_frames(p, lambda f: f.get_by_text(SUCESSO)) is not None:
            return True
        try:
            return bool(NA_BIBLIOTECA.search(self._cta(p).inner_text(timeout=1000)))
        except Exception:
            return False

    def _checkout(self, p: Page, status) -> str:
        """Retorna 'ok', 'captcha' (não resolvido a tempo) ou 'tempo'."""
        pedido = re.compile(r"^\s*place order\s*$", re.I)
        aceitar = re.compile(r"^\s*(i accept|accept)\s*$", re.I)
        clicou_pedido = False
        fim = time.time() + 60
        while time.time() < fim:
            if self._sucesso(p):
                return "ok"
            if self._tem_captcha(p):
                avisar_usuario()
                restaurar_console()
                notificacao.enviar(
                    "A Epic precisa de você",
                    "Resolva o captcha na janela do navegador para terminar o resgate (até 3 min).",
                    self.cfg,
                    importante=True,
                )
                resolvido = self.aguardar_humano(
                    lambda: self._sucesso(p) or not self._tem_captcha(p),
                    status,
                    "A Epic pediu um captcha: resolva na janela do navegador",
                )
                if not resolvido:
                    return "captcha"
                status.update("[bold]Captcha resolvido, continuando o pedido...[/]")
                fim = time.time() + 60
                continue
            # Termos de uso (EULA) que alguns jogos exigem
            botao = self._em_frames(p, lambda f: f.get_by_role("button", name=aceitar))
            if botao is not None:
                botao.click()
            if not clicou_pedido:
                botao = self._em_frames(p, lambda f: f.get_by_role("button", name=pedido))
                if botao is not None and botao.is_enabled():
                    status.update("[bold]Confirmando pedido gratuito na Epic...[/]")
                    botao.click()
                    clicou_pedido = True
            p.wait_for_timeout(1000)
        return "tempo"

    def diagnosticar(self, oferta: Oferta) -> tuple[bool, str]:
        class _Mudo:
            def update(self, _m):
                pass

        p = self.pagina
        self._abrir_jogo(p, oferta.url, _Mudo())
        texto = self._texto_cta(p)
        ok = bool(NA_BIBLIOTECA.search(texto) or re.search(r"\bget\b|\bfree\b|claim", texto, re.I))
        return ok, f"botão '{texto}' em '{oferta.titulo}' (tela de idade tratada)"

    def resgatar(self, oferta: Oferta, status) -> Resultado:
        p = self.pagina
        self._abrir_jogo(p, oferta.url, status)

        texto = self._texto_cta(p)
        if NA_BIBLIOTECA.search(texto):
            return Resultado(oferta, "ja_possui")
        if not re.search(r"\bget\b|\bfree\b|claim", texto, re.I):
            cap = self.captura("botao-inesperado")
            return Resultado(oferta, "falhou", f"botão da loja mostra '{texto}' ({cap})")

        self._cta(p).click()
        p.wait_for_timeout(2000)
        # "Device not supported" e avisos parecidos
        self._clicar_se_visivel(p.locator('button:has-text("Continue")'))

        estado = self._checkout(p, status)
        cap = self.captura("checkout") if estado != "ok" else None

        # Confirmação final: a página do jogo precisa dizer "In Library".
        status.update(f"[bold]Conferindo biblioteca: {oferta.titulo}[/]")
        self._abrir_jogo(p, oferta.url, status)
        if NA_BIBLIOTECA.search(self._texto_cta(p)):
            return Resultado(oferta, "resgatado")
        if estado == "captcha":
            motivo = "o captcha da Epic não foi resolvido a tempo; rode de novo quando estiver no PC"
        else:
            motivo = "a Epic não confirmou o resgate"
        return Resultado(oferta, "falhou", f"{motivo} ({cap or self.captura('sem-confirmacao')})")
