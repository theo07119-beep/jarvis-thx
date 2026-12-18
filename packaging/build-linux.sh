#!/usr/bin/env bash
# Gera o pacote portátil do Vértice para Linux: dist/Vertice-Linux-<versao>.tar.gz
# Uso (na raiz do projeto):  bash packaging/build-linux.sh
# Requisitos da máquina que GERA: Python 3.12, portaudio19-dev e as libs do
# WebKitGTK (ver README, seção Linux). Quem só usa não precisa de Python.
set -euo pipefail

RAIZ="$(cd "$(dirname "$0")/.." && pwd)"
cd "$RAIZ"
VERSAO="$(sed -n 's/^[[:space:]]*version[[:space:]]*=[[:space:]]*"\([^"]*\)".*/\1/p' pyproject.toml | head -1)"
echo "==> Vértice $VERSAO (Linux)"

VENV="$RAIZ/.venv-build-linux"
if [ ! -x "$VENV/bin/python" ]; then
  python3 -m venv "$VENV"
fi
"$VENV/bin/python" -m pip install --upgrade pip
"$VENV/bin/python" -m pip install -r packaging/requirements-build-linux.txt
"$VENV/bin/python" -m pip install --no-deps -e .

# O vertice.ico é binário e não vai para o repositório: num clone limpo (ou no
# build da nuvem) ele não existe, e o spec do PyInstaller o exige. Gera se faltar,
# igual ao build Windows (packaging/build.ps1).
if [ ! -f src/jarvis/ui/vertice.ico ]; then
  echo "==> Ícone não encontrado; gerando com scripts/gerar_icone.py"
  "$VENV/bin/python" scripts/gerar_icone.py
  test -f src/jarvis/ui/vertice.ico
fi

"$VENV/bin/python" scripts/baixar_ffmpeg.py

rm -rf dist/Vertice build
"$VENV/bin/python" -m PyInstaller --noconfirm --clean packaging/jarvis.spec
test -x dist/Vertice/Vertice

# Arquivos de ajuda dentro do pacote (instalação simples, sem root).
cp packaging/linux/LEIA-ME-LINUX.txt dist/Vertice/
cp packaging/linux/instalar.sh dist/Vertice/
chmod +x dist/Vertice/instalar.sh dist/Vertice/Vertice

PACOTE="dist/Vertice-Linux-$VERSAO.tar.gz"
tar -czf "$PACOTE" -C dist Vertice
sha256sum "$PACOTE" | awk '{print $1}' > "$PACOTE.sha256.txt"
echo "==> Pronto: $PACOTE"
echo "    SHA-256: $(cat "$PACOTE.sha256.txt")"
