# commands/scan.sh — lia scan
# Raum-/Area-Scan: Hardware erkennen, Automations-Vorschlaege machen.
# Regelbasiert (capability-map.json), nicht LLM-geraten.
#
# Usage:
#   lia scan --area <n>            Einzelne Area scannen
#   lia scan --all                 Alle Areas scannen
#   lia scan --area <n> --json     JSON fuer Claude

cmd_scan() {
  shift  # remove 'scan'

  if [[ -z "${1:-}" ]]; then
    echo "Usage: lia scan --area <name> [--json]"
    echo "  Scannt einen Raum/Area nach Hardware und schlaegt Automationen vor."
    echo ""
    echo "  lia scan --area Flur                   Einzelne Area"
    echo "  lia scan --all                         Alle Areas"
    echo "  lia scan --area Bad --json             JSON fuer Claude"
    echo ""
    echo "  Immer Gabelung: UI-editierbar (L0) oder FSM (L2/L3)?"
    echo "  Regelbasiert (capability-map.json), nicht LLM-geraten."
    return 1
  fi

  local TOOL
  TOOL=$(_find_tool "lia_room_scan.py") || return 1

  python3 "$TOOL" "$@"
}
