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


# ------------------------------------------------------------ códigos de ativação
from datetime import date  # noqa: E402

from resgategratis import codigos  # noqa: E402
from resgategratis.lojas import luna  # noqa: E402


def test_codigo_fica_pendente_ate_ativar():
    hoje = date(2026, 12, 25)
    codigos.registrar("luna", "a", "WarBreeds", "GOG", "ABC123", "https://www.gog.com/redeem/ABC123", "2027-01-08")
    codigos.registrar("luna", "b", "Sem Prazo", "Legacy Games", "ZZZ999")
    codigos.registrar("luna", "c", "Urgente", "GOG", "URG111", "", "2026-12-26")
    assert [c["titulo"] for c in codigos.pendentes(hoje)] == ["Urgente", "WarBreeds", "Sem Prazo"]
    assert codigos.prazo_texto(codigos.pendentes(hoje)[0], hoje) == "vence amanhã (26/12/2026)"
    assert codigos.prazo_texto(codigos.pendentes(hoje)[1], hoje) == "até 08/01/2027 (faltam 14 dias)"

    codigos.marcar_ativado("luna", "a")
    codigos.registrar("luna", "a", "WarBreeds", "GOG", "ABC123")  # registrar de novo não "desativa"
    assert "WarBreeds" not in [c["titulo"] for c in codigos.pendentes(hoje)]
    assert codigos.situacao(codigos.carregar()[0]) == "ativado"


def test_codigo_vencido_sai_do_lembrete():
    codigos.registrar("luna", "a", "Velho", "GOG", "OLD000", "", "2026-12-01")
    assert codigos.pendentes(date(2026, 12, 25)) == []
    assert codigos.situacao(codigos.carregar()[0], date(2026, 12, 25)) == "expirado"


def test_codigos_importados_do_historico_da_versao_1_2_0():
    historico.registrar(
        "luna", "x", "WarBreeds", "u", "resgatado", "código GOG: ABC123 (ative em https://www.gog.com/redeem/ABC123)"
    )
    historico.registrar("luna", "y", "Arcadia", "u", "resgatado", "Sent to your Amazon Games library")
    lista = codigos.carregar()
    assert [(c["titulo"], c["codigo"], c["ativar_em"]) for c in lista] == [
        ("WarBreeds", "ABC123", "https://www.gog.com/redeem/ABC123")
    ]


def test_relatorio_nao_leva_codigos():
    codigos.registrar("luna", "a", "WarBreeds", "GOG", "ABC123")
    assert codigos.ocultar("Resgatado: WarBreeds código GOG: ABC123") == (
        "Resgatado: WarBreeds código GOG: [código omitido]"
    )


def test_prazo_da_oferta_luna():
    assert luna.prazo_da_oferta("Jan 8, 2027") == "2027-01-08"
    assert luna.prazo_da_oferta("December 28, 2026") == "2026-12-28"
    assert luna.prazo_da_oferta("em breve") is None


def test_consultar_atualizacao(monkeypatch, dados_temporarios):
    import io

    monkeypatch.setattr(atualizacao, "CACHE", dados_temporarios / "atualizacao.json")
    resposta = {"tag_name": "v9.0.0", "html_url": "https://exemplo/rel", "published_at": "2027-01-02T10:00:00Z"}
    monkeypatch.setattr(
        atualizacao.urllib.request, "urlopen", lambda req, timeout: io.BytesIO(json.dumps(resposta).encode())
    )
    assert atualizacao.consultar() == {"versao": "9.0.0", "url": "https://exemplo/rel", "nova": True, "data": "2027-01-02"}
    # o aviso automático reaproveita a mesma consulta
    assert atualizacao.verificar({"atualizacao": {"verificar": True}}, forcar=True) == {
        "versao": "9.0.0", "url": "https://exemplo/rel"
    }
    resposta["tag_name"] = "v0.0.1"
    assert atualizacao.consultar()["nova"] is False
