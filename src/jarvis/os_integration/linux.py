"""Chamadas nativas do Linux isoladas num unico modulo (0.24.0).

Espelha a interface de ``windows.py`` usando ferramentas padrao do desktop
Linux, sempre sem shell e com lista fechada de comandos:

- abrir arquivo/pasta/programa: ``xdg-open`` (ou o executavel conhecido);
- janelas abertas: ``wmctrl -l -p`` (X11); no Wayland puro o ``wmctrl`` nao
  enxerga as janelas e a lista volta vazia, sem quebrar nada;
- fechar janela: ``wmctrl -i -c``; encerrar processo: ``pkill -x`` (nome exato);
- confirmar Sim/Nao: ``zenity`` ou ``kdialog`` (sem eles, nega por seguranca);
- instancia unica: trava de arquivo (``flock``) na pasta de dados do usuario;
- "mostra a janela": arquivo-sinal na mesma pasta, vigiado por mtime.

Nenhuma funcao levanta excecao para quem chama (exceto ``open_with_shell``,
que levanta ``OSError`` como a versao Windows, para a ferramenta avisar).
"""

from __future__ import annotations

import logging
import os
import re
import shutil
import subprocess
import sys
import time
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

IS_LINUX: bool = sys.platform.startswith("linux")

_TIMEOUT_S = 10
_NOME_PROCESSO_OK = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._+-]{0,63}$")


@dataclass(frozen=True)
class Window:
    """Uma janela aberta (mesmo formato da versao Windows)."""

    process: str
    title: str
    hwnd: int  # id da janela X11 (inteiro), como o wmctrl mostra


def _rodar(comando: list[str], timeout: float = _TIMEOUT_S) -> subprocess.CompletedProcess[str]:
    return subprocess.run(  # noqa: S603 - comando de lista fechada, sem shell
        comando, capture_output=True, text=True, timeout=timeout, check=False
    )


def _nome_processo(pid: int) -> str:
    try:
        return Path(f"/proc/{pid}/comm").read_text(encoding="utf-8", errors="ignore").strip()
    except OSError:
        return ""


def analisar_wmctrl(saida: str) -> list[Window]:
    """Saida de ``wmctrl -l -p`` -> janelas (id, pid, titulo). Pura, para testes."""
    janelas: list[Window] = []
    for linha in saida.splitlines():
        partes = linha.split(None, 4)
        if len(partes) < 5:
            continue
        id_texto, _desktop, pid_texto, _host, titulo = partes
        try:
            hwnd = int(id_texto, 16)
            pid = int(pid_texto)
        except ValueError:
            continue
        if _desktop == "-1":  # janela em todos os desktops: costuma ser dock/painel
            continue
        janelas.append(Window(process=_nome_processo(pid), title=titulo.strip(), hwnd=hwnd))
    return janelas


def list_windows(excluded_processes: Iterable[str] = ()) -> list[Window]:
    """Janelas abertas via ``wmctrl`` (X11). Sem wmctrl/Wayland: lista vazia."""
    if not IS_LINUX or shutil.which("wmctrl") is None:
        return []
    excluidos = {str(p).lower().removesuffix(".exe") for p in excluded_processes}
    try:
        resultado = _rodar(["wmctrl", "-l", "-p"])
    except (OSError, subprocess.TimeoutExpired):
        logger.warning("wmctrl falhou ao listar janelas", exc_info=True)
        return []
    if resultado.returncode != 0:
        return []
    return [
        janela
        for janela in analisar_wmctrl(resultado.stdout)
        if janela.title and janela.process.lower() not in excluidos
    ]


def close_window(hwnd: int) -> None:
    """Pede para a janela fechar (``wmctrl -i -c``: o app pode perguntar se salva)."""
    if not IS_LINUX or shutil.which("wmctrl") is None:
        return
    try:
        _rodar(["wmctrl", "-i", "-c", hex(int(hwnd))])
    except (OSError, subprocess.TimeoutExpired, ValueError):
        logger.warning("nao consegui fechar a janela %s", hwnd, exc_info=True)


def kill_process(image_name: str) -> bool:
    """Encerra a forca o processo de nome exato (``pkill -9 -x``). Nunca sistema/Jarvis."""
    nome = str(image_name).strip().removesuffix(".exe")
    if not IS_LINUX or not _NOME_PROCESSO_OK.match(nome):
        return False
    if nome.lower() in {"jarvis", "python", "python3", "systemd", "init"}:
        return False
    if shutil.which("pkill") is None:
        return False
    try:
        resultado = _rodar(["pkill", "-9", "-x", nome])
    except (OSError, subprocess.TimeoutExpired):
        logger.warning("pkill falhou para %s", nome, exc_info=True)
        return False
    logger.info("pkill -9 -x %s -> codigo %s", nome, resultado.returncode)
    return resultado.returncode == 0


def confirm_dialog(title: str, message: str, timeout_s: float | None = None) -> bool:
    """Janela Sim/Nao (zenity/kdialog). SO o clique em "Sim" autoriza; sem janela, nega."""
    if not IS_LINUX:
        return False
    espera = max(1.0, float(timeout_s)) if timeout_s else None
    if shutil.which("zenity"):
        comando = [
            "zenity",
            "--question",
            f"--title={title}",
            f"--text={message}",
            "--ok-label=Sim",
            "--cancel-label=Não",
            "--width=420",
        ]
        if espera:
            comando.append(f"--timeout={int(espera)}")
    elif shutil.which("kdialog"):
        comando = ["kdialog", "--title", title, "--yesno", message]
    else:
        logger.warning("sem zenity/kdialog: confirmacao negada por seguranca")
        return False
    try:
        resultado = _rodar(comando, timeout=(espera + 5) if espera else 3600)
    except (OSError, subprocess.TimeoutExpired):
        logger.warning("janela de confirmacao falhou; negando", exc_info=True)
        return False
    return resultado.returncode == 0


def show_message(title: str, message: str) -> None:
    """Aviso simples (zenity/kdialog/notify-send). Nunca levanta."""
    if not IS_LINUX:
        return
    if shutil.which("zenity"):
        comando = ["zenity", "--info", f"--title={title}", f"--text={message}", "--width=420"]
    elif shutil.which("kdialog"):
        comando = ["kdialog", "--title", title, "--msgbox", message]
    elif shutil.which("notify-send"):
        comando = ["notify-send", title, message]
    else:
        logger.info("%s: %s", title, message)
        return
    try:
        subprocess.Popen(  # noqa: S603 - comando de lista fechada, sem shell
            comando,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            close_fds=True,
        )
    except OSError:
        logger.warning("nao consegui mostrar o aviso", exc_info=True)


def open_with_shell(target: str | Path) -> None:
    """Abre arquivo/pasta/URL com o programa padrao (``xdg-open``).

    Raises:
        OSError: se o ``xdg-open`` nao existir ou recusar o alvo.
    """
    if not IS_LINUX:
        raise NotImplementedError("open_with_shell do Linux so funciona no Linux")
    alvo = str(target)
    if shutil.which("xdg-open") is None:
        raise OSError("xdg-open nao encontrado (instale o pacote xdg-utils)")
    processo = subprocess.Popen(  # noqa: S603 - xdg-open com um alvo, sem shell
        ["xdg-open", alvo],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        close_fds=True,
        start_new_session=True,
    )
    logger.info("xdg-open: %s (pid %s)", alvo, processo.pid)


def abrir_programa(comando: list[str]) -> bool:
    """Abre um programa conhecido (argv de lista fechada, sem shell). True se lancou."""
    if not IS_LINUX or not comando or shutil.which(comando[0]) is None:
        return False
    try:
        subprocess.Popen(  # noqa: S603 - argv montado pelo Vértice, sem shell
            comando,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            close_fds=True,
            start_new_session=True,
        )
    except OSError:
        logger.warning("nao consegui abrir %s", comando[0], exc_info=True)
        return False
    logger.info("programa aberto: %s", comando[0])
    return True


# ---------------------------------------------------------- instancia unica
_trava_arquivo: Any = None  # descritor mantido aberto enquanto o programa roda
_sinal_visto_em: float = 0.0


def _pasta_dados() -> Path:
    from jarvis.armazenamento import pasta_usuario

    return pasta_usuario()


def acquire_single_instance(name: str = "jarvis") -> bool:
    """Uma unica janela: trava ``flock`` no arquivo da pasta de dados.

    True se esta e a primeira instancia (ou se a trava nao pode ser criada,
    para nunca impedir o Vértice de abrir); False se ja ha outra aberta.
    """
    global _trava_arquivo
    if not IS_LINUX:
        return True
    try:
        import fcntl

        pasta = _pasta_dados()
        pasta.mkdir(parents=True, exist_ok=True)
        arquivo = (pasta / "jarvis.lock").open("a+")
        try:
            fcntl.flock(arquivo.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            arquivo.close()
            return False
        _trava_arquivo = arquivo
        return True
    except Exception:  # noqa: BLE001 - sem trava o Vértice abre do mesmo jeito
        logger.warning("trava de instancia unica indisponivel", exc_info=True)
        return True


def _caminho_sinal() -> Path:
    return _pasta_dados() / "mostrar-janela.sinal"


def criar_evento_mostrar() -> bool:
    """Prepara a vigia do arquivo-sinal "mostra a janela"."""
    global _sinal_visto_em
    if not IS_LINUX:
        return False
    try:
        _sinal_visto_em = _caminho_sinal().stat().st_mtime
    except OSError:
        _sinal_visto_em = 0.0
    return True


def sinalizar_mostrar() -> bool:
    """Avisa o Vértice ja aberto (talvez na bandeja) para mostrar a janela."""
    if not IS_LINUX:
        return False
    try:
        caminho = _caminho_sinal()
        caminho.parent.mkdir(parents=True, exist_ok=True)
        caminho.write_text(str(time.time()), encoding="utf-8")
        return True
    except OSError:
        logger.warning("nao consegui sinalizar o Vértice aberto", exc_info=True)
        return False


def esperar_mostrar(timeout_ms: int = 500) -> bool:
    """Espera (ate ``timeout_ms``) um pedido de mostrar a janela. True se chegou."""
    global _sinal_visto_em
    if not IS_LINUX:
        return False
    limite = time.monotonic() + max(0, timeout_ms) / 1000
    while True:
        try:
            mtime = _caminho_sinal().stat().st_mtime
        except OSError:
            mtime = 0.0
        if mtime > _sinal_visto_em:
            _sinal_visto_em = mtime
            return True
        if time.monotonic() >= limite:
            return False
        time.sleep(0.05)


def bloquear_tela() -> bool:
    """Bloqueia a tela (loginctl/xdg-screensaver/gnome-screensaver). True se pediu."""
    if not IS_LINUX:
        return False
    for comando in (
        ["loginctl", "lock-session"],
        ["xdg-screensaver", "lock"],
        ["gnome-screensaver-command", "--lock"],
        ["qdbus", "org.freedesktop.ScreenSaver", "/ScreenSaver", "Lock"],
    ):
        if shutil.which(comando[0]) is None:
            continue
        try:
            if _rodar(comando).returncode == 0:
                return True
        except (OSError, subprocess.TimeoutExpired):
            continue
    return False


def ambiente_grafico() -> bool:
    """True se ha sessao grafica (DISPLAY do X11 ou WAYLAND_DISPLAY)."""
    return bool(os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY"))
