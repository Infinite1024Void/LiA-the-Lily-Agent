#!/bin/bash
# lib/error.sh — Command Error Reporting Interface
# Einheitliche Fehler-Funktionen fuer alle Commands.
# Commands laufen in Subshell via _run → set -e ist DEAKTIVIERT.
# Fehlerbehandlung ist daher IMMER EXPLIZIT (Rule 06).

# MUST_FAIL: Command kann Aufgabe nicht erfuellen → Abbruch
_die() {
  local _cmd="${FUNCNAME[1]:-unknown}"
  echo "❌ [${_cmd}] $*" >&2
  log "ERR" "${_cmd}: $*" 2>/dev/null || true
  return 1
}

# VISIBLE_DEGRADED: Teil fehlt, Hauptfunktion laeuft weiter
_degraded() {
  echo "⚠️  $*" >&2
}

# Structured fail mit Command-Name aus Callstack
_fail() {
  local _cmd="${FUNCNAME[1]:-unknown}" _msg="${1:-unbekannter Fehler}"
  echo "❌ [${_cmd}] ${_msg}" >&2
  log "ERR" "${_cmd}: ${_msg}" 2>/dev/null || true
  return 1
}

# Guard-Helper: Prueft ob Variable gesetzt ist
_require_var() {
  local _name="$1" _val="${!1:-}"
  [[ -n "$_val" ]] || _die "Variable ${_name} nicht gesetzt"
}

# Guard-Helper: Prueft ob Datei existiert
_require_file() {
  [[ -f "$1" ]] || _die "Datei nicht gefunden: $1"
}

# Guard-Helper: Prueft ob Tool verfuegbar ist
_require_tool() {
  command -v "$1" >/dev/null 2>&1 || _die "Tool nicht installiert: $1"
}
