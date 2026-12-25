"""Códigos de ativação (ex.: jogo da Amazon Luna entregue como código GOG).

O app não consegue ativar esses códigos sozinho: eles ficam guardados aqui e são lembrados
(menu, fim de cada resgate e notificação) até você ativar ou o prazo acabar.
"""
from __future__ import annotations

import json
import re
from datetime import date, datetime

from . import config

PADRAO_HISTORICO = re.compile(r"^código (?P<plat>.+?): (?P<codigo>\S+)(?: \(ative em (?P<url>\S+)\))?$")


def _arquivo():
    return config.DADOS / "codigos.json"


def _salvar(lista: list[dict]) -> None:
    _arquivo().write_text(json.dumps(lista, ensure_ascii=False, indent=2), encoding="utf-8")


def _importar_do_historico() -> list[dict]:
    """Versão 1.2.0 guardava o código só no texto do histórico: recupera esses."""
    from . import historico

    lista: list[dict] = []
    for r in historico.carregar():
        m = PADRAO_HISTORICO.match(r.get("detalhe") or "")
        if m and not any(c["loja"] == r["loja"] and c["id"] == r["id"] for c in lista):
            lista.append(
                {
                    "loja": r["loja"],
                    "id": r["id"],
                    "titulo": r["titulo"],
                    "plataforma": m["plat"],
                    "codigo": m["codigo"],
                    "ativar_em": m["url"] or "",
                    "prazo": None,
                    "obtido_em": r["data"],
                    "ativado_em": None,
                }
            )
    return lista


def carregar() -> list[dict]:
    if not _arquivo().exists():
        lista = _importar_do_historico()
        if lista:
            _salvar(lista)
        return lista
    try:
        return json.loads(_arquivo().read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []


def registrar(loja: str, oferta_id: str, titulo: str, plataforma: str | None, codigo: str,
              ativar_em: str = "", prazo: str | None = None) -> None:
    """Guarda (ou completa) um código. Nunca desfaz um 'ativado'."""
    lista = carregar()
    for c in lista:
        if c["loja"] == loja and c["id"] == oferta_id:
            c["codigo"] = codigo
            c["ativar_em"] = ativar_em or c.get("ativar_em", "")
            c["prazo"] = prazo or c.get("prazo")
            c["plataforma"] = plataforma or c.get("plataforma")
            break
    else:
        lista.append(
            {
                "loja": loja,
                "id": oferta_id,
                "titulo": titulo,
                "plataforma": plataforma,
                "codigo": codigo,
                "ativar_em": ativar_em,
                "prazo": prazo,
                "obtido_em": datetime.now().isoformat(timespec="seconds"),
                "ativado_em": None,
            }
        )
    _salvar(lista)


def marcar_ativado(loja: str, oferta_id: str) -> None:
    lista = carregar()
    for c in lista:
        if c["loja"] == loja and c["id"] == oferta_id and not c.get("ativado_em"):
            c["ativado_em"] = datetime.now().isoformat(timespec="seconds")
    _salvar(lista)


def dias_restantes(c: dict, hoje: date | None = None) -> int | None:
    if not c.get("prazo"):
        return None
    return (date.fromisoformat(c["prazo"]) - (hoje or date.today())).days


def situacao(c: dict, hoje: date | None = None) -> str:
    """'ativado', 'expirado' ou 'pendente'."""
    if c.get("ativado_em"):
        return "ativado"
    dias = dias_restantes(c, hoje)
    return "expirado" if dias is not None and dias < 0 else "pendente"


def pendentes(hoje: date | None = None) -> list[dict]:
    """Ainda dá para ativar: os que vencem primeiro vêm antes (sem prazo conhecido, por último)."""
    lista = [c for c in carregar() if situacao(c, hoje) == "pendente"]
    return sorted(lista, key=lambda c: (c.get("prazo") is None, c.get("prazo") or ""))


def prazo_texto(c: dict, hoje: date | None = None) -> str:
    dias = dias_restantes(c, hoje)
    if dias is None:
        return "prazo não informado"
    data = date.fromisoformat(c["prazo"]).strftime("%d/%m/%Y")
    if dias < 0:
        return f"venceu em {data}"
    if dias == 0:
        return f"vence HOJE ({data})"
    if dias == 1:
        return f"vence amanhã ({data})"
    return f"até {data} (faltam {dias} dias)"


def ocultar(texto: str) -> str:
    """Tira os códigos de um texto (ex.: logs que vão no relatório para suporte)."""
    for c in carregar():
        if c.get("codigo"):
            texto = texto.replace(c["codigo"], "[código omitido]")
    return texto
