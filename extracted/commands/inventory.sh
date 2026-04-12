# commands/inventory.sh — lia inventory | lia collect
# Entity/Device/Area Inventar. Read-only.
#
# Usage:
#   lia inventory              Zusammenfassung
#   lia inventory --short      Einzeiler
#   lia inventory --area bad   Filter nach Area
#   lia inventory --domain light  Filter nach Domain
#   lia inventory --search motion  Freitext
#   lia inventory --json       Maschinenlesbar

cmd_inventory() {
  shift  # remove 'inventory' or 'collect'

  local TOOL
  TOOL=$(_find_tool "lia_registry.py") || return 1

  python3 "$TOOL" "$@"
}
