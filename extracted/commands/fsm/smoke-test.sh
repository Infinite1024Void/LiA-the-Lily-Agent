#!/bin/bash
# commands/fsm/smoke-test.sh — lily-agent FSM sub-command



_fsm_smoke_test() {
    _fsm_header

    # P-01: Fail-closed — no live-writes without Supervisor auth
    if [[ -z "${SUPERVISOR_TOKEN:-}" ]]; then
      _err "SUPERVISOR_TOKEN nicht verfuegbar — smoke-test nur im HAOS Add-on moeglich"
      return 1
    fi

    ROOM_ARG=""
    ARGS=("$@")
    for i in "${!ARGS[@]}"; do
      [[ "${ARGS[$i]}" == "--room" ]] && ROOM_ARG="${ARGS[$((i+1))]:-}"
    done

    if [[ -z "$ROOM_ARG" ]]; then
      echo "Usage: lia fsm smoke-test --room XX_Raum"
      echo "       z.B. lia fsm smoke-test --room 01_Flur"
      return 1
    fi

    # Format-Validierung vor Live-Writes (gleiche Regel wie scaffold.sh)
    if ! echo "$ROOM_ARG" | grep -qE '^[0-9]{1,3}_[A-Za-z0-9_-]+$'; then
      _err "Ungültiges Format: '${ROOM_ARG}' — erwartet: XX_Raum (z.B. 01_Flur, 12_Bad_OG)"
      return 1
    fi

    XX=$(echo "$ROOM_ARG" | cut -d_ -f1)
    RAUM=$(echo "$ROOM_ARG" | cut -d_ -f2-)
    RAUM_LOWER="${RAUM,,}"

    FSM_STATE="input_select.fsm_${XX}_${RAUM_LOWER}_motion_state"
    TIMER_GRACE="timer.fsm_${XX}_${RAUM_LOWER}_active_grace"
    TIMER_CD="timer.fsm_${XX}_${RAUM_LOWER}_cooldown"

    # HA REST API Basis
    HA_URL="http://supervisor/core/api"
    AUTH="Authorization: Bearer ${SUPERVISOR_TOKEN}"

    _ha_state() {
      local _raw
      _raw=$(curl -sf -H "$AUTH" "${HA_URL}/states/$1" 2>/dev/null) || {
        _err "HA API: State $1 nicht lesbar"
        return 1
      }
      printf '%s\n' "$_raw" | python3 -c "import sys,json; d=json.load(sys.stdin); print(d.get('state','?'))" 2>/dev/null || {
        _err "HA API: State-Parse fehlgeschlagen fuer $1"
        return 1
      }
    }
    _ha_post() {
      curl -sf -X POST -H "$AUTH" -H "Content-Type: application/json" \
        -d "$2" "${HA_URL}/$1" > /dev/null 2>&1 || {
        _err "HA API: POST $1 fehlgeschlagen"
        return 1
      }
    }

    echo ""
    echo -e "${YELLOW:-\033[1;33m}⚠️  WARNUNG: smoke-test schreibt live FSM-States in Home Assistant!${NC:-\033[0m}"
    echo "   Entity : ${FSM_STATE}"
    echo "   Effekt : Lichter und Aktoren können ausgelöst werden."
    echo ""
    read -rp "   Fortfahren? (ja/nein): " _SMOKE_CONFIRM || _SMOKE_CONFIRM="nein"
    if [[ "${_SMOKE_CONFIRM}" != "ja" ]]; then
      echo "  Abgebrochen."
      return 0
    fi
    echo ""
    echo "Smoke-Test: ${ROOM_ARG}"
    echo "FSM-Entity: ${FSM_STATE}"
    echo ""
    PASS=0; FAIL=0

    # ── Vorzustand sichern (Restore am Ende) ─────────────────────
    _ORIG_FSM_STATE=$(_ha_state "$FSM_STATE")
    _ORIG_TIMER_STATE=$(_ha_state "$TIMER_GRACE")
    _ORIG_TIMER_CD_STATE=$(_ha_state "$TIMER_CD")
    _restore_state() {
      echo ""
      echo "── Vorzustand wiederherstellen"
      if [[ "$_ORIG_FSM_STATE" != "?" ]]; then
        _ha_post "services/input_select/select_option" \
          "{\"entity_id\": \"${FSM_STATE}\", \"option\": \"${_ORIG_FSM_STATE}\"}"
      fi
      if [[ "$_ORIG_TIMER_STATE" == "active" ]]; then
        _ha_post "services/timer/start" "{\"entity_id\": \"${TIMER_GRACE}\"}"
      else
        _ha_post "services/timer/cancel" "{\"entity_id\": \"${TIMER_GRACE}\"}" 2>/dev/null || true
      fi
      if [[ "$_ORIG_TIMER_CD_STATE" == "active" ]]; then
        _ha_post "services/timer/start" "{\"entity_id\": \"${TIMER_CD}\"}"
      else
        _ha_post "services/timer/cancel" "{\"entity_id\": \"${TIMER_CD}\"}" 2>/dev/null || true
      fi
      echo "  FSM: ${_ORIG_FSM_STATE} | Grace: ${_ORIG_TIMER_STATE} | Cooldown: ${_ORIG_TIMER_CD_STATE}"
    }

    _test() {
      local name="$1" expected="$2" actual="$3"
      if [[ "$actual" == "$expected" ]]; then
        _ok "${name}: ${actual}"
        PASS=$(( PASS + 1 ))
      else
        _err "${name}: erwartet '${expected}', ist '${actual}'"
        FAIL=$(( FAIL + 1 ))
      fi
    }

    # ── Test 1: Entity existiert ───────────────────────────────────
    STATE=$(_ha_state "$FSM_STATE")
    if [[ "$STATE" == "?" ]]; then
      _err "Entity nicht gefunden: ${FSM_STATE}"
      echo ""
      echo "  Prüfe ob:"
      echo "  - helpers.yaml / packages korrekt geladen"
      echo "  - Entity-ID stimmt (lia fsm scaffold --room ${ROOM_ARG})"
      return 1
    fi
    _ok "Entity vorhanden: ${FSM_STATE} = ${STATE}"

    # ── Test 2: Startzustand = OFF ─────────────────────────────────
    _test "Safe State" "OFF" "$STATE"

    # ── Test 3: FSM auf ACTIVE setzen ─────────────────────────────
    echo ""
    echo "── Test: ACTIVE Übergang"
    _ha_post "services/input_select/select_option" \
      "{\"entity_id\": \"${FSM_STATE}\", \"option\": \"ACTIVE\"}"
    sleep 1
    STATE=$(_ha_state "$FSM_STATE")
    _test "→ ACTIVE" "ACTIVE" "$STATE"

    # ── Test 4: Timer grace läuft ──────────────────────────────────
    echo ""
    echo "── Test: Timer active_grace"
    _ha_post "services/timer/start" \
      "{\"entity_id\": \"${TIMER_GRACE}\", \"duration\": \"00:00:03\"}"
    sleep 1
    TIMER_STATE=$(_ha_state "$TIMER_GRACE")
    _test "Grace Timer aktiv" "active" "$TIMER_STATE"

    # ── Test 5: Timer cancel ───────────────────────────────────────
    _ha_post "services/timer/cancel" "{\"entity_id\": \"${TIMER_GRACE}\"}"
    sleep 1
    TIMER_STATE=$(_ha_state "$TIMER_GRACE")
    _test "Grace Timer cancel" "idle" "$TIMER_STATE"

    # ── Test 6: MANUAL_OFF setzen ─────────────────────────────────
    echo ""
    echo "── Test: MANUAL_OFF Übergang"
    _ha_post "services/input_select/select_option" \
      "{\"entity_id\": \"${FSM_STATE}\", \"option\": \"MANUAL_OFF\"}"
    sleep 1
    STATE=$(_ha_state "$FSM_STATE")
    _test "→ MANUAL_OFF" "MANUAL_OFF" "$STATE"

    # ── Vorzustand wiederherstellen ────────────────────────────────
    _restore_state

    # ── Ergebnis ───────────────────────────────────────────────────
    echo ""
    echo "── Ergebnis: ${PASS} bestanden / ${FAIL} fehlgeschlagen"
    echo ""
    if [[ $FAIL -eq 0 ]]; then
      _ok "Smoke-Test bestanden — FSM reagiert korrekt"
    else
      _err "Smoke-Test fehlgeschlagen — Automation und Helpers prüfen"
      echo "  Tipp: lia fsm validate /config/packages/${XX}_${RAUM_LOWER}_fsm.yaml"
    fi
    echo ""
    return $FAIL

}

