# commands/audit.sh — lia audit
# Bulk-Gesundheitscheck fuer alle Automationen.
# Checks aus SDV-Filtern, Forum-Wissen, Real-World Anti-Patterns.
#
# Usage:
#   lia audit                     Vollstaendiger Audit
#   lia audit --json              JSON fuer Claude
#   lia audit --scope hmip        Nur HmIP-Checks
#   lia audit --scope orphans     Nur Orphan-Checks

cmd_audit() {
  shift  # remove 'audit'

  local TOOL
  TOOL=$(_find_tool "lia_audit.py") || return 1

  python3 "$TOOL" "$@"
}
