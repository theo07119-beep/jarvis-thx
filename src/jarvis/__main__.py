"""Linha de comando do Vértice.

`jarvis` abre o orb (janela com voz), `jarvis --modo voz` roda so no terminal,
`jarvis --modo texto` e o chat por texto e `jarvis --criar-atalho` cria o icone na
Area de Trabalho. `jarvis --bandeja` comeca escondido na bandeja do Windows, de
prontidao para acordar com duas palmas (usado pela inicializacao com o Windows).
Tambem funciona com `python -m jarvis`.
"""

from __future__ import annotations

import argparse
import asyncio
import logging
import sys
from collections.abc import Sequence
from pathlib import Path

from jarvis import __version__
from jarvis.config import Settings
from jarvis.errors import ConfigError
from jarvis.logging_setup import caminho_log_padrao, setup_logging

logger = logging.getLogger(__name__)


def _tell_user(message: str) -> None:
    """Mostra uma mensagem no terminal; sem terminal (atalho), mostra numa janela do Windows.

    Nunca levanta: no programa sem console (pythonw.exe ou o instalado), ``sys.stdout`` pode
    ser None, e qualquer falha so vai para o log.
    """
    try:
        if sys.stdout is None:  # pythonw.exe / instalado: nao existe console
            from jarvis.os_integration.windows import show_message

            show_message("Vértice", message)
        else:
            print(f"Vértice: {message}")
    except Exception:  # noqa: BLE001 - avisar nunca pode derrubar o Vértice
        logger.warning("nao consegui mostrar a mensagem ao usuario", exc_info=True)


def _print_safe(message: str) -> None:
    """``print`` que nao quebra sem console."""
    try:
        if sys.stdout is not None:
            print(message)
    except Exception:  # noqa: BLE001
        pass


def _log_hint(log_file: Path | None) -> str:
    """Onde o log esta, para as mensagens de erro (o caminho real, tambem no instalado)."""
    return str(log_file) if log_file is not None else str(caminho_log_padrao())


def _build_parser() -> argparse.ArgumentParser:
    """Cria o parser de argumentos da CLI."""
    parser = argparse.ArgumentParser(
        prog="vertice",
        description="Vértice: assistente pessoal de voz com Gemini.",
    )
    parser.add_argument(
        "--modo",
        choices=("orb", "voz", "texto"),
        default="orb",
        help="orb (janela animada + voz, padrão), voz (só terminal) ou texto (chat).",
    )
    parser.add_argument(
        "--bandeja",
        action="store_true",
        help="começa escondido na bandeja do Windows (prontidão para duas palmas).",
    )
    parser.add_argument(
        "--criar-atalho",
        action="store_true",
        help="cria o atalho 'Vértice' na Área de Trabalho e sai.",
    )
    parser.add_argument(
        "--diagnostico",
        action="store_true",
        help="mostra versão, sistema e pasta de dados (sem segredos) e sai.",
    )
    parser.add_argument(
        "--versao",
        action="version",
        version=f"%(prog)s {__version__}",
        help="mostra a versão e sai.",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Ponto de entrada da CLI.

    Args:
        argv: argumentos (sem o nome do programa); None usa sys.argv.

    Returns:
        Codigo de saida: 0 em sucesso, 1 em erro de configuracao ou falha inesperada.
    """
    args = _build_parser().parse_args(argv)
    # Console do Windows nao quebra com acento/emoji em titulo de janela.
    reconfigure = getattr(sys.stdout, "reconfigure", None)
    if reconfigure is not None:
        reconfigure(errors="replace")

    if args.diagnostico:
        from jarvis.armazenamento import pasta_usuario

        _print_safe(f"Vértice {__version__}")
        _print_safe(f"Sistema: {sys.platform}")
        _print_safe(f"Dados: {pasta_usuario()}")
        _print_safe("Atualizações: Vertice-Setup (Windows) / Vertice-Linux (Linux)")
        return 0
    if args.criar_atalho:
        return _create_shortcut()

    log_file: Path | None = None
    try:
        # No modo orb a janela abre mesmo sem chave (ela mesma pede a chave).
        settings = Settings.from_env(exigir_chave=args.modo != "orb")
        log_file = setup_logging(settings.log_file)
        logger.info("Vértice %s iniciando no modo %s", __version__, args.modo)

        if args.modo == "orb":
            _run_orb(settings, escondido=args.bandeja)
            return 0

        # Imports tardios: so carregam SDK/pyaudio depois que a configuracao foi validada.
        from jarvis.tools import ToolRegistry

        registry = ToolRegistry(settings)
        if args.modo == "texto":
            from jarvis.assistants.text_assistant import TextAssistant

            TextAssistant(settings, registry).run()
        else:
            from jarvis.assistants.live_assistant import LiveAssistant

            asyncio.run(LiveAssistant(settings, registry).run())
    except ConfigError as exc:
        _tell_user(str(exc))
        return 1
    except KeyboardInterrupt:
        _print_safe("\nAté logo, senhor.")
        return 0
    except Exception:  # noqa: BLE001 - ultima rede de seguranca: sem traceback na tela
        logger.exception("falha inesperada ao rodar o Vértice")
        _tell_user(
            "Senhor, algo inesperado deu errado e precisei parar. "
            f"Os detalhes ficaram em {_log_hint(log_file)}."
        )
        return 1
    return 0


def _carregar_settings_orb() -> Settings:
    """Le as configuracoes de novo (a janela pode ter acabado de salvar chave/voz)."""
    return Settings.from_env(exigir_chave=False)


def _run_orb(settings: Settings, *, escondido: bool = False) -> None:
    """Abre a janela do orb e inicia o assistente de voz se ja houver chave.

    Sem chave, a janela mostra o assistente de configuracao; o assistente de voz so comeca
    quando a pessoa clica em "Começar a usar" (``concluir_configuracao``).
    Com ``escondido`` (inicializacao com o Windows), comeca na bandeja, de prontidao
    para as duas palmas; com as palmas ligadas, o X esconde na bandeja em vez de fechar.
    """
    import threading

    from jarvis.camera import GerenciadorCamera
    from jarvis.controlador import Controlador
    from jarvis.mute import GerenciadorMute
    from jarvis.os_integration.windows import (
        acquire_single_instance,
        criar_evento_mostrar,
        esperar_mostrar,
        sinalizar_mostrar,
    )
    from jarvis.prontidao import Prontidao
    from jarvis.ui.api_config import ApiJs
    from jarvis.ui.orb_window import ICON_FILE

    if not acquire_single_instance("Local\\Vertice.Orb"):
        # Ja tem um Vértice aberto (talvez escondido na bandeja): pede para ele aparecer.
        if not sinalizar_mostrar():
            _tell_user(
                "O Vértice já está aberto, senhor. Procure a janela dele na barra de tarefas "
                "ou o ícone perto do relógio."
            )
        return
    api = ApiJs(carregar_settings=_carregar_settings_orb)
    # 1.0.1: janela NATIVA (tkinter), sem WebView2 — no Windows o WebView2
    # nao pintava conteudo (tela branca). A janela web so entra se o tkinter
    # nao existir neste Python (ex.: Linux sem python3-tk).
    try:
        from jarvis.ui.native_window import NativeWindow

        window = NativeWindow(settings, api=api, escondida=escondido)
    except Exception:  # noqa: BLE001 - sem tkinter, cai para a janela web antiga
        logger.warning("janela nativa indisponivel; usando a janela web", exc_info=True)
        from jarvis.ui.orb_window import OrbWindow

        window = OrbWindow(settings, api=api, escondida=escondido)
    camera = GerenciadorCamera(
        ao_previa=window.on_camera_previa,
        ao_estado=window.on_camera_estado,
        indice=settings.camera_indice,
        qualidade=settings.camera_qualidade,
    )
    mute = GerenciadorMute()
    controlador = Controlador(window, _carregar_settings_orb, camera=camera, mute=mute)
    prontidao = Prontidao(
        janela=window,
        controlador=controlador,
        carregar_settings=_carregar_settings_orb,
        icone_caminho=ICON_FILE,
        camera=camera,
    )
    api._ligar(
        controlador=controlador,
        ao_mudar_prontidao=prontidao.config_mudou,
        camera=camera,
        mute=mute,
    )
    window.definir_ao_fechar(prontidao.ao_fechar_janela)

    def worker() -> None:
        if settings.has_api_key or escondido:
            prontidao.comecar(escondido=escondido)
        else:
            logger.info("sem chave do Google: a janela vai pedir a configuracao")

    def vigiar_mostrar() -> None:
        # Outra copia do Vértice (atalho clicado de novo) pede para mostrar a janela.
        while esperar_mostrar():
            prontidao.abrir()

    if criar_evento_mostrar():
        threading.Thread(target=vigiar_mostrar, name="jarvis-mostrar", daemon=True).start()
    try:
        window.start(worker)  # bloqueia ate fechar de verdade (X sem palmas, ou Sair)
    finally:
        prontidao.parar_tudo()
        controlador.parar(espera_s=3.0)
        logger.info("janela do orb fechada")


def _create_shortcut() -> int:
    """Cria o atalho na Area de Trabalho (modo orb, sem terminal)."""
    from jarvis.config import PROJECT_ROOT
    from jarvis.os_integration.shortcut import create_desktop_shortcut
    from jarvis.ui.orb_window import ICON_FILE

    _tell_user(create_desktop_shortcut(PROJECT_ROOT, ICON_FILE))
    return 0


if __name__ == "__main__":
    sys.exit(main())
