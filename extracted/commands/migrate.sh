#!/bin/bash
# commands/migrate.sh — lily-agent migration helper
# Checks install structure, shows diff, assists path migration

cmd_migrate() {
  local SUBCMD="${2:-status}"

  echo ""
  echo "  lia migrate — Upgrade-Assistent (ältere Version →)"
  echo ""

  case "$SUBCMD" in
    status)
      _migrate_status
      ;;
    apply)
      echo "  ⚠️  Keine automatischen Pfadänderungen — Upgrade via install.sh"
      echo "     Im SSH-Terminal: lia update"
      echo "     Oder manuell: ZIP entpacken, cd lily-agent-v*, bash install.sh"
      ;;
    *)
      echo "  lia migrate status   — Struktur-Diff anzeigen"
      echo "  lia migrate apply    — Hinweis auf Upgrade-Pfad"
      ;;
  esac
}

_migrate_status() {
  local _ok=0 _warn=0

  echo "  Strukturprüfung:"
  echo ""

  # Check new sub-command dirs
  local _base="/usr/local/bin/lily-agent.d"
  local _state_base="${STATE_DIR}"
  for _d in "commands/fsm" "commands/cleanup" "commands/memory" "commands/hmip" "tools/data" "tools/cleanup" "tools/migration" "templates/fsm" "tests" "memory"; do
    local _live_ok=false _state_ok=false
    [[ -d "${_base}/${_d}" ]] && _live_ok=true
    [[ -d "${STATE_DIR}/${_d}" ]] && _state_ok=true
    if $_live_ok && $_state_ok; then
      echo "  ✅ ${_d}/"
      _ok=$((_ok+1))
    elif $_live_ok; then
      echo "  ⚠️  ${_d}/ — Live OK, STATE_DIR fehlt (Reinstall lückenhaft)"
      _warn=$((_warn+1))
    elif $_state_ok; then
      echo "  ⚠️  ${_d}/ — STATE_DIR OK, Live fehlt (wird bei Reinstall angelegt)"
      _warn=$((_warn+1))
    else
      echo "  ⚠️  ${_d}/ fehlt (wird bei Reinstall angelegt)"
      _warn=$((_warn+1))
    fi
  done

  # Check renamed Python files
  echo ""
  echo "  Python-Tools (Namensschema lia_*.py):"
  local _old_found=0
  # Root tools — check both Live and STATE for legacy hyphen names
  local _root_legacy="lia-context.py lia-validate.py lia-fsm-gather.py lia-fsm-status.py \
    lia-cleanup-gather.py lia-entity-check.py lia-policy-check.py \
    lia-refcheck.py lia-registry.py"
  for _t in $_root_legacy; do
    if [[ -f "${_base}/tools/${_t}" ]] || [[ -f "${_state_base}/tools/${_t}" ]]; then
      echo "  ⚠️  Alter Name: ${_t} (→ ${_t//-/_})"
      _old_found=$((_old_found+1))
    fi
  done
  # Migration tools — check both Live and STATE
  for _t in lia-ccu-migration-scan.py; do
    if [[ -f "${_base}/tools/migration/${_t}" ]] || [[ -f "${_state_base}/tools/migration/${_t}" ]]; then
      echo "  ⚠️  Alter Name: migration/${_t} (→ ${_t//-/_})"
      _old_found=$((_old_found+1))
    fi
  done
  [[ $_old_found -gt 0 ]] && _warn=$((_warn+_old_found))
  # Check new names actually present (false-OK guard) — full tool list
  local _new_missing=0
  for _t in lia_context.py lia_validate.py lia_fsm_gather.py lia_fsm_status.py \
            lia_cleanup_gather.py lia_entity_check.py lia_policy_check.py \
            lia_refcheck.py lia_registry.py; do
    if [[ ! -f "${_base}/tools/${_t}" && ! -f "${_state_base}/tools/${_t}" ]]; then
      echo "  ❌ Neu erwartet, fehlt: ${_t}"
      _new_missing=$((_new_missing+1))
    fi
  done
  # migration sub-dir
  for _t in lia_ccu_migration_scan.py; do
    if [[ ! -f "${_base}/tools/migration/${_t}" && ! -f "${_state_base}/tools/migration/${_t}" ]]; then
      echo "  ❌ Neu erwartet, fehlt: tools/migration/${_t}"
      _new_missing=$((_new_missing+1))
    fi
  done
  # cleanup sub-dir
  for _t in lia_orphan_detect.py lia_registry_cleanup.py; do
    if [[ ! -f "${_base}/tools/cleanup/${_t}" && ! -f "${_state_base}/tools/cleanup/${_t}" ]]; then
      echo "  ❌ Neu erwartet, fehlt: tools/cleanup/${_t}"
      _new_missing=$((_new_missing+1))
    fi
  done
  if [[ $_old_found -eq 0 && $_new_missing -eq 0 ]]; then
    echo "  ✅ Alle Tools auf neuem Namensschema vorhanden"
  elif [[ $_new_missing -gt 0 ]]; then
    echo "  ⚠️  ${_new_missing} neue Tool-Namen fehlen — Reinstall nötig"
    _warn=$((_warn+_new_missing))
  fi

  # Check settings.json.default
  echo ""
  if [[ -f "${STATE_DIR}/settings.json.default" ]]; then
    echo "  ✅ settings.json.default vorhanden"
  else
    echo "  ⚠️  settings.json.default fehlt — Install-State unvollständig"
    echo "     Lösung: bash /config/.lily-agent/reinstall.sh (oder Neuinstall)"
    _warn=$((_warn+1))
  fi

  echo ""
  echo "  ── ${_ok} OK / ${_warn} Hinweise"
  echo ""
  echo "  Für vollständiges Upgrade:"
  echo "  lia update          (interaktiv im SSH-Terminal)"
  echo ""
}
