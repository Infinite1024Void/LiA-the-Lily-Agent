#!/bin/bash
# commands/battery.sh — lia battery
# Battery monitoring: Scan, Dashboard Card, Status
# Read-only (card --json preview). lily-agent

cmd_battery() {
  shift  # remove 'battery'
  local _sub="${1:-status}"

  case "$_sub" in
    status)
      local _tool
      _tool=$(_find_tool "lia_battery.py") || { echo "❌ lia_battery.py nicht gefunden"; return 1; }
      shift 2>/dev/null || true
      python3 "$_tool" status "$@"
      ;;
    card)
      local _tool
      _tool=$(_find_tool "lia_battery.py") || { echo "❌ lia_battery.py nicht gefunden"; return 1; }
      shift 2>/dev/null || true
      python3 "$_tool" card "$@"
      ;;
    help|"")
      echo "Usage: lia battery <command>"
      echo ""
      echo "  status [--json]                  Alle Batterien: Level, Trend, Warnungen"
      echo "  card [--json] [--exclude E1,E2]  Card-Definition generieren"
      echo "  card --mushroom                  Mushroom-Variante (HACS noetig)"
      echo "  card --todo <entity>             Todo-Entity setzen (default: todo.batterien_einkaufsliste)"
      echo ""
      echo "  Auto-Discovery ueber device_class: battery."
      echo "  Claude nutzt card --json und fuegt das Ergebnis via lia yaml-write ein."
      ;;
    *)
      echo "Unbekannter Befehl: $_sub"
      echo "Usage: lia battery <status|card>"
      return 1
      ;;
  esac
}
