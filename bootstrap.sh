#!/bin/bash
set -euo pipefail

echo ""
echo "  LIA — the Swiss army knife for Home Assistant"
echo "  Online-Installer"
echo ""

if [[ ! -d /config ]]; then
  echo "  ❌ /config nicht gefunden — dieses Script laeuft nur auf HAOS."
  exit 1
fi

VERSION="v0.7.3-beta"
ZIP="lily-agent-${VERSION}.zip"

echo "  [1/4] Lade ${VERSION}..."
URLS=(
  "https://github.com/smarthomelily/LiA-the-Lily-Agent/releases/download/${VERSION}/${ZIP}"
  "https://gitlab.com/smarthomelily/lia-the-lily-agent/-/raw/main/releases/${VERSION}/${ZIP}"
  "https://raw.githubusercontent.com/smarthomelily/LiA-the-Lily-Agent/main/releases/${VERSION}/${ZIP}"
)

DOWNLOADED=0
for url in "${URLS[@]}"; do
  if curl -fsSL "$url" -o "/tmp/${ZIP}" 2>/dev/null; then
    echo "  ✅ Download OK"
    DOWNLOADED=1
    break
  fi
done

if [[ $DOWNLOADED -eq 0 ]]; then
  echo "  ❌ Download fehlgeschlagen."
  exit 1
fi

echo "  [2/4] Pruefe Integritaet..."
SHA_URLS=(
  "https://github.com/smarthomelily/LiA-the-Lily-Agent/releases/download/${VERSION}/${ZIP}.sha256"
  "https://gitlab.com/smarthomelily/lia-the-lily-agent/-/raw/main/releases/${VERSION}/${ZIP}.sha256"
  "https://raw.githubusercontent.com/smarthomelily/LiA-the-Lily-Agent/main/releases/${VERSION}/${ZIP}.sha256"
)

SHA_OK=0
for url in "${SHA_URLS[@]}"; do
  if curl -fsSL "$url" -o /tmp/sha256check 2>/dev/null; then
    EXPECTED=$(awk '{print $1}' /tmp/sha256check)
    ACTUAL=$(sha256sum "/tmp/${ZIP}" | awk '{print $1}')
    if [[ "$EXPECTED" == "$ACTUAL" ]]; then
      echo "  ✅ SHA256 OK"
      SHA_OK=1
    else
      echo "  ❌ SHA256 stimmt nicht — Download beschaedigt. Abbruch."
      rm -f "/tmp/${ZIP}" /tmp/sha256check
      exit 1
    fi
    rm -f /tmp/sha256check
    break
  fi
done

[[ $SHA_OK -eq 0 ]] && echo "  ⚠️  SHA256 nicht verfuegbar — uebersprungen"

echo "  [3/4] Entpacke..."
mkdir -p /tmp/lily-install
cd /tmp/lily-install
rm -rf *
unzip -o "/tmp/${ZIP}" >/dev/null

# Falls ZIP ein Unterverzeichnis hat, reinwechseln
if [[ ! -f install.sh ]]; then
  SUB=$(find . -maxdepth 1 -type d ! -name . | head -1)
  [[ -n "$SUB" ]] && cd "$SUB"
fi

echo "  [4/4] Installiere..."
bash install.sh

rm -rf "/tmp/${ZIP}" /tmp/lily-install

echo ""
echo "  Naechster Schritt: Claude Terminal Pro starten → lia eingeben"
echo ""
