#!/bin/bash
# commands/fsm/validate.sh — lily-agent FSM sub-command



_fsm_validate() {
    _fsm_header
    [[ -z "$FSM_FILE" ]] && { _err "Usage: lia fsm validate <datei.yaml>"; return 1; }
    [[ ! -f "$FSM_FILE" ]] && { _err "Datei nicht gefunden: $FSM_FILE"; return 1; }

    echo "Validiere: $FSM_FILE  (Standard v0.9.2)"
    echo ""
    FAIL=0

    # Kritische Pflichtregeln (FAIL bei Verletzung)
    # AP-10: initial: in input_select (NICHT input_number — dort korrekt)
    if [[ $_HAS_PYYAML -eq 1 ]]; then
    AP10_V=$(python3 -c "
import yaml, sys
try:
    doc = yaml.safe_load(open(sys.argv[1]))
    sel = doc.get('input_select', {}) if isinstance(doc, dict) else {}
    bad = [k for k,v in (sel.items() if isinstance(sel,dict) else []) if isinstance(v,dict) and 'initial' in v]
    print(','.join(bad)) if bad else None
except Exception: pass
" "$FSM_FILE" 2>/dev/null || true)
    [[ -n "$AP10_V" ]] && { _err "AP-10 KRITISCH: initial: in input_select ($AP10_V) → entfernen (blockiert State-Restore)"; FAIL=1; } || _ok "AP-10: kein initial: in input_select"
    else
      _wrn "AP-10: übersprungen (PyYAML fehlt)"
    fi
    # AP-05: trigger: homeassistant_started ist ungültig (beide anderen Syntaxen OK)
    if grep -qE "trigger:[[:space:]]*homeassistant_started" "$FSM_FILE" 2>/dev/null; then
      _err "AP-05 KRITISCH: trigger: homeassistant_started ist ungültig → trigger: event + event_type: homeassistant_started"
      FAIL=1
    else
      _ok "AP-05: kein ungültiger homeassistant_started Trigger"
    fi

    # AP-01: delay: > 2s + mode: restart → Race Condition (same logic as scan)
    if grep -q "delay:" "$FSM_FILE" 2>/dev/null; then
      LONG_DELAY=$(grep "delay:" "$FSM_FILE" | grep -vE "delay:[[:space:]]+[\"']?0:00:0[0-2][\"']?" 2>/dev/null || true)
      if [[ -n "$LONG_DELAY" ]] && grep -q "mode: restart" "$FSM_FILE" 2>/dev/null; then
        _err "AP-01 KRITISCH: delay: > 2s + mode: restart → timer.* + mode: queued verwenden"
        FAIL=1
      elif [[ -n "$LONG_DELAY" ]]; then
        _wrn "AP-01: delay: > 2s vorhanden — prüfen ob timer.* besser wäre"
      else
        _ok "AP-01: delay: nur für Bus-Sequenzierung ≤2s (OK)"
      fi
    else
      _ok "AP-01: kein delay:"
    fi

    # Timer-Invariante
    if grep -q "timer\.start" "$FSM_FILE" && ! grep -q "timer\.cancel" "$FSM_FILE"; then
      _err "AP-09: timer.start ohne timer.cancel — Timer-Invariante verletzt"; FAIL=1
    else
      _ok "AP-09: timer.cancel vorhanden"
    fi

    # Veraltete Syntax
    grep -qE "^[[:space:]]+service:" "$FSM_FILE" && _wrn "AP-04: veraltete service: Syntax (action: verwenden)" || _ok "AP-04: keine veralteten service: Aufrufe"

    # Reconnect-Schutz
    grep -q "not_from:"     "$FSM_FILE" && _ok "AP-03: not_from: vorhanden" || _wrn "AP-03: not_from: fehlt — Sensor-Reconnect prüfen (HOCH bei RF/WLAN)"

    # AP-16: continue_on_error im FSM-Kern
    if grep -q "continue_on_error: true" "$FSM_FILE" 2>/dev/null; then
      _wrn "AP-16: continue_on_error: true gefunden — nur in Nebeneffekten erlaubt (nicht in input_select/Hardware-Actions)"
    else
      _ok "AP-16: kein continue_on_error im Kern"
    fi

    # BP-1: Idempotenz-Prüfung (ab L2 Pflicht)
    if grep -q "input_select" "$FSM_FILE" 2>/dev/null; then
      if ! grep -qE "states\(.*\)[[:space:]]*(!=|==|not in)" "$FSM_FILE" 2>/dev/null; then
        _wrn "BP-1: Idempotenz nicht erkennbar — Licht/Switch nur schalten wenn Ist ≠ Ziel"
      else
        _ok "BP-1: Idempotenz-Bedingung vorhanden"
      fi
    fi

    # trigger.id Pattern (empfohlen für L2+)
    if grep -q "input_select" "$FSM_FILE" 2>/dev/null; then
      if grep -q "trigger:" "$FSM_FILE" && ! grep -qE "^[[:space:]]+id:" "$FSM_FILE" 2>/dev/null; then
        _wrn "Implementierung: trigger.id Pattern fehlt — choose: ohne id: ist fehleranfälliger"
      else
        _ok "trigger.id Pattern vorhanden"
      fi
    fi

    # ha core check
    echo ""
    echo "── ha core check ──"
    if [[ -n "${SUPERVISOR_TOKEN:-}" ]]; then
      R=$(curl -s -X POST -H "Authorization: Bearer ${SUPERVISOR_TOKEN}" \
        http://supervisor/core/check 2>/dev/null) || {
        _err "ha core check nicht erreichbar"
        FAIL=1
        return $FAIL
      }
      printf '%s\n' "$R" | grep -q '"result":"ok"' && _ok "HA Config: OK" || { _err "HA Config: FEHLER — $R"; FAIL=1; }
    else
      _wrn "SUPERVISOR_TOKEN nicht gesetzt — Config-Check übersprungen"
    fi

    echo ""
    [[ $FAIL -eq 0 ]] && _ok "Validierung bestanden (v0.9.2)" || _err "Validierung FEHLGESCHLAGEN — Kritische Fehler beheben vor HA-Reload"
    return $FAIL

}

