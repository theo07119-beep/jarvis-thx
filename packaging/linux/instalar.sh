#!/usr/bin/env bash
# Cria atalhos do Jarvis no menu de aplicativos e na Área de Trabalho.
# Só mexe na pasta pessoal do usuário; não pede administrador.
set -euo pipefail
PASTA="$(cd "$(dirname "$0")" && pwd)"
mkdir -p "$HOME/.local/share/applications"
for DESTINO in "$HOME/.local/share/applications/jarvis.desktop" \
               "$HOME/Desktop/jarvis.desktop" "$HOME/Área de Trabalho/jarvis.desktop"; do
  PASTA_DESTINO="$(dirname "$DESTINO")"
  [ -d "$PASTA_DESTINO" ] || continue
  cat > "$DESTINO" <<DESKTOP
[Desktop Entry]
Type=Application
Name=Jarvis
Comment=Jarvis - assistente de voz e texto
Exec="$PASTA/Jarvis"
Terminal=false
Categories=Utility;
DESKTOP
  chmod +x "$DESTINO"
  echo "Atalho criado: $DESTINO"
done
echo "Pronto! Procure \"Jarvis\" no menu de aplicativos."
