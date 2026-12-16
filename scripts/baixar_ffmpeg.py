"""Baixa o FFmpeg estático livre que vai EMBUTIDO no instalador/pacote.

Roda só na máquina que gera o build (build.ps1 / build-linux.sh), nunca no
computador de quem usa. Extrai só ffmpeg + ffprobe + a licença para
packaging/ffmpeg-bin/ (fora do Git: binário não vai pro repositório); o
jarvis.spec coloca em jarvis/bin dentro do pacote.

Fontes (builds estáticos GPLv3, com libx264/loudnorm/zscale):
- Windows: GyanD/codexffmpeg 7.1 essentials (GitHub Releases)
- Linux: johnvansickle.com static amd64
A licença GPLv3 vai junto (FFMPEG-LICENSE.txt) e o código-fonte do FFmpeg
está em https://ffmpeg.org/download.html — redistribuir o binário sem
alteração, com a licença, é o caminho previsto pela GPL.
"""

from __future__ import annotations

import hashlib
import io
import sys
import tarfile
import urllib.request
import zipfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
DESTINO = RAIZ / "packaging" / "ffmpeg-bin"
URLS = {
    "win32": "https://github.com/GyanD/codexffmpeg/releases/download/7.1/"
    "ffmpeg-7.1-essentials_build.zip",
    "linux": "https://johnvansickle.com/ffmpeg/releases/ffmpeg-release-amd64-static.tar.xz",
}


def _baixar(url: str) -> bytes:
    print(f"==> Baixando FFmpeg embutido de {url}")
    pedido = urllib.request.Request(url, headers={"User-Agent": "jarvis-build"})
    with urllib.request.urlopen(pedido, timeout=300) as resposta:
        dados = resposta.read()
    print(f"    {len(dados) / 1e6:.0f} MB, sha256 {hashlib.sha256(dados).hexdigest()[:16]}…")
    return dados


def main() -> int:
    plataforma = "win32" if sys.platform == "win32" else "linux"
    exe = ".exe" if plataforma == "win32" else ""
    DESTINO.mkdir(parents=True, exist_ok=True)
    if (DESTINO / f"ffmpeg{exe}").is_file() and (DESTINO / f"ffprobe{exe}").is_file():
        print("==> FFmpeg embutido já está em packaging/ffmpeg-bin (reaproveitando)")
        return 0
    dados = _baixar(URLS[plataforma])
    achados: dict[str, bytes] = {}
    if plataforma == "win32":
        with zipfile.ZipFile(io.BytesIO(dados)) as z:
            for nome in z.namelist():
                base = Path(nome).name
                if base in ("ffmpeg.exe", "ffprobe.exe"):
                    achados[base] = z.read(nome)
                elif base == "LICENSE":
                    achados["FFMPEG-LICENSE.txt"] = z.read(nome)
    else:
        with tarfile.open(fileobj=io.BytesIO(dados), mode="r:xz") as t:
            for membro in t.getmembers():
                base = Path(membro.name).name
                if base in ("ffmpeg", "ffprobe") and membro.isfile():
                    extraido = t.extractfile(membro)
                    if extraido:
                        achados[base] = extraido.read()
                elif base == "GPLv3.txt":
                    extraido = t.extractfile(membro)
                    if extraido:
                        achados["FFMPEG-LICENSE.txt"] = extraido.read()
    faltando = {f"ffmpeg{exe}", f"ffprobe{exe}"} - achados.keys()
    if faltando:
        print(f"ERRO: não achei {sorted(faltando)} no pacote baixado.", file=sys.stderr)
        return 1
    achados.setdefault(
        "FFMPEG-LICENSE.txt",
        b"FFmpeg is licensed under the GNU GPL v3. Source: https://ffmpeg.org\n",
    )
    for nome, conteudo in achados.items():
        alvo = DESTINO / nome
        alvo.write_bytes(conteudo)
        if not nome.endswith(".txt"):
            alvo.chmod(0o755)
        print(f"    {nome}: {len(conteudo) / 1e6:.0f} MB")
    print("==> FFmpeg embutido pronto em packaging/ffmpeg-bin")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
