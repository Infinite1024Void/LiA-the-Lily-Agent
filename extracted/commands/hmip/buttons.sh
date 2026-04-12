#!/bin/bash
# commands/hmip/buttons.sh — lia hmip buttons
# Wrapper um lia-button-onboard.sh — Taster finden, Naming, Central Links
# lily-agent
set -euo pipefail

cmd_hmip_buttons() {
  shift 2 2>/dev/null || true
  local _tool
  _tool=$(_find_tool "lia-button-onboard.sh") || {
    echo "❌ lia-button-onboard.sh nicht gefunden"
    echo "   → install.sh erneut ausführen"
    return 1
  }
  bash "$_tool" "$@"
}
