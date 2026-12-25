from __future__ import annotations

import re
import urllib.parse

from playwright.sync_api import Page

from .base import Loja, Oferta, Resultado, visivel

HOME = "https://www.gog.com/en/"
BLOCO = '#giveaway, giveaway, [class~="giveaway"], [class*="giveaway-banner"], [class*="giveaway__"]'
JA_TEM = re.compile(r"success!|added to your library|in (your )?library|already (own|claimed)", re.I)
BOTAO = re.compile(r"add to (your )?library|get (it )?(for )?free|claim", re.I)


class Gog(Loja):
    chave = "gog"
    nome = "GOG"
    cor = "#b84dff"
    url_login = "https://www.gog.com/en/#openlogin"

    def _bloco(self, p: Page):
        return p.locator(BLOCO).first

    def _abrir_home(self, p: Page) -> None:
        p.goto(HOME, wait_until="domcontentloaded")
        try:
            p.wait_for_load_state("networkidle", timeout=15_000)
        except Exception:
            pass
        # O banner do giveaway é carregado sob demanda: rola a página para ele aparecer.
        for _ in range(8):
            p.mouse.wheel(0, 1400)
            p.wait_for_timeout(250)
        p.wait_for_timeout(800)

    # ------------------------------------------------------------------ busca
    def buscar_ofertas(self) -> list[Oferta]:
        p = self.pagina
        self._abrir_home(p)
        bloco = self._bloco(p)
        if not bloco.count():
            return []
        bloco.scroll_into_view_if_needed()
        texto = bloco.inner_text()
        m = re.search(r"Claim (.+?) and don.t miss|Success! (.+?) was added", texto, re.I)
        link = bloco.locator("a[href*='/game/']").first
        href = link.get_attribute("href") if link.count() else None
        titulo = (m.group(1) or m.group(2)) if m else None
        if not titulo and href:
            titulo = href.rstrip("/").split("/")[-1].replace("_", " ").title()
        titulo = titulo or "Giveaway GOG"
        slug = href.rstrip("/").split("/")[-1] if href else titulo.lower()
        return [
            Oferta(
                loja=self.chave,
                id=f"giveaway:{slug}",
                titulo=titulo.strip(),
                url=(href if href and href.startswith("http") else HOME),
                extra={"ja_resgatado": bool(JA_TEM.search(texto))},
            )
        ]

    # ------------------------------------------------------------------ login
    def verificar_login(self) -> tuple[bool, str | None]:
        r = self.nav.contexto.request.get("https://www.gog.com/userData.json")
        if not r.ok:
            return False, None
        dados = r.json()
        return bool(dados.get("isLoggedIn")), dados.get("username")

    def possui(self, titulo: str) -> bool | None:
        """O jogo já está na sua conta GOG? None se não der para saber (sem login, sem rede...)."""
        from . import adulto  # normalização de títulos
        from .base import http_get

        r = self.nav.contexto.request.get("https://www.gog.com/user/data/games")
        if not r.ok:
            return None
        donos = set((r.json() or {}).get("owned") or [])
        if not donos:  # sem login a GOG devolve lista vazia
            return None
        alvo = adulto.variantes(titulo)
        dados = http_get(adulto.GOG_BUSCA.format(termo=urllib.parse.quote(titulo)))
        ids = [int(p["id"]) for p in dados.get("products") or [] if adulto.normalizar(p.get("title", "")) in alvo]
        if not ids:
            return None
        return any(i in donos for i in ids)

    def sessao_ativa(self) -> bool:
        try:
            return self.verificar_login()[0]
        except Exception:
            return False

    # --------------------------------------------------------------- resgate
    def diagnosticar(self, oferta: Oferta) -> tuple[bool, str]:
        if oferta.extra.get("ja_resgatado"):
            return True, f"giveaway '{oferta.titulo}' já resgatado"
        bloco = self._bloco(self.pagina)
        botao = bloco.locator("button, a").filter(has_text=BOTAO)
        if visivel(botao):
            return True, f"botão '{botao.first.inner_text().strip()}' no giveaway '{oferta.titulo}'"
        return False, f"banner achado, mas sem botão de resgate ({self.captura('diagnostico')})"

    def resgatar(self, oferta: Oferta, status) -> Resultado:
        if oferta.extra.get("ja_resgatado"):
            return Resultado(oferta, "ja_possui")
        p = self.pagina
        bloco = self._bloco(p)
        if not bloco.count():
            self._abrir_home(p)
            bloco = self._bloco(p)
        if JA_TEM.search(bloco.inner_text()):
            return Resultado(oferta, "ja_possui")

        botao = bloco.locator("button, a").filter(has_text=BOTAO)
        if not visivel(botao):
            botao = p.locator("button").filter(has_text=re.compile(r"add to (your )?library", re.I))
        if not visivel(botao):
            cap = self.captura("sem-botao")
            return Resultado(oferta, "falhou", f"botão do giveaway não encontrado ({cap})")

        botao.first.click()
        for _ in range(20):
            p.wait_for_timeout(1000)
            if JA_TEM.search(self._bloco(p).inner_text() if self._bloco(p).count() else ""):
                return Resultado(oferta, "resgatado")
        cap = self.captura("sem-confirmacao")
        return Resultado(oferta, "falhou", f"a GOG não confirmou o resgate ({cap})")
