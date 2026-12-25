"""Assistente da primeira execução: escolhe lojas, faz login guiado e liga a execução automática."""
from __future__ import annotations

import argparse

from rich import box
from rich.panel import Panel

from . import cli, config, inicializacao, ui
from .lojas import LOJAS
from .ui import Confirma, console

BOAS_VINDAS = """\
O [bold]Resgate Grátis[/] pega para você os jogos grátis da [bold]Steam[/], [bold]Epic Games[/], [bold]GOG[/]
e [bold]Amazon Luna[/] (para assinantes Prime).
Depois de configurado, ele roda sozinho quando o PC liga e avisa por notificação.

[bold]Sobre a sua segurança[/]
  • Você faz login [bold]no site oficial[/] de cada loja, numa janela do navegador Edge.
  • O app [bold]não lê nem guarda a sua senha[/]. Fica salva só a sessão
    (igual ao "lembrar de mim" de qualquer navegador), e ela fica [bold]neste PC[/].
  • Nada é enviado para outro lugar além das próprias lojas.

[bold]É bom saber[/]
  • A Epic costuma pedir um [bold]captcha[/] ao resgatar. O app mostra a janela e
    você resolve (o app nunca tenta burlar o captcha).
  • Jogos com [bold]conteúdo adulto/erótico[/] só são resgatados se você confirmar.
  • Automatizar o resgate pode não ser permitido pelos termos de uso de alguma loja.
    Use por sua conta.\
"""


def _passo(n: int, total: int, titulo: str) -> None:
    console.print()
    console.rule(f"[bold #2fc6ff] Passo {n} de {total} · {titulo} [/]", style="#7a7dff", align="left")


def executar(cfg: dict) -> None:
    console.clear()
    ui.banner("primeira configuração")
    console.print(Panel(BOAS_VINDAS, title="[bold]Bem-vindo![/]", border_style="#7a7dff", box=box.ROUNDED, padding=(1, 2)))
    if not Confirma.ask("Vamos configurar? (leva uns 2 minutos)", default=True):
        config.salvar(cfg)  # não pergunta de novo; tudo fica disponível no menu
        return

    total = 4
    _passo(1, total, "Lojas")
    escolhidas = [
        c
        for c, loja in LOJAS.items()
        if Confirma.ask(
            f"  Resgatar jogos da [bold]{loja.nome}[/]?" + (f" [dim]({loja.requisito})[/]" if loja.requisito else ""),
            default=not loja.requisito,
        )
    ]
    if not escolhidas:
        ui.aviso("Nenhuma loja escolhida; deixei todas ativadas. Dá para mudar em Configurações.")
        escolhidas = list(LOJAS)
    cfg["lojas"] = escolhidas
    config.salvar(cfg)

    _passo(2, total, "Entrar nas suas contas")
    cli.login_guiado(cfg, escolhidas)

    _passo(3, total, "Execução automática")
    if Confirma.ask(
        f"Rodar sozinho quando você ligar o PC e todo dia às {cfg['agendamento']['horario']}?", default=True
    ):
        cli.cmd_instalar(None, cfg)
    else:
        ui.info("Tudo bem. Dá para ligar depois no menu.")

    _passo(4, total, "Primeiro resgate")
    if Confirma.ask("Verificar e resgatar os jogos grátis agora?", default=True):
        cli.cmd_resgatar(argparse.Namespace(lojas=None, simular=False, mostrar=False, inicializacao=False), cfg)

    console.print()
    ui.ok("[bold]Configuração concluída![/] Você pode fechar esta janela; o resto é automático.")
    if not inicializacao.ativo():
        ui.info("Lembre de abrir o Resgate Grátis de vez em quando para resgatar os jogos.")
    cli.pausar("Pressione qualquer tecla para ir ao menu...")
