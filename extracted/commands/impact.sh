# commands/impact.sh — lia impact
# Entity/Device/Area-Auswirkungsanalyse

cmd_impact() {
  shift  # remove 'impact'

  local TARGET="${1:-}"
  if [[ -z "$TARGET" || "$TARGET" == --* ]]; then
    if [[ "$TARGET" == "--orphan-check" ]]; then
      local TOOL
      TOOL=$(_find_tool "lia_impact.py") || return 1
      python3 "$TOOL" "$@"
      return $?
    fi
    echo "Usage:"
    echo "  lia impact <entity_id> [--json]"
    echo "  lia impact device <device_id|device_name> [--json]"
    echo "  lia impact area <area_name> [--json]"
    echo "  lia impact --orphan-check <entity_id>"
    return 1
  fi

  local TOOL
  TOOL=$(_find_tool "lia_impact.py") || return 1
  python3 "$TOOL" "$@"
}
