#!/bin/bash
# commands/memory/export.sh — lia memory export
set -euo pipefail
cmd_memory_export() {
    local _tool
    _tool=$(_find_tool "lia_memory.py") || { echo "❌ lia_memory.py nicht gefunden"; exit 1; }
    export SYSTEM_NAME
    python3 "$_tool" export "$@"
}
