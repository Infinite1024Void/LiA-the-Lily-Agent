#!/bin/bash
# bootstrap.sh — Online-Installer: laedt neuestes Release von GitLab
#
# Einzeiler-Installation:
#   curl -fsSL https://gitlab.com/smarthomelily/lily-agent/-/raw/main/bootstrap.sh -o /tmp/bootstrap.sh && bash /tmp/bootstrap.sh
#
# Bestimmte Version:
#   curl -fsSL https://gitlab.com/smarthomelily/lily-agent/-/raw/main/bootstrap.sh -o /tmp/bootstrap.sh && bash /tmp/bootstrap.sh --version <VERSION>

set -euo pipefail

GITLAB_PROJECT="smarthomelily%2Flily-agent"
GITLAB_API_BASE="https://gitlab.com/api/v4/projects/${GITLAB_PROJECT}"

GREEN='\033[0;32m'; RED='\033[0;31m'; YELLOW='\033[0;33m'; NC='\033[0m'
ok()   { echo -e "${GREEN}  ✅ $1${NC}"; }
warn() { echo -e "${YELLOW}  ⚠️  $1${NC}"; }
err()  { echo -e "${RED}  ❌ $1${NC}"; exit 1; }

# ── Argument parsing ────────────────────────────────────────────────────────
TARGET_VERSION=""
while [[ $# -gt 0 ]]; do
  case "$1" in
    --version) [[ -n "${2:-}" ]] || err "Version angeben: --version X.Y.Z"; TARGET_VERSION="$2"; shift 2 ;;
    *)         shift ;;
  esac
done

echo ""
echo -e "${GREEN}════════════════════════════════════════════════════════════${NC}"
echo -e "${GREEN}  🌿 lily-agent Bootstrap (GitLab Release)${NC}"
echo -e "${GREEN}════════════════════════════════════════════════════════════${NC}"
echo ""

WORK=$(mktemp -d)
trap "rm -rf ${WORK}" EXIT

# ── Prerequisites ───────────────────────────────────────────────────────────
command -v curl  >/dev/null 2>&1 || err "curl nicht verfuegbar"
command -v unzip >/dev/null 2>&1 || {
  apk add --quiet unzip 2>/dev/null || err "unzip nicht verfuegbar — apk add unzip"
}
command -v python3 >/dev/null 2>&1 || err "python3 nicht verfuegbar"

# ── 1. Fetch release info ──────────────────────────────────────────────────
echo "  Lade Release-Info von GitLab..."

if [[ -n "$TARGET_VERSION" ]]; then
  RELEASE_URL="${GITLAB_API_BASE}/releases/v${TARGET_VERSION}"
else
  RELEASE_URL="${GITLAB_API_BASE}/releases/permalink/latest"
fi

RELEASE_JSON=$(curl -fsSL --max-time 15 "$RELEASE_URL" 2>/dev/null) || {
  err "GitLab API nicht erreichbar — pruefe Netzwerk"
}

# ── 2. Parse release metadata ──────────────────────────────────────────────
read -r VERSION ZIP_URL SHA_URL < <(echo "$RELEASE_JSON" | python3 -c "
import sys, json
r = json.load(sys.stdin)
version = r.get('tag_name', '').lstrip('v')
links = r.get('assets', {}).get('links', [])
zip_url = sha_url = ''
for l in links:
    name = l.get('name', '')
    url = l.get('direct_asset_url', l.get('url', ''))
    if name.endswith('-DEPLOY.zip') and 'sha256' not in name.lower():
        zip_url = url
    elif 'sha256' in name.lower() or name.endswith('.sha256'):
        sha_url = url
print(version, zip_url, sha_url)
" 2>/dev/null) || err "Release-Daten nicht lesbar"

if [[ -z "$VERSION" || -z "$ZIP_URL" ]]; then
  err "Release unvollstaendig — kein ZIP-Download gefunden"
fi

ok "Release: v${VERSION}"

# ── 3. Download DEPLOY ZIP ─────────────────────────────────────────────────
ZIP_FILE="lily-agent-latest.zip"
SHA_FILE="lily-agent-latest.sha256"
echo "  Lade ${ZIP_FILE}..."
curl -fsSL --max-time 120 -o "${WORK}/${ZIP_FILE}" "$ZIP_URL" || {
  err "ZIP-Download fehlgeschlagen"
}
ok "ZIP geladen ($(du -h "${WORK}/${ZIP_FILE}" | cut -f1))"

# ── 4. SHA256 verification (P-08 fail-closed) ─────────────────────────────
if [[ -n "$SHA_URL" ]]; then
  echo "  Verifiziere SHA256..."
  curl -fsSL --max-time 15 -o "${WORK}/${SHA_FILE}" "$SHA_URL" \
    || err "SHA256-Datei nicht ladbar (P-08 fail-closed) — Abbruch"
fi

cd "${WORK}"
[[ -f "${SHA_FILE}" ]] || err "SHA256-Datei fehlt — Installation abgebrochen (P-08)"

# SHA-Datei referenziert einen Dateinamen — sicherstellen dass er passt
_EXPECTED_ZIP="$(awk 'NF>=2{print $2; exit}' "${SHA_FILE}" | sed 's#^\*##')"
[[ -n "${_EXPECTED_ZIP}" ]] || err "SHA256-Datei unlesbar — kein Dateiname gefunden (P-08)"
if [[ "${_EXPECTED_ZIP}" != "${ZIP_FILE}" ]]; then
  mv "${ZIP_FILE}" "${_EXPECTED_ZIP}"
  ZIP_FILE="${_EXPECTED_ZIP}"
fi

if sha256sum -c "${SHA_FILE}" >/dev/null 2>&1; then
  ok "SHA256 verifiziert"
else
  err "SHA256-Pruefung fehlgeschlagen — ZIP kompromittiert oder unvollstaendig (P-08)"
fi

# ── 5. Unzip in frisches Staging-Verzeichnis ───────────────────────────────
echo "  Entpacke..."
EXTRACT_DIR="${WORK}/extract"
mkdir -p "${EXTRACT_DIR}"
unzip -q "${ZIP_FILE}" -d "${EXTRACT_DIR}" || err "Entpacken fehlgeschlagen"

INSTALL_PATH=$(find "${EXTRACT_DIR}" -maxdepth 3 -name "install.sh" 2>/dev/null | head -1)
[[ -z "$INSTALL_PATH" ]] && err "install.sh nicht im Archiv gefunden"
INSTALL_DIR=$(dirname "$INSTALL_PATH")

[[ -f "${INSTALL_DIR}/install.sh" ]] || err "install.sh fehlt in ${INSTALL_DIR}"
ok "Bereit: ${INSTALL_DIR}"

# ── 6. Install ──────────────────────────────────────────────────────────────
echo ""
echo "  Starte Installation..."
echo ""
cd "$INSTALL_DIR"
bash install.sh
