#!/bin/bash
# update.sh — lily-agent Updater
# Findet lily-agent ZIPs in /config/, zeigt Versionen, entpackt und installiert.
# Usage: bash /config/.lily-agent/update.sh
#   oder: bash update.sh (wenn in /config/ abgelegt)

set -euo pipefail

GREEN='\033[0;32m'; RED='\033[0;31m'; YELLOW='\033[1;33m'; BOLD='\033[1m'; NC='\033[0m'

# ZIPs finden
ZIPS=()
while IFS= read -r -d '' f; do
  ZIPS+=("$f")
done < <(find /config -maxdepth 1 -name 'lily-agent-*.zip' -print0 2>/dev/null | sort -z)

if [[ ${#ZIPS[@]} -eq 0 ]]; then
  echo -e "${RED}Kein lily-agent-*.zip in /config/ gefunden.${NC}"
  echo "ZIP per Samba/SCP nach /config/ kopieren, dann erneut starten."
  exit 1
fi

if [[ ${#ZIPS[@]} -eq 1 ]]; then
  CHOSEN="${ZIPS[0]}"
  echo -e "${GREEN}Gefunden: $(basename "$CHOSEN")${NC}"
else
  echo -e "${BOLD}Mehrere Versionen gefunden:${NC}"
  echo ""
  for i in "${!ZIPS[@]}"; do
    echo -e "  ${GREEN}$((i+1)))${NC} $(basename "${ZIPS[$i]}")"
  done
  echo ""
  read -rp "Welche Version installieren? [1-${#ZIPS[@]}]: " PICK
  if [[ -z "$PICK" || "$PICK" -lt 1 || "$PICK" -gt ${#ZIPS[@]} ]] 2>/dev/null; then
    echo -e "${RED}Ungueltige Auswahl.${NC}"
    exit 1
  fi
  CHOSEN="${ZIPS[$((PICK-1))]}"
fi

echo ""
echo -e "${BOLD}Installiere: $(basename "$CHOSEN")${NC}"
echo ""

# Entpacken + installieren
rm -rf /tmp/lily-install
mkdir -p /tmp/lily-install
cp "$CHOSEN" /tmp/lily-install/
cd /tmp/lily-install
unzip -qo "$(basename "$CHOSEN")"
if [[ -f install.sh ]]; then
  bash install.sh
else
  echo -e "${RED}install.sh nicht gefunden — ZIP defekt?${NC}"
  exit 1
fi

# Aufräumen
rm -rf /tmp/lily-install
echo ""
echo -e "${GREEN}Update abgeschlossen. ZIP bleibt in /config/.${NC}"
