#!/bin/bash
# install.sh — lily-agent Installer (lokal, Netzwerk nur fuer fehlende Dependencies)
#
# Voraussetzung: alle Dateien liegen im aktuellen Verzeichnis.
# Online-Einstieg: bootstrap.sh lädt ZIP, entpackt, ruft install.sh auf.
# Offline: unzip lily-agent-latest.zip && bash install.sh

set -euo pipefail

STATE_DIR="/config/.lily-agent"

# ── Logging: alles in Logdatei + Terminal ────────────────────────────────────
_LOG_DIR="/config/logs/lily-agent"
mkdir -p "$_LOG_DIR"
_LOG_FILE="${_LOG_DIR}/install_$(date '+%Y%m%d_%H%M%S').log"
exec > >(tee -a "$_LOG_FILE") 2>&1
echo "[$(date '+%Y-%m-%d %H:%M:%S')] install.sh gestartet (Log: $_LOG_FILE)"

GREEN='\033[0;32m'; RED='\033[0;31m'; YELLOW='\033[1;33m'; BOLD='\033[1m'; NC='\033[0m'
_VERBOSE=0
[[ "${1:-}" == "--verbose" || "${1:-}" == "-v" ]] && _VERBOSE=1

ts()  { echo -e "${BOLD}$1${NC}"; }
ok()  {
  local _msg="${GREEN}  ✅ $1${NC}"
  if [[ $_VERBOSE -eq 1 ]]; then
    echo -e "$_msg"
  else
    echo -e "$_msg" >> "$_LOG_FILE"
  fi
}
ok_s() { echo -e "${GREEN}  ✅ $1${NC}"; }
err() { echo -e "${RED}  ❌ $1${NC}"; exit 1; }
wrn() { echo -e "${YELLOW}  ⚠️  $1${NC}"; }

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

# ── Schutz: nicht direkt aus /config/ ausführen ─────────────────────────────
# ZIP-Extraktion nach /config/ hinterlässt Dutzende Source-Dateien.
# install.sh muss aus einem temporären Verzeichnis laufen.
if [[ "$SCRIPT_DIR" == "/config" || "$SCRIPT_DIR" == "/homeassistant" ]]; then
  echo ""
  echo -e "${RED}  ❌ install.sh darf nicht direkt aus /config/ ausgeführt werden!${NC}"
  echo ""
  echo "  Das ZIP wurde nach /config/ entpackt — das hinterlässt Dutzende"
  echo "  Source-Dateien in deinem HA-Verzeichnis."
  echo ""
  echo "  Richtig:"
  echo "    mkdir -p /tmp/lily-install && cd /tmp/lily-install"
  echo "    unzip -o /path/to/lily-agent-v*.zip"
  echo "    bash install.sh"
  echo ""
  exit 1
fi

[[ -s VERSION ]] || err "VERSION fehlt oder leer — Paket defekt (P-06)"
VERSION=$(<VERSION)
_PREV_VERSION=$(cat "${STATE_DIR}/installed_version" 2>/dev/null) || _PREV_VERSION=""

# ── Module list (single source of truth) ─────────────────────────────────────
COMMANDS=(setup cleanup inventory validate can-edit query refcheck ccu ccu_migrate health learn update migrate audit review impact scan energy-check token syntax-upgrade sensor-lookup kennen yaml-write hacs-audit diagnose dashboard battery update-check heating)
LIBS=(core fsm error describe)
FSM_CMDS=(common scan validate scaffold smoke-test review kb audit area-model)
CLEANUP_CMDS=(common scan registry db yaml subsystems all apply trash)
MEMORY_CMDS=(learn search export import status delete)
HMIP_CMDS=(doctor buttons rf-health heating card)

echo ""
echo -e "${GREEN}════════════════════════════════════════════════════════════${NC}"
echo -e "${GREEN}  🌿 lily-agent Install v${VERSION}${NC}"
echo -e "${GREEN}════════════════════════════════════════════════════════════${NC}"
echo ""

# ── 1. Voraussetzungen ───────────────────────────────────────────────────────

ts "── Voraussetzungen"
[[ -d /config ]] || err "/config nicht gefunden — HAOS?"
command -v python3 >/dev/null || err "python3 nicht verfügbar"
[[ -f "lily-agent" ]] || err "lily-agent nicht im Verzeichnis — falsches Arbeitsverzeichnis?"
[[ -f "SHA256SUMS" ]] || err "SHA256SUMS fehlt — Paketintegrität nicht prüfbar (P-08)"
ok_s "Voraussetzungen"

# ── 2. SHA256 Verifikation (P-08 — fail-closed) ─────────────────────────────

ts "── Integritätsprüfung"
if sha256sum -c SHA256SUMS >/dev/null 2>&1; then
  ok_s "Alle Hashes verifiziert"
else
  sha256sum -c SHA256SUMS 2>&1 | sed -n '/: OK$/!p' | head -10 || true
  err "SHA256 MISMATCH — Installation abgebrochen"
fi

# ── 3. Dependencies ──────────────────────────────────────────────────────────

ts "── Abhängigkeiten"
if ! echo "test" | grep -qP '.' 2>/dev/null; then
  apk add --quiet grep 2>/dev/null || err "grep (PCRE) nicht installierbar — validate/fsm nicht funktional. apk add grep manuell ausfuehren."
  echo "test" | grep -qP '.' 2>/dev/null || err "grep (PCRE) nach Installation nicht verfuegbar — Abbruch (P-01)"
  ok_s "grep (PCRE) installiert"
else
  ok_s "grep (PCRE) vorhanden"
fi
# pip preflight — hard prerequisite for Python package installs (F-106)
if ! command -v pip >/dev/null 2>&1 && ! python3 -m pip --version >/dev/null 2>&1; then
  err "pip nicht verfuegbar — Python-Abhaengigkeiten (PyYAML, ruamel.yaml) koennen nicht installiert werden. Bitte pip installieren: apk add py3-pip (Alpine) oder apt install python3-pip (Debian)"
fi
# Python-Dependencies: install + cache in /data/ for offline reinstall
_PIP_CACHE="/data/pip-cache"
mkdir -p "$_PIP_CACHE" 2>/dev/null || true
_pip_install() {
  # Try cached first (offline), then network
  python3 -m pip install "$1" --break-system-packages --quiet \
    --cache-dir "$_PIP_CACHE" 2>/dev/null || \
  python3 -m pip install "$1" --break-system-packages --quiet 2>/dev/null
}
# PyYAML — mandatory for validate/fsm
if ! python3 -c "import yaml" 2>/dev/null; then
  echo -n "  Installiere PyYAML..."
  _pip_install 'pyyaml>=6.0,<7.0' || err "PyYAML nicht installierbar"
  python3 -c "import yaml" 2>/dev/null || err "PyYAML nicht importierbar"
  echo ""; ok_s "PyYAML installiert"
else
  ok_s "PyYAML vorhanden"
fi
# ruamel.yaml — mandatory for lia yaml-write set/merge
if ! python3 -c "import ruamel.yaml" 2>/dev/null; then
  echo -n "  Installiere ruamel.yaml..."
  _pip_install 'ruamel.yaml>=0.18,<1.0' || err "ruamel.yaml nicht installierbar"
  python3 -c "import ruamel.yaml" 2>/dev/null || err "ruamel.yaml nicht importierbar"
  echo ""; ok_s "ruamel.yaml installiert"
else
  ok_s "ruamel.yaml vorhanden"
fi

# ── 4. Binary + Module installieren (loop-based) ─────────────────────────────

ts "── Installiere nach /usr/local/bin"

cp lily-agent /usr/local/bin/lily-agent && chmod +x /usr/local/bin/lily-agent

# Prune sub-command dirs before copy — removes stale files from older releases
rm -f /usr/local/bin/lily-agent.d/commands/fsm/*.sh 2>/dev/null || true
rm -f /usr/local/bin/lily-agent.d/commands/cleanup/*.sh 2>/dev/null || true

mkdir -p /usr/local/bin/lily-agent.d/lib \
         /usr/local/bin/lily-agent.d/commands \
         /usr/local/bin/lily-agent.d/commands/fsm \
         /usr/local/bin/lily-agent.d/commands/cleanup \
         /usr/local/bin/lily-agent.d/commands/memory \
         /usr/local/bin/lily-agent.d/commands/hmip \
         /usr/local/bin/lily-agent.d/templates/fsm \
         /usr/local/bin/lily-agent.d/templates/l0 \
         /usr/local/bin/lily-agent.d/templates/heating \
         /usr/local/bin/lily-agent.d/templates/cover \
         /usr/local/bin/lily-agent.d/templates/ventilation \
         /usr/local/bin/lily-agent.d/templates/helpers

for lib in "${LIBS[@]}"; do
  cp "lib/${lib}.sh" /usr/local/bin/lily-agent.d/lib/
done
for cmd in "${COMMANDS[@]}"; do
  [[ -f "commands/${cmd}.sh" ]] && cp "commands/${cmd}.sh" /usr/local/bin/lily-agent.d/commands/
done
for sub in "${FSM_CMDS[@]}"; do
  [[ -f "commands/fsm/${sub}.sh" ]] && cp "commands/fsm/${sub}.sh" /usr/local/bin/lily-agent.d/commands/fsm/
done
for sub in "${CLEANUP_CMDS[@]}"; do
  [[ -f "commands/cleanup/${sub}.sh" ]] && cp "commands/cleanup/${sub}.sh" /usr/local/bin/lily-agent.d/commands/cleanup/
done
for sub in "${MEMORY_CMDS[@]}"; do
  [[ -f "commands/memory/${sub}.sh" ]] && cp "commands/memory/${sub}.sh" /usr/local/bin/lily-agent.d/commands/memory/
done
for sub in "${HMIP_CMDS[@]}"; do
  [[ -f "commands/hmip/${sub}.sh" ]] && cp "commands/hmip/${sub}.sh" /usr/local/bin/lily-agent.d/commands/hmip/
done

# Prune tool dirs before copy — removes stale lia-*.py from older releases
rm -f /usr/local/bin/lily-agent.d/tools/*.py 2>/dev/null || true
rm -f /usr/local/bin/lily-agent.d/tools/cleanup/*.py 2>/dev/null || true
rm -f /usr/local/bin/lily-agent.d/tools/migration/*.py 2>/dev/null || true
# Tools → verified path
mkdir -p /usr/local/bin/lily-agent.d/tools/cleanup          /usr/local/bin/lily-agent.d/tools/migration          /usr/local/bin/lily-agent.d/tools/data
for f in tools/*.py; do [[ -f "$f" ]] && cp "$f" /usr/local/bin/lily-agent.d/tools/; done
for f in tools/cleanup/*.py; do [[ -f "$f" ]] && cp "$f" /usr/local/bin/lily-agent.d/tools/cleanup/; done
for f in tools/migration/*.py; do [[ -f "$f" ]] && cp "$f" /usr/local/bin/lily-agent.d/tools/migration/; done
for f in tools/data/*.json; do [[ -f "$f" ]] && cp "$f" /usr/local/bin/lily-agent.d/tools/data/; done
[[ -f tools/lia-button-onboard.sh ]] && cp tools/lia-button-onboard.sh /usr/local/bin/lily-agent.d/tools/ && chmod +x /usr/local/bin/lily-agent.d/tools/lia-button-onboard.sh
[[ -f tools/lia-statusline.sh ]] && cp tools/lia-statusline.sh /usr/local/bin/lily-agent.d/tools/ && chmod +x /usr/local/bin/lily-agent.d/tools/lia-statusline.sh
[[ -f tools/lia-notify.sh ]] && cp tools/lia-notify.sh /usr/local/bin/lily-agent.d/tools/ && chmod +x /usr/local/bin/lily-agent.d/tools/lia-notify.sh

# Frontend Assets → /config/www/lily-agent/ + STATE_DIR (P-09 mirror)
if [[ -d frontend ]]; then
  mkdir -p /config/www/lily-agent            /usr/local/bin/lily-agent.d/frontend            "${STATE_DIR}/frontend"
  for f in frontend/*.js; do
    [[ -f "$f" ]] || continue
    bname="$(basename "$f")"
    cp "$f" "/config/www/lily-agent/${bname}"
    cp "$f" "/usr/local/bin/lily-agent.d/frontend/${bname}"
    cp "$f" "${STATE_DIR}/frontend/${bname}"
    ok "Frontend ${bname} → /config/www/lily-agent/"
  done
fi

# Custom Components → STATE_DIR (aktivierung via 'lia ccu setup')
if [[ -d custom_components/ccu_migration ]]; then
  rm -rf "${STATE_DIR}/custom_components/ccu_migration"
  mkdir -p "${STATE_DIR}/custom_components"
  cp -r custom_components/ccu_migration "${STATE_DIR}/custom_components/"
  ok "custom_components/ccu_migration → ${STATE_DIR}/custom_components/ (staged)"
fi

ok_s "Binary + Module + Tools"

# ── 5. Kontext-Dateien ───────────────────────────────────────────────────────

ts "── Kontext-Dateien"
# CLAUDE.md: first-install writes release version; updates warn on drift (F-003)
if [[ -f "CLAUDE.md" ]]; then
  if [[ ! -f /config/CLAUDE.md ]]; then
    cp "CLAUDE.md" "/config/CLAUDE.md"
    ok "CLAUDE.md → /config (Erstinstall)"
  else
    _rel_hash=$(sha256sum "CLAUDE.md" 2>/dev/null | cut -d' ' -f1)
    _live_hash=$(sha256sum /config/CLAUDE.md 2>/dev/null | cut -d' ' -f1)
    if [[ "$_rel_hash" != "$_live_hash" ]]; then
      cp /config/CLAUDE.md "/config/CLAUDE.md.backup.$(date +%s)" 2>/dev/null || true
      cp "CLAUDE.md" "/config/CLAUDE.md"
      wrn "CLAUDE.md aktualisiert (alte Version als .backup gesichert)"
    else
      ok "CLAUDE.md aktuell"
    fi
  fi
fi

# Normative Docs → verified path
DOCS_DIR="/usr/local/bin/lily-agent.d/docs"
mkdir -p "$DOCS_DIR"
for f in SMARTHOMELILY_FRAMEWORK.md LIA_FSM_PLAYBOOK.md \
         FSM-Engineering-Standard-HA-OS-LLM-KB.md \
         CCU_MIGRATION.md LIA_CLEANUP_PLAYBOOK.md \
         CCU_MIGRATION_WORKFLOW.md CCU_MIGRATION_TEMPLATE.md; do
  [[ -f "$f" ]] && cp "$f" "${DOCS_DIR}/${f}" && ok "$f → docs/"
done
# Domain reference docs (docs/ subdirectory in release)
_doc_count=0
for f in docs/*.md docs/*.json; do
  [[ -f "$f" ]] || continue
  cp "$f" "${DOCS_DIR}/$(basename "$f")" && _doc_count=$((_doc_count+1))
done
ok_s "${_doc_count} Referenz-Docs → docs/"

# system-info.md → /config (LIA-editierbar, kein Instruktionsdokument)
[[ ! -f /config/system-info.md ]] && [[ -f system-info.md ]] && cp system-info.md /config/system-info.md && ok "system-info.md (Template)"

# ── 6. Policy + Claude Code Persistenz ───────────────────────────────────────

ts "── Policy + Claude Code Persistenz"

# Shared function from core.sh (source it for install context)
source lib/core.sh
_ensure_symlink || { wrn "Symlink-Setup fehlgeschlagen — fahre fort"; }

# settings.json: install or upgrade based on _settings_version
# Permissions muessen aktuell bleiben — sonst fragt LIA bei jedem Tool nach
_installed_sv=""
_new_sv=""
if [[ -f "${STATE_DIR}/.claude-global/settings.json" ]]; then
  _installed_sv=$(python3 -c "import json; print(json.load(open('${STATE_DIR}/.claude-global/settings.json')).get('_settings_version',''))" 2>/dev/null) || _installed_sv=""
fi
_new_sv=$(python3 -c "import json; print(json.load(open('settings.json.default')).get('_settings_version',''))" 2>/dev/null) || _new_sv=""

# Fallback: wenn python3 fehlschlaegt, immer ueberschreiben (sicher > fragen)
if [[ -z "$_new_sv" ]]; then
  wrn "settings_version nicht lesbar — erzwinge Update"
  _new_sv="forced"
  _installed_sv=""
fi

if [[ ! -f "${STATE_DIR}/.claude-global/settings.json" ]]; then
  cp settings.json.default "${STATE_DIR}/.claude-global/settings.json"
  sed -i "s/__VERSION__/${VERSION}/g" "${STATE_DIR}/.claude-global/settings.json"
  ok_s "settings.json installiert (v${VERSION}) — Erstinstall"
elif [[ -n "$_new_sv" && "$_installed_sv" != "$_new_sv" ]]; then
  cp settings.json.default "${STATE_DIR}/.claude-global/settings.json"
  sed -i "s/__VERSION__/${VERSION}/g" "${STATE_DIR}/.claude-global/settings.json"
  ok_s "settings.json aktualisiert (${_installed_sv:-none} → ${_new_sv})"
else
  ok_s "settings.json aktuell (${_installed_sv})"
fi
ok_s "/root/.claude → ${STATE_DIR}/.claude-global (persistent)"
# settings.local.json: system-spezifisch — NIE aus ZIP deployen (P-06 Fix)
# Bei Erstinstall: Template aus settings.local.json.template erstellen
if [[ ! -f /config/.claude/settings.local.json ]]; then
  mkdir -p /config/.claude
  if [[ -f settings.local.json.template ]]; then
    cp settings.local.json.template /config/.claude/settings.local.json
    ok "settings.local.json erstellt aus Template (Erstinstall)"
  else
    ok "settings.local.json: Erstinstall → 'lia setup' ausfuehren"
  fi
else
  ok "settings.local.json beibehalten (lokale Overrides erhalten)"
fi

# ── 7. FSM-Templates ─────────────────────────────────────────────────────────
# Release-owned templates → lily-agent.d (read-only reference for scaffold)
# /config/templates/fsm/ = operator space — seed-only, never overwrite

ts "── Templates"
_tpl_new=0; _tpl_kept=0

_install_templates() {
  local _src="$1" _cat="$2"
  [[ -d "$_src" ]] || return 0
  mkdir -p "/usr/local/bin/lily-agent.d/templates/${_cat}" \
           "${STATE_DIR}/templates/${_cat}" \
           "/config/templates/${_cat}"
  # Rekursiv: alle *.yaml und *.md in allen Unterordnern
  while IFS= read -r tpl; do
    [[ -f "$tpl" ]] || continue
    local rel_path="${tpl#$_src/}"
    local rel_dir; rel_dir="$(dirname "$rel_path")"
    local bname; bname="$(basename "$tpl")"
    # Unterverzeichnisse anlegen
    if [[ "$rel_dir" != "." ]]; then
      mkdir -p "/usr/local/bin/lily-agent.d/templates/${_cat}/${rel_dir}" \
               "${STATE_DIR}/templates/${_cat}/${rel_dir}" \
               "/config/templates/${_cat}/${rel_dir}"
    fi
    cp "$tpl" "/usr/local/bin/lily-agent.d/templates/${_cat}/${rel_path}"
    cp "$tpl" "${STATE_DIR}/templates/${_cat}/${rel_path}"
    if [[ ! -f "/config/templates/${_cat}/${rel_path}" ]]; then
      cp "$tpl" "/config/templates/${_cat}/${rel_path}"
      _tpl_new=$((_tpl_new+1))
    else
      _tpl_kept=$((_tpl_kept+1))
    fi
  done < <(find "$_src" -type f \( -name "*.yaml" -o -name "*.md" \) 2>/dev/null)
}

_install_templates "templates/fsm" "fsm"
_install_templates "templates/fsm-standard" "fsm-standard"
_install_templates "templates/heating" "heating"
_install_templates "templates/heating/schedule" "heating/schedule"
_install_templates "templates/heating-card" "heating-card"
_install_templates "templates/cover" "cover"
_install_templates "templates/ventilation" "ventilation"
_install_templates "templates/helpers" "helpers"
_install_templates "templates/helper" "helper"
_install_templates "templates/l0" "l0"
_install_templates "templates/appliance" "appliance"
_install_templates "templates/battery" "battery"
_install_templates "templates/calendar" "calendar"
_install_templates "templates/climate" "climate"
_install_templates "templates/energy" "energy"
_install_templates "templates/health" "health"
_install_templates "templates/lighting" "lighting"
_install_templates "templates/logic" "logic"
_install_templates "templates/media" "media"
_install_templates "templates/notification" "notification"
_install_templates "templates/presence" "presence"
_install_templates "templates/remote" "remote"
_install_templates "templates/security" "security"
_install_templates "templates/system" "system"

if [[ $_tpl_new -gt 0 ]]; then
  ok_s "${_tpl_new} neue Templates installiert, ${_tpl_kept} beibehalten (Operator-Versionen)"
else
  ok_s "${_tpl_kept} Templates beibehalten (Operator-Versionen)"
fi

# ── 8. Persistenz (STATE_DIR) — loop-based ───────────────────────────────────

ts "── Persistenz nach ${STATE_DIR}"
# Prune STATE_DIR sub-dirs — removes stale files from older releases
rm -f "${STATE_DIR}/commands/fsm/"*.sh 2>/dev/null || true
rm -f "${STATE_DIR}/commands/cleanup/"*.sh 2>/dev/null || true
rm -f "${STATE_DIR}/commands/memory/"*.sh 2>/dev/null || true

mkdir -p "${STATE_DIR}/lib" \
         "${STATE_DIR}/commands" \
         "${STATE_DIR}/commands/fsm" \
         "${STATE_DIR}/commands/cleanup" \
         "${STATE_DIR}/commands/memory" \
         "${STATE_DIR}/commands/hmip" \
         "${STATE_DIR}/docs" \
         "${STATE_DIR}/pre-change" \
         "${STATE_DIR}/tests" \
         "${STATE_DIR}/memory" \
         "${STATE_DIR}/memory/sync" \
         "${STATE_DIR}/memory/export" \
         "${STATE_DIR}/frontend"

# memory/ Fundament
for _mf in learnings.jsonl confidence.json; do
  [[ -f "${STATE_DIR}/memory/${_mf}" ]] || touch "${STATE_DIR}/memory/${_mf}"
done
for _mf in last_push.txt last_pull.txt; do
  [[ -f "${STATE_DIR}/memory/sync/${_mf}" ]] || touch "${STATE_DIR}/memory/sync/${_mf}"
done

cp lily-agent "${STATE_DIR}/lily-agent"
for lib in "${LIBS[@]}"; do
  cp "lib/${lib}.sh" "${STATE_DIR}/lib/"
done
for cmd in "${COMMANDS[@]}"; do
  [[ -f "commands/${cmd}.sh" ]] && cp "commands/${cmd}.sh" "${STATE_DIR}/commands/"
done
for sub in "${FSM_CMDS[@]}"; do
  [[ -f "commands/fsm/${sub}.sh" ]] && cp "commands/fsm/${sub}.sh" "${STATE_DIR}/commands/fsm/"
done
for sub in "${CLEANUP_CMDS[@]}"; do
  [[ -f "commands/cleanup/${sub}.sh" ]] && cp "commands/cleanup/${sub}.sh" "${STATE_DIR}/commands/cleanup/"
done
for sub in "${MEMORY_CMDS[@]}"; do
  [[ -f "commands/memory/${sub}.sh" ]] && cp "commands/memory/${sub}.sh" "${STATE_DIR}/commands/memory/"
done
for sub in "${HMIP_CMDS[@]}"; do
  [[ -f "commands/hmip/${sub}.sh" ]] && cp "commands/hmip/${sub}.sh" "${STATE_DIR}/commands/hmip/"
done
# Mirror effective live CLAUDE.md to STATE_DIR — drift visible via: diff ${STATE_DIR}/CLAUDE.md ${STATE_DIR}/CLAUDE.md.release 2>/dev/null
cp /config/CLAUDE.md "${STATE_DIR}/CLAUDE.md"
[[ -f "CLAUDE.md" ]] && cp "CLAUDE.md" "${STATE_DIR}/CLAUDE.md.release"
cp settings.json.default "${STATE_DIR}/settings.json.default"
# settings.local.json: system-spezifisch — wird NICHT aus ZIP kopiert
[[ -f bootstrap.sh ]] && cp bootstrap.sh "${STATE_DIR}/bootstrap.sh"
[[ -f update.sh ]] && cp update.sh "${STATE_DIR}/update.sh" && chmod +x "${STATE_DIR}/update.sh"
cp reinstall.sh "${STATE_DIR}/reinstall.sh" && chmod +x "${STATE_DIR}/reinstall.sh"
cp chronicler.sh "${STATE_DIR}/chronicler.sh" && chmod +x "${STATE_DIR}/chronicler.sh"
cp lia-start.sh "${STATE_DIR}/lia-start.sh" && chmod +x "${STATE_DIR}/lia-start.sh"
[[ -f settings.readonly.json.template ]] && cp settings.readonly.json.template "${STATE_DIR}/settings.readonly.json.template"
[[ -f settings.local.json.template ]] && cp settings.local.json.template "${STATE_DIR}/settings.local.json.template"

# Docs
for f in SMARTHOMELILY_FRAMEWORK.md LIA_FSM_PLAYBOOK.md \
         FSM-Engineering-Standard-HA-OS-LLM-KB.md \
         LIA_CLEANUP_PLAYBOOK.md CCU_MIGRATION.md CCU_MIGRATION_WORKFLOW.md CCU_MIGRATION_TEMPLATE.md; do
  [[ -f "$f" ]] && cp "$f" "${STATE_DIR}/docs/"
done
for f in docs/*.md docs/*.json; do
  [[ -f "$f" ]] && cp "$f" "${STATE_DIR}/docs/"
done

# Tools
if [[ -d tools ]]; then
  rm -f "${STATE_DIR}/tools/"*.py 2>/dev/null || true
  rm -f "${STATE_DIR}/tools/cleanup/"*.py 2>/dev/null || true
  rm -f "${STATE_DIR}/tools/migration/"*.py 2>/dev/null || true
  mkdir -p "${STATE_DIR}/tools/cleanup" "${STATE_DIR}/tools/migration" "${STATE_DIR}/tools/data"
  for f in tools/*.py; do [[ -f "$f" ]] && cp "$f" "${STATE_DIR}/tools/"; done
  for f in tools/cleanup/*.py; do [[ -f "$f" ]] && cp "$f" "${STATE_DIR}/tools/cleanup/"; done
  for f in tools/migration/*.py; do [[ -f "$f" ]] && cp "$f" "${STATE_DIR}/tools/migration/"; done
  for f in tools/data/*.json; do [[ -f "$f" ]] && cp "$f" "${STATE_DIR}/tools/data/"; done
  [[ -f tools/lia-button-onboard.sh ]] && cp tools/lia-button-onboard.sh "${STATE_DIR}/tools/" && chmod +x "${STATE_DIR}/tools/lia-button-onboard.sh"
  [[ -f tools/lia-statusline.sh ]] && cp tools/lia-statusline.sh "${STATE_DIR}/tools/" && chmod +x "${STATE_DIR}/tools/lia-statusline.sh"
  [[ -f tools/lia-notify.sh ]] && cp tools/lia-notify.sh "${STATE_DIR}/tools/" && chmod +x "${STATE_DIR}/tools/lia-notify.sh"
fi

# Frontend
if [[ -d frontend ]]; then
  rm -f "${STATE_DIR}/frontend/"*.js 2>/dev/null || true
  mkdir -p "${STATE_DIR}/frontend" /config/www/lily-agent
  for f in frontend/*.js; do
    [[ -f "$f" ]] || continue
    cp "$f" "${STATE_DIR}/frontend/"
    cp "$f" /config/www/lily-agent/
  done
fi

echo "${VERSION}" > "${STATE_DIR}/installed_version"
cp VERSION "${STATE_DIR}/VERSION"
cp VERSION /usr/local/bin/lily-agent.d/VERSION

ok_s "Persistenz"

# ── STATE_DIR Integrity Manifest ─────────────────────────────────────────────
# Generate SHA256 manifest for all restore-relevant files in STATE_DIR
# reinstall.sh verifies against this before restoring (F-001 Trust Anchor)
ts "── STATE_DIR Manifest"
(cd "${STATE_DIR}" && find . -type f ! -name 'manifest.sha256' ! -name 'system-snapshot.json' \
  ! -name 'lily-notify.conf' ! -name 'installed_version' ! -name 'active-session.json' \
  ! -path './cleanup-trash/*' ! -path './pre-change/*' ! -path './logs/*' \
  ! -path './.claude-global/conversations/*' ! -path './.claude-global/todos/*' \
  ! -path './.claude-global/statsig/*' ! -path './.claude-global/projects/*' \
  ! -path './.update-check*' \
  | sort | xargs sha256sum > manifest.sha256)
ok "manifest.sha256 ($(wc -l < "${STATE_DIR}/manifest.sha256") Einträge)"

# ── 9. Shell-Alias + Session-Hook (shared function) ─────────────────────────

ts "── Alias + Session-Hook"
_install_alias
ok_s "Alias + Session-Telegram"

# ── 10. HA-Package (legacy cleanup) ──────────────────────────────────────────

ts "── HA-Package"
mkdir -p /config/packages
if [[ -f /config/packages/lily_agent.yaml ]]; then
  wrn "lily_agent.yaml gefunden — enthält nicht-funktionalen shell_command (löschen empfohlen)"
else
  ok "Kein veraltetes lily_agent.yaml (korrekt)"
fi

# ── 11. Telegram-Setup ──────────────────────────────────────────────────────

echo ""
if [[ ! -f "${STATE_DIR}/lily-notify.conf" ]] || \
   ! grep -q "^TELEGRAM_BOT_TOKEN=" "${STATE_DIR}/lily-notify.conf" 2>/dev/null; then
  # Ensure LIA_LANG default exists (de) even before setup is run
  if [[ ! -f "${STATE_DIR}/lily-notify.conf" ]]; then
    { echo "TELEGRAM_BOT_TOKEN="; echo "TELEGRAM_CHAT_ID="; echo "SYSTEM_NAME=haos"; echo "LIA_LANG=de"; } > "${STATE_DIR}/lily-notify.conf"
    chmod 600 "${STATE_DIR}/lily-notify.conf"
  elif ! grep -q "^LIA_LANG=" "${STATE_DIR}/lily-notify.conf" 2>/dev/null; then
    echo "LIA_LANG=de" >> "${STATE_DIR}/lily-notify.conf"
  fi
  echo -e "${YELLOW}  Telegram noch nicht konfiguriert.${NC}"
  if [[ -t 0 ]]; then
    read -rp "  Jetzt lily-agent setup starten? [J/n]: " _DO_SETUP
  else
    _DO_SETUP="n"
  fi
  if [[ "${_DO_SETUP,,}" != "n" ]]; then
    echo ""
    /usr/local/bin/lily-agent setup || wrn "Setup fehlgeschlagen — später: lily-agent setup"
    # Setup done — clear first_run sentinel to prevent duplicate onboarding
    rm -f "${STATE_DIR}/first_run.pending"
  fi
else
  # Conf exists — migrate: add LIA_LANG=de if missing (existing installs)
  if ! grep -q "^LIA_LANG=" "${STATE_DIR}/lily-notify.conf" 2>/dev/null; then
    echo "LIA_LANG=de" >> "${STATE_DIR}/lily-notify.conf"
    ok "LIA_LANG=de (Standard) in Konfiguration eingetragen"
  fi
fi

# ── 12. Chronicler (erster Snapshot) ─────────────────────────────────────────

ts "── Chronicler"
if [[ -n "${SUPERVISOR_TOKEN:-}" ]]; then
  if bash "${STATE_DIR}/chronicler.sh" 2>/dev/null && [[ -f "${STATE_DIR}/system-snapshot.json" ]]; then
    ok "system-snapshot.json"
  else
    wrn "Chronicler fehlgeschlagen — manuell: bash /config/.lily-agent/chronicler.sh"
  fi
else
  wrn "SUPERVISOR_TOKEN nicht gesetzt (SSH ohne API-Zugang?) — Chronicler uebersprungen"
fi

# ── Self-Validation (P-11 — loop-based) ──────────────────────────────────────

ts "── Validation"
_FAIL=0
_PASS=0

_check() {
  local _path="$1"
  local _label="${2:-${_path##*/usr/local/bin/lily-agent.d/}}"
  if [[ -f "$_path" ]] || [[ -d "$_path" ]]; then
    _PASS=$((_PASS+1))
    ok "$_label"
  else
    wrn "${_label} fehlt"
    _FAIL=$((_FAIL+1))
  fi
}

# Essential files
for _f in /usr/local/bin/lily-agent /config/CLAUDE.md /root/.claude/settings.json \
          "${STATE_DIR}/reinstall.sh" "${STATE_DIR}/chronicler.sh"; do
  _check "$_f"
done

# Libs + Commands (silent count, errors shown)
for lib in "${LIBS[@]}"; do _check "/usr/local/bin/lily-agent.d/lib/${lib}.sh"; done
for cmd in "${COMMANDS[@]}"; do _check "/usr/local/bin/lily-agent.d/commands/${cmd}.sh"; done
for sub in "${FSM_CMDS[@]}"; do _check "/usr/local/bin/lily-agent.d/commands/fsm/${sub}.sh"; done
for sub in "${CLEANUP_CMDS[@]}"; do _check "/usr/local/bin/lily-agent.d/commands/cleanup/${sub}.sh"; done
for sub in "${MEMORY_CMDS[@]}"; do _check "/usr/local/bin/lily-agent.d/commands/memory/${sub}.sh"; done
for sub in "${HMIP_CMDS[@]}"; do _check "/usr/local/bin/lily-agent.d/commands/hmip/${sub}.sh"; done

# Dirs
_check "/usr/local/bin/lily-agent.d/docs"
_check "/usr/local/bin/lily-agent.d/tools"

# Tools
for _t in lia_validate.py lia_policy_check.py lia_entity_check.py lia_refcheck.py lia_registry.py \
          lia_context.py lia_fsm_gather.py lia_fsm_status.py lia_cleanup_gather.py \
          lia_review.py lia_audit.py lia_impact.py lia_room_scan.py lia_common.py \
          lia_token.py lia_energy_check.py lia_syntax_upgrade.py lia_sensor_lookup.py \
          lia_memory.py lia_onboarding.py lia_measure_deadtime.py lia_yaml_write.py \
          lia_dashboard_check.py lia_diagnose.py lia_hacs_audit.py lia_battery.py \
          lia_hmip_card.py lia_hmip_schedule.py lia_template_learn.py lia_doc_check.py \
          lia_learn_util.py lia_health_diff.py \
          lia-button-onboard.sh lia-statusline.sh lia-notify.sh; do
  _check "/usr/local/bin/lily-agent.d/tools/${_t}"
done
for _d in sensor_kb.json capability-map-hmip.json capability-map-shelly.json capability-map-zigbee.json capability-map-esphome.json; do
  _check "/usr/local/bin/lily-agent.d/tools/data/${_d}"
done
for _t in lia_ccu_migration_scan.py lia_regadom_parser.py; do
  _check "/usr/local/bin/lily-agent.d/tools/migration/${_t}"
done
for _t in lia_orphan_detect.py lia_registry_cleanup.py; do
  _check "/usr/local/bin/lily-agent.d/tools/cleanup/${_t}"
done

if [[ $_FAIL -gt 0 ]]; then
  echo ""
  err "Installation unvollständig — ${_FAIL} Fehler (P-11)"
fi
ok_s "${_PASS} Artefakte verifiziert"

# ── First-Run Sentinel (F-006) ────────────────────────────────────────────────
# Set only on fresh install (no previous version) — cleared by lia_onboarding after guided scan
if [[ -z "${_PREV_VERSION:-}" ]]; then
  touch "${STATE_DIR}/first_run.pending"
fi

# ── P-06: Versions-Konsistenz (simplified) ───────────────────────────────────

ts "── Versions-Konsistenz (P-06)"
_check_version
ok_s "Version: ${VERSION}"

# ── Fertig ───────────────────────────────────────────────────────────────────

echo ""
echo -e "${GREEN}════════════════════════════════════════════════════════════${NC}"
echo -e "${GREEN}  ✅ lily-agent v${VERSION} installiert${NC}"
echo -e "${GREEN}════════════════════════════════════════════════════════════${NC}"
echo ""
if [[ -n "$_PREV_VERSION" && "$_PREV_VERSION" != "$VERSION" ]]; then
  echo "  Update v${_PREV_VERSION} → v${VERSION} abgeschlossen."
  echo ""
elif [[ -f "${STATE_DIR}/.setup-complete" ]]; then
  echo "  Nächster Schritt:"
  echo "  Claude Terminal Pro starten → lia eingeben → loslegen"
  echo ""
else
  echo "  Nächste Schritte:"
  echo "  1. lily-agent setup  (Telegram + Systemname — im Add-on-Terminal)"
  echo "  2. Claude Terminal Pro starten → lia eingeben → loslegen"
  echo ""
fi
