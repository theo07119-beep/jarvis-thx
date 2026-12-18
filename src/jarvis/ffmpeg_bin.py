"""Localiza o FFmpeg: primeiro o embutido no Vértice, depois o do sistema.

O instalador/pacote traz um build estático livre do FFmpeg (GPLv3, com a
licença junto em jarvis/bin/FFMPEG-LICENSE.txt), então criar/editar vídeo
funciona sem a pessoa instalar nada. Em desenvolvimento (sem o binário
embutido), cai para o ffmpeg do PATH ou o do pacote imageio-ffmpeg, se houver.
"""

from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path


def _candidatos(nome: str) -> list[Path]:
    exe = nome + (".exe" if sys.platform == "win32" else "")
    pastas: list[Path] = []
    env = os.getenv("JARVIS_FFMPEG_DIR", "").strip()
    if env:
        pastas.append(Path(env))
    meipass = getattr(sys, "_MEIPASS", "")
    if meipass:
        pastas += [Path(meipass) / "jarvis" / "bin", Path(meipass) / "bin"]
    try:
        aqui = Path(sys.executable).resolve().parent
        pastas += [aqui / "_internal" / "jarvis" / "bin", aqui / "bin", aqui]
    except OSError:
        pass
    pastas.append(Path(__file__).resolve().parent / "bin")
    return [pasta / exe for pasta in pastas]


def localizar_binario(nome: str) -> str | None:
    """Caminho do ffmpeg/ffprobe embutido ou do sistema; None se não houver."""
    for candidato in _candidatos(nome):
        try:
            if candidato.is_file():
                return str(candidato)
        except OSError:
            continue
    if nome == "ffmpeg":
        try:
            import imageio_ffmpeg

            caminho = imageio_ffmpeg.get_ffmpeg_exe()
            if caminho and Path(caminho).is_file():
                return str(caminho)
        except Exception:  # noqa: BLE001 - pacote opcional
            pass
    return shutil.which(nome)


def ffmpeg_embutido() -> bool:
    """True se o FFmpeg que será usado é o que veio dentro do Vértice."""
    caminho = localizar_binario("ffmpeg")
    if not caminho:
        return False
    return any(str(c) == caminho for c in _candidatos("ffmpeg"))
