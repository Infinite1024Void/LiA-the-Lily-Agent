#!/bin/bash
# commands/memory/search.sh — lia memory search
set -euo pipefail
cmd_memory_search() {
    local _tool
    _tool=$(_find_tool "lia_memory.py") || { echo "❌ lia_memory.py nicht gefunden"; exit 1; }
    python3 "$_tool" search "$@"
}
