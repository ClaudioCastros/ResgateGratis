"""Caminhos e configuração do Resgate Grátis.

Precedência da configuração: padrões (PADRAO) < config.toml (só em desenvolvimento)
< config.json (preferências que o usuário escolhe pelo menu).
"""
from __future__ import annotations

import copy
import json
import os
import sys
import tomllib
from pathlib import Path

CONGELADO = getattr(sys, "frozen", False)  # rodando como .exe (PyInstaller)

PROJETO = Path(__file__).resolve().parent.parent
# Pasta onde está o programa: a do .exe, ou a raiz do projeto em desenvolvimento.
PASTA_APP = Path(sys.executable).resolve().parent if CONGELADO else PROJETO

_LOCAL = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local")) / "ResgateGratis"

# Sessões do navegador (dado sensível) ficam sempre fora da pasta do programa.
# Quem grava nessa pasta é o próprio Edge.
PERFIL_NAVEGADOR = _LOCAL / "perfil-navegador"

# No .exe, todos os dados ficam em %LOCALAPPDATA%\ResgateGratis: trocar a pasta do programa
# ou atualizar não perde login nem histórico. Em desenvolvimento ficam em ./dados, porque o
# Python da Microsoft Store redireciona o que ele grava em %LOCALAPPDATA% para uma pasta oculta.
DADOS = _LOCAL if CONGELADO else PROJETO / "dados"
HISTORICO = DADOS / "historico.json"
LOGS = DADOS / "logs"
CAPTURAS = DADOS / "capturas"
ARQUIVO_USUARIO = DADOS / "config.json"
ARQUIVO_DEV = PROJETO / "config.toml"

# O que fazer com jogos de temática adulta/erótica.
MODOS_ADULTO = {
    "perguntar": "Perguntar antes de resgatar",
    "pular": "Nunca resgatar",
    "resgatar": "Resgatar sem perguntar",
}

PADRAO: dict = {
    # A Amazon Luna fica de fora por padrão: precisa de Amazon Prime (o assistente pergunta).
    "lojas": ["steam", "epic", "gog"],
    "pais": "BR",
    "navegador": {"canal": "msedge", "oculto": True},
    "steam": {"incluir_dlc": True},
    "conteudo_adulto": "perguntar",
    "notificacoes": True,
    "agendamento": {"diario": True, "horario": "13:30"},
    "inicializacao": {"fechar_apos": 15, "aguardar_internet": 180},
    "atualizacao": {"verificar": True},
}

# Avisos gerados ao carregar (ex.: config.json corrompido), mostrados pela interface.
AVISOS: list[str] = []


def _mesclar(base: dict, extra: dict) -> dict:
    for chave, valor in extra.items():
        if isinstance(valor, dict) and isinstance(base.get(chave), dict):
            _mesclar(base[chave], valor)
        elif chave in base or not isinstance(valor, dict):
            base[chave] = valor
    return base


def _validar(cfg: dict) -> dict:
    """Corrige valores que quebrariam o app, voltando ao padrão."""
    from .lojas import LOJAS  # import tardio: evita ciclo

    lojas = [l for l in cfg.get("lojas", []) if l in LOJAS] if isinstance(cfg.get("lojas"), list) else []
    if not lojas and cfg.get("lojas"):
        AVISOS.append("Lista de lojas inválida na configuração; usando todas.")
        lojas = list(PADRAO["lojas"])
    cfg["lojas"] = lojas
    if cfg.get("conteudo_adulto") not in MODOS_ADULTO:
        cfg["conteudo_adulto"] = PADRAO["conteudo_adulto"]
    h = str(cfg["agendamento"].get("horario", ""))
    try:
        hh, mm = (int(x) for x in h.split(":"))
        assert 0 <= hh < 24 and 0 <= mm < 60
        cfg["agendamento"]["horario"] = f"{hh:02d}:{mm:02d}"
    except Exception:
        cfg["agendamento"]["horario"] = PADRAO["agendamento"]["horario"]
    return cfg


def existe_config_usuario() -> bool:
    return ARQUIVO_USUARIO.exists()


def carregar() -> dict:
    for pasta in (DADOS, LOGS, CAPTURAS):
        pasta.mkdir(parents=True, exist_ok=True)
    cfg = copy.deepcopy(PADRAO)
    if not CONGELADO and ARQUIVO_DEV.exists():
        try:
            with ARQUIVO_DEV.open("rb") as f:
                _mesclar(cfg, tomllib.load(f))
        except (tomllib.TOMLDecodeError, OSError) as ex:
            AVISOS.append(f"config.toml ignorado: {ex}")
    if ARQUIVO_USUARIO.exists():
        try:
            _mesclar(cfg, json.loads(ARQUIVO_USUARIO.read_text(encoding="utf-8")))
        except (json.JSONDecodeError, OSError, AttributeError):
            AVISOS.append("O arquivo de configuração estava danificado; usando as opções padrão.")
            ARQUIVO_USUARIO.replace(ARQUIVO_USUARIO.with_suffix(".json.bak"))
    return _validar(cfg)


def salvar(cfg: dict) -> None:
    ARQUIVO_USUARIO.parent.mkdir(parents=True, exist_ok=True)
    dados = {k: v for k, v in cfg.items() if k in PADRAO}
    ARQUIVO_USUARIO.write_text(json.dumps(dados, ensure_ascii=False, indent=2), encoding="utf-8")
