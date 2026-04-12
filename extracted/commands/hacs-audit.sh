#!/bin/bash
set -euo pipefail
cmd_hacs_audit() {
    shift
    local _tool
    _tool=$(_find_tool "lia_hacs_audit.py") || { echo "❌ lia_hacs_audit.py nicht gefunden"; exit 1; }
    python3 "$_tool" "$@"
}
