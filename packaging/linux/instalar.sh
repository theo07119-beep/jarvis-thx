#!/usr/bin/env bash
# Cria atalhos do Vértice no menu de aplicativos e na Área de Trabalho.
set -euo pipefail
PASTA="$(cd "$(dirname "$0")" && pwd)"
mkdir -p "$HOME/.local/share/applications"
# Remove atalhos da identidade antiga.
rm -f "$HOME/.local/share/applications/jarvis.desktop" \
      "$HOME/Desktop/jarvis.desktop" "$HOME/Área de Trabalho/jarvis.desktop"
for DESTINO in "$HOME/.local/share/applications/vertice.desktop" \
               "$HOME/Desktop/vertice.desktop" "$HOME/Área de Trabalho/vertice.desktop"; do
  PASTA_DESTINO="$(dirname "$DESTINO")"
  [ -d "$PASTA_DESTINO" ] || continue
  cat > "$DESTINO" <<DESKTOP
[Desktop Entry]
Type=Application
Name=Vértice
Comment=Vértice - assistente de voz e texto
Exec="$PASTA/Vertice"
Terminal=false
Categories=Utility;
DESKTOP
  chmod +x "$DESTINO"
  echo "Atalho criado: $DESTINO"
done
echo "Pronto! Procure \"Vértice\" no menu de aplicativos."
