#!/bin/bash
# bootstrap.sh — LIA Online-Installer
# Usage:
#   GitHub: curl -fsSL https://raw.githubusercontent.com/smarthomelily/LiA-the-Lily-Agent/main/bootstrap.sh | bash
#   GitLab: curl -fsSL https://gitlab.com/smarthomelily/lia-the-lily-agent/-/raw/main/bootstrap.sh -o /tmp/bootstrap.sh && bash /tmp/bootstrap.sh

set -euo pipefail

echo ""
echo "  LIA — the Swiss army knife for Home Assistant"
echo "  Online-Installer"
echo ""

if [[ ! -d /config ]]; then
  echo "❌ /config nicht gefunden — dieses Script läuft nur auf HAOS."
  exit 1
fi

cd /config

VERSION="v0.7.3-beta"
ZIP="lily-agent-${VERSION}.zip"

# Versuche GitHub Release Asset, dann GitLab, dann Repo-Pfad
echo "[1/4] Lade ${VERSION}..."
URLS=(
  "https://github.com/smarthomelily/LiA-the-Lily-Agent/releases/download/${VERSION}/${ZIP}"
  "https://gitlab.com/smarthomelily/lia-the-lily-agent/-/releases/${VERSION}/downloads/${ZIP}"
  "https://raw.githubusercontent.com/smarthomelily/LiA-the-Lily-Agent/main/releases/${VERSION}/${ZIP}"
  "https://gitlab.com/smarthomelily/lia-the-lily-agent/-/raw/main/releases/${VERSION}/${ZIP}"
)

DOWNLOADED=0
for url in "${URLS[@]}"; do
  if curl -fsSL "$url" -o /tmp/lily-agent.zip 2>/dev/null; then
    echo "  ✅ Download OK"
    DOWNLOADED=1
    break
  fi
done

if [[ $DOWNLOADED -eq 0 ]]; then
  echo "  ❌ Download fehlgeschlagen. Bitte ZIP manuell herunterladen."
  exit 1
fi

# SHA256 prüfen (optional — wenn verfügbar)
echo "[2/4] Prüfe Integrität..."
SHA_URLS=(
  "https://github.com/smarthomelily/LiA-the-Lily-Agent/releases/download/${VERSION}/${ZIP}.sha256"
  "https://raw.githubusercontent.com/smarthomelily/LiA-the-Lily-Agent/main/releases/${VERSION}/${ZIP}.sha256"
  "https://gitlab.com/smarthomelily/lia-the-lily-agent/-/raw/main/releases/${VERSION}/${ZIP}.sha256"
)

SHA_OK=0
for url in "${SHA_URLS[@]}"; do
  if curl -fsSL "$url" -o /tmp/lily-agent.zip.sha256 2>/dev/null; then
    cd /tmp
    if sha256sum -c lily-agent.zip.sha256 >/dev/null 2>&1; then
      echo "  ✅ SHA256 OK"
      SHA_OK=1
    else
      echo "  ❌ SHA256 stimmt nicht — Download beschädigt. Abbruch."
      rm -f /tmp/lily-agent.zip /tmp/lily-agent.zip.sha256
      exit 1
    fi
    break
  fi
done

[[ $SHA_OK -eq 0 ]] && echo "  ⚠️  SHA256 nicht verfügbar — übersprungen"

# Entpacken
echo "[3/4] Entpacke..."
mkdir -p /tmp/lily-install
cd /tmp/lily-install
rm -rf *
unzip -o /tmp/lily-agent.zip >/dev/null

# Installieren
echo "[4/4] Installiere..."
bash install.sh

# Aufräumen
rm -rf /tmp/lily-agent.zip /tmp/lily-agent.zip.sha256 /tmp/lily-install

echo ""
echo "  Nächster Schritt: Claude Terminal Pro starten → lia eingeben"
echo ""
