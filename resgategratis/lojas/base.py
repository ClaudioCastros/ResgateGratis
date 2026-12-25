from __future__ import annotations

import json
import time
import urllib.request
from dataclasses import dataclass, field
from datetime import datetime
from typing import Callable

from playwright.sync_api import Page

from ..config import CAPTURAS
from ..navegador import Navegador

UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)


@dataclass
class Oferta:
    loja: str
    id: str
    titulo: str
    url: str
    termina: datetime | None = None
    extra: dict = field(default_factory=dict)


@dataclass
class Resultado:
    oferta: Oferta
    # resgatado | ja_possui | anterior | sem_login | requer_base | requer_vinculo | falhou | simulacao
    # | recusado | adulto_pulado | aguarda_confirmacao (conteúdo adulto)
    status: str
    detalhe: str = ""


def http_get(url: str, como_json: bool = True, timeout: int = 25):
    req = urllib.request.Request(
        url, headers={"User-Agent": UA, "Accept-Language": "en-US,en;q=0.9"}
    )
    with urllib.request.urlopen(req, timeout=timeout) as r:
        dados = r.read().decode("utf-8", errors="replace")
    return json.loads(dados) if como_json else dados


class Loja:
    chave = ""
    nome = ""
    cor = "white"
    url_login = ""
    requisito = ""  # ex.: "precisa de Amazon Prime" (mostrado ao escolher as lojas)

    def __init__(self, nav: Navegador, cfg: dict):
        self.nav = nav
        self.cfg = cfg
        self._pagina: Page | None = None
        self.proximas: list[tuple[str, datetime | None]] = []

    @property
    def pagina(self) -> Page:
        if self._pagina is None or self._pagina.is_closed():
            self._pagina = self.nav.nova_pagina()
            self._preparar(self._pagina)
        return self._pagina

    def _preparar(self, page: Page) -> None:
        """Ajustes antes do primeiro acesso (cookies etc.)."""

    # --- interface de cada loja -------------------------------------------
    def buscar_ofertas(self) -> list[Oferta]:
        raise NotImplementedError

    def verificar_login(self) -> tuple[bool, str | None]:
        raise NotImplementedError

    def abrir_login(self, page: Page) -> None:
        """Leva a aba até a tela de login da loja (usado pelo login guiado)."""
        page.goto(self.url_login, wait_until="domcontentloaded")

    def conteudo_adulto(self, oferta: Oferta) -> str | None:
        """Motivo se a oferta parece ter conteúdo adulto/erótico; None se não."""
        from . import adulto

        return adulto.verificar(oferta.titulo)

    # Cookies que só existem com sessão ativa (usados por sessao_ativa).
    cookies_url = ""
    cookies_sessao: tuple[str, ...] = ()

    def sessao_ativa(self) -> bool:
        """Checagem rápida que NÃO navega: serve para detectar o login enquanto a pessoa digita."""
        nomes = {c["name"] for c in self.nav.contexto.cookies(self.cookies_url)}
        return bool(nomes & set(self.cookies_sessao))

    def resgatar(self, oferta: Oferta, status) -> Resultado:
        raise NotImplementedError

    def diagnosticar(self, oferta: Oferta) -> tuple[bool, str]:
        """Abre a página da oferta e confere se o botão de resgate é encontrado, SEM clicar."""
        return False, "não implementado"

    # --- utilitários --------------------------------------------------------
    def captura(self, motivo: str) -> str | None:
        if self._pagina is None or self._pagina.is_closed():
            return None
        caminho = CAPTURAS / f"{self.chave}-{motivo}-{datetime.now():%Y%m%d-%H%M%S}.png"
        try:
            self._pagina.screenshot(path=str(caminho))
            return str(caminho)
        except Exception:
            return None

    def aguardar_humano(
        self, condicao: Callable[[], bool], status, mensagem: str, limite: int = 180
    ) -> bool:
        """Mostra a janela e espera o usuário resolver algo (captcha, verificação)."""
        page = self.pagina
        self.nav.mostrar(page)
        fim = time.time() + limite
        try:
            while time.time() < fim:
                restante = int(fim - time.time())
                status.update(f"[bold yellow]{mensagem}[/] [dim]({restante}s)[/]")
                try:
                    if condicao():
                        return True
                except Exception:
                    pass
                page.wait_for_timeout(1000)
            return False
        finally:
            self.nav.esconder(page)

    def fechar(self) -> None:
        if self._pagina is not None:
            self.nav.liberar(self._pagina)
        self._pagina = None


def visivel(locator) -> bool:
    try:
        return locator.count() > 0 and locator.first.is_visible()
    except Exception:
        return False
