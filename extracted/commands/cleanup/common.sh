#!/bin/bash
# commands/cleanup/common.sh — shared cleanup helpers
# Sourced by cmd_cleanup() before any sub-command dispatch.
# Contains: _TRASH_BASE, _CANDIDATES_FILE, _cleanup_help(), all _cs_*() helpers.

# ── Trash / Kandidaten Konstanten ──────────────────────────────────────────────
_TRASH_BASE="${STATE_DIR}/cleanup-trash"
_CANDIDATES_FILE=""   # wird von _cleanup_scan/_cleanup_yaml/etc. gesetzt

# ── Help + shared _cs_*() functions ───────────────────────────────────────────
_cleanup_help() {
  cat <<'EOF'
Verwendung: lia cleanup <subkommando>    (DE: lia wartung)

  Analyse (Read-Only)               DE-Alias
  gather      ALLES in 1 Aufruf      sammlung
  scan        Dateisystem-Scan       scannen
  registry    .storage Zombies       register
  db          Datenbank-Check        daten
  yaml        YAML-Konsistenz        yaml
  subsystems  Z2M, ESPHome, HmIP    systeme
  all         Alle Scans             alles

  Ausfuehren
  apply [--force]                    anwenden
              Kandidaten aus letztem Scan interaktiv in Trash.

  Papierkorb                         DE-Alias
  trash list                         papierkorb
  trash restore <id>                 wiederherstellen <id>
  trash empty <id>                   loeschen <id>
  trash empty --all                  loeschen --all

  Scan-Reports  : /config/logs/lily-agent/cleanup_<typ>_YYYY-MM-DD.txt
  Kandidaten    : /config/logs/lily-agent/cleanup_candidates_YYYYMMDD_HHMMSS.jsonl
  Trash         : /config/.lily-agent/cleanup-trash/<YYYYMMDD_HHMMSS>/

Empfohlener Workflow:
  lia wartung alles
  lia wartung anwenden
  lia wartung papierkorb
  lia wartung wiederherstellen <id>
EOF
}

# ════════════════════════════════════════════════════════════
# GEMEINSAME HILFSFUNKTIONEN
# ════════════════════════════════════════════════════════════

_cs_hr()   { printf '%.0s-' {1..64}; echo; }
_cs_ok()   { echo "  OK  $*"; }
_cs_warn() { echo "  WARN $*"; }
_cs_info() { echo "  INFO $*"; }
_cs_err()  { echo "  ERR  $*" >&2; }

_cs_report_path()     { echo "${LOG_DIR}/cleanup_${1}_$(date '+%Y-%m-%d').txt"; }
_cs_candidates_path() { echo "${LOG_DIR}/cleanup_candidates_$(date '+%Y%m%d_%H%M%S').jsonl"; }

# BusyBox-compatible age helpers (no GNU find -printf needed)
_cs_file_epoch()          { stat -c '%Y' "$1" 2>/dev/null || true; }
_cs_dir_newest_epoch()    { find "$1" -type f -exec stat -c '%Y' {} + 2>/dev/null | sort -rn | head -1; }
_cs_dir_oldest_epoch()    { find "$1" -type f -exec stat -c '%Y' {} + 2>/dev/null | sort -n  | head -1; }
_cs_epoch_to_days()       { local E="${1:-}"; [[ -z "$E" ]] && echo 0 && return; awk -v ts="$E" 'BEGIN{print int((systime()-ts)/86400)}'; }
_cs_epoch_to_date()       { local E="${1:-}"; [[ -z "$E" ]] && echo "?" && return; awk -v ts="$E" 'BEGIN{print strftime("%Y-%m-%d",ts)}'; }
_cs_dir_age_days()        { _cs_epoch_to_days "$(_cs_dir_newest_epoch "$1")"; }
_cs_file_age_days()       { _cs_epoch_to_days "$(_cs_file_epoch "$1")"; }

_cs_header() {
  echo "================================================================"
  printf "  %s -- %s\n" "$1" "$(date '+%Y-%m-%d %H:%M')"
  echo "================================================================"
  echo ""
}

_cs_footer() {
  local DEL=$1 WARN=$2 REPORT=$3
  local CFILE="${_CANDIDATES_FILE:---}"
  echo "----------------------------------------------------------------"
  printf "  Loeschkandidaten  : %d\n"  "$DEL"
  printf "  Zu pruefen        : %d\n"  "$WARN"
  printf "  Report            : %s\n"  "$REPORT"
  if [[ "$CFILE" != "--" && "$DEL" -gt 0 ]]; then
    printf "  Kandidaten-JSONL  : %s\n"  "$CFILE"
    echo "  Weiter mit: lia cleanup apply"
  fi
  echo "  LIA loescht NICHTS automatisch -- Sicherheitsregel"
  echo "================================================================"
}

# Portable path canonicalization (BusyBox realpath lacks -m)
# Returns canonical path via Python os.path.realpath (works for non-existent paths).
# Fails closed: returns 1 if canonicalization fails.
_safe_realpath() {
  python3 -c "import os,sys; print(os.path.realpath(sys.argv[1]))" "$1" 2>/dev/null
}

_cs_require_python() {
  command -v python3 &>/dev/null && return 0
  _cs_err "python3 nicht gefunden -- $1 uebersprungen"; return 1
}

_cs_require_sqlite() {
  command -v sqlite3 &>/dev/null && return 0
  _cs_warn "sqlite3 nicht installiert -- apk add sqlite"; return 1
}

# _cs_candidate PATH REASON [SCAN_CATEGORY]
# Zeigt Kandidat an UND schreibt JSON-Zeile in _CANDIDATES_FILE.
_cs_candidate() {
  local FPATH="$1" REASON="$2" SCAN="${3:-scan}"
  echo "  DEL  $REASON"
  [[ -z "$_CANDIDATES_FILE" ]] && return
  local FTYPE SIZE
  if [[ -d "$FPATH" ]]; then FTYPE="dir"
  elif [[ -f "$FPATH" ]]; then FTYPE="file"
  else FTYPE="missing"; fi
  SIZE=$(du -sh "$FPATH" 2>/dev/null | cut -f1) || SIZE="?"
  python3 -c "import json,sys; print(json.dumps({'path':sys.argv[1],'reason':sys.argv[2],'type':sys.argv[3],'size':sys.argv[4],'scan':sys.argv[5]}, ensure_ascii=False))" \
    "$FPATH" "$REASON" "$FTYPE" "$SIZE" "$SCAN" >> "$_CANDIDATES_FILE"
}

# _cs_candidate_yaml_key FILE KEY REASON
_cs_candidate_yaml_key() {
  local FILE="$1" KEY="$2" REASON="$3"
  echo "  DEL  $REASON"
  [[ -z "$_CANDIDATES_FILE" ]] && return
  python3 -c "
import json, sys
print(json.dumps({'path':sys.argv[1],'key':sys.argv[2],'reason':sys.argv[3],
                  'type':'yaml_key','size':'-','scan':'yaml'}, ensure_ascii=False))
" "$FILE" "$KEY" "$REASON" >> "$_CANDIDATES_FILE"
}

# ════════════════════════════════════════════════════════════
# SCAN -- Dateisystem
# ════════════════════════════════════════════════════════════

