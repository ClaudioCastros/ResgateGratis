"""Execução automática: atalho na pasta Inicializar + tarefa diária. Nada exige administrador."""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

from .config import CONGELADO, DADOS, PASTA_APP, PROJETO

ATALHO = (
    Path(os.environ["APPDATA"]) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup"
    / "Resgate Grátis.lnk"
)
TAREFA = "ResgateGratis"
ESTADO = DADOS / "inicializacao.json"
SEM_JANELA = subprocess.CREATE_NO_WINDOW


def _alvo() -> tuple[str, str]:
    """(programa, argumentos) que a inicialização deve executar."""
    if CONGELADO:
        return str(Path(sys.executable).resolve()), "resgatar --inicializacao"
    return str(PROJETO / "iniciar.bat"), ""


def _icone() -> str:
    ico = Path(__file__).resolve().parent / "recursos" / "icone.ico"
    return str(ico) if ico.exists() else ""


def _criar_atalho() -> None:
    programa, argumentos = _alvo()
    ps = (
        "$s = (New-Object -ComObject WScript.Shell).CreateShortcut($env:GR_ATALHO);"
        "$s.TargetPath = $env:GR_ALVO;"
        "$s.Arguments = $env:GR_ARGS;"
        "$s.WorkingDirectory = $env:GR_PASTA;"
        "$s.WindowStyle = 7;"  # minimizado
        "$s.Description = 'Resgata jogos gratis da Steam, Epic e GOG';"
        "if ($env:GR_ICONE) { $s.IconLocation = $env:GR_ICONE };"
        "$s.Save()"
    )
    env = {
        **os.environ,
        "GR_ATALHO": str(ATALHO),
        "GR_ALVO": programa,
        "GR_ARGS": argumentos,
        "GR_PASTA": str(PASTA_APP),
        "GR_ICONE": _icone(),
    }
    subprocess.run(
        ["powershell", "-NoProfile", "-Command", ps],
        check=True, env=env, capture_output=True, creationflags=SEM_JANELA,
    )


def _criar_tarefa(horario: str) -> None:
    programa, argumentos = _alvo()
    comando = f'"{programa}" {argumentos}'.strip()
    subprocess.run(
        ["schtasks", "/create", "/f", "/sc", "daily", "/st", horario, "/tn", TAREFA, "/tr", comando, "/it"],
        check=True, capture_output=True, creationflags=SEM_JANELA,
    )


def _remover_tarefa() -> None:
    subprocess.run(
        ["schtasks", "/delete", "/f", "/tn", TAREFA], capture_output=True, creationflags=SEM_JANELA
    )


def tarefa_existe() -> bool:
    r = subprocess.run(
        ["schtasks", "/query", "/tn", TAREFA], capture_output=True, creationflags=SEM_JANELA
    )
    return r.returncode == 0


def _estado_desejado(cfg: dict) -> dict:
    ag = cfg["agendamento"]
    return {"alvo": list(_alvo()), "diario": bool(ag["diario"]), "horario": ag["horario"]}


def ativo() -> bool:
    return ATALHO.exists()


def ativar(cfg: dict) -> None:
    _criar_atalho()
    desejado = _estado_desejado(cfg)
    if desejado["diario"]:
        _criar_tarefa(desejado["horario"])
    else:
        _remover_tarefa()
    ESTADO.write_text(json.dumps(desejado), encoding="utf-8")


def desativar() -> None:
    ATALHO.unlink(missing_ok=True)
    _remover_tarefa()
    ESTADO.unlink(missing_ok=True)


def sincronizar(cfg: dict) -> None:
    """Se estiver ativo, refaz atalho/tarefa quando o app mudou de pasta ou o horário mudou."""
    if not ativo():
        return
    try:
        atual = json.loads(ESTADO.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        atual = {}
    if atual != _estado_desejado(cfg):
        ativar(cfg)
