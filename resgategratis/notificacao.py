"""Notificações do Windows (toast). Nunca derrubam o app: em caso de erro, só não aparecem."""
from __future__ import annotations

import logging
from pathlib import Path

APP_ID = "Resgate Grátis"
ICONE = Path(__file__).resolve().parent / "recursos" / "icone.png"

log = logging.getLogger(__name__)


def _limpo(texto: str) -> str:
    # O texto vai para um script PowerShell dentro de uma here-string com aspas duplas.
    return str(texto).replace("`", "'").replace("$", "S").replace('"@', '" @')


def enviar(titulo: str, mensagem: str, cfg: dict | None = None, url: str = "", importante: bool = False) -> None:
    if cfg is not None and not cfg.get("notificacoes", True):
        return
    try:
        from winotify import Notification, audio

        n = Notification(
            app_id=APP_ID,
            title=_limpo(titulo),
            msg=_limpo(mensagem),
            icon=str(ICONE) if ICONE.exists() else "",
            duration="long" if importante else "short",
            launch=url,
        )
        n.set_audio(audio.Reminder if importante else audio.Default, loop=False)
        n.show()
    except Exception as ex:  # notificação é acessório: nunca interrompe o resgate
        log.warning("notificação falhou: %s", ex)
