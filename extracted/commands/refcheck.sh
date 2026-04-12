# commands/refcheck.sh — lia refcheck
# Consumer-Suche: wo wird eine Entity referenziert?
# Thin wrapper fuer tools/lia_refcheck.py.
#
# Usage:
#   lia refcheck <entity_id>         Human-readable
#   lia refcheck <entity_id> --json  Strukturiert

cmd_refcheck() {
  shift  # remove 'refcheck'

  local ENTITY="${1:-}"
  if [[ -z "$ENTITY" ]]; then
    echo "Usage: lia refcheck <entity_id> [--json]"
    echo "  Durchsucht Automationen, Packages, Scripts, Scenes nach Entity-Referenzen."
    echo "  Vor Rename/Loeschen: alle Consumer aktualisieren (AP-11)."
    return 1
  fi

  local TOOL
  TOOL=$(_find_tool "lia_refcheck.py") || return 1

  python3 "$TOOL" "$@"
}
