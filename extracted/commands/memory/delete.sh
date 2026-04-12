#!/bin/bash
# commands/memory/delete.sh — lia memory delete (DSGVO)
set -euo pipefail
cmd_memory_delete() {
    # P-05: destruktiver Pfad — nur im interaktiven Terminal
    if in_claude_code; then
      echo "⛔ lia memory delete nur im SSH-Terminal (destruktiver Pfad — P-05)."
      echo "   → Separates Terminal öffnen: lia memory delete"
      return 1
    fi
    local _tool
    _tool=$(_find_tool "lia_memory.py") || { echo "❌ lia_memory.py nicht gefunden"; exit 1; }
    python3 "$_tool" delete
}
