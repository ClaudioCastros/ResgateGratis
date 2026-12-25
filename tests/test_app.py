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


def test_historico_guarda_recusa_de_conteudo_adulto():
    historico.registrar("epic", "x:1", "Jogo", "u", "aguarda_confirmacao")
    assert historico.anterior("epic", "x:1") is None
    historico.registrar("epic", "x:1", "Jogo", "u", "recusado", "Steam: nudez")
    assert historico.anterior("epic", "x:1") == "recusado"
    assert not historico.ja_concluido("epic", "x:1")
    historico.registrar("epic", "x:1", "Jogo", "u", "resgatado")
    assert historico.anterior("epic", "x:1") == "resgatado"
    assert historico.carregar()[0]["detalhe"] == "Steam: nudez"


def test_config_conteudo_adulto(dados_temporarios):
    assert config.carregar()["conteudo_adulto"] == "perguntar"
    config.ARQUIVO_USUARIO.write_text(json.dumps({"conteudo_adulto": "talvez"}), encoding="utf-8")
    assert config.carregar()["conteudo_adulto"] == "perguntar"
    config.ARQUIVO_USUARIO.write_text(json.dumps({"conteudo_adulto": "pular"}), encoding="utf-8")
    assert config.carregar()["conteudo_adulto"] == "pular"


def test_decidir_conteudo_adulto(monkeypatch, cfg):
    from resgategratis import cli, ui

    respostas = []
    monkeypatch.setattr(ui.Confirma, "ask", classmethod(lambda cls, *a, **k: respostas.pop(0)))
    assert cli.decidir_adulto("J", "m", cfg, interativo=False) == "aguarda_confirmacao"
    respostas[:] = [False, True]
    assert cli.decidir_adulto("J", "m", cfg, interativo=True) == "recusado"
    assert cli.decidir_adulto("J", "m", cfg, interativo=True) == "resgatar"
    cfg["conteudo_adulto"] = "pular"
    assert cli.decidir_adulto("J", "m", cfg, interativo=True) == "adulto_pulado"
    cfg["conteudo_adulto"] = "resgatar"
    assert cli.decidir_adulto("J", "m", cfg, interativo=False) == "resgatar"
