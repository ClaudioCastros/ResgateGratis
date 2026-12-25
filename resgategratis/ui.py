"""Tudo o que aparece no terminal."""
from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime

from rich import box
from rich.align import Align
from rich.console import Console, Group
from rich.markup import escape
from rich.panel import Panel
from rich.prompt import Confirm, Prompt
from rich.table import Table
from rich.text import Text

console = Console(record=True, highlight=False)


class Pergunta(Prompt):
    illegal_choice_message = "[prompt.invalid.choice]Opção inválida. Digite um dos números da lista."


class Confirma(Confirm):
    choices = ["s", "n"]
    validate_error_message = "[prompt.invalid]Responda s (sim) ou n (não)."

    def render_default(self, default) -> Text:  # mostra (S/n) em vez de (y)
        return Text(f"({'S/n' if default else 's/N'})", "prompt.default")

    def make_prompt(self, default) -> Text:
        prompt = self.prompt.copy()
        prompt.end = ""
        prompt.append(" ")
        prompt.append(self.render_default(default))
        prompt.append(self.prompt_suffix)
        return prompt

LOGO = [
    "██████╗ ███████╗███████╗ ██████╗  █████╗ ████████╗███████╗",
    "██╔══██╗██╔════╝██╔════╝██╔════╝ ██╔══██╗╚══██╔══╝██╔════╝",
    "██████╔╝█████╗  ███████╗██║  ███╗███████║   ██║   █████╗  ",
    "██╔══██╗██╔══╝  ╚════██║██║   ██║██╔══██║   ██║   ██╔══╝  ",
    "██║  ██║███████╗███████║╚██████╔╝██║  ██║   ██║   ███████╗",
    "╚═╝  ╚═╝╚══════╝╚══════╝ ╚═════╝ ╚═╝  ╚═╝   ╚═╝   ╚══════╝",
]
SUBLOGO = "G   R   Á   T   I   S"
GRADIENTE = ["#ff4fd8", "#d65cff", "#a46bff", "#7a7dff", "#4f9dff", "#2fc6ff"]

ROTULOS = {
    "resgatado": "[bold green]✔ Resgatado[/]",
    "ja_possui": "[dim]● Já estava na biblioteca[/]",
    "anterior": "[dim]↺ Resgatado anteriormente[/]",
    "sem_login": "[yellow]⚠ Precisa de login[/]",
    "requer_base": "[dim yellow]⊘ DLC: falta o jogo base[/]",
    "requer_vinculo": "[yellow]⚠ Vincule a conta da loja[/]",
    "recusado": "[dim]⊘ Recusado (conteúdo adulto)[/]",
    "adulto_pulado": "[dim]⊘ Pulado (conteúdo adulto)[/]",
    "aguarda_confirmacao": "[yellow]? Conteúdo adulto: confirme no app[/]",
    "falhou": "[bold red]✖ Falhou[/]",
    "simulacao": "[cyan]◌ Disponível (simulação)[/]",
}


# Situações que precisam de uma ação sua.
PENDENCIAS = ("falhou", "sem_login", "requer_vinculo", "aguarda_confirmacao")


def e(texto: str) -> str:
    return escape(str(texto))


def banner(subtitulo: str) -> None:
    if console.width >= 66:
        logo = Text()
        for linha, cor in zip(LOGO, GRADIENTE):
            logo.append(linha + "\n", style=f"bold {cor}")
        logo.append("\n" + SUBLOGO.center(len(LOGO[0])) + "\n", style="bold #2fc6ff")
        topo = Align.center(logo)
    else:
        topo = Align.center(Text("RESGATE GRÁTIS", style="bold #a46bff"))
    from . import __version__

    rodape = Align.center(
        Text.assemble(
            ("jogos grátis da Steam, Epic, GOG e Amazon Luna no automático · ", "dim"),
            (f"v{__version__}", "dim"),
            (f" · {subtitulo}" if subtitulo else "", "dim italic"),
        )
    )
    console.print(Panel(Group(topo, rodape), box=box.ROUNDED, border_style="#7a7dff", padding=(1, 2)))


def cabecalho(nome: str, cor: str) -> None:
    console.print()
    console.rule(f"[bold {cor}] ◆ {nome} [/]", style=cor, align="left")


def ok(msg: str) -> None:
    console.print(f"  [bold green]✔[/] {msg}")


def aviso(msg: str) -> None:
    console.print(f"  [bold yellow]⚠[/] {msg}")


def erro(msg: str) -> None:
    console.print(f"  [bold red]✖[/] {msg}")


def info(msg: str) -> None:
    console.print(f"  [dim]•[/] {msg}")


def item(msg: str) -> None:
    console.print(f"     [#7a7dff]›[/] {msg}")


@contextmanager
def etapa(msg: str):
    with console.status(f"[bold]{msg}[/]", spinner="dots", spinner_style="#2fc6ff") as st:
        yield st


def _janela_console(comando: int) -> None:
    try:
        import ctypes

        hwnd = ctypes.windll.kernel32.GetConsoleWindow()
        if hwnd:
            ctypes.windll.user32.ShowWindow(hwnd, comando)
            if comando == 9:
                ctypes.windll.user32.SetForegroundWindow(hwnd)
    except Exception:
        pass


def minimizar_console() -> None:
    _janela_console(6)  # SW_MINIMIZE


def restaurar_console() -> None:
    _janela_console(9)  # SW_RESTORE


def data_curta(d: datetime | None) -> str:
    return d.astimezone().strftime("%d/%m %H:%M") if d else ""


def _urgente(c: dict) -> bool:
    from . import codigos

    dias = codigos.dias_restantes(c)
    return dias is not None and dias <= 3


def linha_codigo(c: dict) -> str:
    """Uma linha: para o topo do menu."""
    from . import codigos

    cor = "bold red" if _urgente(c) else "yellow"
    return (
        f"🔑 [bold]{e(c['titulo'])}[/] [dim]({e(c.get('plataforma') or 'outra loja')})[/]: "
        f"código [bold cyan]{e(c['codigo'])}[/] · [{cor}]{e(codigos.prazo_texto(c))}[/]"
    )


def painel_codigos(lista: list[dict]) -> None:
    """Quadro com tudo o que é preciso para ativar cada código: código, prazo e onde."""
    if not lista:
        return
    from . import codigos

    blocos = []
    for c in lista:
        cor = "bold red" if _urgente(c) else "yellow"
        onde = c.get("ativar_em") or f"na loja {c.get('plataforma') or 'indicada'}"
        blocos.append(
            f"[bold]{e(c['titulo'])}[/] [dim]· {e(c.get('plataforma') or 'outra loja')} · obtido na "
            f"{e(c['loja'].upper())}[/]\n"
            f"   Código:   [bold cyan]{e(c['codigo'])}[/]\n"
            f"   Prazo:    [{cor}]{e(codigos.prazo_texto(c))}[/]\n"
            f"   Ative em: {e(onde)}"
        )
    console.print(
        Panel(
            "\n\n".join(blocos),
            title=f"[bold]🔑 Código(s) para ativar ({len(lista)})[/]",
            subtitle="[dim]o lembrete some quando você ativar · menu → Códigos para ativar[/]",
            border_style="red" if any(_urgente(c) for c in lista) else "yellow",
            box=box.ROUNDED,
            padding=(1, 2),
        )
    )


def resumo(resultados: list, segundos: float) -> None:
    console.print()
    if resultados:
        tabela = Table(box=box.SIMPLE_HEAVY, header_style="bold #a46bff", expand=False)
        tabela.add_column("Loja", style="bold")
        tabela.add_column("Jogo")
        tabela.add_column("Situação")
        for r in resultados:
            tabela.add_row(r.oferta.loja.upper(), e(r.oferta.titulo), ROTULOS.get(r.status, r.status))
        console.print(Align.center(tabela))

    novos = [r for r in resultados if r.status == "resgatado"]
    if novos:
        corpo = Text.from_markup(
            "\n".join(
                f"[bold green]✔[/] {e(r.oferta.titulo)} [dim]({r.oferta.loja.upper()})[/]"
                + (f"\n   [cyan]{e(r.detalhe)}[/]" if r.detalhe else "")
                for r in novos
            )
        )
        titulo, borda = "🎮 Jogos resgatados na sua conta", "green"
    else:
        corpo = Text("Nenhum jogo novo para resgatar agora. Tudo em dia!", style="dim")
        titulo, borda = "Jogos resgatados na sua conta", "#7a7dff"

    pendencias = [r for r in resultados if r.status in PENDENCIAS]
    if pendencias:
        corpo.append("\n\n")
        corpo.append(f"{len(pendencias)} item(ns) precisam da sua atenção (veja acima).", style="yellow")

    console.print(
        Panel(
            corpo,
            title=f"[bold]{titulo}[/]",
            subtitle=f"[dim]concluído em {segundos:.0f}s[/]",
            border_style=borda,
            box=box.ROUNDED,
            padding=(1, 3),
        )
    )
