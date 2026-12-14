import json

from resgategratis import atualizacao, config, historico


def test_versao_mais_nova():
    assert atualizacao.mais_nova("v1.2.0", "1.1.9")
    assert atualizacao.mais_nova("1.10.0", "1.9.0")
    assert not atualizacao.mais_nova("v1.1.0", "1.1.0")
    assert not atualizacao.mais_nova("1.0.5", "1.1.0")


def test_repositorio_aceita_url_ou_atalho():
    esperado = "ClaudioCastros/ResgateGratis"
    for texto in (
        "ClaudioCastros/ResgateGratis",
        "https://github.com/ClaudioCastros/ResgateGratis",
        "https://github.com/ClaudioCastros/ResgateGratis.git",
        "https://github.com/ClaudioCastros/ResgateGratis/",
        "git@github.com:ClaudioCastros/ResgateGratis.git",
    ):
        assert atualizacao.dono_repo(texto) == esperado, texto
    assert atualizacao.dono_repo("") == ""


def test_config_usuario_tem_prioridade(dados_temporarios):
    config.ARQUIVO_USUARIO.write_text(json.dumps({"lojas": ["epic"], "notificacoes": False}), encoding="utf-8")
    cfg = config.carregar()
    assert cfg["lojas"] == ["epic"]
    assert cfg["notificacoes"] is False
    assert cfg["steam"]["incluir_dlc"] is True  # padrão preservado


def test_config_corrompida_volta_ao_padrao(dados_temporarios):
    config.ARQUIVO_USUARIO.write_text("{ quebrado", encoding="utf-8")
    cfg = config.carregar()
    assert cfg["lojas"] == config.PADRAO["lojas"]
    assert config.AVISOS
    assert config.ARQUIVO_USUARIO.with_suffix(".json.bak").exists()


def test_config_corrige_valores_invalidos(dados_temporarios):
    config.ARQUIVO_USUARIO.write_text(
        json.dumps({"lojas": ["xbox"], "agendamento": {"horario": "25:99"}}), encoding="utf-8"
    )
    cfg = config.carregar()
    assert cfg["lojas"] == config.PADRAO["lojas"]
    assert cfg["agendamento"]["horario"] == "13:30"


def test_salvar_e_recarregar(dados_temporarios):
    cfg = config.carregar()
    cfg["agendamento"]["horario"] = "9:05"
    config.salvar(cfg)
    assert config.carregar()["agendamento"]["horario"] == "09:05"


def test_historico_so_registra_concluidos():
    historico.registrar("steam", "app:1", "A", "u", "falhou")
    assert not historico.ja_concluido("steam", "app:1")
    historico.registrar("steam", "app:1", "A", "u", "resgatado")
    assert historico.ja_concluido("steam", "app:1")
    assert not historico.ja_concluido("epic", "app:1")
