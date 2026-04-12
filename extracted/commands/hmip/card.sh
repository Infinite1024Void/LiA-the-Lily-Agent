#!/bin/bash
# commands/hmip/card.sh — lia hmip card
# HmIP Schedule Card Generator (Raum / Übersicht)
set -euo pipefail

cmd_hmip_card() {
  shift 2 2>/dev/null || true
  local _tool
  _tool=$(_find_tool "lia_hmip_card.py") || {
    echo "❌ lia_hmip_card.py nicht gefunden"
    echo "   Reinstall: bash /config/.lily-agent/reinstall.sh"
    return 1
  }
  python3 "$_tool" "$@"
}
