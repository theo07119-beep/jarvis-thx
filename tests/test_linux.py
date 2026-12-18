"""Testes do suporte a Linux (0.24.0): caminhos, janelas, apps, entrada, updater."""

from __future__ import annotations

import hashlib
import io
import tarfile
from pathlib import Path

import pytest

from jarvis import atualizacao
from jarvis.os_integration import entrada, inicializacao, linux, shortcut
from jarvis.tools.app_tools import AppTools, desktop_is_safe, ler_desktop
from jarvis.tools.controle_tools import ControleTools
from jarvis.tools.util_tools import _ClipboardLinux
from jarvis.ui import preferencias


# ------------------------------------------------------------------ caminhos
def test_preferencias_respeita_xdg(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    assert preferencias.caminho_preferencias() == (
        tmp_path / "config" / "vertice" / "preferencias.json"
    )


# ------------------------------------------------------------------ janelas
def test_analisar_wmctrl(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(linux, "_nome_processo", lambda pid: {111: "firefox"}.get(pid, ""))
    saida = "0x03a00003  0 111  pc Mozilla Firefox\n0x03a00004 -1 222  pc Painel\nlinha quebrada\n"
    janelas = linux.analisar_wmctrl(saida)
    assert len(janelas) == 1
    assert janelas[0].process == "firefox"
    assert janelas[0].title == "Mozilla Firefox"


def test_kill_process_recusa_sistema_e_nome_estranho() -> None:
    assert linux.kill_process("systemd") is False
    assert linux.kill_process("jarvis") is False
    assert linux.kill_process("a; rm -rf /") is False
    assert linux.kill_process("") is False


def test_confirm_dialog_sem_zenity_nega(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(linux.shutil, "which", lambda _nome: None)
    assert linux.confirm_dialog("Apagar?", "Tem certeza?") is False


def test_instancia_unica_e_sinal(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(linux, "_pasta_dados", lambda: tmp_path)
    assert linux.acquire_single_instance("teste") is True
    # Segunda trava no mesmo processo: o flock e por descritor, entao outra
    # abertura do arquivo nao consegue travar.
    import fcntl

    outro = (tmp_path / "jarvis.lock").open("a+")
    with pytest.raises(OSError):
        fcntl.flock(outro.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    outro.close()
    assert linux.criar_evento_mostrar() is True
    assert linux.esperar_mostrar(10) is False
    assert linux.sinalizar_mostrar() is True
    assert linux.esperar_mostrar(1000) is True


# ------------------------------------------------------------------ entrada
def test_entrada_linux_usa_xdotool(monkeypatch: pytest.MonkeyPatch) -> None:
    chamadas: list[tuple[tuple[str, ...], str | None]] = []

    def falso(*args: str, entrada: str | None = None) -> bool:
        chamadas.append((args, entrada))
        return True

    monkeypatch.setattr(entrada, "_xdotool", falso)
    monkeypatch.setattr(entrada.windows, "IS_LINUX", True)
    assert entrada.pressionar_teclas([0x11, ord("S")]) is True
    assert chamadas[-1][0] == ("key", "--", "ctrl+s")
    assert entrada.digitar_unicode("olá, senhor") is True
    assert chamadas[-1] == (("type", "--delay", "12", "--file", "-"), "olá, senhor")
    assert entrada.mover_mouse(10, 20) is True
    assert entrada.clicar("direito") is True
    assert chamadas[-1][0] == ("click", "3")
    assert entrada.rolar(-240) is True
    assert chamadas[-1][0] == ("click", "--repeat", "2", "--delay", "40", "5")


def test_controle_linux_sem_xdotool_explica() -> None:
    ferramentas = ControleTools(eh_windows=False, eh_linux=False, dormir=lambda _s: None)
    assert "xdotool" in ferramentas.digitar_texto("oi")


# ------------------------------------------------------------------ apps .desktop
def _desktop(pasta: Path, nome_arquivo: str, conteudo: str) -> Path:
    pasta.mkdir(parents=True, exist_ok=True)
    arquivo = pasta / nome_arquivo
    arquivo.write_text(conteudo, encoding="utf-8")
    return arquivo


def test_ler_desktop_e_seguranca(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    bom = _desktop(
        tmp_path,
        "firefox.desktop",
        "[Desktop Entry]\nType=Application\nName=Firefox\nExec=firefox %u\n",
    )
    app = ler_desktop(bom)
    assert app is not None and app.exec_argv == ("firefox",)
    monkeypatch.setattr("jarvis.tools.app_tools.shutil.which", lambda nome: f"/usr/bin/{nome}")
    assert desktop_is_safe(app) is True

    terminal = _desktop(
        tmp_path,
        "term.desktop",
        "[Desktop Entry]\nType=Application\nName=Terminal\nExec=gnome-terminal\nTerminal=true\n",
    )
    assert ler_desktop(terminal) is None

    perigoso = _desktop(
        tmp_path,
        "x.desktop",
        "[Desktop Entry]\nType=Application\nName=Ajuda\nExec=sudo rm -rf /\n",
    )
    app_perigoso = ler_desktop(perigoso)
    assert app_perigoso is not None and desktop_is_safe(app_perigoso) is False

    solto = _desktop(
        tmp_path,
        "y.desktop",
        "[Desktop Entry]\nType=Application\nName=Baixado\nExec=/home/alguem/Downloads/programa\n",
    )
    app_solto = ler_desktop(solto)
    assert app_solto is not None and desktop_is_safe(app_solto) is False


def test_open_app_linux_conhecido_e_menu(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _desktop(
        tmp_path,
        "obs.desktop",
        "[Desktop Entry]\nType=Application\nName=OBS Studio\nExec=obs\n",
    )
    abertos: list[list[str]] = []
    monkeypatch.setattr("jarvis.tools.app_tools.shutil.which", lambda nome: f"/usr/bin/{nome}")
    monkeypatch.setattr(
        "jarvis.tools.app_tools.linux_os.abrir_programa",
        lambda comando: abertos.append(comando) or True,
    )
    ferramentas = AppTools(pastas_linux=[tmp_path], eh_linux=True)
    assert ferramentas.open_app("calculadora") == "calculadora aberto."
    assert abertos[-1] == ["gnome-calculator"]
    assert ferramentas.open_app("OBS Studio") == "OBS Studio aberto."
    assert abertos[-1] == ["obs"]
    assert "nao abro" in ferramentas.open_app("terminal")
    assert "caminho" in ferramentas.open_app("/usr/bin/firefox")


# ------------------------------------------------------------------ clipboard
def test_clipboard_linux_sem_ferramenta(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("shutil.which", lambda _nome: None)
    monkeypatch.delenv("WAYLAND_DISPLAY", raising=False)
    clip = _ClipboardLinux()
    assert clip.copiar("oi") is False
    assert clip.ler() == ""


# ------------------------------------------------------------------ autostart/atalho
def test_autostart_linux(tmp_path: Path) -> None:
    arquivo = tmp_path / "autostart" / "jarvis.desktop"
    assert inicializacao._definir_linux(True, caminho=arquivo, comando="/opt/Jarvis --bandeja")
    conteudo = arquivo.read_text(encoding="utf-8")
    assert "Exec=/opt/Jarvis --bandeja" in conteudo
    assert inicializacao._ligado_linux(arquivo) is True
    assert inicializacao._definir_linux(False, caminho=arquivo)
    assert not arquivo.exists()
    assert inicializacao.disponivel() is True


def test_conteudo_desktop_linux() -> None:
    conteudo = shortcut.conteudo_desktop_linux('"/home/eu/Jarvis/Jarvis"')
    assert "Name=Jarvis" in conteudo
    assert 'Exec="/home/eu/Jarvis/Jarvis"' in conteudo
    assert "Terminal=false" in conteudo


# ------------------------------------------------------------------ camera
def test_camera_linux_adapter() -> None:
    from jarvis.camera import _GrafoOpenCV

    class CapturaFalsa:
        def isOpened(self) -> bool:  # noqa: N802 - cara do OpenCV
            return True

        def set(self, *_args: object) -> None:
            pass

        def read(self) -> tuple[bool, object]:
            return True, "quadro-bgr"

        def release(self) -> None:
            pass

    class Cv2Falso:
        CAP_V4L2 = 200
        CAP_PROP_FRAME_WIDTH = 3
        CAP_PROP_FRAME_HEIGHT = 4
        CAP_PROP_BUFFERSIZE = 38

        @staticmethod
        def VideoCapture(indice: int, backend: int) -> CapturaFalsa:  # noqa: N802
            assert (indice, backend) == (0, 200)
            return CapturaFalsa()

    grafo = _GrafoOpenCV(cv2=Cv2Falso)
    recebidos: list[object] = []
    grafo.add_video_input_device(0)
    grafo.add_sample_grabber(recebidos.append)
    grafo.prepare_preview_graph()
    assert grafo.grab_frame() is True
    assert recebidos == ["quadro-bgr"]
    grafo.stop()


# ------------------------------------------------------------------ atualizacao
def _release_linux(versao: str = "0.25.0") -> dict:
    nome = f"Vertice-Linux-{versao}.tar.gz"
    base = f"https://github.com/theo07119-beep/vertice/releases/download/v{versao}"
    return {
        "tag_name": f"v{versao}",
        "assets": [
            {"name": nome, "browser_download_url": f"{base}/{nome}"},
            {"name": f"{nome}.sha256.txt", "browser_download_url": f"{base}/{nome}.sha256.txt"},
        ],
    }


def test_analisar_release_linux() -> None:
    resultado = atualizacao.analisar_release(_release_linux(), "0.24.0", plataforma="linux")
    assert resultado is not None
    assert resultado.nome_instalador == "Vertice-Linux-0.25.0.tar.gz"
    assert resultado.plataforma == "linux"
    # Release so com asset Windows nao serve para o Linux.
    assert atualizacao.analisar_release(_release_linux(), "0.24.0", plataforma="win32") is None


def _tar_gz(membros: dict[str, bytes]) -> bytes:
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:gz") as pacote:
        for nome, dados in membros.items():
            info = tarfile.TarInfo(nome)
            info.size = len(dados)
            pacote.addfile(info, io.BytesIO(dados))
    return buffer.getvalue()


def test_pacote_linux_seguro(tmp_path: Path) -> None:
    bom = tmp_path / "bom.tar.gz"
    bom.write_bytes(_tar_gz({"Vertice/Vertice": b"exe", "Vertice/_internal/x": b"y"}))
    assert atualizacao._pacote_linux_seguro(bom) is True
    for nome_ruim in ("../fora", "/etc/passwd", "Outro/Vertice", "Vertice/../../x"):
        ruim = tmp_path / "ruim.tar.gz"
        ruim.write_bytes(_tar_gz({"Vertice/Vertice": b"exe", nome_ruim: b"x"}))
        assert atualizacao._pacote_linux_seguro(ruim) is False, nome_ruim


def test_ajudante_linux_conteudo() -> None:
    script = atualizacao._conteudo_ajudante_linux([123, 456], espera_s=30)
    assert "for pid in 123 456" in script
    assert "JARVIS_PACOTE_ATUALIZACAO" in script
    assert "cp -a" in script
    assert hashlib.sha256(script.encode()).hexdigest()  # script nao vazio
