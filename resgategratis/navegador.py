"""Navegador com perfil próprio e persistente.

Você faz login uma única vez nesse perfil (comando `login`); depois o app reaproveita
a sessão salva, como qualquer navegador faria. Suas senhas nunca passam pelo app.
"""
from __future__ import annotations

from playwright.sync_api import BrowserContext, Page, Playwright, sync_playwright

from .config import PERFIL_NAVEGADOR

FORA_DA_TELA = {"left": -32000, "top": -32000, "width": 1280, "height": 900}
NA_TELA = {"left": 80, "top": 60, "width": 1280, "height": 900}


class PerfilEmUso(RuntimeError):
    pass


class NavegadorAusente(RuntimeError):
    pass


class Navegador:
    def __init__(self, cfg: dict, visivel: bool = False):
        self.canal = cfg["navegador"]["canal"]
        self.oculto = cfg["navegador"]["oculto"] and not visivel
        self._pw: Playwright | None = None
        self._ctx: BrowserContext | None = None
        self._usadas: set[int] = set()

    @property
    def aberto(self) -> bool:
        return self._ctx is not None

    @property
    def contexto(self) -> BrowserContext:
        if self._ctx is None:
            self._abrir()
        return self._ctx

    def _abrir(self) -> None:
        args = [
            "--disable-blink-features=AutomationControlled",
            "--no-first-run",
            "--no-default-browser-check",
            "--disable-features=msEdgeSidebarV2,msHubApps,msEdgeShopping",
        ]
        if self.oculto:
            args.append("--window-position=-32000,-32000")
        args.append("--window-size=1280,900")

        self._pw = sync_playwright().start()
        canais = list(dict.fromkeys([self.canal, "msedge", "chrome"]))
        for canal in canais:
            try:
                self._ctx = self._pw.chromium.launch_persistent_context(
                    str(PERFIL_NAVEGADOR),
                    channel=canal,
                    headless=False,
                    args=args,
                    ignore_default_args=["--enable-automation"],
                    no_viewport=True,
                    locale="en-US",
                )
                break
            except Exception as e:
                msg = str(e)
                if "already in use" in msg or "ProcessSingleton" in msg or "exitCode=21" in msg:
                    self._pw.stop()
                    self._pw = None
                    raise PerfilEmUso(
                        "O perfil do navegador já está em uso (outra execução aberta?)."
                    ) from e
                if "is not found" in msg or "doesn't exist" in msg or "not installed" in msg.lower():
                    continue  # este navegador não está instalado: tenta o próximo
                self._pw.stop()
                self._pw = None
                raise
        else:
            self._pw.stop()
            self._pw = None
            raise NavegadorAusente(
                "Não encontrei o Microsoft Edge nem o Google Chrome. Instale um deles e tente de novo."
            )
        self._ctx.set_default_timeout(30_000)

    def nova_pagina(self) -> Page:
        ctx = self.contexto
        for pg in ctx.pages:
            if id(pg) not in self._usadas and pg.url in ("about:blank", "") and not pg.is_closed():
                self._usadas.add(id(pg))
                return pg
        pg = ctx.new_page()
        self._usadas.add(id(pg))
        return pg

    def liberar(self, page: Page) -> None:
        """Devolve a aba para reuso. Não fecha: fechar a última aba encerra o navegador."""
        if page.is_closed():
            return
        try:
            page.goto("about:blank")
        except Exception:
            pass
        self._usadas.discard(id(page))

    def _janela(self, page: Page, limites: dict) -> None:
        try:
            cdp = self.contexto.new_cdp_session(page)
            wid = cdp.send("Browser.getWindowForTarget")["windowId"]
            cdp.send("Browser.setWindowBounds", {"windowId": wid, "bounds": {"windowState": "normal"}})
            cdp.send("Browser.setWindowBounds", {"windowId": wid, "bounds": limites})
            cdp.detach()
        except Exception:
            pass

    def mostrar(self, page: Page) -> None:
        """Traz a janela para a tela quando a loja pede ação humana (captcha etc.)."""
        self._janela(page, NA_TELA)
        try:
            page.bring_to_front()
        except Exception:
            pass

    def esconder(self, page: Page) -> None:
        if self.oculto:
            self._janela(page, FORA_DA_TELA)

    def fechar(self) -> None:
        try:
            if self._ctx is not None:
                self._ctx.close()
        except Exception:
            pass
        try:
            if self._pw is not None:
                self._pw.stop()
        except Exception:
            pass
        self._ctx = None
        self._pw = None
        self._usadas.clear()
