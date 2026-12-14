import json
from pathlib import Path

import pytest

FIXTURES = Path(__file__).parent / "fixtures"


def fixture(nome: str):
    return json.loads((FIXTURES / nome).read_text(encoding="utf-8"))


@pytest.fixture
def cfg():
    from resgategratis.config import PADRAO
    import copy

    return copy.deepcopy(PADRAO)


@pytest.fixture(autouse=True)
def dados_temporarios(tmp_path, monkeypatch):
    """Nenhum teste escreve nos dados reais do usuário."""
    from resgategratis import config, historico

    monkeypatch.setattr(historico, "HISTORICO", tmp_path / "historico.json")
    monkeypatch.setattr(config, "ARQUIVO_USUARIO", tmp_path / "config.json")
    monkeypatch.setattr(config, "ARQUIVO_DEV", tmp_path / "nao-existe.toml")
    monkeypatch.setattr(config, "DADOS", tmp_path)
    monkeypatch.setattr(config, "LOGS", tmp_path / "logs")
    monkeypatch.setattr(config, "CAPTURAS", tmp_path / "capturas")
    config.AVISOS.clear()
    return tmp_path
