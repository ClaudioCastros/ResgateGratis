"""Histórico local dos jogos já resgatados (evita abrir o navegador à toa).

Também guarda os jogos de conteúdo adulto que você recusou, para não perguntar de novo.
"""
from __future__ import annotations

import json
from datetime import datetime

from .config import HISTORICO

CONCLUIDOS = {"resgatado", "ja_possui"}
GUARDADOS = CONCLUIDOS | {"recusado"}


def carregar() -> list[dict]:
    try:
        return json.loads(HISTORICO.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return []


def ja_concluido(loja: str, oferta_id: str) -> bool:
    return any(
        r["loja"] == loja and r["id"] == oferta_id and r["status"] in CONCLUIDOS
        for r in carregar()
    )


def anterior(loja: str, oferta_id: str) -> str | None:
    """Situação mais recente guardada para a oferta (resgatado, ja_possui, recusado) ou None."""
    for r in reversed(carregar()):
        if r["loja"] == loja and r["id"] == oferta_id:
            return r["status"]
    return None


def registrar(loja: str, oferta_id: str, titulo: str, url: str, status: str, detalhe: str = "") -> None:
    if status not in GUARDADOS:
        return
    registros = carregar()
    registro = {
        "loja": loja,
        "id": oferta_id,
        "titulo": titulo,
        "url": url,
        "status": status,
        "data": datetime.now().isoformat(timespec="seconds"),
    }
    if detalhe:  # ex.: código de ativação entregue pela Amazon Luna
        registro["detalhe"] = detalhe
    registros.append(registro)
    HISTORICO.write_text(json.dumps(registros, ensure_ascii=False, indent=2), encoding="utf-8")
