#!/bin/bash
# commands/yaml-write.sh — lia yaml-write: Comment-preserving YAML modifications
#
# Usage:
#   lia yaml-write patch <file> --search "old" --replace "new" [--dry-run]
#   lia yaml-write set <file> --key "path.to.key" --value "val" [--dry-run]
#   lia yaml-write merge <file> --block "yaml: block" [--dry-run]
#   lia yaml-write check   # ruamel.yaml availability
set -euo pipefail
cmd_yaml_write() {
    shift  # remove 'yaml-write'
    local _tool _policy _mode _target _dry_run=0
    _tool=$(_find_tool "lia_yaml_write.py") || { echo "❌ lia_yaml_write.py nicht gefunden"; exit 1; }
    _policy=$(_find_tool "lia_policy_check.py") || true

    _mode="${1:-}"
    case "$_mode" in
      patch|set|merge)
        _target="${2:-}"
        [[ " $* " == *" --dry-run "* ]] && _dry_run=1
        if [[ $_dry_run -eq 0 ]]; then
          [[ -n "$_target" ]] || { echo "❌ Zielpfad fehlt"; exit 1; }
          [[ -n "$_policy" ]] || { echo "❌ lia_policy_check.py nicht gefunden"; exit 1; }
          if ! python3 "$_policy" "$_target" >/dev/null; then
            echo "❌ Write policy blockiert: $_target"
            exit 1
          fi
        fi
        ;;
      check) ;;
    esac
    python3 "$_tool" "$@"
}
