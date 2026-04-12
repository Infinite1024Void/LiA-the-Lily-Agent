#!/bin/bash
# commands/dashboard.sh — lia dashboard check
# Dashboard-Audit: tote Entities, ungültige Referenzen, fehlende Custom-Card-Resources
# lily-agent
set -euo pipefail

cmd_dashboard() {
  shift  # remove 'dashboard'
  local _subcmd="${1:-help}"

  case "$_subcmd" in
    check)
      local _tool
      _tool=$(_find_tool "lia_dashboard_check.py") || { echo "❌ lia_dashboard_check.py nicht gefunden"; return 1; }
      python3 "$_tool" "${@:2}"
      ;;
    *)
      echo "lia dashboard: check"
      echo ""
      echo "  check [--json] [--deep] [--dashboard NAME] [--file PATH]"
      echo ""
      echo "    Basic:"
      echo "      - Tote/unavailable Entities in Cards"
      echo "      - Doppelte Entity-Referenzen"
      echo ""
      echo "    Deep (--deep):"
      echo "      - Rekursive View/Section/Card-Analyse"
      echo "      - Feldgenaue Entity-/Device-/Area-Referenzen"
      echo "      - Custom-Card-/Resource-Pruefung"
      echo "      - Struktur- und Plausibilitaets-Findings"
      echo ""
      echo "  Quellen: .storage/lovelace* UND /config/ui-lovelace*.yaml"
      ;;
  esac
}
