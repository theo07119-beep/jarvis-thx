"""Cria o atalho "Vértice" na Area de Trabalho (Windows: .lnk; Linux: .desktop).

O atalho abre o Vértice no modo orb sem janela de terminal. Nunca sobrescreve
um atalho que ja existe. No Linux o mesmo .desktop tambem vai para o menu de
aplicativos (``~/.local/share/applications``).
"""

from __future__ import annotations

import logging
import os
import shlex
import stat
import subprocess
import sys
from pathlib import Path

from jarvis.os_integration.windows import IS_LINUX, IS_WINDOWS

logger = logging.getLogger(__name__)

SHORTCUT_NAME = "Vértice.lnk"
SHORTCUT_ARGS = "-m jarvis --modo orb"

# O PowerShell le os valores de variaveis de ambiente: sem problema com aspas ou acentos.
_PS_SCRIPT = r"""
$desktop = [Environment]::GetFolderPath('Desktop')
$path = Join-Path $desktop $env:JARVIS_LNK_NAME
if (Test-Path -LiteralPath $path) { Write-Output "EXISTE|$path"; exit 0 }
$shell = New-Object -ComObject WScript.Shell
$lnk = $shell.CreateShortcut($path)
$lnk.TargetPath = $env:JARVIS_LNK_TARGET
$lnk.Arguments = $env:JARVIS_LNK_ARGS
$lnk.WorkingDirectory = $env:JARVIS_LNK_DIR
if ($env:JARVIS_LNK_ICON) { $lnk.IconLocation = $env:JARVIS_LNK_ICON }
$lnk.Description = 'Vértice - assistente de voz'
$lnk.Save()
Write-Output "CRIADO|$path"
"""


def gui_python() -> Path:
    """Devolve o ``pythonw.exe`` do ambiente atual (ou o ``python.exe``, se nao houver)."""
    current = Path(sys.executable)
    windowless = current.with_name("pythonw.exe")
    return windowless if windowless.exists() else current


def create_desktop_shortcut(project_root: Path, icon: Path | None = None) -> str:
    """Cria o atalho na Area de Trabalho e devolve uma mensagem para o usuario.

    Args:
        project_root: pasta do projeto (vira a pasta de trabalho do atalho, onde fica o .env).
        icon: arquivo .ico do atalho (opcional).

    Returns:
        Mensagem em portugues dizendo onde o atalho ficou ou por que nao foi criado.
    """
    if IS_LINUX:
        return _create_desktop_shortcut_linux(project_root, icon)
    if not IS_WINDOWS:
        return "O atalho na Área de Trabalho só pode ser criado no Windows e no Linux."
    env = os.environ | {
        "JARVIS_LNK_NAME": SHORTCUT_NAME,
        "JARVIS_LNK_TARGET": str(gui_python()),
        "JARVIS_LNK_ARGS": SHORTCUT_ARGS,
        "JARVIS_LNK_DIR": str(project_root),
        "JARVIS_LNK_ICON": str(icon) if icon and icon.exists() else "",
    }
    result = subprocess.run(
        ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", _PS_SCRIPT],
        capture_output=True,
        text=True,
        env=env,
        timeout=30,
        check=False,
    )
    status, _, where = result.stdout.strip().partition("|")
    if status == "CRIADO":
        logger.info("atalho criado em %s", where)
        return f"Atalho criado: {where}. Dê dois cliques nele para abrir o Vértice."
    if status == "EXISTE":
        return (
            f"Já existe um atalho em {where}. Não sobrescrevi. "
            "Se quiser recriar, apague o antigo e rode o comando de novo."
        )
    logger.error("falha ao criar atalho: %s %s", result.stdout, result.stderr)
    return "Não consegui criar o atalho. Os detalhes ficaram no log do Vértice."


def conteudo_desktop_linux(comando: str, icone: str = "") -> str:
    """Arquivo .desktop do Vértice (puro, para testes)."""
    linhas = [
        "[Desktop Entry]",
        "Type=Application",
        "Name=Vértice",
        "Comment=Vértice - assistente de voz",
        f"Exec={comando}",
        "Terminal=false",
        "Categories=Utility;",
    ]
    if icone:
        linhas.append(f"Icon={icone}")
    return "\n".join(linhas) + "\n"


def _pasta_area_trabalho_linux() -> Path:
    for nome in ("Desktop", "Área de Trabalho"):
        pasta = Path.home() / nome
        if pasta.is_dir():
            return pasta
    return Path.home() / "Desktop"


def _create_desktop_shortcut_linux(project_root: Path, icon: Path | None = None) -> str:
    """Atalho .desktop na Area de Trabalho e no menu de aplicativos."""
    if getattr(sys, "frozen", False):
        comando = shlex.quote(sys.executable)
    else:
        comando = f"{shlex.quote(sys.executable)} -m jarvis --modo orb"
    # O .ico do Windows nao serve de icone no Linux; sem icone, o tema decide.
    conteudo = conteudo_desktop_linux(comando)
    destinos = [
        _pasta_area_trabalho_linux() / "vertice.desktop",
        Path.home() / ".local" / "share" / "applications" / "vertice.desktop",
    ]
    criados: list[Path] = []
    for destino in destinos:
        if destino.exists():
            continue
        try:
            destino.parent.mkdir(parents=True, exist_ok=True)
            destino.write_text(conteudo, encoding="utf-8")
            destino.chmod(destino.stat().st_mode | stat.S_IXUSR)
            criados.append(destino)
        except OSError:
            logger.warning("nao consegui criar o atalho %s", destino, exc_info=True)
    if criados:
        logger.info("atalho criado em %s", criados[0])
        return (
            f"Atalho criado: {criados[0]}. Dê dois cliques nele para abrir o Vértice "
            '(se o sistema perguntar, escolha "Permitir lançamento").'
        )
    return (
        "Já existe um atalho do Vértice. Não sobrescrevi. "
        "Se quiser recriar, apague o antigo e rode o comando de novo."
    )
