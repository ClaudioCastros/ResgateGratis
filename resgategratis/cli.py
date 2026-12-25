from __future__ import annotations

import argparse
import logging
import logging.handlers
import msvcrt
import socket
import sys
import time
import traceback
from datetime import datetime

from rich import box
from rich.panel import Panel
from rich.table import Table

from . import __version__, atualizacao, codigos, historico, inicializacao, notificacao, suporte, ui
from .config import AVISOS, LOGS, carregar
from .instancia import JaEmExecucao, Trava
from .lojas import LOJAS, Loja, Resultado
from .navegador import Navegador, NavegadorAusente, PerfilEmUso
from .ui import Confirma, console, e

log = logging.getLogger("resgategratis")

MSG_LOGIN = "Abra o Resgate Grátis e escolha [bold]Entrar nas lojas[/]."


# ---------------------------------------------------------------- utilitários
def _configurar_log() -> None:
    LOGS.mkdir(parents=True, exist_ok=True)
    h = logging.handlers.RotatingFileHandler(LOGS / "app.log", maxBytes=1_000_000, backupCount=3, encoding="utf-8")
    h.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    raiz = logging.getLogger()
    raiz.addHandler(h)
    raiz.setLevel(logging.INFO)


def _lojas(cfg: dict, filtro: str | None) -> list[str]:
    nomes = [n.strip().lower() for n in filtro.split(",")] if filtro else cfg["lojas"]
    invalidas = [n for n in nomes if n not in LOJAS]
    if invalidas:
        raise SystemExit(f"Loja desconhecida: {', '.join(invalidas)} (use: {', '.join(LOJAS)})")
    return nomes


def _online() -> bool:
    for host in ("store.steampowered.com", "store.epicgames.com", "www.gog.com", "luna.amazon.com"):
        try:
            socket.create_connection((host, 443), timeout=4).close()
            return True
        except OSError:
            continue
    return False


def _aguardar_internet(limite: int) -> bool:
    if _online():
        return True
    with ui.etapa("Aguardando conexão com a internet...") as st:
        fim = time.time() + limite
        while time.time() < fim:
            st.update(f"[bold]Aguardando conexão com a internet...[/] [dim]({int(fim - time.time())}s)[/]")
            time.sleep(3)
            if _online():
                break
        else:
            return False
    ui.ok("Internet conectada")
    return True


def _erro_curto(ex: Exception) -> str:
    return str(ex).strip().splitlines()[0][:160] if str(ex).strip() else type(ex).__name__


def _salvar_log() -> None:
    LOGS.mkdir(parents=True, exist_ok=True)
    console.save_text(str(LOGS / f"{datetime.now():%Y-%m-%d_%H%M%S}.log"))
    for antigo in sorted(LOGS.glob("2*.log"))[:-30]:
        antigo.unlink(missing_ok=True)


def _contagem(segundos: int) -> None:
    console.print()
    with console.status("", spinner="simpleDots") as st:
        for s in range(segundos, 0, -1):
            st.update(f"[dim]Esta janela fecha em {s}s. Pressione qualquer tecla para fechar agora[/]")
            fim = time.time() + 1
            while time.time() < fim:
                if msvcrt.kbhit():
                    msvcrt.getch()
                    return
                time.sleep(0.05)


def pausar(msg: str = "Pressione qualquer tecla para continuar...") -> None:
    console.print(f"\n[dim]{msg}[/]")
    msvcrt.getch()


# ---------------------------------------------------------------- resgatar
def _classificar(loja: Loja, oferta) -> str | None:
    """Motivo se o jogo parece ter conteúdo adulto/erótico. Erro na consulta conta como 'não'."""
    try:
        with ui.etapa(f"Conferindo a classificação de {e(oferta.titulo)}..."):
            return loja.conteudo_adulto(oferta)
    except Exception:
        log.exception("falha ao classificar %s", oferta.titulo)
        return None


def decidir_adulto(titulo: str, motivo: str, cfg: dict, interativo: bool) -> str:
    """'resgatar', 'recusado' (você disse não), 'adulto_pulado' (configuração) ou
    'aguarda_confirmacao' (rodando sozinho: ninguém para responder agora)."""
    modo = cfg["conteudo_adulto"]
    if modo == "resgatar":
        return "resgatar"
    if modo == "pular":
        return "adulto_pulado"
    if not interativo:
        return "aguarda_confirmacao"
    ui.aviso(f"[bold]{e(titulo)}[/] parece ter [bold]conteúdo adulto/erótico[/] [dim]({e(motivo)})[/]")
    if Confirma.ask("    Resgatar mesmo assim?", default=False):
        return "resgatar"
    return "recusado"


def _completar_prazos(loja: Loja, ofertas: list) -> None:
    """Código guardado sem prazo (veio da versão 1.2.0): relê a página do código, sem resgatar nada."""
    sem_prazo = {(c["loja"], c["id"]): c for c in codigos.pendentes() if not c.get("prazo")}
    for o in ofertas:
        c = sem_prazo.get((o.loja, o.id))
        if not c or not o.extra.get("ja_resgatado"):  # só ofertas que a loja confirma como já resgatadas
            continue
        try:
            with ui.etapa(f"Conferindo o prazo do código de {e(o.titulo)}...") as st:
                loja.resgatar(o, st)
            cod = o.extra.get("codigo") or {}
            if o.extra.get("prazo"):
                codigos.registrar(
                    c["loja"], c["id"], c["titulo"], c.get("plataforma"),
                    cod.get("codigo") or c["codigo"], cod.get("ativar_em", ""), o.extra["prazo"],
                )
        except Exception:
            log.exception("falha ao conferir o prazo do código de %s", o.titulo)


def _processar_loja(loja: Loja, simular: bool, interativo: bool = False) -> list[Resultado]:
    ui.cabecalho(loja.nome, loja.cor)
    resultados: list[Resultado] = []

    with ui.etapa(f"Verificando jogos na {loja.nome}..."):
        ofertas = loja.buscar_ofertas()
    if ofertas:
        ui.ok(f"Verificação concluída: [bold]{len(ofertas)}[/] oferta(s) grátis encontrada(s)")
    else:
        ui.ok("Verificação concluída: nenhum jogo grátis no momento")

    pendentes = []
    for o in ofertas:
        prazo = f" [dim](até {ui.data_curta(o.termina)})[/]" if o.termina else ""
        if o.extra.get("jogo_base"):
            prazo += f" [dim]· DLC de {e(o.extra['jogo_base'][1])}[/]"
        anterior = historico.anterior(o.loja, o.id)
        if anterior in historico.CONCLUIDOS:
            ui.item(f"{e(o.titulo)}{prazo} [dim]· já resgatado antes[/]")
            resultados.append(Resultado(o, "anterior"))
        elif anterior == "recusado" and loja.cfg["conteudo_adulto"] != "resgatar":
            ui.item(f"{e(o.titulo)}{prazo} [dim]· recusado antes (conteúdo adulto)[/]")
            resultados.append(Resultado(o, "recusado"))
        else:
            ui.item(f"[bold]{e(o.titulo)}[/]{prazo}")
            pendentes.append(o)
    for titulo, inicio in loja.proximas:
        ui.info(f"[dim]Em breve:[/] {e(titulo)} [dim](a partir de {ui.data_curta(inicio)})[/]")
    _completar_prazos(loja, [r.oferta for r in resultados if r.status == "anterior"])
    if not pendentes:
        return resultados

    with ui.etapa(f"Verificando sua sessão na {loja.nome}..."):
        logado, usuario = loja.verificar_login()
    if not logado:
        ui.aviso(f"Você não está conectado na {loja.nome}. {MSG_LOGIN}")
        return resultados + [Resultado(o, "sem_login") for o in pendentes]
    ui.ok(f"Conectado{f' como [bold]{e(usuario)}[/]' if usuario else ''}")

    for o in pendentes:
        motivo = _classificar(loja, o)
        if simular:
            resultados.append(Resultado(o, "simulacao"))
            aviso = f" [yellow]· conteúdo adulto ({e(motivo)})[/]" if motivo else ""
            ui.info(f"{e(o.titulo)}: [cyan]seria resgatado[/] [dim](modo simulação)[/]{aviso}")
            continue
        if motivo:
            decisao = decidir_adulto(o.titulo, motivo, loja.cfg, interativo)
            if decisao != "resgatar":
                resultados.append(Resultado(o, decisao, motivo))
                historico.registrar(o.loja, o.id, o.titulo, o.url, decisao, motivo)
                if decisao == "recusado":
                    ui.info(f"{e(o.titulo)}: [dim]não será resgatado (não pergunto de novo)[/]")
                elif decisao == "adulto_pulado":
                    ui.info(f"{e(o.titulo)}: [dim]pulado, conteúdo adulto ({e(motivo)})[/]")
                else:
                    ui.aviso(f"{e(o.titulo)}: conteúdo adulto ({e(motivo)}). Confirme abrindo o app.")
                continue
        try:
            with ui.etapa(f"Resgatando {e(o.titulo)}...") as st:
                r = loja.resgatar(o, st)
        except Exception as ex:
            log.exception("erro ao resgatar %s", o.titulo)
            cap = loja.captura("erro")
            r = Resultado(o, "falhou", f"{_erro_curto(ex)}" + (f" ({cap})" if cap else ""))
        resultados.append(r)
        historico.registrar(o.loja, o.id, o.titulo, o.url, r.status, r.detalhe)
        cod = o.extra.get("codigo")
        if cod and r.status in historico.CONCLUIDOS:
            codigos.registrar(
                o.loja, o.id, o.titulo, o.extra.get("plataforma"), cod["codigo"], cod["ativar_em"], o.extra.get("prazo")
            )
        extra = f"\n       [cyan]{e(r.detalhe)}[/]" if r.detalhe else ""
        if r.status == "resgatado":
            ui.ok(f"[bold green]Resgatado:[/] {e(o.titulo)}{extra}")
        elif r.status == "ja_possui":
            ui.info(f"{e(o.titulo)}: já estava na sua biblioteca{extra}")
        elif r.status == "requer_base":
            ui.info(f"{e(o.titulo)}: [yellow]pulado[/], {e(r.detalhe)}")
        elif r.status == "requer_vinculo":
            ui.aviso(f"{e(o.titulo)}: {e(r.detalhe)}")
        else:
            ui.erro(f"{e(o.titulo)}: {e(r.detalhe)}")
    return resultados


def _conferir_codigos(nav: Navegador, cfg: dict) -> None:
    """Marca sozinho como ativados os códigos GOG cujo jogo já apareceu na sua conta GOG."""
    gog = [c for c in codigos.pendentes() if c.get("plataforma") == "GOG"]
    if not gog:
        return
    loja = LOJAS["gog"](nav, cfg)
    try:
        with ui.etapa("Conferindo na GOG se você já ativou os códigos..."):
            ativados = [c for c in gog if loja.possui(c["titulo"])]
        for c in ativados:
            codigos.marcar_ativado(c["loja"], c["id"])
            ui.ok(f"Código de [bold]{e(c['titulo'])}[/] ativado na GOG: lembrete removido")
    except Exception:
        log.exception("falha ao conferir códigos na GOG")
    finally:
        loja.fechar()


def _lembrar_codigos(cfg: dict) -> None:
    """Notificação enquanto houver código sem ativar. Clicar abre a página de ativação do mais urgente."""
    lista = codigos.pendentes()
    if not lista:
        return
    c = lista[0]
    dias = codigos.dias_restantes(c)
    outros = f" e mais {len(lista) - 1}" if len(lista) > 1 else ""
    notificacao.enviar(
        f"🔑 {len(lista)} código(s) para ativar",
        f"{c['titulo']} ({c.get('plataforma') or 'outra loja'}): {codigos.prazo_texto(c)}{outros}. "
        "Clique para ativar ou abra o app em 'Códigos para ativar'.",
        cfg,
        url=c.get("ativar_em") or "",
        importante=dias is not None and dias <= 3,
    )


def _notificar_resultado(resultados: list[Resultado], lojas_com_erro: list[str], nova: dict | None, cfg: dict) -> None:
    novos = [r.oferta.titulo for r in resultados if r.status == "resgatado"]
    if novos:
        notificacao.enviar(f"🎮 {len(novos)} jogo(s) resgatado(s)!", ", ".join(novos), cfg)
    _lembrar_codigos(cfg)
    adultos = [r.oferta.titulo for r in resultados if r.status == "aguarda_confirmacao"]
    if adultos:
        notificacao.enviar(
            "Jogo com conteúdo adulto esperando você",
            f"{', '.join(adultos)}. Abra o Resgate Grátis e escolha 'Resgatar jogos agora' para decidir.",
            cfg,
            importante=True,
        )
    vincular = [r.oferta.titulo for r in resultados if r.status == "requer_vinculo"]
    if vincular:
        notificacao.enviar(
            "Amazon Luna: vincule sua conta",
            f"{', '.join(vincular)}: abra o app para ver como vincular a conta da loja (só uma vez).",
            cfg,
            importante=True,
        )
    sem_login = sorted({LOJAS[r.oferta.loja].nome for r in resultados if r.status == "sem_login"})
    falhas = [r.oferta.titulo for r in resultados if r.status == "falhou"] + lojas_com_erro
    if sem_login:
        notificacao.enviar(
            f"Login necessário: {', '.join(sem_login)}",
            "Há jogo grátis esperando. Abra o Resgate Grátis e escolha 'Entrar nas lojas'.",
            cfg,
            importante=True,
        )
    elif falhas:
        notificacao.enviar(
            "Não consegui resgatar tudo",
            f"{', '.join(falhas)}. Abra o Resgate Grátis e tente 'Resgatar jogos agora'.",
            cfg,
            importante=True,
        )
    if nova:
        notificacao.enviar(
            f"Nova versão do Resgate Grátis: {nova['versao']}",
            "Clique para baixar. As lojas mudam o site e as versões novas trazem correções.",
            cfg,
            url=nova["url"],
        )


def cmd_resgatar(args, cfg) -> int:
    discreto = args.inicializacao
    if discreto:
        ui.minimizar_console()
        try:
            inicializacao.sincronizar(cfg)
        except Exception:
            log.exception("falha ao sincronizar inicialização")

    inicio = time.time()
    ui.banner(datetime.now().strftime("%d/%m/%Y %H:%M"))
    if args.simular:
        ui.info("[cyan]Modo simulação: nada será resgatado.[/]")
    if not cfg["lojas"]:
        ui.aviso("Nenhuma loja ativada. Escolha as lojas em [bold]Configurações[/].")
        return 1

    limite = cfg["inicializacao"]["aguardar_internet"] if discreto else 20
    if not _aguardar_internet(limite):
        ui.erro("Sem internet. Tente novamente mais tarde.")
        if discreto:
            _salvar_log()
        return 2

    # Rodando sozinho não há quem responda perguntas (ex.: confirmar jogo de conteúdo adulto).
    interativo = not discreto and bool(sys.stdin) and sys.stdin.isatty()
    nav = Navegador(cfg, visivel=args.mostrar)
    resultados: list[Resultado] = []
    lojas_com_erro: list[str] = []
    try:
        for chave in _lojas(cfg, args.lojas):
            loja = LOJAS[chave](nav, cfg)
            try:
                resultados += _processar_loja(loja, args.simular, interativo)
            except (PerfilEmUso, NavegadorAusente):
                raise
            except Exception as ex:
                log.exception("erro na loja %s", chave)
                lojas_com_erro.append(loja.nome)
                ui.erro(f"Erro ao verificar a {loja.nome}: {e(_erro_curto(ex))}")
            finally:
                loja.fechar()
        _conferir_codigos(nav, cfg)
    finally:
        if nav.aberto:
            with ui.etapa("Fechando navegador..."):
                nav.fechar()

    ui.resumo(resultados, time.time() - inicio)
    ui.painel_codigos(codigos.pendentes())
    nova = atualizacao.verificar(cfg)
    if nova:
        ui.aviso(f"Nova versão disponível: [bold]{nova['versao']}[/]. Baixe em {nova['url']}")
    _salvar_log()

    if discreto:
        _notificar_resultado(resultados, lojas_com_erro, nova, cfg)
        _contagem(cfg["inicializacao"]["fechar_apos"])
    precisa_atencao = bool(lojas_com_erro) or any(r.status in ui.PENDENCIAS for r in resultados)
    return 1 if precisa_atencao else 0


# ---------------------------------------------------------------- login/status
def _tabela_status(lojas: list[Loja]) -> Table:
    tabela = Table(box=box.ROUNDED, header_style="bold #a46bff", title="Suas contas")
    tabela.add_column("Loja", style="bold")
    tabela.add_column("Situação")
    for loja in lojas:
        try:
            logado, usuario = loja.verificar_login()
            if logado:
                situacao = "[green]✔ Conectado[/]" + (f" como [bold]{e(usuario)}[/]" if usuario else "")
            else:
                situacao = "[yellow]✖ Não conectado[/]"
        except Exception as ex:
            situacao = f"[red]Erro: {e(_erro_curto(ex))}[/]"
        tabela.add_row(f"[{loja.cor}]{loja.nome}[/]", situacao)
    return tabela


def cmd_status(args, cfg) -> int:
    nav = Navegador(cfg)
    try:
        lojas = [LOJAS[c](nav, cfg) for c in _lojas(cfg, args.lojas)]
        with ui.etapa("Consultando suas contas..."):
            tabela = _tabela_status(lojas)
        console.print(tabela)
    finally:
        nav.fechar()
    return 0


def login_guiado(cfg: dict, chaves: list[str]) -> None:
    """Abre uma loja por vez e detecta sozinho quando a pessoa termina de entrar."""
    console.print(
        Panel(
            "Uma janela do navegador vai abrir com a página de login de cada loja, [bold]uma de cada vez[/].\n\n"
            "  • Entre normalmente com seu e-mail e senha [dim](marque [bold]Lembrar de mim[/] / [bold]Remember me[/] se aparecer)[/]\n"
            "  • O app percebe sozinho quando você entrou e passa para a próxima loja\n"
            "  • Para pular uma loja, pressione [bold]ENTER[/] aqui\n\n"
            "[dim]Sua senha é digitada direto no site oficial da loja. O Resgate Grátis não lê nem guarda senhas:\n"
            "só a sessão (como o 'lembrar de mim' de qualquer navegador) fica salva neste PC.[/]",
            title="[bold]Entrar nas lojas[/]",
            border_style="#7a7dff",
            box=box.ROUNDED,
            padding=(1, 2),
        )
    )
    nav = Navegador(cfg, visivel=True)
    try:
        for chave in chaves:
            loja = LOJAS[chave](nav, cfg)
            ui.cabecalho(loja.nome, loja.cor)
            if loja.sessao_ativa():
                ui.ok("Você já está conectado")
                continue
            pagina = loja.pagina
            nav.mostrar(pagina)
            loja.abrir_login(pagina)
            resultado = "pulou"
            with ui.etapa(f"Entre na sua conta {loja.nome} na janela do navegador... [dim](ENTER para pular)[/]"):
                while True:
                    if msvcrt.kbhit() and msvcrt.getch() in (b"\r", b"\n"):
                        break
                    try:
                        if loja.sessao_ativa():
                            resultado = "ok"
                            pagina.wait_for_timeout(2500)  # deixa a loja terminar de salvar a sessão
                            break
                    except Exception:
                        resultado = "fechou"
                        break
                    time.sleep(0.7)
            if resultado == "ok":
                ui.ok(f"Conectado na {loja.nome}!")
            elif resultado == "fechou":
                ui.aviso("O navegador foi fechado. As lojas restantes ficaram para depois.")
                break
            else:
                ui.info(f"{loja.nome} pulada.")
            loja.fechar()
    finally:
        nav.fechar()


def cmd_login(args, cfg) -> int:
    chaves = _lojas(cfg, ",".join(args.lojas) if args.lojas else None)
    login_guiado(cfg, chaves)
    console.print()
    return cmd_status(argparse.Namespace(lojas=",".join(chaves)), cfg)


def cmd_codigos(args, cfg) -> int:
    lista = codigos.pendentes()
    if not lista:
        ui.ok("Nenhum código esperando ativação.")
    ui.painel_codigos(lista)
    return 0


def cmd_historico(args, cfg) -> int:
    registros = historico.carregar()
    if not registros:
        ui.info("Nenhum jogo resgatado ainda.")
        return 0
    tabela = Table(box=box.ROUNDED, header_style="bold #a46bff", title="Histórico de resgates")
    tabela.add_column("Data")
    tabela.add_column("Loja", style="bold")
    tabela.add_column("Jogo")
    tabela.add_column("Situação")
    for r in registros[-args.ultimos:]:
        data = datetime.fromisoformat(r["data"]).strftime("%d/%m/%Y %H:%M")
        jogo = e(r["titulo"]) + (f"\n[cyan]{e(r['detalhe'])}[/]" if r.get("detalhe") else "")
        tabela.add_row(data, r["loja"].upper(), jogo, ui.ROTULOS.get(r["status"], r["status"]))
    console.print(tabela)
    return 0


def cmd_instalar(args, cfg) -> int:
    with ui.etapa("Configurando a inicialização automática..."):
        inicializacao.ativar(cfg)
    extra = (
        f" e todo dia às [bold]{cfg['agendamento']['horario']}[/]" if cfg["agendamento"]["diario"] else ""
    )
    ui.ok(f"Pronto! O Resgate Grátis vai rodar sozinho quando você entrar no Windows{extra}.")
    return 0


def cmd_desinstalar(args, cfg) -> int:
    inicializacao.desativar()
    ui.ok("Inicialização automática desligada.")
    return 0


def cmd_relatorio(args, cfg) -> int:
    with ui.etapa("Gerando relatório..."):
        destino = suporte.gerar()
    ui.ok(f"Relatório salvo na Área de Trabalho:\n    [bold]{destino}[/]")
    ui.info("Envie esse arquivo para quem te passou o app. Ele não contém senhas nem sessões.")
    return 0


def cmd_diagnostico(args, cfg) -> int:
    """Confere se o app ainda 'enxerga' cada loja, SEM resgatar nada."""
    tabela = Table(box=box.ROUNDED, header_style="bold #a46bff", title=f"Diagnóstico v{__version__}")
    tabela.add_column("Loja", style="bold")
    tabela.add_column("Verificação")
    tabela.add_column("Resultado")
    nav = Navegador(cfg, visivel=args.mostrar)

    def linha(loja: Loja, nome: str, funcao) -> None:
        try:
            ok, detalhe = funcao()
            tabela.add_row(loja.nome, nome, ("[green]✔ " if ok else "[yellow]⚠ ") + e(detalhe) + "[/]")
        except Exception as ex:
            tabela.add_row(loja.nome, nome, f"[red]✖ {e(_erro_curto(ex))}[/]")

    try:
        for chave in _lojas(cfg, args.lojas):
            loja = LOJAS[chave](nav, cfg)
            with ui.etapa(f"Diagnosticando {loja.nome}..."):
                ofertas: list = []

                def buscar():
                    ofertas.extend(loja.buscar_ofertas())
                    return True, f"{len(ofertas)} oferta(s): " + ", ".join(o.titulo for o in ofertas[:3])

                linha(loja, "Busca de ofertas", buscar)
                linha(loja, "Sessão", lambda: (lambda r: (r[0], "conectado" if r[0] else "não conectado"))(loja.verificar_login()))
                if ofertas:
                    linha(loja, "Botão de resgate", lambda: loja.diagnosticar(ofertas[0]))
                else:
                    tabela.add_row(loja.nome, "Botão de resgate", "[dim]sem oferta ativa para testar[/]")
            loja.fechar()
    finally:
        nav.fechar()
    console.print(tabela)
    return 0


# ---------------------------------------------------------------- main
def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="resgategratis", description="Resgata jogos grátis da Steam, Epic Games, GOG e Amazon Luna."
    )
    parser.add_argument("--version", action="version", version=f"Resgate Grátis {__version__}")
    sub = parser.add_subparsers(dest="comando")

    p = sub.add_parser("resgatar", help="verifica as lojas e resgata os jogos grátis")
    p.add_argument("--lojas", help="ex.: steam,epic,luna (padrão: as ativadas nas configurações)")
    p.add_argument("--simular", action="store_true", help="só mostra o que seria resgatado")
    p.add_argument("--mostrar", action="store_true", help="mostra a janela do navegador trabalhando")
    p.add_argument("--inicializacao", action="store_true", help=argparse.SUPPRESS)

    p = sub.add_parser("login", help="entrar nas lojas (detecta o login sozinho)")
    p.add_argument("lojas", nargs="*", help=f"{', '.join(LOJAS)} (padrão: as ativadas)")

    p = sub.add_parser("status", help="mostra em quais lojas você está conectado")
    p.add_argument("--lojas")

    sub.add_parser("codigos", help="códigos de ativação pendentes (prazo e onde ativar)")

    p = sub.add_parser("historico", help="lista os jogos já resgatados")
    p.add_argument("--ultimos", type=int, default=50)

    sub.add_parser("instalar", help="roda sozinho ao entrar no Windows (e diariamente)")
    sub.add_parser("desinstalar", help="desliga a execução automática")
    sub.add_parser("relatorio", help="gera um .zip para suporte na Área de Trabalho")
    sub.add_parser("menu", help="abre o menu interativo (padrão ao abrir sem argumentos)")

    p = sub.add_parser("diagnostico", help=argparse.SUPPRESS)
    p.add_argument("--lojas")
    p.add_argument("--mostrar", action="store_true")
    return parser


COMANDOS = {
    "resgatar": cmd_resgatar,
    "login": cmd_login,
    "status": cmd_status,
    "historico": cmd_historico,
    "codigos": cmd_codigos,
    "instalar": cmd_instalar,
    "desinstalar": cmd_desinstalar,
    "relatorio": cmd_relatorio,
    "diagnostico": cmd_diagnostico,
}
SEM_TRAVA = {"historico", "relatorio", "codigos"}


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv:
        argv = ["menu"]
    elif argv[0].startswith("-") and argv[0] not in ("-h", "--help", "--version"):
        argv.insert(0, "resgatar")
    args = _parser().parse_args(argv)

    _configurar_log()
    interativo = args.comando == "menu" or not getattr(args, "inicializacao", False)
    try:
        cfg = carregar()
        for aviso in AVISOS:
            ui.aviso(aviso)
        if args.comando in SEM_TRAVA:
            return COMANDOS[args.comando](args, cfg)
        with Trava():
            if args.comando == "menu":
                from .menu import executar

                return executar(cfg)
            return COMANDOS[args.comando](args, cfg)
    except JaEmExecucao as ex:
        if getattr(args, "inicializacao", False):
            return 0  # atalho e tarefa diária coincidiram: sai em silêncio
        ui.aviso(str(ex))
        if args.comando == "menu":
            pausar("Pressione qualquer tecla para fechar...")
        return 1
    except (PerfilEmUso, NavegadorAusente) as ex:
        ui.erro(str(ex))
        if args.comando == "menu":
            pausar("Pressione qualquer tecla para fechar...")
        return 1
    except KeyboardInterrupt:
        ui.aviso("Cancelado.")
        return 130
    except SystemExit:
        raise
    except Exception:
        log.error("erro inesperado:\n%s", traceback.format_exc())
        try:
            ui.erro(
                "Algo deu errado. Os detalhes foram salvos em:\n"
                f"    [bold]{LOGS / 'app.log'}[/]\n"
                "  Se continuar acontecendo, use [bold]Gerar relatório para suporte[/] no menu."
            )
        except Exception:  # até o console pode falhar: último recurso em ASCII
            print(f"Algo deu errado. Detalhes em: {LOGS / 'app.log'}")
        if interativo and sys.stdin and sys.stdin.isatty():
            pausar("Pressione qualquer tecla para fechar...")
        else:
            notificacao.enviar("Resgate Grátis encontrou um erro", "Abra o app e gere um relatório para suporte.")
        return 1
