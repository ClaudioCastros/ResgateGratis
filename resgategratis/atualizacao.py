"""Aviso de nova versão via GitHub Releases (no máximo 1 consulta por dia)."""
from __future__ import annotations

import json
import re
import time
import urllib.request

from . import __version__
from .config import DADOS

# Repositório no GitHub ("usuario/repo" ou a URL completa). Vazio = verificação desligada.
# O repositório precisa ser PÚBLICO: a consulta é feita sem login.
REPOSITORIO = "https://github.com/ClaudioCastros/ResgateGratis.git"

CACHE = DADOS / "atualizacao.json"
INTERVALO = 24 * 3600


def dono_repo(texto: str = REPOSITORIO) -> str:
    """Aceita 'usuario/repo', 'https://github.com/usuario/repo(.git)' ou 'git@github.com:usuario/repo.git'."""
    m = re.search(r"(?:github\.com[/:])?([\w.-]+)/([\w.-]+?)(?:\.git)?/?$", texto.strip())
    return f"{m.group(1)}/{m.group(2)}" if m else ""


def _numeros(versao: str) -> tuple[int, ...]:
    return tuple(int(n) for n in re.findall(r"\d+", versao)[:3])


def mais_nova(remota: str, local: str = __version__) -> bool:
    return _numeros(remota) > _numeros(local)


def consultar() -> dict:
    """Consulta o GitHub agora (sem cache). Retorna {'versao', 'url', 'nova', 'data'}.

    Levanta exceção se não conseguir (sem internet, GitHub fora, repositório não configurado).
    """
    repo = dono_repo()
    if not repo:
        raise RuntimeError("repositório de atualizações não configurado")
    req = urllib.request.Request(
        f"https://api.github.com/repos/{repo}/releases/latest",
        headers={"User-Agent": f"ResgateGratis/{__version__}", "Accept": "application/vnd.github+json"},
    )
    with urllib.request.urlopen(req, timeout=8) as r:
        dados = json.load(r)
    cache = {"verificado": time.time(), "versao": dados["tag_name"], "url": dados["html_url"]}
    try:
        CACHE.write_text(json.dumps(cache), encoding="utf-8")
    except OSError:
        pass
    return {
        "versao": dados["tag_name"].lstrip("vV"),
        "url": dados["html_url"],
        "nova": mais_nova(dados["tag_name"]),
        "data": (dados.get("published_at") or "")[:10],
    }


def verificar(cfg: dict, forcar: bool = False) -> dict | None:
    """Retorna {'versao', 'url'} se houver versão mais nova que a instalada; senão None."""
    repo = dono_repo()
    if not repo or not cfg.get("atualizacao", {}).get("verificar", True):
        return None
    try:
        cache = json.loads(CACHE.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        cache = {}

    if forcar or time.time() - cache.get("verificado", 0) > INTERVALO:
        try:
            r = consultar()
            cache = {"versao": r["versao"], "url": r["url"]}
        except Exception:
            return None  # sem internet ou GitHub fora: tenta de novo outro dia

    if cache.get("versao") and mais_nova(cache["versao"]):
        return {"versao": cache["versao"].lstrip("vV"), "url": cache["url"]}
    return None
