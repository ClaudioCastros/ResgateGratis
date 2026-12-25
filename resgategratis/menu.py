"""Menu interativo: o que aparece ao dar dois cliques no app."""
from __future__ import annotations

import argparse
import logging
import subprocess
import webbrowser

from rich import box
from rich.table import Table

from . import atualizacao, cli, codigos, config, inicializacao, ui
from .lojas import LOJAS
from .navegador import NavegadorAusente, PerfilEmUso
from .ui import Confirma, Pergunta, console

log = logging.getLogger(__name__)


def _sim(v: bool) -> str:
    return "[green]Sim[/]" if v else "[dim]Não[/]"


def _opcoes(itens: list[tuple[str, str]], titulo: str) -> None:
    t = Table(box=box.ROUNDED, show_header=False, title=f"[bold]{titulo}[/]", border_style="#7a7dff", padding=(0, 2))
    t.add_column(style="bold #2fc6ff", justify="right")
    t.add_column()
    for chave, texto in itens:
        t.add_row(chave, texto)
    console.print(t)


def _rodar(funcao, *args) -> None:
    """Executa uma ação do menu sem derrubar o menu se algo der errado."""
    try:
        funcao(*args)
    except (PerfilEmUso, NavegadorAusente) as ex:
        ui.erro(str(ex))
    except KeyboardInterrupt:
        ui.aviso("Cancelado.")
    except Exception:
        log.exception("erro no menu")
        ui.erro(
            f"Algo deu errado. Detalhes em [bold]{config.LOGS / 'app.log'}[/]. "
            "Se continuar, use [bold]Gerar relatório para suporte[/]."
        )
    cli.pausar()


def _salvar(cfg: dict) -> None:
    config.salvar(cfg)
    try:
        inicializacao.sincronizar(cfg)
    except Exception:
        log.exception("falha ao sincronizar inicialização")


# ------------------------------------------------------------- configurações
def _lojas(cfg: dict) -> None:
    while True:
        console.clear()
        itens = [
            (str(i), f"{l.nome:<12} {_sim(chave in cfg['lojas'])}")
            for i, (chave, l) in enumerate(LOJAS.items(), 1)
        ]
        _opcoes(itens + [("0", "Voltar")], "Lojas: digite o número para ligar/desligar")
        escolha = Pergunta.ask("Opção", choices=[str(i) for i in range(len(LOJAS) + 1)], show_choices=False)
        if escolha == "0":
            return
        chave = list(LOJAS)[int(escolha) - 1]
        if chave in cfg["lojas"]:
            if len(cfg["lojas"]) == 1:
                ui.aviso("Pelo menos uma loja precisa ficar ativada.")
                cli.pausar()
                continue
            cfg["lojas"].remove(chave)
        else:
            cfg["lojas"] = [c for c in LOJAS if c in cfg["lojas"] or c == chave]
        _salvar(cfg)


def _conteudo_adulto(cfg: dict) -> None:
    console.clear()
    modos = list(config.MODOS_ADULTO.items())
    _opcoes(
        [(str(i), texto + ("  [green]◀ atual[/]" if chave == cfg["conteudo_adulto"] else ""))
         for i, (chave, texto) in enumerate(modos, 1)] + [("0", "Voltar")],
        "Jogos com conteúdo adulto/erótico",
    )
    ui.info(
        "[dim]A classificação vem da Steam e da GOG (só jogos eróticos; violência ou\n"
        "    uma cena de nudez, como em The Witcher 3, não contam).\n"
        "    Rodando sozinho, 'Perguntar' deixa o jogo esperando e avisa por notificação.\n"
        "    'Resgatar sem perguntar' também resgata os que você recusou antes.[/]"
    )
    escolha = Pergunta.ask("Opção", choices=[str(i) for i in range(len(modos) + 1)], show_choices=False)
    if escolha != "0":
        cfg["conteudo_adulto"] = modos[int(escolha) - 1][0]


def _horario(cfg: dict) -> None:
    ag = cfg["agendamento"]
    if not Confirma.ask("Verificar também todo dia num horário fixo?", default=ag["diario"]):
        ag["diario"] = False
    else:
        ag["diario"] = True
        while True:
            h = Pergunta.ask("Horário (HH:MM)", default=ag["horario"])
            try:
                hh, mm = (int(x) for x in h.split(":"))
                assert 0 <= hh < 24 and 0 <= mm < 60
                ag["horario"] = f"{hh:02d}:{mm:02d}"
                break
            except Exception:
                ui.aviso("Use o formato HH:MM, por exemplo 13:30.")
    _salvar(cfg)
    if not inicializacao.ativo():
        ui.info("A execução automática está desligada; o horário vale quando você ligá-la no menu.")
        cli.pausar()


def _configuracoes(cfg: dict) -> None:
    while True:
        console.clear()
        ag = cfg["agendamento"]
        lojas = ", ".join(LOJAS[c].nome for c in cfg["lojas"])
        _opcoes(
            [
                ("1", f"Lojas ativas: [bold]{lojas}[/]"),
                ("2", f"Incluir DLCs grátis da Steam: {_sim(cfg['steam']['incluir_dlc'])}"),
                ("3", f"Verificar todo dia: {_sim(ag['diario'])}" + (f" às [bold]{ag['horario']}[/]" if ag["diario"] else "")),
                ("4", f"Notificações do Windows: {_sim(cfg['notificacoes'])}"),
                ("5", f"Mostrar o navegador trabalhando: {_sim(not cfg['navegador']['oculto'])}"),
                ("6", f"Avisar quando houver versão nova: {_sim(cfg['atualizacao']['verificar'])}"),
                ("7", f"Jogos com conteúdo adulto/erótico: [bold]{config.MODOS_ADULTO[cfg['conteudo_adulto']]}[/]"),
                ("0", "Voltar"),
            ],
            "Configurações",
        )
        escolha = Pergunta.ask("Opção", choices=[str(i) for i in range(8)], show_choices=False)
        if escolha == "0":
            return
        if escolha == "1":
            _lojas(cfg)
        elif escolha == "2":
            cfg["steam"]["incluir_dlc"] = not cfg["steam"]["incluir_dlc"]
        elif escolha == "3":
            _horario(cfg)
        elif escolha == "4":
            cfg["notificacoes"] = not cfg["notificacoes"]
        elif escolha == "5":
            cfg["navegador"]["oculto"] = not cfg["navegador"]["oculto"]
        elif escolha == "6":
            cfg["atualizacao"]["verificar"] = not cfg["atualizacao"]["verificar"]
        elif escolha == "7":
            _conteudo_adulto(cfg)
        _salvar(cfg)


# ---------------------------------------------------------------------- menu
def _entrar(cfg: dict) -> None:
    """Login em todas as lojas ativas ou numa loja específica, mesmo desligada (ex.: Amazon Luna)."""
    console.clear()
    lojas = list(LOJAS.items())
    itens = [("1", "Todas as lojas ativas")]
    for i, (chave, loja) in enumerate(lojas, 2):
        if chave in cfg["lojas"]:
            situacao = "[green]ativa[/]"
        else:
            situacao = "[dim]desligada" + (f" · {loja.requisito}" if loja.requisito else "") + "[/]"
        itens.append((str(i), f"{loja.nome:<12} {situacao}"))
    _opcoes(itens + [("0", "Voltar")], "Entrar em qual loja?")
    escolha = Pergunta.ask("Opção", choices=[str(i) for i in range(len(lojas) + 2)], show_choices=False)
    if escolha == "0":
        return
    chaves = list(cfg["lojas"]) if escolha == "1" else [lojas[int(escolha) - 2][0]]

    def acao() -> None:
        console.clear()
        cli.cmd_login(argparse.Namespace(lojas=chaves), cfg)
        for chave in chaves:
            if chave not in cfg["lojas"] and Confirma.ask(
                f"\nAtivar a [bold]{LOJAS[chave].nome}[/] nos resgates (inclusive nos automáticos)?", default=True
            ):
                cfg["lojas"] = [c for c in LOJAS if c in cfg["lojas"] or c == chave]
                _salvar(cfg)
                ui.ok(f"{LOJAS[chave].nome} ativada.")

    _rodar(acao)


def _copiar(texto: str) -> bool:
    try:
        subprocess.run(["clip"], input=texto.encode("utf-16-le"), check=True, creationflags=0x08000000)
        return True
    except Exception:
        return False


def _codigos() -> None:
    """Códigos de ativação: abrir a página de ativação, copiar o código, marcar como ativado."""
    while True:
        console.clear()
        lista = codigos.pendentes() + [c for c in codigos.carregar() if codigos.situacao(c) != "pendente"]
        if not lista:
            ui.ok("Nenhum código de ativação guardado.")
            cli.pausar()
            return
        ui.painel_codigos(codigos.pendentes())
        itens = []
        for i, c in enumerate(lista, 1):
            sit = codigos.situacao(c)
            if sit == "ativado":
                estado = "[green]✔ ativado[/]"
            elif sit == "expirado":
                estado = f"[dim]✖ {codigos.prazo_texto(c)}[/]"
            else:
                estado = f"[yellow]{codigos.prazo_texto(c)}[/]"
            itens.append((str(i), f"{ui.e(c['titulo'])} [dim]({ui.e(c.get('plataforma') or 'outra loja')})[/] · {estado}"))
        _opcoes(itens + [("0", "Voltar")], "Escolha o código")
        escolha = Pergunta.ask("Opção", choices=[str(i) for i in range(len(lista) + 1)], show_choices=False)
        if escolha == "0":
            return
        c = lista[int(escolha) - 1]
        acoes = [("1", "Abrir a página de ativação" + ("" if c.get("ativar_em") else " [dim](não informada)[/]")),
                 ("2", "Copiar o código"),
                 ("3", "Já ativei: parar de lembrar" if not c.get("ativado_em") else "[dim]Já marcado como ativado[/]"),
                 ("0", "Voltar")]
        console.print()
        _opcoes(acoes, f"{ui.e(c['titulo'])}: código {ui.e(c['codigo'])}")
        acao = Pergunta.ask("Opção", choices=["0", "1", "2", "3"], show_choices=False)
        if acao == "1" and c.get("ativar_em"):
            webbrowser.open(c["ativar_em"])
            ui.info("A página abriu no seu navegador. Depois de ativar, volte e escolha 'Já ativei'.")
            cli.pausar()
        elif acao == "2":
            if _copiar(c["codigo"]):
                ui.ok("Código copiado. É só colar (Ctrl+V) na página da loja.")
            else:
                ui.aviso(f"Não consegui copiar. Anote o código: [bold]{ui.e(c['codigo'])}[/]")
            cli.pausar()
        elif acao == "3":
            codigos.marcar_ativado(c["loja"], c["id"])


def _verificar_atualizacao(nova: dict | None) -> dict | None:
    """Consulta o GitHub na hora. Retorna a versão nova (para o aviso do menu) ou None."""
    if nova:  # já se sabe de uma versão nova: a opção vira "Baixar"
        webbrowser.open(nova["url"])
        ui.info(f"A página da versão [bold]{nova['versao']}[/] abriu no seu navegador.")
        _instrucoes_atualizar()
        cli.pausar()
        return nova
    try:
        with ui.etapa("Consultando a versão mais recente no GitHub..."):
            r = atualizacao.consultar()
    except Exception as ex:
        log.warning("verificação de atualização falhou: %s", ex)
        ui.erro("Não consegui consultar agora. Confira a internet e tente de novo em alguns minutos.")
        cli.pausar()
        return None
    from . import __version__

    if not r["nova"]:
        ui.ok(f"Você já está na versão mais recente: [bold]{__version__}[/]")
        cli.pausar()
        return None
    data = ""
    if r.get("data"):
        a, m, d = r["data"].split("-")
        data = f" [dim](publicada em {d}/{m}/{a})[/]"
    ui.aviso(f"Nova versão disponível: [bold]{r['versao']}[/]{data}. Você está na {__version__}.")
    nova = {"versao": r["versao"], "url": r["url"]}
    if Confirma.ask("Abrir a página de download?", default=True):
        webbrowser.open(r["url"])
        _instrucoes_atualizar()
    cli.pausar()
    return nova


def _instrucoes_atualizar() -> None:
    ui.info(
        "Baixe o [bold]ResgateGratis-v….zip[/], feche este app e extraia o zip [bold]por cima desta pasta[/].\n"
        "    Login, histórico e códigos são mantidos."
    )


def _alternar_inicializacao(cfg: dict) -> None:
    if inicializacao.ativo():
        cli.cmd_desinstalar(None, cfg)
    else:
        cli.cmd_instalar(None, cfg)


def executar(cfg: dict) -> int:
    if not config.existe_config_usuario():
        from .assistente import executar as assistente

        assistente(cfg)

    nova = atualizacao.verificar(cfg)
    while True:
        console.clear()
        ui.banner("")
        if nova:
            ui.aviso(f"Nova versão [bold]{nova['versao']}[/] disponível! Escolha a opção 7 para baixar.")
        auto = inicializacao.ativo()
        itens = [
            ("1", "Resgatar jogos agora"),
            ("2", "Entrar nas lojas"),
            ("3", "Ver minhas contas conectadas"),
            ("4", "Histórico de resgates"),
            ("5", "Configurações"),
            ("6", f"Rodar sozinho ao ligar o PC: {'[green]LIGADO[/]' if auto else '[yellow]DESLIGADO[/]'}"),
            ("7", f"[bold]Baixar a versão {nova['versao']}[/]" if nova else "Verificar atualização"),
            ("8", "Gerar relatório para suporte"),
        ]
        pendentes = codigos.pendentes()
        opcao_codigos = "9" if codigos.carregar() else None
        if opcao_codigos:
            rotulo = f"[bold yellow]Códigos para ativar ({len(pendentes)})[/]" if pendentes else "Códigos de ativação"
            itens.append((opcao_codigos, rotulo))
        itens.append(("0", "Sair"))
        for c in pendentes:  # lembrete fixo até você ativar
            console.print(f"  {ui.linha_codigo(c)}")
        if pendentes:
            console.print(f"  [dim]   Detalhes, link e 'já ativei': opção {opcao_codigos}.[/]")
        _opcoes(itens, "O que você quer fazer?")
        escolha = Pergunta.ask("Opção", choices=[c for c, _ in itens], show_choices=False)
        console.clear()

        resgatar = argparse.Namespace(lojas=None, simular=False, mostrar=False, inicializacao=False)
        if escolha == "0":
            return 0
        if escolha == opcao_codigos:
            _codigos()
        elif escolha == "1":
            _rodar(cli.cmd_resgatar, resgatar, cfg)
        elif escolha == "2":
            _entrar(cfg)
        elif escolha == "3":
            _rodar(cli.cmd_status, argparse.Namespace(lojas=None), cfg)
        elif escolha == "4":
            _rodar(cli.cmd_historico, argparse.Namespace(ultimos=50), cfg)
        elif escolha == "5":
            _configuracoes(cfg)
        elif escolha == "6":
            _rodar(_alternar_inicializacao, cfg)
        elif escolha == "7":
            nova = _verificar_atualizacao(nova)
        elif escolha == "8":
            ui.info(
                "As capturas de tela do relatório podem mostrar o nome da sua conta nas lojas. "
                "Os códigos de ativação são retirados dos logs."
            )
            if Confirma.ask("Gerar o relatório?", default=True):
                _rodar(cli.cmd_relatorio, None, cfg)
