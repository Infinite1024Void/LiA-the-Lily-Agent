#!/bin/bash
# commands/diagnose.sh — lia diagnose <automation_id>
# Automation-Diagnose: Trace, Entity-States, Timer, Trigger-Kontext
# lily-agent
set -euo pipefail

cmd_diagnose() {
  shift  # remove 'diagnose'
  local _auto="${1:-}"
  local _format="${2:-}"

  if [[ -z "$_auto" ]]; then
    echo "Usage: lia diagnose <automation_id>"
    echo ""
    echo "  Sammelt Fakten zu einer Automation:"
    echo "  - Letzte Trace (Trigger, Ergebnis, Dauer)"
    echo "  - Alle referenzierten Entities: State, last_changed"
    echo "  - unavailable/unknown Entities"
    echo "  - Timer-Status"
    echo ""
    echo "  lia diagnose automation.flur_licht       Diagnose"
    echo "  lia diagnose automation.flur_licht --json JSON fuer Claude"
    return 1
  fi

  if [[ -z "${SUPERVISOR_TOKEN:-}" ]]; then
    echo "❌ SUPERVISOR_TOKEN nicht gesetzt — Diagnose braucht API-Zugriff"
    echo "   → Im Claude Terminal Add-on ausführen"
    return 1
  fi

  local _tool
  _tool=$(_find_tool "lia_diagnose.py") || { echo "❌ lia_diagnose.py nicht gefunden"; return 1; }
  python3 "$_tool" "$_auto" ${_format:+"$_format"}
}
