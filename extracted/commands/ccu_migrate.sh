#!/bin/bash
# ccu_migrate.sh — lia ccu migrate Dispatcher-Integration
# Wird in commands/ccu.sh als neuer Subcommand eingehängt.
#
# Usage:
#   lia ccu migrate              → Status / weitermachen
#   lia ccu migrate start        → Neue Migration starten
#   lia ccu migrate resume       → Nach Pause weitermachen
#   lia ccu migrate status       → Nur Status anzeigen
#   lia ccu migrate choice N     → User-Antwort N übergeben
#   lia ccu migrate system N     → System N auswählen

_ccu_migrate() {
  local SUB="${1:-}"
  shift 2>/dev/null || true

  local RUNNER
  RUNNER=$(_find_tool "migration/lia_ccu_runner.py") || {
    echo "ERROR: lia_ccu_runner.py nicht gefunden"
    return 1
  }

  case "$SUB" in
    start)   python3 "$RUNNER" --start || return 1 ;;
    resume)  python3 "$RUNNER" --resume || return 1 ;;
    status)  python3 "$RUNNER" --status || return 1 ;;
    choice)
      if [[ -z "${1:-}" ]]; then
        echo "Usage: lia ccu migrate choice <nummer>"
        return 1
      fi
      python3 "$RUNNER" --choice "$1" || return 1
      ;;
    system)
      if [[ -z "${1:-}" ]]; then
        echo "Usage: lia ccu migrate system <nummer>"
        return 1
      fi
      python3 "$RUNNER" --system "$1" || return 1
      ;;
    "")
      # Kein Argument: automatisch weitermachen oder Status
      python3 "$RUNNER" || return 1
      ;;
    *)
      echo "Usage: lia ccu migrate [start|resume|status|choice N|system N]"
      return 1
      ;;
  esac
}
