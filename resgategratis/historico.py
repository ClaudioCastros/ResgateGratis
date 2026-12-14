"""Histórico local dos jogos já resgatados (evita abrir o navegador à toa)."""
from __future__ import annotations

import json
from datetime import datetime

from .config import HISTORICO

CONCLUIDOS = {"resgatado", "ja_possui"}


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


def registrar(loja: str, oferta_id: str, titulo: str, url: str, status: str) -> None:
    if status not in CONCLUIDOS:
        return
    registros = carregar()
    registros.append(
        {
            "loja": loja,
            "id": oferta_id,
            "titulo": titulo,
            "url": url,
            "status": status,
            "data": datetime.now().isoformat(timespec="seconds"),
        }
    )
    HISTORICO.write_text(json.dumps(registros, ensure_ascii=False, indent=2), encoding="utf-8")
