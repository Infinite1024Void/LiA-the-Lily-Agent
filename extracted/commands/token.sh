# commands/token.sh — lia token
# Token & Cost Tracker: reads token-usage.jsonl from statusline hook.
# Read-only — no writes to HA, no API calls.
#
# Usage:
#   lia token                   Letzte 7 Tage + Monatsprojektion
#   lia token --today           Nur heute
#   lia token --month           Aktueller Monat
#   lia token --all             Gesamte Historie
#   lia token --sessions        Pro Session aufschluesseln
#   lia token --json            Maschinenlesbar

cmd_token() {
  shift  # remove 'token'

  case "${1:-}" in
    help)
      echo "Usage: lia token [--today|--month|--all] [--sessions] [--json]"
      echo "  Token-Verbrauch und Kosten aus statusline-Hook-Daten."
      echo "  Voraussetzung: statuslineCommand in settings.json gesetzt."
      echo ""
      echo "  --today       Nur heute"
      echo "  --month       Aktueller Monat"
      echo "  --all         Gesamte Historie"
      echo "  --sessions    Pro Session aufschluesseln"
      echo "  --json        JSON fuer Claude"
      ;;
    *)
      local TOOL
      TOOL=$(_find_tool "lia_token.py") || return 1
      python3 "$TOOL" "$@"
      ;;
  esac
}
