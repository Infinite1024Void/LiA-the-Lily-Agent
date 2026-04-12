# commands/syntax-upgrade.sh — lia syntax-upgrade
# YAML syntax modernization: platform->trigger, service->action, data_template->data.
# Read-only scan by default. --patches/--fix outputs search/replace patches.
#
# Usage:
#   lia syntax-upgrade [scan] [config_dir]           Scan for legacy syntax
#   lia syntax-upgrade [scan] --json                  JSON fuer Claude
#   lia syntax-upgrade [scan] --patches               Output search/replace patches
#   lia syntax-upgrade [scan] --fix                   Alias fuer --patches
#   lia syntax-upgrade [scan] --include-blueprints    Auch Blueprints scannen

cmd_syntax_upgrade() {
  shift  # remove 'syntax-upgrade'

  local SUB="${1:-scan}"

  case "$SUB" in
    scan|"")
      local TOOL
      TOOL=$(_find_tool "lia_syntax_upgrade.py") || return 1
      shift 2>/dev/null || true
      python3 "$TOOL" "$@"
      ;;
    help)
      echo "Usage: lia syntax-upgrade [scan] [config_dir] [--patches] [--json] [--include-blueprints]"
      echo "  Scannt automations.yaml auf veraltete YAML-Syntax."
      echo "  Modernisiert: platform→trigger, service→action, data_template→data."
      echo ""
      echo "  scan                     Scan + Report (default)"
      echo "  scan --patches           Gibt search/replace Patches aus (Alias: --fix)"
      echo "  scan --json              JSON fuer Claude"
      echo "  scan --include-blueprints  Auch blueprints/ scannen (nur Hinweise)"
      echo ""
      echo "  Read-only — aendert keine Dateien."
      ;;
    *)
      echo "Unbekannter Befehl: $SUB"
      echo "Run 'lia syntax-upgrade help' for usage."
      return 1
      ;;
  esac
}
