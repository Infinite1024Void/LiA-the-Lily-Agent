#!/bin/bash
# commands/memory/import.sh — lia memory import
set -euo pipefail
cmd_memory_import() {
    local _tool
    _tool=$(_find_tool "lia_memory.py") || { echo "❌ lia_memory.py nicht gefunden"; exit 1; }
    python3 "$_tool" import "$@"
}
