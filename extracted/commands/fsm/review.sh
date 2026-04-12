#!/bin/bash
# commands/fsm/review.sh — lily-agent FSM sub-command



_fsm_review() {
    _fsm_header
    [[ -z "$FSM_FILE" ]] && { _err "Usage: lia fsm review <datei.yaml>"; return 1; }
    [[ ! -f "$FSM_FILE" ]] && { _err "Datei nicht gefunden: $FSM_FILE"; return 1; }

    echo "## FSM-Review: $(basename "$FSM_FILE")"
    echo ""

    # ── Level klassifizieren — shared function aus scan.sh (eliminiert Drift) ──
    # Source scan.sh for _fsm_classify (sets LEVEL as global)
    source "${_FSM_DIR}/scan.sh" || { _err "scan.sh nicht ladbar"; return 1; }
    _fsm_classify "$@" > /dev/null 2>&1 || true

    echo "**Einstufung:**"
    echo "| Achse | Wert |"
    echo "|---|---|"
    echo "| FIL-Level (aktuell) | L${LEVEL} |"

    # Protokoll-Profil ermitteln
    RF="RF-A0"
    grep -qiE "hmip|homematic|bidcos" "$FSM_FILE" && RF="RF-A3"
    grep -qiE "zigbee|zb|zha|z2m"   "$FSM_FILE" && RF="RF-A1"
    TP="TP-RF"
    grep -qi "knx"                     "$FSM_FILE" && TP="TP-B1"
    grep -qiE "esphome|shelly|tasmota" "$FSM_FILE" && TP="TP-IP1"

    echo "| RF-Profil | ${RF} |"
    echo "| TP-Profil | ${TP} |"
    echo ""

    # Anti-Patterns (v0.9.2 konform)
    echo "**Erkannte Anti-Patterns:**"
    AP_COUNT=0
    _ap() {
      local sev="$1" code="$2" desc="$3" fix="$4"
      echo "- [${sev}] ${code} — ${desc} → ${fix}"
      AP_COUNT=$(( AP_COUNT + 1 ))
    }

    # S-4: AP-10 via YAML-Parser (initial: in input_number ist korrekt)
    if [[ $_HAS_PYYAML -eq 1 ]]; then
    _REV_AP10=$(python3 -c "
import yaml, sys
try:
    doc = yaml.safe_load(open(sys.argv[1]))
    sel = doc.get('input_select', {}) if isinstance(doc, dict) else {}
    bad = [k for k,v in (sel.items() if isinstance(sel,dict) else []) if isinstance(v,dict) and 'initial' in v]
    print(','.join(bad)) if bad else None
except Exception: pass
" "$FSM_FILE" 2>/dev/null || true)
    [[ -n "$_REV_AP10" ]] && _ap KRITISCH AP-10 "initial: in input_select ($_REV_AP10)" "initial: aus input_select entfernen"
    fi
    grep -qE "trigger:[[:space:]]*homeassistant_started" "$FSM_FILE" && _ap KRITISCH AP-05 "trigger: homeassistant_started (ungültig)" "trigger: event + event_type: homeassistant_started"
    # AP-01: delay: mit Ausnahme für Bus-Sequenzierung ≤2s
    if grep -q "delay:" "$FSM_FILE" 2>/dev/null; then
      LONG_D=$(grep "delay:" "$FSM_FILE" | grep -vE "delay:[[:space:]]+[\"']?0:00:0[0-2][\"']?" 2>/dev/null || true)
      [[ -n "$LONG_D" ]] && _ap KRITISCH AP-01 "delay: als Timeout"          "timer.* + mode: queued"
    fi
    grep -qE "^[[:space:]]+service:"     "$FSM_FILE" && _ap MITTEL   AP-04 "service: veraltet"             "action: verwenden"
    ! grep -q "not_from:"       "$FSM_FILE" && _ap HOCH     AP-03 "not_from: fehlt an allen state-Triggern"  "not_from: [unavailable, unknown]"
    grep -q "timer\.start"      "$FSM_FILE" && \
      ! grep -q "timer\.cancel" "$FSM_FILE" && _ap HOCH     AP-09 "timer.cancel fehlt"            "vor jedem timer.start cancel einfügen"
    grep -q "continue_on_error: true" "$FSM_FILE" 2>/dev/null && \
      _ap HOCH AP-16 "continue_on_error: true gefunden" "Im FSM-Kern entfernen, nur Nebeneffekte OK"
    [[ $AP_COUNT -eq 0 ]] && echo "- Keine Anti-Patterns gefunden ✅"

    echo ""

    # ── Use-Case-Gate: Ziel-Level-Empfehlung — v0.9.2 normkonform ─
    # Standard: NIEMALS pauschal auf L3+ hochstufen ohne Use-Case-Bewertung
    # L0/L1 bleiben korrekte Empfehlungen für einfache Fälle
    echo "**Use-Case-Bewertung (v0.9.2 — Entscheidungsbaum):**"
    _UC_MANUAL=false;   grep -qi "MANUAL_ON\|MANUAL_OFF\|override" "$FSM_FILE" 2>/dev/null && _UC_MANUAL=true
    _UC_MULTI_STATE=false; grep -q "input_select\|ACTIVE\|COOLDOWN" "$FSM_FILE" 2>/dev/null && _UC_MULTI_STATE=true
    _UC_RESTART=false; grep -q "homeassistant_started\|restore:" "$FSM_FILE" 2>/dev/null && _UC_RESTART=true
    _UC_UNAVAIL=false; grep -q "not_from:\|unavailable" "$FSM_FILE" 2>/dev/null && _UC_UNAVAIL=true

    _REC_LEVEL=0
    if [[ "$_UC_MULTI_STATE" == true ]]; then _REC_LEVEL=2; fi
    if [[ "$_UC_MANUAL" == true ]];      then _REC_LEVEL=2; fi
    if [[ "$_UC_RESTART" == true ]];     then _REC_LEVEL=$(( _REC_LEVEL < 3 ? 3 : _REC_LEVEL )); fi
    if [[ "$_UC_UNAVAIL" == true ]];     then _REC_LEVEL=$(( _REC_LEVEL < 3 ? 3 : _REC_LEVEL )); fi
    echo "  Manueller Override benötigt:  $( [[ $_UC_MANUAL == true ]] && echo 'ja → min. L2' || echo 'nein')"
    echo "  Mehrere FSM-Zustände:         $( [[ $_UC_MULTI_STATE == true ]] && echo 'ja → min. L2' || echo 'nein — L0 reicht')"
    echo "  Neustart-Robustheit benötigt: $( [[ $_UC_RESTART == true ]] && echo 'ja → min. L3' || echo 'nein')"
    echo "  Sensor kann unavailable gehen:$( [[ $_UC_UNAVAIL == true ]] && echo 'ja → min. L3' || echo 'nein')"
    echo ""
    # Empfohlenes Ziel-Level ist max(aktuell_erkannt, use-case-minimum) — KEIN pauschales L3+
    _TARGET_LEVEL=$(( LEVEL > _REC_LEVEL ? LEVEL : _REC_LEVEL ))
    echo "**Empfohlenes Ziel-Level:** L${_TARGET_LEVEL}"
    if [[ $_TARGET_LEVEL -le 1 ]]; then
      echo "  → L0/L1: FSM Over-Engineering für diesen Use Case. Vereinfachen empfohlen."
    elif [[ $_TARGET_LEVEL -eq 2 ]]; then
      echo "  → L2: input_select + timer + mode: queued + MANUAL-States ausreichend."
    elif [[ $_TARGET_LEVEL -eq 3 ]]; then
      echo "  → L3: + homeassistant_started + 10-Fall-Reconciliation + sensor_dead_time"
    else
      echo "  → L${_TARGET_LEVEL}: Schichten-Trennung / Event-Bus / Harel-Konzept"
    fi
    echo ""
    echo "**Validierungsschritte:**"
    echo "1. \`lia fsm validate $(basename "$FSM_FILE")\`"
    echo "2. ha core check"
    echo "3. Smoke-Test: Sensor manuell triggern → State prüfen"
    echo ""
    echo "**system-info.md aktualisieren:** ja — FSM-Inventar Abschnitt"
    echo ""
    return 0

}

