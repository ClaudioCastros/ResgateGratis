"""Menu interativo: o que aparece ao dar dois cliques no app."""
from __future__ import annotations

import argparse
import logging
import webbrowser

from rich import box
from rich.table import Table

from . import atualizacao, cli, config, inicializacao, ui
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
            ("7", "Gerar relatório para suporte" if not nova else f"[bold]Baixar a versão {nova['versao']}[/]"),
        ]
        if nova:
            itens.append(("8", "Gerar relatório para suporte"))
        itens.append(("0", "Sair"))
        _opcoes(itens, "O que você quer fazer?")
        escolha = Pergunta.ask("Opção", choices=[c for c, _ in itens], show_choices=False)
        console.clear()

        resgatar = argparse.Namespace(lojas=None, simular=False, mostrar=False, inicializacao=False)
        if escolha == "0":
            return 0
        if escolha == "1":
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
        elif escolha == "7" and nova:
            webbrowser.open(nova["url"])
        elif escolha in ("7", "8"):
            ui.info("As capturas de tela do relatório podem mostrar o nome da sua conta nas lojas.")
            if Confirma.ask("Gerar o relatório?", default=True):
                _rodar(cli.cmd_relatorio, None, cfg)
