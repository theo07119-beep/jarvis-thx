"""Iniciar com o sistema: chave ``Run`` no Windows, ``.desktop`` de autostart no Linux.

Ligar grava ``HKCU\\Software\\Microsoft\\Windows\\CurrentVersion\\Run`` -> ``Vértice``
com o comando que abre o Vértice escondido na bandeja (``--bandeja``), de
prontidao para as duas palmas. Desligar apaga o valor. E reversivel a qualquer
momento pelo interruptor nas configuracoes (ou pelo Gerenciador de Tarefas >
Aplicativos de inicializacao).

Fora do Windows (ou sem acesso ao registro), as funcoes devolvem False e nada
quebra. O acesso ao registro fica atras de um objeto simples (ler/gravar/apagar)
para os testes usarem um registro falso, sem tocar no Windows de verdade.
"""

from __future__ import annotations

import logging
import os
import shlex
import sys
from pathlib import Path, PureWindowsPath
from typing import Protocol

logger = logging.getLogger(__name__)

CHAVE_RUN = r"Software\Microsoft\Windows\CurrentVersion\Run"
NOME_VALOR = "Vértice"


class Registro(Protocol):
    """O minimo do registro do Windows que usamos (testes passam um falso)."""

    def ler(self, nome: str) -> str | None: ...

    def gravar(self, nome: str, valor: str) -> bool: ...

    def apagar(self, nome: str) -> bool: ...


class _RegistroWindows:
    """``HKCU\\...\\Run`` de verdade, via ``winreg`` (so existe no Windows)."""

    def ler(self, nome: str) -> str | None:
        import winreg

        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, CHAVE_RUN) as chave:
                valor, _tipo = winreg.QueryValueEx(chave, nome)
        except OSError:
            return None
        return valor if isinstance(valor, str) else None

    def gravar(self, nome: str, valor: str) -> bool:
        import winreg

        try:
            with winreg.CreateKey(winreg.HKEY_CURRENT_USER, CHAVE_RUN) as chave:
                winreg.SetValueEx(chave, nome, 0, winreg.REG_SZ, valor)
        except OSError:
            logger.warning("nao consegui gravar a inicializacao com o Windows", exc_info=True)
            return False
        return True

    def apagar(self, nome: str) -> bool:
        import winreg

        try:
            with winreg.OpenKey(
                winreg.HKEY_CURRENT_USER, CHAVE_RUN, 0, winreg.KEY_SET_VALUE
            ) as chave:
                winreg.DeleteValue(chave, nome)
        except FileNotFoundError:
            return True  # ja nao estava la: desligado do mesmo jeito
        except OSError:
            logger.warning("nao consegui apagar a inicializacao com o Windows", exc_info=True)
            return False
        return True


def _registro_padrao() -> Registro | None:
    return _RegistroWindows() if sys.platform == "win32" else None


# --------------------------------------------------------------------- Linux
def caminho_autostart_linux() -> Path:
    """``~/.config/autostart/vertice.desktop`` (respeita ``XDG_CONFIG_HOME``)."""
    base = os.environ.get("XDG_CONFIG_HOME", "").strip()
    raiz = Path(base) if base else Path.home() / ".config"
    return raiz / "autostart" / "vertice.desktop"


def conteudo_autostart_linux(comando: str) -> str:
    """Arquivo .desktop de autostart (puro, para testes)."""
    return (
        "[Desktop Entry]\n"
        "Type=Application\n"
        "Name=Vértice\n"
        "Comment=Vértice de prontidão (duas palmas para acordar)\n"
        f"Exec={comando}\n"
        "Terminal=false\n"
        "X-GNOME-Autostart-enabled=true\n"
    )


def comando_inicializacao_linux(
    executavel: str | None = None, congelado: bool | None = None
) -> str:
    """Comando do autostart no Linux: o Vértice escondido na bandeja."""
    exe = executavel or sys.executable
    eh_congelado = congelado if congelado is not None else bool(getattr(sys, "frozen", False))
    if eh_congelado:
        return f"{shlex.quote(exe)} --bandeja"
    return f"{shlex.quote(exe)} -m jarvis --bandeja"


def _ligado_linux(caminho: Path | None = None) -> bool:
    return (caminho or caminho_autostart_linux()).is_file()


def _definir_linux(ligar: bool, caminho: Path | None = None, comando: str | None = None) -> bool:
    arquivo = caminho or caminho_autostart_linux()
    try:
        if ligar:
            arquivo.parent.mkdir(parents=True, exist_ok=True)
            arquivo.write_text(
                conteudo_autostart_linux(comando or comando_inicializacao_linux()),
                encoding="utf-8",
            )
        else:
            arquivo.unlink(missing_ok=True)
    except OSError:
        logger.warning("falha ao mudar o autostart do Linux", exc_info=True)
        return False
    return True


def comando_inicializacao(executavel: str | None = None, congelado: bool | None = None) -> str:
    """Comando que o Windows roda ao ligar: o Vértice escondido na bandeja.

    Congelado (instalador): ``"Vertice.exe" --bandeja``. Pelo codigo: o Python
    sem console (``pythonw.exe``) com ``-m jarvis --bandeja``.
    """
    exe = executavel or sys.executable
    eh_congelado = congelado if congelado is not None else bool(getattr(sys, "frozen", False))
    if eh_congelado:
        return f'"{exe}" --bandeja'
    caminho = PureWindowsPath(exe)  # caminho do Windows mesmo rodando testes no Linux
    if caminho.name.lower() == "python.exe":
        caminho = caminho.with_name("pythonw.exe")
    return f'"{caminho}" -m jarvis --bandeja'


def ligado(registro: Registro | None = None) -> bool:
    """True se o Vértice esta na inicializacao do sistema."""
    if registro is None and sys.platform.startswith("linux"):
        return _ligado_linux()
    reg = registro if registro is not None else _registro_padrao()
    if reg is None:
        return False
    try:
        return bool(reg.ler(NOME_VALOR))
    except Exception:  # noqa: BLE001 - registro ilegivel = nao esta ligado
        logger.debug("nao consegui ler a inicializacao", exc_info=True)
        return False


def definir(
    ligar: bool,
    *,
    registro: Registro | None = None,
    comando: str | None = None,
) -> bool:
    """Liga/desliga a inicializacao com o sistema. True se ficou como pedido."""
    if registro is None and sys.platform.startswith("linux"):
        ok_linux = _definir_linux(ligar, comando=comando)
        if ok_linux:
            logger.info("iniciar com o Linux: %s", "ligado" if ligar else "desligado")
        return ok_linux
    reg = registro if registro is not None else _registro_padrao()
    if reg is None:
        if ligar:
            logger.info("iniciar com o sistema nao existe neste sistema")
        return not ligar
    try:
        ok = (
            reg.gravar(NOME_VALOR, comando or comando_inicializacao())
            if ligar
            else reg.apagar(NOME_VALOR)
        )
    except Exception:  # noqa: BLE001
        logger.warning("falha ao mudar a inicializacao com o Windows", exc_info=True)
        return False
    if ok:
        logger.info("iniciar com o Windows: %s", "ligado" if ligar else "desligado")
    return ok


def disponivel() -> bool:
    """True onde da para iniciar com o sistema (Windows e Linux)."""
    return sys.platform == "win32" or sys.platform.startswith("linux")
