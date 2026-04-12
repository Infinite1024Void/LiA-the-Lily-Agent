# commands/ccu.sh — lia ccu
# CCU3-Migration: Scan, Preflight, Migration-Workflow, Orphan-Erkennung.
#
# Usage:
#   lia ccu scan                    CCU3-Programme analysieren → Report
#   lia ccu scan --backup FILE      Offline-Scan aus .sbk-Backup
#   lia ccu preflight               Preflight-Check vor Migration
#   lia ccu migrate [start|resume|status]  CCU→HA Migration Workflow
#   lia ccu latest                  Letzten Migrations-Report anzeigen
#   lia ccu program NAME --backup F Programm aus .sbk dekomponieren (nur offline)
#   lia ccu orphans --backup FILE   Orphans aus .sbk erkennen (nur offline)

cmd_ccu() {
  shift  # remove 'ccu'
  local SUB="${1:-}"

  # DE→EN Subcommand-Aliasse
  case "$SUB" in
    scannen)       SUB="scan" ;;
    letzter)       SUB="latest" ;;
    programm)      SUB="program" ;;
    verwaist)      SUB="orphans" ;;
    einrichten)    SUB="setup" ;;
    entfernen)     SUB="teardown" ;;
  esac

  case "$SUB" in
    scan)
      shift
      local BACKUP_FILE=""
      # Parse --backup flag
      while [[ $# -gt 0 ]]; do
        case "$1" in
          --backup) BACKUP_FILE="${2:-}"; [[ $# -ge 2 ]] && shift 2 || shift ;;
          *) shift ;;
        esac
      done

      if [[ -n "$BACKUP_FILE" ]]; then
        # Offline mode via regadom parser
        local PARSER
        PARSER=$(_find_tool "migration/lia_regadom_parser.py") || return 1
        if [[ ! -f "$BACKUP_FILE" ]]; then
          echo "ERROR: Backup-Datei nicht gefunden: $BACKUP_FILE"
          return 1
        fi
        echo "Offline-Scan aus Backup: $BACKUP_FILE"
        python3 "$PARSER" "$BACKUP_FILE"
      else
        # Online mode via JSON-RPC
        local TOOL
        TOOL=$(_find_tool "migration/lia_ccu_migration_scan.py") || return 1
        python3 "$TOOL"
      fi
      ;;

    program)
      shift
      local PROG_NAME=""
      local BACKUP_FILE=""
      # Parse args
      while [[ $# -gt 0 ]]; do
        case "$1" in
          --backup) BACKUP_FILE="${2:-}"; [[ $# -ge 2 ]] && shift 2 || shift ;;
          *) [[ -z "$PROG_NAME" ]] && PROG_NAME="$1"; shift ;;
        esac
      done

      if [[ -z "$PROG_NAME" ]]; then
        echo "Usage: lia ccu program <NAME|ID> --backup FILE"
        echo "  Dekomponiert ein CCU-Programm in Trigger/Conditions/Actions."
        echo "  Output: JSON — direkt als Claude-Prompt nutzbar."
        return 1
      fi

      local PARSER
      PARSER=$(_find_tool "migration/lia_regadom_parser.py") || return 1

      if [[ -n "$BACKUP_FILE" ]]; then
        if [[ ! -f "$BACKUP_FILE" ]]; then
          echo "ERROR: Backup-Datei nicht gefunden: $BACKUP_FILE"
          return 1
        fi
        python3 "$PARSER" "$BACKUP_FILE" --program "$PROG_NAME"
      else
        echo "❌ lia ccu program erfordert --backup FILE"
        echo ""
        echo "  lia ccu program \"$PROG_NAME\" --backup /pfad/zur/datei.sbk"
        echo ""
        echo "  Online-Dekomposition ist derzeit nicht belegt."
        echo "  Backup-Export: CCU → Einstellungen → Sicherheit → Systemsicherung"
        return 1
      fi
      ;;

    orphans)
      shift
      local BACKUP_FILE=""
      while [[ $# -gt 0 ]]; do
        case "$1" in
          --backup) BACKUP_FILE="${2:-}"; [[ $# -ge 2 ]] && shift 2 || shift ;;
          *) shift ;;
        esac
      done

      local PARSER
      PARSER=$(_find_tool "migration/lia_regadom_parser.py") || return 1

      if [[ -n "$BACKUP_FILE" ]]; then
        if [[ ! -f "$BACKUP_FILE" ]]; then
          echo "ERROR: Backup-Datei nicht gefunden: $BACKUP_FILE"
          return 1
        fi
        python3 "$PARSER" "$BACKUP_FILE" --orphans
      else
        echo "❌ lia ccu orphans erfordert --backup FILE"
        echo ""
        echo "  lia ccu orphans --backup /pfad/zur/datei.sbk"
        echo ""
        echo "  Online-Orphan-Erkennung ist derzeit nicht belegt."
        echo "  Fuer Online-Uebersicht: lia ccu scan"
        return 1
      fi
      ;;

    preflight)
      # CCU-Migration Preflight-Check
      shift
      local PREFLIGHT_TOOL
      PREFLIGHT_TOOL=$(_find_tool "migration/lia_ccu_preflight.py") || return 1
      python3 "$PREFLIGHT_TOOL" "$@"
      ;;

    setup)
      # CCU-Migration Integration aktivieren
      local _state_comp="${STATE_DIR}/custom_components/ccu_migration"
      local _target="/config/custom_components/ccu_migration"
      local _config="/config/configuration.yaml"

      if [[ ! -d "$_state_comp" ]]; then
        echo "❌ custom_components/ccu_migration nicht in STATE_DIR gefunden."
        echo "   Bitte zuerst lily-agent neu installieren."
        return 1
      fi

      local _needs_restart=0

      if [[ -d "$_target" ]]; then
        # Versionsvergleich
        local _staged_ver _active_ver
        _staged_ver=$(python3 -c "import json; print(json.load(open('${_state_comp}/manifest.json'))['version'])" 2>/dev/null || echo "?")
        _active_ver=$(python3 -c "import json; print(json.load(open('${_target}/manifest.json'))['version'])" 2>/dev/null || echo "?")
        if [[ "$_staged_ver" == "$_active_ver" ]]; then
          echo "✅ CCU-Migration Integration deployed (v${_active_ver})."
        else
          echo "⬆️  Update: v${_active_ver} → v${_staged_ver}"
          rm -rf "$_target"
          mkdir -p "$_target"
          cp -r "${_state_comp}/"* "$_target/"
          echo "✅ Integration updated"
          _needs_restart=1
        fi
      else
        echo "📦 CCU-Migration Integration wird aktiviert..."
        mkdir -p "$_target"
        cp -r "${_state_comp}/"* "$_target/"
        echo "✅ Integration deployed nach ${_target}"
        _needs_restart=1
      fi

      # YAML-Config eintragen (damit HA die Integration laedt) — immer pruefen
      if [[ -f "$_config" ]]; then
        if ! grep -q "^ccu_migration:" "$_config" 2>/dev/null; then
          [[ -s "$_config" ]] && [[ "$(tail -c1 "$_config")" != "" ]] && echo "" >> "$_config"
          echo "ccu_migration:" >> "$_config"
          echo "✅ ccu_migration: in configuration.yaml eingetragen"
          _needs_restart=1
        fi
      fi

      if [[ $_needs_restart -eq 0 ]]; then
        echo "✅ Alles in Ordnung. Kein Restart noetig."
        return 0
      fi

      echo ""
      echo "⚠️  Home Assistant muss neu gestartet werden damit die Integration geladen wird."
      echo "   Soll ich HA jetzt neu starten? (Ja: lia ccu setup --restart)"

      if [[ "${2:-}" == "--restart" ]]; then
        echo "   → HA wird neu gestartet..."
        local _token="${SUPERVISOR_TOKEN:-}"
        if [[ -z "$_token" ]]; then
          echo "❌ SUPERVISOR_TOKEN nicht verfuegbar. Bitte HA manuell neu starten."
          return 1
        fi
        if ! curl -fsS -X POST -H "Authorization: Bearer ${_token}" \
          -H "Content-Type: application/json" \
          http://supervisor/core/api/services/homeassistant/restart >/dev/null 2>&1; then
          echo "❌ HA-Restart fehlgeschlagen. Bitte manuell neu starten."
          return 1
        fi
        echo "✅ HA-Restart ausgeloest. Bitte 1-2 Minuten warten."
      fi
      ;;

    teardown)
      # CCU-Migration Integration deaktivieren
      local _target="/config/custom_components/ccu_migration"
      local _config="/config/configuration.yaml"

      local _changed=0

      # Verzeichnis entfernen (wenn vorhanden)
      if [[ -d "$_target" ]]; then
        echo "🗑️  Entferne CCU-Migration Integration..."
        rm -rf "$_target"
        echo "✅ Integration entfernt aus ${_target}"
        _changed=1
      fi

      # YAML-Config entfernen — IMMER pruefen (auch bei fehlendem Verzeichnis)
      if [[ -f "$_config" ]] && grep -q "^ccu_migration:" "$_config" 2>/dev/null; then
        sed -i '/^ccu_migration:$/d' "$_config"
        echo "✅ ccu_migration: aus configuration.yaml entfernt"
        _changed=1
      fi

      if [[ $_changed -eq 0 ]]; then
        echo "ℹ️  CCU-Migration Integration ist nicht aktiv. Nichts zu tun."
        return 0
      fi

      echo ""
      echo "⚠️  Home Assistant muss neu gestartet werden."
      echo "   Soll ich HA jetzt neu starten? (Ja: lia ccu teardown --restart)"

      if [[ "${2:-}" == "--restart" ]]; then
        echo "   → HA wird neu gestartet..."
        local _token="${SUPERVISOR_TOKEN:-}"
        if [[ -z "$_token" ]]; then
          echo "❌ SUPERVISOR_TOKEN nicht verfuegbar. Bitte HA manuell neu starten."
          return 1
        fi
        if ! curl -fsS -X POST -H "Authorization: Bearer ${_token}" \
          -H "Content-Type: application/json" \
          http://supervisor/core/api/services/homeassistant/restart >/dev/null 2>&1; then
          echo "❌ HA-Restart fehlgeschlagen. Bitte manuell neu starten."
          return 1
        fi
        echo "✅ HA-Restart ausgeloest. Bitte 1-2 Minuten warten."
      fi
      ;;

    migrate)
      # CCU-Migration Workflow — delegiert an ccu_migrate.sh
      shift
      local _migrate_sh="${_CMD_DIR}/ccu_migrate.sh"
      if [[ -f "$_migrate_sh" ]]; then
        source "$_migrate_sh"
        if ! type -t _ccu_migrate &>/dev/null; then
          echo "❌ _ccu_migrate Funktion nicht gefunden in ccu_migrate.sh"
          return 1
        fi
        _ccu_migrate "$@"
      else
        echo "❌ ccu_migrate.sh nicht gefunden"
        return 1
      fi
      ;;

    latest)
      local LATEST
      LATEST=$(ls -t /config/logs/lia-migration-*.md 2>/dev/null | head -1 || true)
      if [[ -z "$LATEST" ]]; then
        echo "Kein CCU-Migrationsreport gefunden."
        echo "  Zuerst: lia ccu scan"
        return 1
      fi
      echo "Letzter Report: $LATEST"
      echo ""
      head -40 "$LATEST"
      echo ""
      echo "  Vollstaendig: cat $LATEST"
      ;;

    "")
      echo "Usage: lia ccu <command>  (DE: lia migration <befehl>)"
      echo ""
      echo "  setup   [--restart]           Integration aktivieren (+ HA-Restart)"
      echo "  teardown [--restart]          Integration deaktivieren (+ HA-Restart)"
      echo "  scan    [--backup FILE]       CCU-Programme analysieren (online oder offline)"
      echo "  program <NAME> [--backup FILE]  Einzelnes Programm dekomponieren"
      echo "  orphans --backup FILE         Migrierte/offene Programme erkennen (nur offline)"
      echo "  preflight                         Preflight-Check vor Migration"
      echo "  migrate [start|resume|status]   CCU→HA Migration Workflow"
      echo "  latest                           Letzten Report anzeigen"
      echo ""
      echo "  --backup: Offline-Modus aus .sbk-Backup (CCU → Sicherheit → Systemsicherung)"
      echo ""
      echo "  Explain/Migrate: In der Claude-Session direkt fragen:"
      echo "    'Erklaere mir CCU-Programm 123'"
      echo "    'Migriere CCU-Programm 123 nach Home Assistant'"
      ;;

    *)
      echo "Unbekannter CCU-Befehl: $SUB"
      echo "Usage: lia ccu <setup|teardown|scan|program|orphans|preflight|migrate|latest>"
      return 1
      ;;
  esac
}
