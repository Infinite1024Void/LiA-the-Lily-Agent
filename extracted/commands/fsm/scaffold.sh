#!/bin/bash
# commands/fsm/scaffold.sh — lily-agent FSM sub-command



_fsm_scaffold() {
    _fsm_header

    # packages: Prüfung — FSM braucht packages-Integration in configuration.yaml
    if ! grep -qE '^\s*packages:\s*!include_dir_(named|merge_named)\s+packages' /config/configuration.yaml 2>/dev/null; then
      _err "packages: fehlt in configuration.yaml — FSM-Packages können nicht geladen werden"
      echo ""
      echo "  Bitte ergänzen in /config/configuration.yaml:"
      echo ""
      echo "  homeassistant:"
      echo "    packages: !include_dir_named packages"
      echo ""
      echo "  Danach HA neu starten: ha core restart"
      return 1
    fi

    LEVEL_ARG=""
    ROOM_ARG=""
    FORCE=0
    # Index-basierte Verarbeitung: --level L2|L3|L4 --room XX_Raum [--force]
    ARGS=("$@")
    for i in "${!ARGS[@]}"; do
      [[ "${ARGS[$i]}" == "--level" ]] && LEVEL_ARG="${ARGS[$((i+1))]:-}"
      [[ "${ARGS[$i]}" == "--room"  ]] && ROOM_ARG="${ARGS[$((i+1))]:-}"
      [[ "${ARGS[$i]}" == "--force" ]] && FORCE=1
    done

    if [[ -z "$LEVEL_ARG" ]]; then
      echo "Usage: lia fsm scaffold --level L2|L3|L4 --room XX_Raum [--force]"
      echo ""
      echo "Verfügbare Templates:"
      ls "${TEMPLATES_DIR}/"*.yaml 2>/dev/null | while read -r f; do echo "  $(basename "$f")"; done
      return 1
    fi

    case "$LEVEL_ARG" in
      L2) TPL="${TEMPLATES_DIR}/fsm_l2_motion_light.yaml" ;;
      L3) TPL="${TEMPLATES_DIR}/fsm_l3_motion_light_recovery.yaml" ;;
      L4) TPL="${TEMPLATES_DIR}/fsm_l4_supervisory_scene.yaml" ;;
      *)  _err "Unbekanntes Level: $LEVEL_ARG (L2/L3/L4)"; return 1 ;;
    esac

    [[ ! -f "$TPL" ]] && { _err "Template nicht gefunden: $TPL"; _wrn "Tipp: install.sh erneut ausführen"; return 1; }

    if [[ -z "$ROOM_ARG" ]]; then
      echo "  Raum-Bezeichnung (Format: XX_Raum, z.B. 01_Flur):"
      read -rp "  → " ROOM_ARG || ROOM_ARG=""
    fi

    # XX und RAUM aus Eingabe extrahieren + validieren (S2-2)
    if ! echo "$ROOM_ARG" | grep -qE '^[0-9]{1,3}_[A-Za-z0-9_-]+$'; then
      _err "Ungültiges Format: '${ROOM_ARG}' — erwartet: XX_Raum (z.B. 01_Flur, 12_Bad_OG)"
      return 1
    fi
    XX=$(echo "$ROOM_ARG" | cut -d_ -f1)
    RAUM=$(echo "$ROOM_ARG" | cut -d_ -f2-)
    RAUM="${RAUM,,}"  # Normalize to lowercase — HA lowercases entity object_ids
    OUTFILE="/config/packages/${XX}_${RAUM}_fsm.yaml"

    # P-04: Existence check — no silent overwrite without --force
    if [[ -f "$OUTFILE" && $FORCE -eq 0 ]]; then
      _err "Datei existiert bereits: $OUTFILE"
      echo "  → --force zum Überschreiben (Backup wird erstellt)"
      return 1
    fi

    # Backup before overwrite
    local _scaffold_bak=""
    if [[ -f "$OUTFILE" ]]; then
      local _bak_dir="${STATE_DIR}/pre-change"
      mkdir -p "$_bak_dir"
      _scaffold_bak="${_bak_dir}/$(basename "$OUTFILE").$(date '+%Y%m%d_%H%M%S').bak"
      if ! cp "$OUTFILE" "$_scaffold_bak"; then
        _err "Backup fehlgeschlagen: $_scaffold_bak — Abbruch"
        return 1
      fi
      _ok "Backup: $_scaffold_bak"
    fi

    mkdir -p /config/packages

    # P-01/P-04: SUPERVISOR_TOKEN required before /config write
    if [[ -z "${SUPERVISOR_TOKEN:-}" ]]; then
      _err "SUPERVISOR_TOKEN nicht gesetzt — kein Write ohne Validierung"
      return 1
    fi

    # S2-2: Python statt sed für sichere Platzhalter-Ersetzung (kein Breakage bei Sonderzeichen)
    if ! python3 -c "
import sys, os
tpl = open(sys.argv[1]).read()
tpl = tpl.replace('XX', sys.argv[2]).replace('RAUM', sys.argv[3])
_t = sys.argv[4] + '.tmp'
open(_t, 'w').write(tpl)
os.replace(_t, sys.argv[4])
" "$TPL" "$XX" "$RAUM" "$OUTFILE"; then
      _err "Template-Write fehlgeschlagen: $OUTFILE"
      [[ -n "$_scaffold_bak" && -f "$_scaffold_bak" ]] && cp "$_scaffold_bak" "$OUTFILE"
      return 1
    fi

    _ok "Template erstellt: $OUTFILE"

    # P-04: ha core check after write — rollback on failure
    local _ha_r
    _ha_r=$(curl -s -X POST -H "Authorization: Bearer ${SUPERVISOR_TOKEN}" \
      http://supervisor/core/check 2>/dev/null) || {
      _err "ha core check nicht erreichbar"
      return 1
    }
    if printf '%s\n' "$_ha_r" | grep -q '"result":"ok"'; then
      _ok "ha core check: OK"
    else
      _err "ha core check FEHLGESCHLAGEN — Rollback"
      if [[ -n "$_scaffold_bak" && -f "$_scaffold_bak" ]]; then
        cp "$_scaffold_bak" "$OUTFILE"
      else
        rm -f "$OUTFILE"
      fi
      return 1
    fi

    echo ""
    echo "  Nächste Schritte:"
    echo "  1. $OUTFILE öffnen — alle '← anpassen' Kommentare abarbeiten"
    echo "  2. lia fsm validate $OUTFILE"
    echo "  3. HA neu laden"
    echo "  4. lia fsm smoke-test --room ${XX}_${RAUM}"
    echo ""
    return 0

}

