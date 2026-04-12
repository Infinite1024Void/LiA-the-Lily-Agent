#!/bin/bash
# commands/kennen.sh — lia kennen: System-Überblick
set -euo pipefail

cmd_kennen() {
  local _subcmd="${2:-system}"
  # Detect --json anywhere in args
  local _json_flag=""
  for _a in "$@"; do [[ "$_a" == "--json" ]] && _json_flag="--json"; done

  case "$_subcmd" in
    --system|system)             _kennen_system "${_json_flag}" ;;
    --areas|areas)               _kennen_areas "${_json_flag}" ;;
    --integrations|integrations) _kennen_integrations "${_json_flag}" ;;
    --gaps|gaps)
      local _area="${3:-}"
      [[ "$_area" == "--json" ]] && _area="${4:-}"
      if [[ -z "$_area" ]]; then
        echo "Usage: lia kennen --gaps <Raumname>"
        echo "  Zeigt was in einem Raum installiert ist und was noch moeglich waere."
        exit 1
      fi
      _kennen_gaps "$_area" "${_json_flag}"
      ;;
    *)
      echo "lia kennen: --system | --areas | --integrations | --gaps <Raum>"
      echo "  Optional: --json fuer maschinenlesbare Ausgabe"
      exit 1 ;;
  esac
}

_kennen_system() {
  local _json="${1:-}"
  local _tool
  _tool=$(_find_tool "lia_onboarding.py") || { echo "❌ lia_onboarding.py nicht gefunden"; exit 1; }
  if [[ "$_json" == "--json" ]]; then
    python3 "$_tool" --integrations --json
    return
  fi
  echo ""
  echo "  System-Ueberblick"
  echo ""
  local _ha_version
  _ha_version=$(ha core info 2>/dev/null | python3 -c "import sys,json; d=json.load(sys.stdin); print(d.get('version','?'))" 2>/dev/null || echo "?")
  echo "  HA Version:  ${_ha_version}"
  python3 "$_tool" --integrations
  local _fsm_count
  _fsm_count=$(grep -rl "input_select.*fsm_" /config/automations.yaml /config/packages/ 2>/dev/null | wc -l || echo "0")
  echo ""
  echo "  FSM-Automationen: ${_fsm_count} aktiv"
  echo ""
}

_kennen_areas() {
  local _json="${1:-}"
  local _tool
  _tool=$(_find_tool "lia_onboarding.py") || { echo "❌ lia_onboarding.py nicht gefunden"; exit 1; }
  python3 "$_tool" --scan ${_json}
}

_kennen_integrations() {
  local _json="${1:-}"
  local _tool
  _tool=$(_find_tool "lia_onboarding.py") || { echo "❌ lia_onboarding.py nicht gefunden"; exit 1; }
  python3 "$_tool" --integrations ${_json}
}

_kennen_gaps() {
  local _area="${1:-}"
  local _json="${2:-}"
  local _tool
  _tool=$(_find_tool "lia_onboarding.py") || { echo "❌ lia_onboarding.py nicht gefunden"; exit 1; }

  if [[ -z "$_area" ]]; then
    python3 "$_tool" --scan ${_json}
    return
  fi

  python3 "$_tool" --gaps "$_area" ${_json}
}
