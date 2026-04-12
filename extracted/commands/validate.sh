# commands/validate.sh — lia validate
# YAML + Entity-Referenzen + leichte Best-Practice-Hinweise.
#
# Usage:
#   lia validate <datei.yaml>         Entity-Check
#   lia validate <datei.yaml> --json  Strukturiert

cmd_validate() {
  shift  # remove 'validate'

  local TARGET="${1:-}"
  if [[ -z "$TARGET" ]]; then
    echo "Usage: lia validate <datei.yaml> [--json]"
    echo "  Prueft YAML, Entity-Referenzen und leichte Best-Practice-Hinweise."
    echo "  Exit 0 = OK | Exit 1 = Blocker | Exit 2 = nur Warnungen"
    return 1
  fi

  if [[ ! -f "$TARGET" ]]; then
    echo "ERR: Datei nicht gefunden: $TARGET" >&2
    return 1
  fi

  local TOOL
  TOOL=$(_find_tool "lia_validate.py") || return 1

  python3 "$TOOL" "$@"
}
