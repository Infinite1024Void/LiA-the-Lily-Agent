# commands/sensor-lookup.sh — lia sensor-lookup
# Sensor Knowledge Base: model specs, grace times, FSM templates.
# Read-only — queries sensor_kb.json.
#
# Usage:
#   lia sensor-lookup <search>          Search by model/vendor
#   lia sensor-lookup <search> --json   JSON fuer Claude
#   lia sensor-lookup --list            All known sensors
#   lia sensor-lookup --type pir        Filter by type
#   lia sensor-lookup --type mmwave     Filter by type

cmd_sensor_lookup() {
  shift  # remove 'sensor-lookup'

  case "${1:-}" in
    help)
      echo "Usage: lia sensor-lookup <search> [--json]"
      echo "  Sensor Knowledge Base — FSM-relevante Parameter nachschlagen."
      echo ""
      echo "  lia sensor-lookup SMI55             Suche nach Modell"
      echo "  lia sensor-lookup aqara             Suche nach Hersteller"
      echo "  lia sensor-lookup FP2 --json        JSON fuer Claude"
      echo "  lia sensor-lookup --list             Alle bekannten Sensoren"
      echo "  lia sensor-lookup --type pir         Nur PIR-Sensoren"
      echo "  lia sensor-lookup --type mmwave      Nur mmWave-Sensoren"
      echo ""
      echo "  Zeigt: Totzeit, Grace, FSM-Template, Montage, Anti-Patterns."
      ;;
    *)
      local TOOL
      TOOL=$(_find_tool "lia_sensor_lookup.py") || return 1
      python3 "$TOOL" "$@"
      ;;
  esac
}
