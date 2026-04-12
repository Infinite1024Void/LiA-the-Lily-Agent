#!/bin/bash
# commands/update-check.sh — lia update-check
# Aggregator: Syntax-Deprecations + HACS-Risiken + HA-Update-Hinweise
# Read-only. Bündelt vorhandene Checks unter einem Einstiegspunkt.
# lily-agent

cmd_update_check() {
  shift  # remove 'update-check'

  local _fail=0 _warn=0 _ok=0

  echo ""
  echo "  ══════════════════════════════════════════════"
  echo "  🔍 LiA Update-Check — Was bricht beim nächsten Update?"
  echo "  ══════════════════════════════════════════════"
  echo ""

  # ── 1. Syntax Deprecations ──────────────────────────────────────────
  echo "  ── 1. YAML-Syntax Deprecations ──"
  echo ""

  local _syntax_tool
  _syntax_tool=$(_find_tool "lia_syntax_upgrade.py") || { echo "  ⚠️  lia_syntax_upgrade.py nicht gefunden"; _warn=$((_warn+1)); }

  if [[ -n "${_syntax_tool:-}" ]]; then
    local _syntax_out
    _syntax_out=$(python3 "$_syntax_tool" /config --json 2>/dev/null || echo '{"error": true}')
    local _syntax_count
    _syntax_count=$(echo "$_syntax_out" | python3 -c "
import sys, json
try:
    d = json.load(sys.stdin)
    findings = d.get('findings', [])
    print(len(findings))
except:
    print('0')
" 2>/dev/null)

    if [[ "$_syntax_count" -gt 0 ]] 2>/dev/null; then
      echo "  ⚠️  ${_syntax_count} veraltete Syntax-Muster gefunden"
      echo "     platform: → trigger:, service: → action:, data_template: → data"
      echo "     Details: lia syntax-upgrade scan"
      echo "     Patches: lia syntax-upgrade scan --patches"
      _warn=$((_warn + _syntax_count))
    else
      echo "  ✅ Keine veralteten Syntax-Muster"
      _ok=$((_ok+1))
    fi
  fi

  echo ""

  # ── 2. HACS Risiken ────────────────────────────────────────────────
  echo "  ── 2. HACS-Integrations-Risiken ──"
  echo ""

  local _hacs_tool
  _hacs_tool=$(_find_tool "lia_hacs_audit.py") || { echo "  ⚠️  lia_hacs_audit.py nicht gefunden"; _warn=$((_warn+1)); }

  if [[ -n "${_hacs_tool:-}" ]]; then
    local _hacs_out
    _hacs_out=$(python3 "$_hacs_tool" --json 2>/dev/null || echo '{"error": true}')
    local _hacs_issues
    _hacs_issues=$(echo "$_hacs_out" | python3 -c "
import sys, json
try:
    d = json.load(sys.stdin)
    issues = d.get('issues', [])
    print(len(issues))
except:
    print('0')
" 2>/dev/null)

    if [[ "$_hacs_issues" -gt 0 ]] 2>/dev/null; then
      echo "  ⚠️  ${_hacs_issues} HACS-Probleme gefunden"
      echo "     Details: lia hacs-audit"
      _warn=$((_warn + _hacs_issues))
    else
      echo "  ✅ HACS-Integrations sauber"
      _ok=$((_ok+1))
    fi
  fi

  echo ""

  # ── 3. Bekannte Deprecation-Patterns ────────────────────────────────
  echo "  ── 3. HA-Deprecation-Patterns ──"
  echo ""

  local _depr_count=0

  # Check for deprecated YAML config patterns
  if [[ -d /config ]]; then
    # 3a. device_tracker in configuration.yaml (deprecated since 2024.x)
    if grep -q "^device_tracker:" /config/configuration.yaml 2>/dev/null; then
      echo "  ⚠️  device_tracker: in configuration.yaml — seit 2024.x UI-only empfohlen"
      _depr_count=$((_depr_count+1))
    fi

    # 3b. sensor/binary_sensor platform in configuration.yaml (template migration)
    if grep -qE "^(sensor|binary_sensor):" /config/configuration.yaml 2>/dev/null && \
       grep -qA2 "platform: template" /config/configuration.yaml 2>/dev/null; then
      echo "  ⚠️  platform: template unter sensor:/binary_sensor: — modern: template: Top-Level"
      _depr_count=$((_depr_count+1))
    fi

    # 3c. automation/script in configuration.yaml statt eigener Datei
    if grep -q "^automation:" /config/configuration.yaml 2>/dev/null && \
       ! grep -q "automation: !include" /config/configuration.yaml 2>/dev/null; then
      echo "  ℹ️  automation: inline in configuration.yaml — empfohlen: !include automations.yaml"
      _depr_count=$((_depr_count+1))
    fi

    # 3d. Deprecated climate platform names
    if grep -rq "platform: generic_thermostat" /config/*.yaml /config/packages/*.yaml 2>/dev/null; then
      echo "  ⚠️  generic_thermostat platform — pruefen ob UI-Migration verfuegbar"
      _depr_count=$((_depr_count+1))
    fi

    # 3e. Legacy customize: in configuration.yaml
    if grep -q "^customize:" /config/configuration.yaml 2>/dev/null; then
      echo "  ℹ️  customize: Top-Level — modern: homeassistant: customize:"
      _depr_count=$((_depr_count+1))
    fi
  fi

  if [[ $_depr_count -eq 0 ]]; then
    echo "  ✅ Keine bekannten Deprecation-Patterns"
    _ok=$((_ok+1))
  else
    _warn=$((_warn + _depr_count))
  fi

  echo ""

  # ── 4. HA-Version-Check ─────────────────────────────────────────────
  echo "  ── 4. Installierte Version ──"
  echo ""

  if [[ -n "${SUPERVISOR_TOKEN:-}" ]]; then
    local _ha_ver
    _ha_ver=$(curl -sf -H "Authorization: Bearer ${SUPERVISOR_TOKEN}" \
      http://supervisor/core/api/config 2>/dev/null | python3 -c "
import sys, json
try:
    d = json.load(sys.stdin)
    print(d.get('version', '?'))
except:
    print('?')
" 2>/dev/null) || true
    echo "  HA Core: ${_ha_ver:-?}"

    local _os_ver
    _os_ver=$(curl -sf -H "Authorization: Bearer ${SUPERVISOR_TOKEN}" \
      http://supervisor/os/info 2>/dev/null | python3 -c "
import sys, json
try:
    d = json.load(sys.stdin).get('data', {})
    print(d.get('version', '?'))
except:
    print('?')
" 2>/dev/null) || true
    echo "  HAOS: ${_os_ver:-?}"

    local _lia_ver
    _lia_ver=$(cat "${STATE_DIR}/installed_version" 2>/dev/null || echo "?")
    echo "  lily-agent: v${_lia_ver}"
  else
    echo "  ⚠️  Kein SUPERVISOR_TOKEN — Versions-Check uebersprungen"
    echo "     → Im Claude Terminal Add-on ausfuehren"
  fi

  echo ""

  # ── Summary ─────────────────────────────────────────────────────────
  echo "  ══════════════════════════════════════════════"
  if [[ $_warn -eq 0 ]]; then
    echo "  ✅ Keine Update-Risiken erkannt (${_ok} Checks bestanden)"
  else
    echo "  ⚠️  ${_warn} Hinweise — vor dem naechsten HA-Update pruefen"
  fi
  echo "  ══════════════════════════════════════════════"
  echo ""
}
