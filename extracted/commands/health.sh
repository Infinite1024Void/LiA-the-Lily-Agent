#!/bin/bash
# commands/health.sh — Quick system health check + post-update diff
# Write-Risk: NONE (pure read + /tmp)

cmd_health() {
  shift  # remove 'health'
  case "${1:-}" in
    --diff)  _health_diff ;;
    --deep)  _health_deep ;;
    *)       _health_quick ;;
  esac
}

_health_quick() {
  local _fail=0 _warn=0

  # Essential files (P-01 fail-closed)
  for _f in /usr/local/bin/lily-agent /config/CLAUDE.md \
            "${STATE_DIR}/.claude-global/settings.json"; do
    [[ -f "$_f" ]] && echo "  ✅ ${_f##*/}" || { echo "  ❌ ${_f}"; _fail=$((_fail+1)); }
  done

  # settings.json parseable
  if python3 -c "import json; json.load(open('${STATE_DIR}/.claude-global/settings.json'))" 2>/dev/null; then
    echo "  ✅ settings.json valid"
  else
    echo "  ❌ settings.json Lesefehler"; _fail=$((_fail+1))
  fi

  # HA config check (same method as safe_write — curl/JSON, not ha CLI)
  if [[ -n "${SUPERVISOR_TOKEN:-}" ]]; then
    local _check_result
    _check_result=$(curl -s --max-time 10 -X POST -H "Authorization: Bearer ${SUPERVISOR_TOKEN}" \
      http://supervisor/core/check 2>/dev/null || echo '{"result":"unreachable"}')
    if echo "$_check_result" | grep -q '"result":"ok"'; then
      echo "  ✅ HA config valid"
    elif echo "$_check_result" | grep -q '"result":"unreachable"'; then
      echo "  ℹ️  HA config check nicht erreichbar (Timeout)"; _warn=$((_warn+1))
    else
      echo "  ❌ HA config invalid"; _fail=$((_fail+1))
      # Detail-Fehler extrahieren und anzeigen
      local _detail
      _detail=$(echo "$_check_result" | python3 -c "
import json,sys,re
try:
    msg = json.load(sys.stdin).get('message','')
    # 'Unable to read file ...' oder 'Invalid config ...' extrahieren
    for line in msg.split('\n'):
        line = line.strip()
        if line and ('Unable' in line or 'Invalid' in line or 'not found' in line or 'Error' in line):
            print('     ' + line[:120])
            break
except: pass
" 2>/dev/null)
      [[ -n "$_detail" ]] && echo "$_detail"
    fi
  else
    echo "  ⚠️  SUPERVISOR_TOKEN nicht gesetzt (nur in Claude Code verfuegbar)"; _warn=$((_warn+1))
  fi

  # Version consistency (P-06 simplified)
  local _v_bin _v_inst
  _v_bin=$(_get_version)
  _v_inst=$(cat "${STATE_DIR}/installed_version" 2>/dev/null || echo "?")
  if [[ "$_v_bin" == "$_v_inst" ]]; then
    echo "  ✅ Version: ${_v_bin}"
  else
    echo "  ❌ Versionsdrift: binary=${_v_bin} installed=${_v_inst}"; _fail=$((_fail+1))
  fi

  # Snapshot age hint
  if [[ -f "${STATE_DIR}/system-snapshot.json" ]]; then
    local _snap_ts
    _snap_ts=$(python3 -c "import json; print(json.load(open('${STATE_DIR}/system-snapshot.json')).get('timestamp','?'))" 2>/dev/null || echo "?")
    echo "  ✅ Snapshot: ${_snap_ts}"
    echo "     Tipp: lia health --diff (Vorher/Nachher-Vergleich)"
  else
    echo "  ⚠️  Kein Snapshot vorhanden"; _warn=$((_warn+1))
  fi

  echo ""
  if [[ $_fail -gt 0 ]]; then
    echo "❌ ${_fail} Fehler — reinstall.sh oder install.sh noetig"
    echo "-> Naechster Schritt: bash /config/.lily-agent/reinstall.sh"
    return 1
  elif [[ $_warn -gt 0 ]]; then
    echo "⚠️  OK mit ${_warn} Warnungen"
    echo "-> Naechster Schritt: lia context (Session-Ueberblick)"
  else
    echo "✅ Alles OK"
    echo "-> Naechster Schritt: lia context (Session-Ueberblick)"
  fi
}

_health_deep() {
  echo ""
  echo "  ══════════════════════════════════════════════"
  echo "  🔬 LiA Health Deep — Erweiterter System-Check"
  echo "  ══════════════════════════════════════════════"
  echo ""

  # ── Phase 1: Quick Health (Baseline) ──────────────────────────────
  echo "  ── Phase 1: Basis-Health ──"
  local _rc=0
  _health_quick || _rc=$?
  [[ $_rc -ne 0 ]] && { echo "  ❌ Basis-Health fehlgeschlagen — Deep-Check abgebrochen"; return 1; }
  echo ""

  # ── Phase 2: Automation Audit ─────────────────────────────────────
  echo "  ── Phase 2: Automation Audit ──"
  echo ""
  local _audit_tool
  _audit_tool=$(_find_tool "lia_audit.py") || { echo "  ⚠️  lia_audit.py nicht gefunden"; }

  if [[ -n "${_audit_tool:-}" && -n "${SUPERVISOR_TOKEN:-}" ]]; then
    local _audit_out
    _audit_out=$(python3 "$_audit_tool" --json 2>&1) || { echo "  ❌ Audit fehlgeschlagen: $_audit_out"; _audit_out="{}"; }
    local _audit_summary
    _audit_summary=$(echo "$_audit_out" | python3 -c "
import sys, json
try:
    d = json.load(sys.stdin)
    findings = d.get('findings', [])
    by_sev = {}
    for f in findings:
        s = f.get('severity', 'INFO')
        by_sev[s] = by_sev.get(s, 0) + 1
    total = len(findings)
    if total == 0:
        print('OK|0')
    else:
        parts = [f'{v} {k}' for k, v in sorted(by_sev.items())]
        print(f'WARN|{total}|' + ', '.join(parts))
except:
    print('ERROR|0')
" 2>/dev/null)
    local _a_status="${_audit_summary%%|*}"
    if [[ "$_a_status" == "OK" ]]; then
      echo "  ✅ Keine Audit-Findings"
    elif [[ "$_a_status" == "WARN" ]]; then
      local _a_detail="${_audit_summary#*|*|}"
      local _a_count="${_audit_summary#*|}"; _a_count="${_a_count%%|*}"
      echo "  ⚠️  ${_a_count} Audit-Findings: ${_a_detail}"
      echo "     Details: lia audit"
    else
      echo "  ⚠️  Audit konnte nicht ausgefuehrt werden"
    fi
  elif [[ -z "${SUPERVISOR_TOKEN:-}" ]]; then
    echo "  ⚠️  Kein SUPERVISOR_TOKEN — Audit uebersprungen"
  fi
  echo ""

  # ── Phase 3: Energy Check ─────────────────────────────────────────
  echo "  ── Phase 3: Energy Dashboard ──"
  echo ""
  local _energy_tool
  _energy_tool=$(_find_tool "lia_energy_check.py") || { echo "  ⚠️  lia_energy_check.py nicht gefunden"; }

  if [[ -n "${_energy_tool:-}" && -n "${SUPERVISOR_TOKEN:-}" ]]; then
    local _energy_out
    _energy_out=$(python3 "$_energy_tool" --json 2>&1) || { echo "  ❌ Energy-Check fehlgeschlagen: $_energy_out"; _energy_out="{}"; }
    local _energy_count
    _energy_count=$(echo "$_energy_out" | python3 -c "
import sys, json
try:
    d = json.load(sys.stdin)
    print(len(d.get('findings', [])))
except:
    print('0')
" 2>/dev/null)

    if [[ "${_energy_count:-0}" =~ ^[0-9]+$ ]] && [[ "$_energy_count" -gt 0 ]]; then
      echo "  ⚠️  ${_energy_count} Energy-Findings"
      echo "     Details: lia energy-check"
    else
      echo "  ✅ Energy Dashboard sauber"
    fi
  elif [[ -z "${SUPERVISOR_TOKEN:-}" ]]; then
    echo "  ⚠️  Kein SUPERVISOR_TOKEN — Energy-Check uebersprungen"
  fi
  echo ""

  # ── Phase 4: Dashboard Check ──────────────────────────────────────
  echo "  ── Phase 4: Dashboard Integritaet ──"
  echo ""
  local _dash_tool
  _dash_tool=$(_find_tool "lia_dashboard_check.py") || { echo "  ⚠️  lia_dashboard_check.py nicht gefunden"; }

  if [[ -n "${_dash_tool:-}" && -n "${SUPERVISOR_TOKEN:-}" ]]; then
    local _dash_out
    _dash_out=$(python3 "$_dash_tool" --json 2>&1) || { echo "  ❌ Dashboard-Check fehlgeschlagen: $_dash_out"; _dash_out="{}"; }
    local _dash_count
    _dash_count=$(echo "$_dash_out" | python3 -c "
import sys, json
try:
    d = json.load(sys.stdin)
    dead = len(d.get('dead_entities', []))
    dupes = len(d.get('duplicate_refs', []))
    print(dead + dupes)
except:
    print('0')
" 2>/dev/null)

    if [[ "${_dash_count:-0}" =~ ^[0-9]+$ ]] && [[ "$_dash_count" -gt 0 ]]; then
      echo "  ⚠️  ${_dash_count} Dashboard-Probleme (tote Entities / Duplikate)"
      echo "     Details: lia dashboard check"
    else
      echo "  ✅ Dashboards sauber"
    fi
  elif [[ -z "${SUPERVISOR_TOKEN:-}" ]]; then
    echo "  ⚠️  Kein SUPERVISOR_TOKEN — Dashboard-Check uebersprungen"
  fi
  echo ""

  # ── Phase 5: Update-Risiken ───────────────────────────────────────
  echo "  ── Phase 5: Update-Risiken ──"
  echo ""
  # Delegate to update-check (if available)
  if type cmd_update_check &>/dev/null; then
    # Already loaded — just summarize syntax/deprecation counts
    echo "  → Fuer Details: lia update-check"
  else
    _load "${_CMD_DIR}/update-check.sh" 2>/dev/null
    if type cmd_update_check &>/dev/null; then
      echo "  → Fuer Details: lia update-check"
    else
      echo "  ⚠️  update-check.sh nicht verfuegbar"
    fi
  fi

  echo ""
  echo "  ══════════════════════════════════════════════"
  echo "  Deep-Check abgeschlossen."
  echo "  ══════════════════════════════════════════════"
  echo ""
}

_health_diff() {
  local _snapshot="${STATE_DIR}/system-snapshot.json"

  if [[ ! -f "$_snapshot" ]]; then
    echo "❌ Kein Baseline-Snapshot: $_snapshot"
    echo "   chronicler.sh wird beim Session-Start ausgefuehrt."
    return 1
  fi

  if [[ -z "${SUPERVISOR_TOKEN:-}" ]]; then
    echo "❌ SUPERVISOR_TOKEN nicht gesetzt — nur in Claude Code verfuegbar"
    return 1
  fi

  local _diff_tool
  _diff_tool=$(_find_tool "lia_health_diff.py") || { echo "❌ lia_health_diff.py nicht gefunden"; return 1; }
  LIA_SNAPSHOT="$_snapshot" python3 "$_diff_tool"
}
