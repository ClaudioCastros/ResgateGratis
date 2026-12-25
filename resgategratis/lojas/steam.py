from __future__ import annotations

import html
import re
import time

from playwright.sync_api import Page

from . import adulto
from .base import Loja, Oferta, Resultado, http_get, visivel

BUSCA = (
    "https://store.steampowered.com/search/results/"
    "?maxprice=free&specials=1&infinite=1&count=100&start=0&l=english&cc={pais}"
)
ERRO = re.compile(r"an error was encountered|there was a problem|unable to add|try again later", re.I)
LINHA = re.compile(r'<a\s+href="(?P<href>[^"]+)"(?P<attrs>[^>]*)>(?P<corpo>.*?)</a>', re.S)


def _attr(texto: str, nome: str) -> str | None:
    m = re.search(rf'{nome}="([^"]*)"', texto)
    return m.group(1) if m else None


class Steam(Loja):
    chave = "steam"
    nome = "STEAM"
    cor = "#66c0f4"
    url_login = "https://store.steampowered.com/login/?redir=&redir_ssl=1"
    cookies_url = "https://store.steampowered.com"
    cookies_sessao = ("steamLoginSecure",)

    def _preparar(self, page: Page) -> None:
        # Passa direto pela verificação de idade das páginas de jogos +18.
        cookies = [
            ("birthtime", "470703601"),
            ("lastagecheckage", "1-0-1985"),
            ("wants_mature_content", "1"),
        ]
        page.context.add_cookies(
            [
                {"name": n, "value": v, "domain": "store.steampowered.com", "path": "/"}
                for n, v in cookies
            ]
        )

    # ------------------------------------------------------------------ busca
    def buscar_ofertas(self) -> list[Oferta]:
        dados = http_get(BUSCA.format(pais=self.cfg["pais"]))
        ofertas: list[Oferta] = []
        for m in LINHA.finditer(dados.get("results_html", "")):
            attrs, corpo = m.group("attrs"), m.group("corpo")
            if "search_result_row" not in attrs:
                continue
            if _attr(corpo, "data-discount") != "100" or _attr(corpo, "data-price-final") != "0":
                continue
            appid = (_attr(attrs, "data-ds-appid") or "").split(",")[0]
            pacote = (_attr(attrs, "data-ds-packageid") or "").split(",")[0]
            if not appid and not pacote:
                continue
            titulo = re.search(r'class="title">([^<]+)', corpo)
            ofertas.append(
                Oferta(
                    loja=self.chave,
                    id=f"app:{appid}" if appid else f"sub:{pacote}",
                    titulo=html.unescape(titulo.group(1).strip()) if titulo else f"App {appid}",
                    url=m.group("href").split("?")[0],
                    extra={"appid": appid, "pacote": pacote},
                )
            )
        for o in ofertas:
            self._detalhes(o)
        if not self.cfg["steam"]["incluir_dlc"]:
            ofertas = [o for o in ofertas if o.extra.get("tipo") in (None, "game")]
        return ofertas

    def _detalhes(self, oferta: Oferta) -> None:
        """Tipo do item, classificação de conteúdo e, se for DLC, qual é o jogo base exigido."""
        appid = oferta.extra.get("appid")
        if not appid:
            return
        try:
            d = http_get(f"https://store.steampowered.com/api/appdetails?appids={appid}&filters=basic,content_descriptors")
            dados = d[appid]["data"]
        except Exception:
            return
        oferta.extra["tipo"] = dados.get("type")
        oferta.extra["descritores"] = (dados.get("content_descriptors") or {}).get("ids") or []
        base = dados.get("fullgame") or {}
        if base.get("appid"):
            oferta.extra["jogo_base"] = (int(base["appid"]), base.get("name") or f"App {base['appid']}")

    def conteudo_adulto(self, oferta: Oferta) -> str | None:
        if "descritores" in oferta.extra:  # a Steam já informou: não precisa procurar
            return adulto.descritores_steam(oferta.extra["descritores"]) or (
                "o título indica conteúdo adulto" if adulto.PALAVRAS.search(oferta.titulo) else None
            )
        return super().conteudo_adulto(oferta)

    # ------------------------------------------------------------------ login
    def verificar_login(self) -> tuple[bool, str | None]:
        p = self.pagina
        p.goto("https://store.steampowered.com/", wait_until="domcontentloaded")
        info = p.evaluate(
            """() => {
                const cfg = document.querySelector('#application_config');
                if (cfg && cfg.dataset.userinfo) {
                    try {
                        const u = JSON.parse(cfg.dataset.userinfo);
                        if (u.logged_in) return {ok: true, nome: u.persona_name || u.account_name || null};
                    } catch (e) {}
                }
                if (typeof g_AccountID !== 'undefined' && g_AccountID) {
                    const a = document.querySelector('#account_pulldown');
                    return {ok: true, nome: a ? a.textContent.trim() : null};
                }
                return {ok: false, nome: null};
            }"""
        )
        return bool(info["ok"]), info.get("nome")

    # --------------------------------------------------------------- resgate
    def _dados_usuario(self) -> dict:
        r = self.nav.contexto.request.get(
            f"https://store.steampowered.com/dynamicstore/userdata/?t={int(time.time() * 1000)}"
        )
        return r.json() if r.ok else {}

    def _possui(self, oferta: Oferta) -> bool:
        dados = self._dados_usuario()
        appid, pacote = oferta.extra.get("appid"), oferta.extra.get("pacote")
        if appid and int(appid) in dados.get("rgOwnedApps", []):
            return True
        if pacote and int(pacote) in dados.get("rgOwnedPackages", []):
            return True
        return False

    def _botao_resgate(self, p: Page):
        candidatos = [
            p.locator("#game_area_purchase a, #game_area_purchase button").filter(
                has_text=re.compile(r"add to account|add to library", re.I)
            ),
            p.locator(
                "#game_area_purchase a[href*='AddFreeLicense'], "
                "#game_area_purchase [onclick*='AddFreeLicense']"
            ),
        ]
        for c in candidatos:
            if visivel(c):
                return c.first
        return None

    def _erro_steam(self, p: Page) -> str | None:
        alvo = p.get_by_text(ERRO)
        if visivel(alvo):
            return alvo.first.inner_text().strip()[:140]
        return None

    def diagnosticar(self, oferta: Oferta) -> tuple[bool, str]:
        p = self.pagina
        p.goto(oferta.url, wait_until="domcontentloaded")
        if visivel(p.locator(".game_area_already_owned")):
            return True, f"'{oferta.titulo}' já está na conta"
        botao = self._botao_resgate(p)
        if botao is None:
            return False, f"botão 'Add to Account' NÃO encontrado ({self.captura('diagnostico')})"
        return True, f"botão '{botao.inner_text().strip()}' encontrado em '{oferta.titulo}'"

    def resgatar(self, oferta: Oferta, status) -> Resultado:
        if self._possui(oferta):
            return Resultado(oferta, "ja_possui")

        # A Steam recusa DLC sem o jogo base ("An error was encountered while processing...").
        base = oferta.extra.get("jogo_base")
        if base and base[0] not in self._dados_usuario().get("rgOwnedApps", []):
            return Resultado(oferta, "requer_base", f"precisa do jogo base '{base[1]}' na conta")

        p = self.pagina
        p.goto(oferta.url, wait_until="domcontentloaded")
        if "/agecheck/" in p.url:
            try:
                p.select_option("#ageYear", "1985")
                p.click("#view_product_page_btn")
                p.wait_for_load_state("domcontentloaded")
            except Exception:
                pass

        if visivel(p.locator(".game_area_already_owned")):
            return Resultado(oferta, "ja_possui")

        botao = self._botao_resgate(p)
        if botao is None:
            cap = self.captura("sem-botao")
            return Resultado(oferta, "falhou", f"botão 'Add to Account' não encontrado ({cap})")

        status.update(f"[bold]Adicionando à conta Steam: {oferta.titulo}[/]")
        botao.click()
        for _ in range(25):
            p.wait_for_timeout(1000)
            if self._possui(oferta):
                return Resultado(oferta, "resgatado")
            erro = self._erro_steam(p)
            if erro:
                cap = self.captura("erro-steam")
                return Resultado(oferta, "falhou", f"a Steam recusou: \"{erro}\" ({cap})")
        cap = self.captura("sem-confirmacao")
        return Resultado(oferta, "falhou", f"a Steam não confirmou o resgate ({cap})")
