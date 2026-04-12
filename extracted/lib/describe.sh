#!/bin/bash
# lib/describe.sh — Command Discovery Interface
# Ermoeglicht maschinenlesbare Command-Metadaten via describe().
# Dispatcher nutzt dies fuer: lia --capabilities

# Sammelt describe() Output aller Commands die es implementieren.
# Commands OHNE describe() werden uebersprungen (rueckwaertskompatibel).
_collect_capabilities() {
  local _cmd_dir="${1:-${_CMD_DIR}}"
  local _first=1

  echo "["
  for _f in "${_cmd_dir}"/*.sh; do
    [[ -f "$_f" ]] || continue
    # Source in Subshell um Namespace nicht zu verschmutzen
    local _desc
    _desc=$(
      source "$_f" 2>/dev/null
      if declare -f describe >/dev/null 2>&1; then
        describe
      fi
    ) || continue
    [[ -z "$_desc" ]] && continue

    if [[ $_first -eq 1 ]]; then
      _first=0
    else
      echo ","
    fi
    printf '%s' "$_desc"
  done
  echo ""
  echo "]"
}
