"""Amazon Luna (antigo Prime Gaming): jogos grátis todo mês para quem assina o Amazon Prime.

Cada jogo é entregue numa de três formas, indicada pelo fim do endereço da oferta:
  - "-aga": vai para a biblioteca do app Amazon Games (nada mais a fazer);
  - "-gog", "-legacy" etc.: a Luna mostra um código que você ativa na outra loja;
  - "-epic": costuma exigir a conta Epic vinculada à Amazon (feito uma única vez, no site).
"""
from __future__ import annotations

import re
from datetime import datetime

from playwright.sync_api import Page

from .base import Loja, Oferta, Resultado, visivel

BASE = "https://luna.amazon.com"
HOME = f"{BASE}/claims/home"

CARD = '[data-a-target="item-card"]'
LISTA = '[data-a-target="offer-list-FGWP_FULL"]'
ENTRAR = '[data-a-target="sign-in-button"]'
USUARIO = '[data-a-target="user-dropdown-first-name-text"]'
ASSINAR_PRIME = '[data-a-target="try-prime-button"]'
CAIXA = '[data-a-target="buy-box"]'
TEXTO_CTA = '[data-a-target="buy-box_call-to-action-text"]'
COOKIES = '[data-a-target="cookie-policy-banner-dismiss-button"]'
# Quadro que aparece na página do jogo depois do resgate ("You collected this on Dec 25, 2026.")
COLETADO_EM = '[data-a-target="ClaimStateQuantityAndDateContent"]'
ENTREGA = '[data-a-target="ClaimStateVendorContent"]'  # ex.: "Sent to your Amazon Games library."
CODIGO = '[data-a-target="ClaimStateClaimCodeContent"]'
CAMPO_CODIGO = (
    '[data-a-target="claim-code-input"] input, '
    f'{CAIXA} input[type="text"], [role="dialog"] input[type="text"], .ReactModal__Content input[type="text"]'
)
LINK_CODIGO = 'a[data-a-target="claim-code"]'  # "Claim Code": link de ativação já com o código
DETALHES = '[data-a-target="ClaimStateViewDetailsAndInstructionsLink"]'  # página onde o código fica guardado
TOPO_SUCESSO = '[data-a-target^="header-state_"]'  # "Success, you received a code to redeem ..."
PRAZO = '[data-a-target="buy-box_ac-text"] .availability-date .tw-bold'  # title="Jan 8, 2027"
VINCULAR = '[data-a-target="LinkAccountButton"], [data-a-target="LinkAccountModal"]'

CTA = re.compile(r"^\s*(get game|claim( game| now)?|complete claim)\s*$", re.I)
COLETADO = re.compile(r"\b(collected|claimed)\b", re.I)
# Botão do card na lista: "Claim game" enquanto pendente; depois vira "Play game", "View code"...
CARD_PENDENTE = re.compile(r"^\s*(claim|get)\b", re.I)
JA_TEM_CTA = re.compile(r"collected|claimed|copy code|redeem|play|install|download", re.I)
SUCESSO = re.compile(r"^\s*success", re.I)
VINCULAR_TEXTO = re.compile(r"link (your |game )?(\w+ )?account", re.I)
ID = re.compile(r"amzn1\.pg\.item\.[0-9a-f-]+", re.I)
PRAZO_NO_TEXTO = re.compile(r"\b(?:by|through|until)\s+([A-Z][a-z]+ \d{1,2}, \d{4})")

PLATAFORMAS = {
    "aga": "Amazon Games",
    "epic": "Epic Games",
    "gog": "GOG",
    "legacy": "Legacy Games",
    "legacygames": "Legacy Games",
    "xbox": "Xbox",
    "microsoft": "Xbox",
    "ubisoft": "Ubisoft",
}
RESGATE = {
    "GOG": "https://www.gog.com/redeem/{codigo}",  # formato do link "Claim Code" da própria Luna
    "Epic Games": "https://store.epicgames.com/redeem",
    "Legacy Games": "https://www.legacygames.com/primedeal",
    "Xbox": "https://redeem.microsoft.com",
    "Ubisoft": "https://store.ubisoft.com/redeem",
}


def prazo_da_oferta(texto: str) -> str | None:
    """'Jan 8, 2027' -> '2027-01-08'. A página é sempre em inglês (o navegador abre em en-US)."""
    for formato in ("%b %d, %Y", "%B %d, %Y"):
        try:
            return datetime.strptime(texto.strip(), formato).date().isoformat()
        except ValueError:
            continue
    return None


def plataforma(href: str) -> str | None:
    slug = href.split("/claims/", 1)[-1].split("/", 1)[0]
    return PLATAFORMAS.get(slug.rsplit("-", 1)[-1].lower()) if "-" in slug else None


def _ja_resgatado(texto_card: str) -> bool:
    """A última linha do card é o botão: qualquer coisa diferente de "Claim game" = já resgatado."""
    linhas = [l.strip() for l in (texto_card or "").splitlines() if l.strip()]
    if len(linhas) < 2:
        return False
    return bool(COLETADO.search(texto_card)) or not CARD_PENDENTE.search(linhas[-1])


def ofertas_dos_cards(cards: list[dict]) -> list[Oferta]:
    """Converte os cards lidos da página ({titulo, href, texto}) em ofertas, sem repetir."""
    ofertas: dict[str, Oferta] = {}
    for c in cards:
        href = (c.get("href") or "").split("?", 1)[0]
        titulo = (c.get("titulo") or "").strip()
        if "/claims/" not in href or not titulo:
            continue
        m = ID.search(href)
        oid = m.group(0) if m else href.rstrip("/").split("/")[-1]
        ofertas.setdefault(
            oid,
            Oferta(
                loja="luna",
                id=oid,
                titulo=titulo,
                url=href if href.startswith("http") else BASE + href,
                extra={
                    "plataforma": plataforma(href),
                    "ja_resgatado": _ja_resgatado(c.get("texto") or ""),
                },
            ),
        )
    return list(ofertas.values())


class Luna(Loja):
    chave = "luna"
    nome = "AMAZON LUNA"
    cor = "#ff9900"
    url_login = HOME
    requisito = "precisa de assinatura Amazon Prime"
    cookies_url = "https://www.amazon.com"
    cookies_sessao = ("at-main", "sess-at-main")

    def _preparar(self, page: Page) -> None:
        # Vincular conta ou resgatar em outra loja pode abrir abas novas fora da janela escondida.
        page.on("popup", lambda pop: pop.close())

    def _fechar_cookies(self, p: Page) -> None:
        botao = p.locator(COOKIES)
        if visivel(botao):
            try:
                botao.first.click(timeout=3000)
            except Exception:
                pass

    def _abrir_home(self, p: Page) -> None:
        p.goto(HOME, wait_until="domcontentloaded")
        try:
            p.locator(CARD).first.wait_for(timeout=30_000)
        except Exception:
            return
        self._fechar_cookies(p)
        # A lista é carregada aos poucos: rola até o número de cards parar de crescer.
        anterior = -1
        for _ in range(12):
            total = p.locator(CARD).count()
            if total == anterior:
                break
            anterior = total
            p.mouse.wheel(0, 2500)
            p.wait_for_timeout(700)

    # ------------------------------------------------------------------ busca
    def buscar_ofertas(self) -> list[Oferta]:
        p = self.pagina
        self._abrir_home(p)
        seletor = f"{LISTA} {CARD}" if p.locator(LISTA).count() else CARD
        cards = p.evaluate(
            """(sel) => [...document.querySelectorAll(sel)].map(c => {
                const a = c.closest('a[href*="/claims/"]') || c.querySelector('a[href*="/claims/"]');
                const h = c.querySelector('h3');
                return {
                    titulo: h ? (h.getAttribute('title') || h.textContent) : '',
                    href: a ? a.getAttribute('href') : '',
                    texto: c.innerText || '',
                };
            })""",
            seletor,
        )
        ofertas = ofertas_dos_cards(cards)
        if not ofertas:
            raise RuntimeError(f"não encontrei a lista de jogos da Luna ({self.captura('sem-lista')})")
        return ofertas

    # ------------------------------------------------------------------ login
    def abrir_login(self, page: Page) -> None:
        page.goto(HOME, wait_until="domcontentloaded")
        try:  # o endereço do login da Amazon é gerado na hora: clica no "Sign in" da Luna
            page.locator(ENTRAR).first.click(timeout=20_000)
        except Exception:
            pass  # a pessoa clica em "Sign in" na janela

    def sessao_ativa(self) -> bool:
        if not super().sessao_ativa():
            return False
        # Durante o login a Amazon já criou o cookie, mas ainda não voltou para a Luna.
        p = self._pagina
        return p is None or p.is_closed() or "/ap/" not in p.url

    def verificar_login(self) -> tuple[bool, str | None]:
        p = self.pagina
        if not p.url.startswith(HOME):
            p.goto(HOME, wait_until="domcontentloaded")
        try:
            p.locator(CARD).first.wait_for(timeout=30_000)
        except Exception:
            return self.sessao_ativa(), None
        if visivel(p.locator(ENTRAR)):
            return False, None
        usuario = p.locator(USUARIO)
        return True, (usuario.first.inner_text().strip() or None) if visivel(usuario) else None

    # --------------------------------------------------------------- resgate
    def _abrir_oferta(self, p: Page, oferta: Oferta) -> None:
        p.goto(oferta.url, wait_until="domcontentloaded")
        p.locator(CAIXA).first.wait_for(timeout=30_000)
        self._fechar_cookies(p)
        p.wait_for_timeout(1500)  # o botão muda de "Get game" para o estado da conta depois de carregar
        loc = p.locator(PRAZO)
        try:  # "Available through Jan 8, 2027": o código também vence nesse dia
            prazo = prazo_da_oferta(loc.first.get_attribute("title", timeout=2000) or "") if loc.count() else None
        except Exception:
            prazo = None
        if prazo:
            oferta.extra["prazo"] = prazo

    def _cta(self, p: Page):
        return p.locator(f"{CAIXA} button, {CAIXA} a, [role='dialog'] button").filter(has_text=CTA)

    def _texto_cta(self, p: Page) -> str:
        loc = p.locator(TEXTO_CTA)
        try:
            return loc.first.inner_text(timeout=2000).strip() if loc.count() else ""
        except Exception:
            return ""

    def _codigo(self, p: Page) -> str | None:
        loc = p.locator(CODIGO)
        if visivel(loc):
            texto = re.sub(r"^\s*your code\s*:?\s*", "", loc.first.inner_text(), flags=re.I).strip()
            if texto:
                return texto
        for campo in p.locator(CAMPO_CODIGO).all():
            try:
                valor = campo.input_value(timeout=1000).strip()
                if valor and campo.is_visible():
                    return valor
            except Exception:
                continue
        return None

    def _precisa_vincular(self, p: Page) -> bool:
        return visivel(p.locator(VINCULAR)) or visivel(
            p.locator("button, a").filter(has_text=VINCULAR_TEXTO)
        )

    def _entrega(self, p: Page) -> str:
        loc = p.locator(ENTREGA)
        try:
            return loc.first.inner_text(timeout=1000).strip().rstrip(".") if visivel(loc) else ""
        except Exception:
            return ""

    def _texto_codigo(self, p: Page, oferta: Oferta, codigo: str) -> str:
        """Texto para a tela/histórico; guarda o código em oferta.extra para os lembretes."""
        plat = oferta.extra.get("plataforma")
        onde = None
        link = p.locator(LINK_CODIGO)
        if link.count():
            href = link.first.get_attribute("href") or ""
            onde = href if href.startswith("http") else None
        onde = onde or (RESGATE[plat].format(codigo=codigo) if plat in RESGATE else None)
        oferta.extra["codigo"] = {"codigo": codigo, "ativar_em": onde or ""}
        if not oferta.extra.get("prazo"):
            # Jogo já resgatado não mostra mais "Available through"; a página do código diz
            # "...redeem the unique game code by January 8, 2027".
            try:
                m = PRAZO_NO_TEXTO.search(p.inner_text("body", timeout=3000))
            except Exception:
                m = None
            if m and prazo_da_oferta(m.group(1)):
                oferta.extra["prazo"] = prazo_da_oferta(m.group(1))
        return f"código {plat or 'do jogo'}: {codigo}" + (f" (ative em {onde})" if onde else "")

    def _codigo_guardado(self, p: Page, oferta: Oferta) -> str:
        """Jogo resgatado antes: o código fica na página 'View details & instructions'."""
        plat = oferta.extra.get("plataforma")
        codigo = self._codigo(p)
        if not codigo and plat not in ("Amazon Games", "Epic Games"):
            link = p.locator(DETALHES)
            href = link.first.get_attribute("href") if link.count() else None
            if href:
                p.goto(href if href.startswith("http") else BASE + href, wait_until="domcontentloaded")
                try:
                    p.locator(CAMPO_CODIGO).first.wait_for(timeout=15_000)
                except Exception:
                    pass
                codigo = self._codigo(p)
        return self._texto_codigo(p, oferta, codigo) if codigo else self._entrega(p)

    def _resgatado(self, p: Page, oferta: Oferta) -> Resultado:
        plat = oferta.extra.get("plataforma")
        codigo = self._codigo(p)
        if codigo:
            return Resultado(oferta, "resgatado", self._texto_codigo(p, oferta, codigo))
        try:  # o quadro "Sent to your ... library" aparece alguns segundos depois do sucesso
            p.locator(ENTREGA).first.wait_for(timeout=6000)
        except Exception:
            pass
        entrega = self._entrega(p)  # o que a própria Luna diz, ex.: "Sent to your Epic Games Store library"
        if entrega:
            return Resultado(oferta, "resgatado", entrega)
        if plat == "Amazon Games":
            return Resultado(oferta, "resgatado", "na biblioteca do app Amazon Games")
        return Resultado(oferta, "resgatado", f"vinculado à sua conta {plat}" if plat else "")

    def _concluido(self, p: Page) -> bool:
        if visivel(p.locator(f".thank-you-title, {TOPO_SUCESSO}").filter(has_text=SUCESSO)):
            return True
        if visivel(p.locator(COLETADO_EM).filter(has_text=COLETADO)):
            return True
        texto = self._texto_cta(p)
        return bool(texto) and not CTA.search(texto) and bool(JA_TEM_CTA.search(texto))

    def diagnosticar(self, oferta: Oferta) -> tuple[bool, str]:
        p = self.pagina
        self._abrir_oferta(p, oferta)
        if self._concluido(p) or oferta.extra.get("ja_resgatado"):
            return True, f"'{oferta.titulo}' já resgatado"
        botao = self._cta(p)
        if visivel(botao):
            return True, f"botão '{botao.first.inner_text().strip()}' em '{oferta.titulo}'"
        return False, f"botão 'Get game' NÃO encontrado ({self.captura('diagnostico')})"

    def resgatar(self, oferta: Oferta, status) -> Resultado:
        p = self.pagina
        self._abrir_oferta(p, oferta)
        plat = oferta.extra.get("plataforma")

        if oferta.extra.get("ja_resgatado") or self._concluido(p):
            # Jogo com código: mostra o código de novo para não se perder.
            return Resultado(oferta, "ja_possui", self._codigo_guardado(p, oferta))

        cliques = 0
        for _ in range(45):
            if self._precisa_vincular(p):
                return Resultado(
                    oferta,
                    "requer_vinculo",
                    f"vincule sua conta {plat or 'da loja'} à Amazon (só uma vez): abra {oferta.url}, "
                    "clique em 'Get game' e siga 'Link account'",
                )
            if cliques and (self._concluido(p) or self._codigo(p)):
                return self._resgatado(p, oferta)
            botao = self._cta(p)
            if visivel(botao) and cliques < 3:
                status.update(f"[bold]Resgatando na Amazon Luna: {oferta.titulo}[/]")
                try:
                    if botao.first.is_enabled():
                        botao.first.click(timeout=5000)
                        cliques += 1
                        p.wait_for_timeout(2000)
                        continue
                except Exception:
                    pass
            elif not cliques and visivel(p.locator(ASSINAR_PRIME)):
                return Resultado(oferta, "falhou", "sua conta Amazon não tem Prime ativo")
            p.wait_for_timeout(1000)

        cap = self.captura("sem-confirmacao" if cliques else "sem-botao")
        if not cliques:
            return Resultado(oferta, "falhou", f"botão 'Get game' não encontrado ({cap})")
        return Resultado(oferta, "falhou", f"a Luna não confirmou o resgate ({cap})")
