# commands/energy-check.sh — lia energy-check
# Energy Dashboard sensor validation (read-only diagnostic).
#
# Usage:
#   lia energy-check scan     Validate all energy-relevant sensors
#   lia energy-check           Same as scan

cmd_energy_check() {
  shift  # remove 'energy-check'

  local SUB="${1:-scan}"

  case "$SUB" in
    scan|"")
      local TOOL
      TOOL=$(_find_tool "lia_energy_check.py") || return 1
      shift 2>/dev/null || true  # remove 'scan' if present
      python3 "$TOOL" "$@"
      ;;
    help)
      echo "Usage: lia energy-check [scan]"
      echo "  Validates energy dashboard sensors: state_class, device_class,"
      echo "  unit_of_measurement, availability, dashboard config cross-check."
      echo "  Includes platform-specific guidance for known integrations."
      echo "  Read-only — no changes made."
      echo ""
      echo "  Checks: E-01..E-12 (11 active, E-09 reserved)"
      ;;
    *)
      echo "Unbekannter Befehl: $SUB"
      echo "Run 'lia energy-check help' for usage."
      return 1
      ;;
  esac
}
