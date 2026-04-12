#!/bin/bash
# commands/cleanup.sh — cleanup dispatcher (slim router,)
# Sub-commands lazy-loaded from commands/cleanup/*.sh

cmd_cleanup() {
  local SUBCMD="${2:-help}"
  shift 2 || shift || true

  _CLEANUP_DIR="${_LILY_DIR}/lily-agent.d/commands/cleanup"

  _cleanup_load() {
    local _mod="$1"
    [[ -f "${_CLEANUP_DIR}/${_mod}" ]] || { echo "❌ cleanup sub-module fehlt: ${_mod}" >&2; return 1; }
    source "${_CLEANUP_DIR}/${_mod}"
  }

  # Load shared helpers (constants + _cs_*() + _cleanup_help()) — must be first
  _cleanup_load common.sh || return 1

  # DE→EN Subcommand-Aliasse
  case "$SUBCMD" in
    alles)              SUBCMD="all" ;;
    scannen)            SUBCMD="scan" ;;
    register)           SUBCMD="registry" ;;
    daten)              SUBCMD="db" ;;
    systeme)            SUBCMD="subsystems" ;;
    anwenden)           SUBCMD="apply" ;;
    papierkorb)         SUBCMD="trash" ;;
    wiederherstellen)   SUBCMD="trash"; set -- "restore" "$@" ;;
    loeschen)           SUBCMD="trash"; set -- "empty" "$@" ;;
    sammlung)           SUBCMD="gather" ;;
    hilfe)              SUBCMD="help" ;;
  esac

  # P-05: Only destructive operations blocked in Claude Code (not read-only scans)
  # cleanup all = aggregated scan only, no writes → allowed
  # yaml = read-only analysis → allowed
  # trash list = read-only → allowed; trash restore/empty = destructive → blocked
  if in_claude_code; then
    if [[ "$SUBCMD" == "apply" ]]; then
      _cs_err "lia cleanup apply ist innerhalb Claude Code nicht erlaubt — nur im SSH-Terminal."
      echo "  → Separates Terminal öffnen: lia cleanup apply"
      return 1
    fi
    if [[ "$SUBCMD" == "trash" ]]; then
      local _pre_tcmd="${1:-list}"
      if [[ "$_pre_tcmd" != "list" ]]; then
        _cs_err "lia cleanup trash ${_pre_tcmd} ist innerhalb Claude Code nicht erlaubt — nur im SSH-Terminal."
        echo "  → Separates Terminal öffnen: lia cleanup trash ${_pre_tcmd}"
        return 1
      fi
    fi
  fi

  case "$SUBCMD" in
    gather)
      local _gather_tool
      _gather_tool=$(_find_tool "lia_cleanup_gather.py") || { _cs_err "lia_cleanup_gather.py nicht gefunden"; return 1; }
      python3 "$_gather_tool" "$@"
      return $?
      ;;
    scan)
      _cleanup_load scan.sh && _cleanup_scan
      ;;
    registry)
      _cleanup_load registry.sh && _cleanup_registry
      ;;
    db)
      _cleanup_load db.sh && _cleanup_db
      ;;
    yaml)
      _cleanup_load yaml.sh && _cleanup_yaml
      ;;
    subsystems)
      _cleanup_load subsystems.sh && _cleanup_subsystems
      ;;
    all)
      _cleanup_load all.sh && _cleanup_all
      ;;
    apply)
      _cleanup_load apply.sh && _cleanup_apply "$@"
      ;;
    trash)
      _cleanup_load trash.sh || return 1
      local TCMD="${1:-list}"; shift || true
      case "$TCMD" in
        list)    _cleanup_trash_list            ;;
        restore) _cleanup_trash_restore "$@"    ;;
        empty)   _cleanup_trash_empty   "$@"    ;;
        *)       _cs_err "Unbekannt: lia cleanup trash $TCMD"; _cleanup_help ;;
      esac
      ;;
    help|*)
      _cleanup_help
      ;;
  esac
}
