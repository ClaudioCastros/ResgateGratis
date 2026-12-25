"""Relatório para suporte: um .zip com logs e capturas para mandar a quem mantém o app."""
from __future__ import annotations

import ctypes
import json
import platform
import zipfile
from datetime import datetime
from pathlib import Path

from . import __version__, codigos
from .config import ARQUIVO_USUARIO, CAPTURAS, CONGELADO, LOGS


def area_de_trabalho() -> Path:
    buf = ctypes.create_unicode_buffer(260)
    # CSIDL_DESKTOPDIRECTORY = 0x10 (respeita Área de Trabalho redirecionada para o OneDrive)
    if ctypes.windll.shell32.SHGetFolderPathW(None, 0x10, None, 0, buf) == 0 and buf.value:
        return Path(buf.value)
    return Path.home() / "Desktop"


def _recentes(pasta: Path, padrao: str, n: int) -> list[Path]:
    return sorted(pasta.glob(padrao), key=lambda p: p.stat().st_mtime)[-n:]


def gerar() -> Path:
    destino = area_de_trabalho() / f"ResgateGratis-relatorio-{datetime.now():%Y%m%d-%H%M}.zip"
    info = {
        "versao": __version__,
        "executavel": CONGELADO,
        "windows": platform.platform(),
        "python": platform.python_version(),
        "gerado_em": datetime.now().isoformat(timespec="seconds"),
    }
    with zipfile.ZipFile(destino, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("info.json", json.dumps(info, ensure_ascii=False, indent=2))
        if ARQUIVO_USUARIO.exists():
            z.write(ARQUIVO_USUARIO, "config.json")
        for arq in _recentes(LOGS, "*.log", 15):
            # Os logs mostram os códigos de ativação (ex.: GOG): eles não saem deste PC.
            texto = arq.read_text(encoding="utf-8", errors="replace")
            z.writestr(f"logs/{arq.name}", codigos.ocultar(texto))
        for arq in _recentes(CAPTURAS, "*.png", 10):
            z.write(arq, f"capturas/{arq.name}")
        # Nunca inclui o perfil do navegador (sessões/cookies).
    return destino
