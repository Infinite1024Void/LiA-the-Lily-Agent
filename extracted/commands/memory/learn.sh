#!/bin/bash
# commands/memory/learn.sh — lia memory learn
set -euo pipefail
cmd_memory_learn() {
    local _tool
    _tool=$(_find_tool "lia_memory.py") || { echo "❌ lia_memory.py nicht gefunden"; exit 1; }
    python3 "$_tool" learn "$@"
}
