#!/bin/bash
# bootstrap.sh — LIA Online-Installer
# Usage: curl -fsSL https://raw.githubusercontent.com/smarthomelily/LiA-the-Lily-Agent/main/bootstrap.sh | bash

set -euo pipefail

echo ""
echo "  LIA — the Swiss army knife for Home Assistant"
echo "  Online-Installer"
echo ""

# Prüfe ob wir auf HAOS sind
if [[ ! -d /config ]]; then
  echo "❌ /config nicht gefunden — dieses Script läuft nur auf HAOS."
  exit 1
fi

cd /config

# Aktuelle Version holen
echo "[1/4] Lade aktuelle Version..."
RELEASE_URL="https://github.com/smarthomelily/LiA-the-Lily-Agent/raw/main/releases/v0.7.3-beta/lily-agent-v0.7.3-beta.zip"
SHA_URL="https://github.com/smarthomelily/LiA-the-Lily-Agent/raw/main/releases/v0.7.3-beta/lily-agent-v0.7.3-beta.zip.sha256"

curl -fsSL "$RELEASE_URL" -o /tmp/lily-agent.zip
curl -fsSL "$SHA_URL" -o /tmp/lily-agent.zip.sha256

# SHA256 prüfen
echo "[2/4] Prüfe Integrität..."
cd /tmp
if sha256sum -c lily-agent.zip.sha256 >/dev/null 2>&1; then
  echo "  ✅ SHA256 OK"
else
  echo "  ❌ SHA256 stimmt nicht — Download beschädigt. Abbruch."
  rm -f /tmp/lily-agent.zip /tmp/lily-agent.zip.sha256
  exit 1
fi

# Entpacken
echo "[3/4] Entpacke..."
mkdir -p /tmp/lily-install
cd /tmp/lily-install
unzip -o /tmp/lily-agent.zip >/dev/null

# Installieren
echo "[4/4] Installiere..."
bash install.sh

# Aufräumen
rm -rf /tmp/lily-agent.zip /tmp/lily-agent.zip.sha256 /tmp/lily-install

echo ""
echo "  Nächster Schritt: Claude Terminal Pro starten → lia eingeben"
echo ""
