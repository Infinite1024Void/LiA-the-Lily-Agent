#!/bin/bash
# commands/learn.sh — lia learn
# Write-at-Discovery: Wissen sofort in system-info.md sichern.
# Sessions koennen jederzeit abbrechen — was nicht geschrieben ist, ist verloren.
# Write-Klasse: TRIVIAL (kein ha core check, keine HA-Config).
# Append-Only: Zeile in richtige Sektion, nie ganze Datei neu schreiben.
#
# Usage:
#   lia learn hardware   "02_Kueche: FP2 mmWave, Totzeit 0s, 2 Zonen"
#   lia learn design     "02_Kueche: L3 mmWave, Grace 15s, AP-GR"
#   lia learn workaround "Solar tpl_* wrappen -> 0 nachts"
#   lia learn incident   "Kueche false COOLDOWN | FP2 on | AP-GR Fix"
#
# DE: lia merken hardware "..."

cmd_learn() {
  shift  # remove 'learn'

  local SYSINFO="/config/system-info.md"
  local SECTION="${1:-}"
  local ENTRY="${2:-}"

  # -- Route: lia learn template → lia template learn --
  if [[ "$SECTION" == "template" || "$SECTION" == "vorlage" ]]; then
    local _tmpl_tool
    _tmpl_tool=$(_find_tool "lia_template_learn.py") || { echo "❌ lia_template_learn.py nicht gefunden"; return 1; }
    shift  # remove 'template'
    python3 "$_tmpl_tool" learn "$@"
    return $?
  fi

  # -- Help --
  if [[ -z "$SECTION" || -z "$ENTRY" || "$SECTION" == "help" || "$SECTION" == "hilfe" ]]; then
    echo "Usage: lia learn <sektion> \"<eintrag>\""
    echo ""
    echo "  Sektionen:"
    echo "    hardware    Sensor-Typ, Totzeit, Montage, Protokoll-Eigenheit  (hw, sensor)"
    echo "    design      Level, Grace, Begruendung, Szene                   (auto, fsm)"
    echo "    workaround  Stabile, getestete Loesung (wird datiert)          (wa, fix)"
    echo "    incident    Bug + Ursache + Fix (wird datiert)                  (bug, issue)"
    echo "    template    Automation als wiederverwendbare Vorlage speichern  (vorlage)"
    echo ""
    echo "  Beispiele:"
    echo "    lia learn hardware \"01_Flur: HmIP-SMI PIR, Totzeit 240s, Decke\""
    echo "    lia learn design \"01_Flur: L3 PIR, Grace 300s (240+60), flur_normal\""
    echo "    lia learn workaround \"NUT Watchdog nach Restart noetig\""
    echo "    lia learn incident \"Kueche Grace-Bug | FP2 bleibt on | AP-GR Fix\""
    echo ""
    echo "  Write-at-Discovery: sofort bei Erkenntnis schreiben, nicht am Session-Ende."
    echo "  Qualitaet: nur getestetes/bestaetigtes Wissen. Keine Hypothesen."
    return 0
  fi

  # -- Sektion normalisieren (EN + DE Aliasse) --
  local HEADER=""
  case "$SECTION" in
    hardware|hw|sensor)           HEADER="## Hardware" ;;
    design|auto|fsm|entwurf)      HEADER="## Automations-Design" ;;
    workaround|wa|fix|problemloesung) HEADER="## Workarounds" ;;
    incident|bug|issue|vorfall)   HEADER="## Incidents" ;;
    *)
      echo "Unbekannte Sektion: $SECTION"
      echo "   Erlaubt: hardware | design | workaround | incident"
      return 1
      ;;
  esac

  # -- system-info.md erstellen wenn noetig --
  if [[ ! -f "$SYSINFO" ]]; then
    local _SYS_NAME="SYSTEM"
    [[ -f "${STATE_DIR}/lily-notify.conf" ]] && \
      _SYS_NAME=$(grep '^SYSTEM_NAME=' "${STATE_DIR}/lily-notify.conf" 2>/dev/null \
                  | cut -d= -f2 | tr -d '"' || echo "SYSTEM")
    export LIA_SYS_NAME="$_SYS_NAME"
    export LIA_SYSINFO_PATH="$SYSINFO"
    python3 -c "
import os
name = os.environ.get('LIA_SYS_NAME', 'SYSTEM')
path = os.environ['LIA_SYSINFO_PATH']
content = '''# System-Info — {name}
<!-- LIA pflegt. Append-Only. Write-Klasse: TRIVIAL. -->
<!-- Lesen: Session-Start (Pflicht). Schreiben: sofort bei Erkenntnis (lia learn). -->

## Hardware
<!-- Format: - RR_Raum: Typ Modell, Totzeit Xs, Montage, Eigenheit -->

## Automations-Design
<!-- Format: - RR_Raum: Level, Grace Xs (Begruendung), Szene/Modus -->

## Workarounds
<!-- Format: - YYYY-MM-DD: Was -> Warum (nur stabile, getestete Workarounds) -->

## Incidents
<!-- Format: - YYYY-MM-DD: Was kaputt | Ursache | Fix (nur bestaetigte Ursachen) -->
'''.format(name=name)
with open(path, 'w') as f:
    f.write(content)
" || { echo "❌ system-info.md Erstellung fehlgeschlagen"; return 1; }
    unset LIA_SYS_NAME LIA_SYSINFO_PATH
    echo "system-info.md angelegt"
  fi

  # -- Zeile vorbereiten (auto-date for workarounds/incidents) --
  local LINE=""
  case "$SECTION" in
    workaround|wa|fix|problemloesung|incident|bug|issue|vorfall)
      LINE="- $(date +%Y-%m-%d): ${ENTRY}"
      ;;
    *)
      LINE="- ${ENTRY}"
      ;;
  esac

  # -- In richtige Sektion einfuegen (atomisch: .tmp + os.replace) --
  local _learn_tool
  _learn_tool=$(_find_tool "lia_learn_util.py") || { echo "❌ lia_learn_util.py nicht gefunden"; return 1; }
  local _learn_rc=0
  python3 "$_learn_tool" insert "$HEADER" "$LINE" "$SYSINFO" || _learn_rc=$?

  if [[ $_learn_rc -eq 0 ]]; then
    echo "OK ${HEADER}: ${LINE}"
    log_activity "learn" 0 section="$SECTION"
  else
    # Fallback: append under Unsorted marker (better than losing knowledge)
    if ! grep -q "^## Unsorted" "$SYSINFO" 2>/dev/null; then
      echo "" >> "$SYSINFO"
      echo "## Unsorted / Manual Review" >> "$SYSINFO"
    fi
    echo "${LINE}" >> "$SYSINFO"
    echo "WARN Fallback-Append (Python exit=${_learn_rc}): ${LINE}"
    log_activity "learn" "$_learn_rc" section="$SECTION" fallback="true"
  fi

  # -- Session-State aktualisieren (stiller Nebeneffekt, kein Prompt) --
  local _SESSION="${STATE_DIR}/active-session.json"
  if [[ -f "$_SESSION" ]] && command -v python3 &>/dev/null; then
    python3 -c "
import json, sys, os
from datetime import datetime, timezone
f = sys.argv[1]
try:
    s = json.load(open(f))
    s['last_action'] = 'learn'
    s['last_learn'] = sys.argv[2] + ': ' + sys.argv[3]
    s['updated'] = datetime.now(timezone.utc).isoformat(timespec='seconds')
    tmp = f + '.tmp'
    json.dump(s, open(tmp, 'w'), indent=2)
    os.replace(tmp, f)
except: pass
" "$_SESSION" "$SECTION" "$ENTRY" 2>/dev/null
  fi
}
