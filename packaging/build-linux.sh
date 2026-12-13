#!/usr/bin/env bash
# Gera o pacote portátil do Jarvis para Linux: dist/Jarvis-Linux-<versao>.tar.gz
# Uso (na raiz do projeto):  bash packaging/build-linux.sh
# Requisitos da máquina que GERA: Python 3.12, portaudio19-dev e as libs do
# WebKitGTK (ver README, seção Linux). Quem só usa não precisa de Python.
set -euo pipefail

RAIZ="$(cd "$(dirname "$0")/.." && pwd)"
cd "$RAIZ"
VERSAO="$(sed -n 's/^[[:space:]]*version[[:space:]]*=[[:space:]]*"\([^"]*\)".*/\1/p' pyproject.toml | head -1)"
echo "==> Jarvis $VERSAO (Linux)"

VENV="$RAIZ/.venv-build-linux"
if [ ! -x "$VENV/bin/python" ]; then
  python3 -m venv "$VENV"
fi
"$VENV/bin/python" -m pip install --upgrade pip
"$VENV/bin/python" -m pip install -r packaging/requirements-build-linux.txt
"$VENV/bin/python" -m pip install --no-deps -e .

rm -rf dist/Jarvis build
"$VENV/bin/python" -m PyInstaller --noconfirm --clean packaging/jarvis.spec
test -x dist/Jarvis/Jarvis

# Arquivos de ajuda dentro do pacote (instalação simples, sem root).
cp packaging/linux/LEIA-ME-LINUX.txt dist/Jarvis/
cp packaging/linux/instalar.sh dist/Jarvis/
chmod +x dist/Jarvis/instalar.sh dist/Jarvis/Jarvis

PACOTE="dist/Jarvis-Linux-$VERSAO.tar.gz"
tar -czf "$PACOTE" -C dist Jarvis
sha256sum "$PACOTE" | awk '{print $1}' > "$PACOTE.sha256.txt"
echo "==> Pronto: $PACOTE"
echo "    SHA-256: $(cat "$PACOTE.sha256.txt")"
