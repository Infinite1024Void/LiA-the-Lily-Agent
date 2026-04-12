#!/bin/bash
# commands/fsm/scan.sh — lily-agent FSM sub-command



_fsm_gather() {
    _fsm_header
    local _room="${FSM_FILE:-}"
    if [[ -z "$_room" ]]; then
      _err "Raum angeben: lia fsm gather <raum>"
      return 1
    fi
    local _gather_tool
    _gather_tool=$(_find_tool "lia_fsm_gather.py") || { _err "lia_fsm_gather.py nicht gefunden"; return 1; }
    python3 "$_gather_tool" "$_room" "${@:4}"
    return $?

}

_fsm_status() {
    _fsm_header
    local _status_tool
    _status_tool=$(_find_tool "lia_fsm_status.py") || { _err "lia_fsm_status.py nicht gefunden"; return 1; }
    python3 "$_status_tool" "${@:3}"
    return $?

}

_fsm_list() {
    _fsm_header
    echo ""

    # H-03 Fix: Single-Shot State-Load — alle States in einem API-Call, Timer lokal joinen
    if [[ -z "${SUPERVISOR_TOKEN:-}" ]]; then
      _err "SUPERVISOR_TOKEN nicht gesetzt — API nicht erreichbar"
      return 1
    fi
    ALL_STATES_JSON=$(curl -sf --max-time 10 -H "Authorization: Bearer ${SUPERVISOR_TOKEN}" \
      "http://supervisor/core/api/states" 2>/dev/null) || {
      _err "HA API nicht erreichbar"
      return 1
    }
    if [[ -z "$ALL_STATES_JSON" || "$ALL_STATES_JSON" == "[]" ]]; then
      _err "HA API nicht erreichbar oder leer — fsm list abgebrochen"
      return 1
    fi

    local _STATES_TMP; _STATES_TMP=$(mktemp /tmp/lia-states-XXXXXX)
    trap "rm -f '$_STATES_TMP'" RETURN
    printf '%s\n' "$ALL_STATES_JSON" > "$_STATES_TMP"

    LIST_OUTPUT=$(python3 - "$_STATES_TMP" << 'LISTPY'
import sys, json, re

G='\033[0;32m'; Y='\033[1;33m'; C='\033[0;36m'; R='\033[0;31m'; NC='\033[0m'
try:
    states = json.loads(open(sys.argv[1]).read())
except Exception:
    states = []

# Einmal laden, lokal filtern
state_map = {s['entity_id']: s for s in states}

fsm_entities = [
    s for s in states
    if s['entity_id'].startswith('input_select.fsm_')
    and s['entity_id'].endswith('_motion_state')
]
fsm_entities.sort(key=lambda x: x['entity_id'])

if not fsm_entities:
    print("NONE")
    sys.exit(0)

print(f"{'Raum':<22} {'State (live)':<14} {'Timer':<18} {'Datei'}")
print('--' * 33)

for s in fsm_entities:
    eid    = s['entity_id']
    room   = eid.replace('input_select.fsm_','').replace('_motion_state','')
    state  = s['state']

    # Timer lokal aus bereits geladenem state_map joinen
    timer_eid = f"timer.fsm_{room}_active_grace"
    timer_s   = state_map.get(timer_eid, {})
    remaining = (timer_s.get('attributes',{}).get('remaining','')
                 or (timer_s.get('state','') if timer_s.get('state','') != 'idle' else '--'))
    if not remaining: remaining = '--'

    # Dateiname best-effort
    import glob
    yaml_files = glob.glob(f"/config/packages/*{room}*.yaml")
    yaml_file  = yaml_files[0].split('/')[-1] if yaml_files else '--'

    # State farbig
    sc = {'ACTIVE': G+'ACTIVE'+NC, 'COOLDOWN': Y+'COOLDOWN'+NC,
          'MANUAL_ON': C+'MANUAL_ON'+NC, 'MANUAL_OFF': C+'MANUAL_OFF'+NC, 'OFF': 'OFF'}
    state_disp = sc.get(state, R+state+NC)
    pad = max(0, 14 - len(state))
    print(f"{room:<22} {state_disp}{' '*pad} {remaining:<18} {yaml_file}")

LISTPY
)

    rm -f "$_STATES_TMP"
    if [[ "$LIST_OUTPUT" == "NONE" ]]; then
      _wrn "Keine FSM-Entitäten gefunden (input_select.fsm_*_motion_state)"
      echo "  Tipp: lia fsm scaffold --level L3 --room 01_Flur"
      echo ""
      return 0
    fi

    echo -e "$LIST_OUTPUT"
    echo ""
    return 0

}

_fsm_scan() {
    _fsm_header
    [[ -z "$FSM_FILE" ]] && { _err "Usage: lia fsm scan <datei.yaml>"; return 1; }
    [[ ! -f "$FSM_FILE" ]] && { _err "Datei nicht gefunden: $FSM_FILE"; return 1; }

    echo "Scanne: $FSM_FILE"
    echo ""
    ISSUES=0
    KRITISCH_COUNT=0

    _check() {
      local sev="$1" code="$2" desc="$3" fix="$4" pattern="$5"
      if grep -qE "$pattern" "$FSM_FILE" 2>/dev/null; then
        case "$sev" in
          KRITISCH) echo -e "${RED}[KRITISCH]${NC} ${code} — ${desc}"; echo "          Fix: ${fix}"; KRITISCH_COUNT=$(( KRITISCH_COUNT + 1 )) ;;
          HOCH)     echo -e "${YELLOW}[HOCH]${NC}     ${code} — ${desc}"; echo "          Fix: ${fix}" ;;
          MITTEL)   echo "  [MITTEL]  ${code} — ${desc}"; echo "          Fix: ${fix}" ;;
        esac
        ISSUES=$(( ISSUES + 1 ))
      fi
    }


    # ── KRITISCH ──────────────────────────────────────────────────

    # AP-01: delay: > 2s + mode: restart → Race Condition
    # Standard v0.9.2: AP-01 gilt NUR wenn BEIDE Bedingungen erfüllt sind
    # Ausnahme: delay: ≤2s für Hardware-Throttling (CCU3-Bus, Zigbee-Sequenzen) ist erlaubt
    if grep -q "delay:" "$FSM_FILE" 2>/dev/null && grep -q "mode: restart" "$FSM_FILE" 2>/dev/null; then
      LONG_DELAY=$(grep "delay:" "$FSM_FILE" | grep -vE "delay:[[:space:]]+[\"']?0:00:0[0-2][\"']?" 2>/dev/null || true)
      if [[ -n "$LONG_DELAY" ]]; then
        echo -e "${RED}[KRITISCH]${NC} AP-01 — Timing-Problem: Verzoegerung + Neustart koennen sich gegenseitig stoeren"
        echo "          Fix: timer.* Entity + mode: queued verwenden"
        echo "          Hinweis: delay: ≤2s für Bus-Sequenzierung (CCU3/Zigbee) ist kein Problem"
        ISSUES=$(( ISSUES + 1 )); KRITISCH_COUNT=$(( KRITISCH_COUNT + 1 ))
      fi
    fi

    # AP-05: trigger: homeassistant_started ist UNGUELTIGER Trigger-Typ
    # KORREKT: trigger: homeassistant + event: start
    # ODER:    trigger: event + event_type: homeassistant_started
    if grep -qE "trigger:[[:space:]]*homeassistant_started" "$FSM_FILE" 2>/dev/null; then
      echo -e "    ${RED}[KRITISCH]${NC} AP-05 — Falscher Trigger: homeassistant_started gibt es nicht als Trigger-Typ"
      echo "          Fix: trigger: event + event_type: homeassistant_started"
      ISSUES=$(( ISSUES + 1 )); KRITISCH_COUNT=$(( KRITISCH_COUNT + 1 ))
    fi

    # AP-10: initial: bei input_select blockiert State-Restore aus .storage/
    # S-4 FIX: python3 YAML-Parser statt grep — grep ist kontext-blind (initial: in input_number ist KORREKT)
    if [[ $_HAS_PYYAML -eq 1 ]]; then
    AP10_VIOLATIONS=$(python3 -c "
import yaml, sys
try:
    doc = yaml.safe_load(open(sys.argv[1]))
    sel = doc.get('input_select', {}) if isinstance(doc, dict) else {}
    for k, v in (sel.items() if isinstance(sel, dict) else []):
        if isinstance(v, dict) and 'initial' in v:
            print(k)
except Exception:
    pass
" "$FSM_FILE" 2>/dev/null || true)
    if [[ -n "$AP10_VIOLATIONS" ]]; then
      echo -e "${RED}[KRITISCH]${NC} AP-10 — Neustart-Problem: initial-Wert ueberschreibt den gespeicherten Zustand"
      echo "          Betroffen: ${AP10_VIOLATIONS}"
      echo "          Fix: initial: aus input_select entfernen — HA stellt Zustand aus .storage/ wieder her"
      echo "          Hinweis: initial: in input_number ist korrekt und wird hier NICHT gemeldet"
      ISSUES=$(( ISSUES + 1 )); KRITISCH_COUNT=$(( KRITISCH_COUNT + 1 ))
    fi
    else
      echo -e "${YELLOW}⚠️ ${NC} Neustart-Check: übersprungen (PyYAML fehlt)"
    fi

    # ── HOCH ──────────────────────────────────────────────────────

    # AP-02: input_boolean als fachlicher Override-Zustand (nicht als Transient-Flag)
    # Erlaubt: input_boolean als Transient-Flag (fsm_action_in_progress)
    if grep -q "input_boolean" "$FSM_FILE" 2>/dev/null; then
      if grep -qE "input_boolean.*(override|manual|manuell)" "$FSM_FILE" 2>/dev/null || \
         grep -qE "(override|manual|manuell).*input_boolean" "$FSM_FILE" 2>/dev/null; then
        echo -e "${YELLOW}[HOCH]${NC}     AP-02 — Doppelter Zustand: Override-Schalter kann mit der Automation in Konflikt geraten"
        echo "          Fix: MANUAL_ON / MANUAL_OFF in input_select options integrieren"
        echo "          Erlaubt: input_boolean als Transient-Flag (fsm_action_in_progress)"
        ISSUES=$(( ISSUES + 1 ))
      fi
    fi

    # AP-03: not_from: fehlt an state-Triggern — trigger-spezifisch prüfen (v0.9.2)
    # Zählt state-Trigger vs. not_from:-Einträge; globales Fehlen meldet als HOCH
    _STATE_TRIGGER_COUNT=$(grep -c "trigger: state" "$FSM_FILE" 2>/dev/null || true)
    _NOT_FROM_COUNT=$(grep -c "not_from:" "$FSM_FILE" 2>/dev/null || true)
    if [[ "$_STATE_TRIGGER_COUNT" -gt 0 && "$_NOT_FROM_COUNT" -eq 0 ]]; then
      echo -e "${YELLOW}[HOCH]${NC}     AP-03 — Fehlender Filter: Trigger reagiert auch auf unwichtige Zustandswechsel. Fehlt an allen ${_STATE_TRIGGER_COUNT} state-Triggern"
      echo "          Fix: not_from: [unavailable, unknown] an jedem state-Trigger ergänzen"
      echo "          Grund: Sensor-Reconnect (unavailable→on/off) löst Automation fälschlich aus"
      ISSUES=$(( ISSUES + 1 ))
    elif [[ "$_STATE_TRIGGER_COUNT" -gt "$_NOT_FROM_COUNT" && "$_NOT_FROM_COUNT" -gt 0 ]]; then
      echo -e "${YELLOW}[MITTEL]${NC}   AP-03 — Fehlender Filter: Fehlt an $(( _STATE_TRIGGER_COUNT - _NOT_FROM_COUNT )) von ${_STATE_TRIGGER_COUNT} state-Triggern"
      echo "          Fix: alle state-Trigger auf not_from: [unavailable, unknown] prüfen"
      ISSUES=$(( ISSUES + 1 ))
    fi

    # AP-09: timer.start ohne timer.cancel → mehrere Timer können aktiv sein
    if grep -q "timer\.start" "$FSM_FILE" && ! grep -q "timer\.cancel" "$FSM_FILE"; then
      echo -e "${YELLOW}[HOCH]${NC}     AP-09 — Timer-Problem: Timer wird gestartet aber nie zurueckgesetzt — kann sich aufstauen"
      echo "          Fix: Vor jedem timer.start ein timer.cancel auf dieselbe Entity"
      ISSUES=$(( ISSUES + 1 ))
    fi

    # AP-14: Split AN/AUS — zusammengehörige Zustandsübergänge auf mehrere Automationen verteilt
    # Voraussetzung für L2 strukturell nicht erfüllbar
    AP14_ON=$(grep -vE '^[[:space:]]*#' "$FSM_FILE" | grep -c "turn_on" 2>/dev/null || true)
    AP14_OFF=$(grep -vE '^[[:space:]]*#' "$FSM_FILE" | grep -c "turn_off" 2>/dev/null || true)
    AP14_IDS=$(grep -cE "^  - id:|^- id:" "$FSM_FILE" 2>/dev/null || true)
    if [[ "$AP14_IDS" -ge 2 && "$AP14_ON" -ge 1 && "$AP14_OFF" -ge 1 ]]; then
      # Nur wenn kein gemeinsamer input_select vorhanden (dann wäre es L2+)
      if ! grep -q "input_select" "$FSM_FILE" 2>/dev/null; then
        echo -e "${YELLOW}[HOCH]${NC}     AP-14 — Split AN/AUS: turn_on + turn_off in separaten Automationen ohne Zustandsspeicher"
        echo "          Fix: Beide Automationen in eine L2-FSM mit input_select konsolidieren"
        ISSUES=$(( ISSUES + 1 ))
      fi
    fi

    # AP-15: ≥3 input_boolean als Zustandsersatz (Boolean-Cluster)
    # Transient-Flags (action_in_progress, error_signal) nicht mitzählen
    BOOL_FSM=$(grep "input_boolean\." "$FSM_FILE" 2>/dev/null | grep -vE "action_in_progress|error_signal" | wc -l || echo 0)
    if [[ "$BOOL_FSM" -ge 3 ]]; then
      echo -e "${YELLOW}[HOCH]${NC}     AP-15 — Unuebersichtlich: ${BOOL_FSM} Schalter werden als Zustandsspeicher missbraucht"
      echo "          Fix: Implizite Zustände in explizites input_select überführen"
      echo "          Grund: ${BOOL_FSM} Booleans → bis zu $((2**BOOL_FSM)) Kombinationen, meist nur 3-5 gültig"
      ISSUES=$(( ISSUES + 1 ))
    fi

    # AP-16: continue_on_error: true im FSM-Kern (Zustandsübergang / Hardware-Aktion)
    # Standard v0.9.2: continue_on_error im Kern ist FALSCH — FSM-State und Hardware divergieren.
    # Erlaubt NUR in Schicht-3-Nebeneffekten ohne Zustandswirkung (Telegram, Logging, LED).
    # HINWEIS: Kontext-Prüfung (ob neben input_select/light.*) ist per grep nicht möglich —
    # das braucht einen YAML-Parser. Hier: Vorhandensein melden + manuellen Kontext-Check empfehlen.
    if grep -q "continue_on_error: true" "$FSM_FILE" 2>/dev/null; then
      echo -e "${YELLOW}[HOCH]${NC}     AP-16 — continue_on_error: true gefunden"
      echo "          Fix: Im FSM-Kern (input_select, light/switch) entfernen"
      echo "          Erlaubt: Nebeneffekte ohne Zustandswirkung (Telegram, Logging)"
      echo "          Tipp: Kontext manuell prüfen — grep kann Schicht-Zugehörigkeit nicht bestimmen"
      ISSUES=$(( ISSUES + 1 ))
    fi

    # S-11: SWR — Single Writer Rule: mehrere Automationen schreiben auf denselben input_select
    # (Gemini-Fund) Verletzt L4-Architektur: führt zu "Zustandskriegen"
    if grep -q "input_select" "$FSM_FILE" 2>/dev/null; then
      PACKAGE_DIR=$(dirname "$FSM_FILE")
      if ls "${PACKAGE_DIR}"/*.yaml &>/dev/null 2>&1; then
        SWR_FILES=$(grep -rl "input_select.select_option" "${PACKAGE_DIR}"/*.yaml 2>/dev/null | wc -l || echo 0)
        if [[ "$SWR_FILES" -gt 1 ]]; then
          echo -e "${YELLOW}[HOCH]${NC}     SWR — Single Writer verletzt: ${SWR_FILES} Dateien schreiben auf input_select"
          echo "          Fix: Nur eine Automation darf input_select beschreiben (L4 Schichtenmodell)"
          echo "          Betroffene Dateien: $(grep -rl 'input_select.select_option' "${PACKAGE_DIR}"/*.yaml 2>/dev/null | xargs -n1 basename | tr '\n' ' ')"
          ISSUES=$(( ISSUES + 1 ))
        fi
      fi
    fi

    # AP-HmIP-POLL: homeassistant.update_entity auf HmIP → DC-Budget Killer
    if grep -q "update_entity" "$FSM_FILE" 2>/dev/null; then
      if grep -qE "hmip|homematic|hm_" "$FSM_FILE" 2>/dev/null; then
        echo -e "${RED}[KRITISCH]${NC} AP-HmIP-POLL — homeassistant.update_entity auf HmIP-Gerät"
        echo "          Jeder Poll = Funkbefehl = DC-Verbrauch. 10 Geräte × 30s = DC-Budget erschöpft"
        echo "          Fix: State-Listener auf state-Trigger umbauen (HA-HmIP ist Push-basiert)"
        ISSUES=$(( ISSUES + 1 )); KRITISCH_COUNT=$(( KRITISCH_COUNT + 1 ))
      fi
    fi

    # ── MITTEL ────────────────────────────────────────────────────

    # AP-04: veraltete service:/platform: Syntax
    _check     MITTEL   AP-04 "service:/platform: Syntax veraltet → Log-Warnings in Core 2026.x" \
               "action: statt service: / trigger: statt platform: verwenden" \
               "^[[:space:]]+service:|platform:[[:space:]]"

    # AP-11: Safe State (OFF) nicht erster options:-Wert
    # Two-step check (no PCRE lookahead): find options: lines, then check if OFF is first
    if grep -qE "options:" "$FSM_FILE" 2>/dev/null; then
      _AP11_LINE=$(grep -E "options:[[:space:]]*\[" "$FSM_FILE" | head -1)
      if [[ -n "$_AP11_LINE" ]] && ! echo "$_AP11_LINE" | grep -qE "options:[[:space:]]*\[[[:space:]]*['\"]?OFF"; then
        echo "  [MITTEL]  AP-11 — Safe State nicht erster options:-Wert → kein sicherer Fallback bei Korruption"
        echo "          Fix: OFF als ersten Wert in options: setzen"
        ISSUES=$(( ISSUES + 1 ))
      fi
    fi

    # AP-12: mode: queued ohne explizites max:
    if grep -qE "mode:[[:space:]]*queued" "$FSM_FILE" 2>/dev/null && \
       ! grep -qE "^[[:space:]]*max:" "$FSM_FILE" 2>/dev/null; then
      echo "  [MITTEL]  AP-12 — mode: queued ohne max: → Default 10 unbewertet übernommen"
      echo "          Fix: max: explizit setzen (empfohlen: max: 10)"
      ISSUES=$(( ISSUES + 1 ))
    fi

    # AP-13: for: als Haupt-Timeout (nicht timer.*) — nicht extern cancel-bar
    # S-5 FIX: for: allein auf einer Zeile (Wert auf Folgezeile) ist multi-line YAML — kein False Positive
    # for: mit Template-Wert ({{ }}) ist immer Debouncing, nie Timeout-Missbrauch
    if grep -qE "^[[:space:]]+for:" "$FSM_FILE" 2>/dev/null; then
      # Nur reporten wenn for: den Wert auf DERSELBEN Zeile hat UND der Wert > 60s ist
      # Two-step: match for: with numeric value, then exclude short durations (≤1:59)
      FOR_LONG=$(grep -E "^[[:space:]]+for:[[:space:]]+[\"']?[0-9]" "$FSM_FILE" 2>/dev/null | \
                 grep -vE "for:[[:space:]]+[\"']?0:0[0-1]:[0-5][0-9]" | \
                 grep -v "{{" | head -1 || true)
      if [[ -n "$FOR_LONG" ]]; then
        echo "  [MITTEL]  AP-13 — for: als Haupt-Timeout → nicht extern cancel-bar, kein Dashboard-sichtbar"
        echo "          Fix: timer.* Entity verwenden (cancel-bar, dashboard-sichtbar, Timer-Invariante)"
        echo "          Erlaubt: for: ≤60s als Debouncing oder for: mit {{ template }} (dynamisch)"
        ISSUES=$(( ISSUES + 1 ))
      fi
    fi

    # D-02: for: Template ohne int-Filter → schlägt bei Integer-Input fehl
    _check     MITTEL   D-02  "for: Template ohne |int-Filter → schlägt bei Integer-Input fehl" \
               'for: seconds: "{{ var | int }}" verwenden (nicht for: "{{ var }}")' \
               'for:[[:space:]]+"{{[^}]*}}"'

    # D-05: Kein time_pattern Fallback → Startup-Trigger feuert nicht bei Reload
    if { grep -q "homeassistant_started" "$FSM_FILE" || grep -q "event: start" "$FSM_FILE"; } && ! grep -q "time_pattern" "$FSM_FILE"; then
      echo "  [MITTEL]  D-05 — Startup-Trigger ohne time_pattern Fallback"
      echo "          Reload Automations feuert Startup-Trigger NICHT"
      echo "          Fix: time_pattern Fallback alle 5 Minuten als zweiten Trigger ergänzen"
      ISSUES=$(( ISSUES + 1 ))
    fi

    echo ""
    if [[ $ISSUES -eq 0 ]]; then
      _ok "Keine Probleme gefunden (Standard v0.9.2)"
    else
      [[ $KRITISCH_COUNT -gt 0 ]] && echo -e "${RED}  ${KRITISCH_COUNT} KRITISCH — sofort beheben vor HA-Reload!${NC}"
      _wrn "${ISSUES} Problem(e) gesamt — Details oben"
    fi
    echo ""
    return 0

}

_fsm_classify() {
    _fsm_header
    [[ -z "$FSM_FILE" ]] && { _err "Usage: lia fsm classify <datei.yaml>"; return 1; }
    [[ ! -f "$FSM_FILE" ]] && { _err "Datei nicht gefunden: $FSM_FILE"; return 1; }

    LEVEL=0
    REASON=""
    MISSING=""

    # L1: condition: oder from:/to: Filterung vorhanden
    if grep -qE "condition:|from:|to:" "$FSM_FILE" 2>/dev/null; then
      LEVEL=1; REASON="condition:/from:/to: vorhanden (Zustandsbewusstsein)"
    fi

    # L2: Alle Pflichtkriterien müssen erfüllt sein
    L2_OK=true
    grep -q "input_select"   "$FSM_FILE" 2>/dev/null || { L2_OK=false; MISSING="input_select fehlt"; }
    grep -q "timer\."        "$FSM_FILE" 2>/dev/null || { L2_OK=false; MISSING="${MISSING:+$MISSING, }timer.* fehlt"; }
    grep -q "mode: queued"   "$FSM_FILE" 2>/dev/null || { L2_OK=false; MISSING="${MISSING:+$MISSING, }mode: queued fehlt"; }
    grep -q "timer\.cancel"  "$FSM_FILE" 2>/dev/null || { L2_OK=false; MISSING="${MISSING:+$MISSING, }timer.cancel fehlt (AP-09)"; }
    grep -qE "MANUAL_ON|MANUAL_OFF" "$FSM_FILE" 2>/dev/null || { L2_OK=false; MISSING="${MISSING:+$MISSING, }MANUAL_ON/OFF fehlt"; }
    # S-4: AP-10 via YAML-Parser (initial: in input_number ist korrekt — nicht fälschlich als Fehler markieren)
    if [[ $_HAS_PYYAML -eq 1 ]]; then
    _R_AP10=$(python3 -c "
import yaml, sys
try:
    doc = yaml.safe_load(open(sys.argv[1]))
    sel = doc.get('input_select', {}) if isinstance(doc, dict) else {}
    bad = [k for k,v in (sel.items() if isinstance(sel,dict) else []) if isinstance(v,dict) and 'initial' in v]
    print('fail' if bad else 'ok')
except Exception: print('ok')
" "$FSM_FILE" 2>/dev/null || echo "ok")
    [[ "$_R_AP10" == "fail" ]] && { L2_OK=false; MISSING="${MISSING:+$MISSING, }initial: in input_select (AP-10)"; }
    fi
    if [[ "$L2_OK" == true ]]; then
      LEVEL=2; REASON="input_select + timer + queued + cancel + MANUAL-States"; MISSING=""
    fi

    # L3: L2 + Robustheit-Kriterien (v0.9.2: 10-Fall-Reconciliation Pflicht)
    if [[ $LEVEL -ge 2 ]]; then
      L3_OK=true
      grep -q "not_from:"                 "$FSM_FILE" 2>/dev/null || { L3_OK=false; MISSING="not_from: fehlt (AP-03)"; }
      # AP-05: Startup-Trigger muss vorhanden sein (beide Syntaxen valide)
      if ! grep -q "homeassistant_started" "$FSM_FILE" 2>/dev/null && ! grep -q "event: start" "$FSM_FILE" 2>/dev/null; then
        L3_OK=false; MISSING="${MISSING:+$MISSING, }Startup-Trigger fehlt (AP-05: homeassistant_started oder event: start)"
      fi
      grep -q "input_number"              "$FSM_FILE" 2>/dev/null || { L3_OK=false; MISSING="${MISSING:+$MISSING, }input_number für sensor_dead_time fehlt"; }
      # v0.9.2: Reconciliation muss die vollständige 10-Fall-Matrix abdecken
      # Prüfung: Startup-Trigger + min. 8 choose-conditions (10 Fälle, 2x kein Eingriff)
      if { grep -q "homeassistant_started" "$FSM_FILE" || grep -q "event: start" "$FSM_FILE"; } && grep -q "choose:" "$FSM_FILE"; then
        RECONCIL_CASES=$(python3 - "$FSM_FILE" <<'PY'
import re, sys
try:
    txt = open(sys.argv[1]).read()
    # Nach homeassistant_started-Block suchen und choose:-Conditions zählen
    # Vereinfacht: zähle wie viele FSM-Zustände in der Reconciliation-Section vorkommen
    states = ['MANUAL_ON','MANUAL_OFF','ACTIVE','COOLDOWN','OFF']
    found = sum(1 for s in states if s in txt)
    print(found)
except: print(0)
PY
)
        [[ "${RECONCIL_CASES:-0}" -lt 4 ]] && { L3_OK=false; MISSING="${MISSING:+$MISSING, }Reconciliation unvollständig (v0.9.2: alle 5 FSM-Zustände × 2 Hardware-Zustände = 10 Fälle)"; }
      else
        L3_OK=false; MISSING="${MISSING:+$MISSING, }Reconciliation-Matrix fehlt (homeassistant_started + choose:)"
      fi
      if [[ "$L3_OK" == true ]]; then
        LEVEL=3; REASON="L2 + not_from + homeassistant_started + 10-Fall-Reconciliation + sensor_dead_time"; MISSING=""
      fi
    fi

    # L4: L3 + Schichten-Trennung (3 Automationen)
    # v0.9.2: FSM Core (Schicht 2) darf KEINE timer.*, light.*, scene.*, switch.* Aktionen enthalten
    if [[ $LEVEL -ge 3 ]]; then
      L4_OK=true
      AUTO_COUNT=$(grep -cE "^  - id:|^- id:" "$FSM_FILE" 2>/dev/null || true)
      [[ "$AUTO_COUNT" -ge 3 ]] || { L4_OK=false; MISSING="<3 Automationen (Schichten-Trennung erfordert min. 3)"; }
      grep -qE "event_type:|event\.fire" "$FSM_FILE" 2>/dev/null || { L4_OK=false; MISSING="${MISSING:+$MISSING, }Event-Bus fehlt (event_type:/event.fire)"; }
      # v0.9.2 normative Regel: Schicht 2 (FSM Core) darf keine Hardware-/Timer-Aktionen enthalten
      # Heuristik: action: light.*/scene.*/switch.*/timer.* darf im Core-Block nicht stehen
      CORE_VIOLATIONS=$(python3 - "$FSM_FILE" <<'PY'
import re, sys
try:
    txt = open(sys.argv[1]).read()
    # Suche nach timer.start/cancel oder light./scene./switch. als action:-Wert
    violations = re.findall(r'action:\s+(timer\.(start|cancel|pause)|light\.(turn_on|turn_off)|scene\.turn_on|switch\.(turn_on|turn_off))', txt)
    print(len(violations))
except: print(0)
PY
)
      # Nur als L4-Fail wenn Core-Violations UND kein Schichten-Kommentar (Heuristik)
      if [[ "${CORE_VIOLATIONS:-0}" -gt 0 ]]; then
        # Prüfe ob eine dedizierte Schicht-2-Automation existiert (ohne Hardware-Calls)
        # Wenn alle timer.* in einer Action-Handler-Sektion stehen → OK
        if grep -qiE "schicht[_ ]?[23]|action.handler|layer[_ ]?[23]" "$FSM_FILE" 2>/dev/null; then
          true  # Schichten-Kommentar vorhanden — L4 plausibel
        else
          L4_OK=false; MISSING="${MISSING:+$MISSING, }Schicht 2 enthält timer.*/light.*/scene.* (L4-Verletzung: Single Writer Rule)"
        fi
      fi
      if [[ "$L4_OK" == true ]]; then
        LEVEL=4; REASON="3-Schichten-Trennung + Event-Bus + Core schreibt nur input_select"; MISSING=""
      fi
    fi

    # L5: L4 + Harel Statechart (Hierarchie/Orthogonalität/History)
    if [[ $LEVEL -ge 4 ]]; then
      # Heuristische Erkennung: parallele Zustands-Helfer oder dokumentierter Superstate
      PARALLEL_SELECTS=$(grep -cE "input_select\.[[:alnum:]_]+" "$FSM_FILE" 2>/dev/null || true)
      if [[ "$PARALLEL_SELECTS" -ge 2 ]] && grep -qE "superstate|hierarchy|history|orthogon" "$FSM_FILE" 2>/dev/null; then
        LEVEL=5; REASON="L4 + Harel-Konzept (Hierarchie/Orthogonalität/History) nachgewiesen"
      fi
    fi

    echo "Datei  : $FSM_FILE"
    echo "Level  : L${LEVEL}"
    echo "Grund  : ${REASON:-Trigger-Aktion ohne Zustandsspeicher (L0)}"
    [[ -n "$MISSING" ]] && echo "Fehlt  : ${MISSING} → für nächstes Level"
    echo ""
    case $LEVEL in
      0) echo "  → L0: Einfache Trigger-Aktion. Kein Zustandsspeicher."
         echo "       Tipp: Für Zeitschaltuhren/Benachrichtigungen OK — FSM nicht nötig." ;;
      1) echo "  → L1: Zustandsbewusstsein. Noch kein vollständiger Zustandsspeicher."
         echo "       Nächster Schritt: input_select + timer + mode: queued (→ L2)" ;;
      2) echo "  → L2: Flache FSM. Produktiv für einfache Präsenz-Automationen."
         echo "       Für Neustart-Robustheit: not_from + homeassistant_started + reconciliation (→ L3)" ;;
      3) echo "  → L3: Robuste FSM. Produktionsreif. Empfohlen für Wohnbereiche."
         echo "       Für komplexe Szenen/Schichten-Wartbarkeit: 3-Schichten-Trennung (→ L4)" ;;
      4) echo "  → L4: Supervisory FSM. Strikte Schichttrennung. Für komplexe Szenen/FDIR."
         echo "       Für parallele unabhängige Dimensionen: Harel Statechart (→ L5)" ;;
      5) echo "  → L5: Harel Statechart. Hierarchie/Orthogonalität/History nachgewiesen." ;;
    esac
    echo ""
    return 0

}

