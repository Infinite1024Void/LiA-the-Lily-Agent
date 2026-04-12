#!/bin/bash
# commands/cleanup/trash.sh — lily-agent cleanup sub-command

_cleanup_trash_list() {
  echo ""
  echo "================================================================"
  echo " LIA Muelleimer -- Trash-Sessions"
  echo "================================================================"
  echo ""
  [[ ! -d "$_TRASH_BASE" ]] && echo "  (Trash leer)" && return

  local FOUND=0
  while IFS= read -r SESS; do
    local SID; SID=$(basename "$SESS")
    local MF="$SESS/MANIFEST.json"
    [[ ! -f "$MF" ]] && continue
    python3 - "$SID" "$MF" "$SESS" <<'PYEOF'
import json, sys, os, subprocess
sid, mf, sdir = sys.argv[1], sys.argv[2], sys.argv[3]
d     = json.load(open(mf))
moved = d.get("moved_to_trash",[])
ts_d  = f"{sid[:4]}-{sid[4:6]}-{sid[6:8]} {sid[9:11]}:{sid[11:13]}:{sid[13:15]}"
try:
    size = subprocess.run(['du', '-sh', f'{sdir}/files'], capture_output=True, text=True, timeout=5).stdout.split()[0]
except Exception:
    size = '0B'
print(f"  ID  : {sid}")
print(f"  Datum    : {ts_d}")
print(f"  In Trash : {len(moved)} Elemente  ({size})")
print(f"  Status   : {d.get('status') or '?'}")
if moved:
    print(f"  Elemente :")
    for item in moved[:6]:
        if item.get("type") == "yaml_key":
            print(f"    [secret] {item.get('key') or ''} in {os.path.basename(item.get('original_path') or '')}")
        else:
            print(f"    [{item.get('type') or '?':4s}] {item.get('original_path') or ''}  ({item.get('size') or '?'})")
    if len(moved) > 6: print(f"    ... +{len(moved)-6} weitere")
print()
PYEOF
    ((FOUND++)) || true
  done < <(find "$_TRASH_BASE" -maxdepth 1 -mindepth 1 -type d 2>/dev/null | sort -r)

  [[ $FOUND -eq 0 ]] && echo "  (Trash leer)"
  echo "  Befehle:"
  echo "    lia cleanup trash restore <id>"
  echo "    lia cleanup trash empty   <id>"
  echo "    lia cleanup trash empty   --all"
  echo ""
}

_cleanup_trash_restore() {
  local SID=""
  while [[ $# -gt 0 ]]; do
    case "${1:-}" in
      *)  [[ -z "$SID" ]] && SID="$1" ;;
    esac
    shift 2>/dev/null || true
  done
  [[ -z "$SID" ]] && { _cs_err "Session-ID fehlt. Verfuegbar: lia cleanup trash list"; return 1; }

  # Validate session ID: alphanumeric, hyphens, underscores only — no path traversal
  [[ "$SID" =~ ^[a-zA-Z0-9_-]+$ ]] || { _cs_err "Ungueltige Session-ID: $SID"; return 1; }

  # Exclusive lock
  local _LOCKFILE="${_TRASH_BASE}/.cleanup.lock"
  mkdir -p "${_TRASH_BASE}"
  exec 9>"$_LOCKFILE"
  if ! flock -n 9; then
    _cs_err "Ein anderer cleanup-Prozess läuft bereits — Abbruch"
    return 1
  fi
  trap 'exec 9>&-; rm -f "$_LOCKFILE"' RETURN
  local TRASH_DIR="${_TRASH_BASE}/${SID}"
  local MF="${TRASH_DIR}/MANIFEST.json"
  [[ ! -f "$MF" ]] && { _cs_err "Session nicht gefunden: $SID"; return 1; }

  # Check session status — don't restore successfully rolled-back sessions
  local _MF_STATUS
  _MF_STATUS=$(python3 -c "import json,sys; f=open(sys.argv[1]); d=json.load(f); f.close(); print(d.get('status') or '?')" "$MF" 2>/dev/null || echo "?")
  if [[ "$_MF_STATUS" == "rolled_back" ]]; then
    _cs_err "Session $SID ist bereits rolled_back — Restore nicht sinnvoll."
    return 1
  fi
  if [[ "$_MF_STATUS" == "rollback_failed" ]]; then
    echo "  ⚠️  Session-Status: rollback_failed — Rollback war unvollständig, manueller Restore nötig."
  fi
  if [[ "$_MF_STATUS" == "aborted" || "$_MF_STATUS" == "partial" ]]; then
    echo "  ⚠️  Session-Status: ${_MF_STATUS} — Restore auf eigene Verantwortung."
  fi

  # P-01: SUPERVISOR_TOKEN Pflicht (fail-closed)
  if [[ -z "${SUPERVISOR_TOKEN:-}" ]]; then
    _cs_err "SUPERVISOR_TOKEN fehlt — ha core check nicht möglich."
    echo "  Restore ohne HA-Validierung ist nicht erlaubt ohne HA-Validierung."
    return 1
  fi

  echo ""
  echo "================================================================"
  printf " LIA Trash-Restore -- Session %s\n" "$SID"
  echo "================================================================"
  echo ""

  local OK=0 FAIL=0
  local -a _RESTORED_ITEMS=()  # Track items actually restored (for targeted rollback)
  while IFS= read -r ITEM_JSON; do
    [[ -z "$ITEM_JSON" ]] && continue
    local ORIG DEST ITYPE IKEY _IDATA
    _IDATA=$(python3 -c "
import json,sys
d=json.loads(sys.argv[1])
print(d.get('original_path') or '', d.get('trash_path') or '', d.get('type') or 'path', d.get('key') or '', sep='\t')
" "$ITEM_JSON" 2>/dev/null) || _IDATA=""
    IFS=$'\t' read -r ORIG DEST ITYPE IKEY <<< "$_IDATA" || { ORIG=""; DEST=""; ITYPE="path"; IKEY=""; }

    # Path validation: ORIG must resolve under /config (before any mkdir/write)
    local _REAL_ORIG
    _REAL_ORIG=$(_safe_realpath "$ORIG") || { printf "  ERR Pfad nicht auflösbar: %s — uebersprungen\n" "$ORIG"; ((FAIL++)) || true; continue; }
    case "$_REAL_ORIG" in
      /config/*) ;;
      *) printf "  ERR Restore-Ziel ausserhalb /config: %s — uebersprungen\n" "$ORIG"
         ((FAIL++)) || true; continue ;;
    esac

    # DEST validation: must resolve inside trash session dir
    local _REAL_DEST
    _REAL_DEST=$(_safe_realpath "$DEST") || { printf "  ERR Pfad nicht auflösbar: %s — uebersprungen\n" "$DEST"; ((FAIL++)) || true; continue; }
    case "$_REAL_DEST" in
      "${TRASH_DIR}"/*) ;;
      *) printf "  ERR Trash-Quelle ausserhalb Session-Dir: %s — uebersprungen\n" "$DEST"
         ((FAIL++)) || true; continue ;;
    esac

    if [[ "$ITYPE" == "yaml_key" ]]; then
      if [[ ! -f "$DEST" ]]; then
        printf "  ERR Backup fehlt: %s\n" "$DEST"
        ((FAIL++)) || true; continue
      fi
      # Save pre-change state of live file for proper rollback
      # Sanitize IKEY for filesystem path
      local _SAFE_IKEY; _SAFE_IKEY=$(printf '%s' "$IKEY" | tr '/' '_' | sed 's/\.\./_/g')
      local _YK_PRE="${TRASH_DIR}/pre-change/${ORIG##/}.pre_restore_${_SAFE_IKEY}"
      mkdir -p "$(dirname "$_YK_PRE")" 2>/dev/null || true
      if [[ -f "$ORIG" ]]; then
        cp "$ORIG" "$_YK_PRE" 2>/dev/null || true
      fi
      local _YK_RC=0
      python3 - "$ORIG" "$DEST" "$IKEY" <<'PYEOF' || _YK_RC=$?
import sys, re, os
orig_file, bak_file, key = sys.argv[1], sys.argv[2], sys.argv[3]
key_pat = re.compile(rf'^{re.escape(key)}\s*:', flags=re.MULTILINE)
try:
    bak = open(bak_file).read()
    current = open(orig_file).read() if os.path.isfile(orig_file) else ''
    m = re.search(rf'^{re.escape(key)}\s*:.*?(?:\n|$)(?:[ \t]+.*(?:\n|$))*', bak, flags=re.MULTILINE)
    if m and not key_pat.search(current):
        with open(orig_file,'a') as f: f.write('\n' + m.group(0))
        sys.exit(0)  # restored
    elif key_pat.search(current):
        sys.exit(2)  # already present
    else:
        sys.exit(1)  # not found in backup
except Exception:
    sys.exit(1)
PYEOF
      if [[ $_YK_RC -eq 0 ]]; then
        printf "  OK  Secret wiederhergestellt: %s\n" "$IKEY"
        ((OK++)) || true
        _RESTORED_ITEMS+=("$ITEM_JSON")
      elif [[ $_YK_RC -eq 2 ]]; then
        printf "  SKIP Secret bereits vorhanden: %s\n" "$IKEY"
      else
        printf "  ERR Secret-Restore fehlgeschlagen: %s\n" "$IKEY"
        ((FAIL++)) || true
      fi
    else
      mkdir -p "$(dirname "$ORIG")" 2>/dev/null || true
      if [[ -e "$ORIG" ]]; then
        # Live file exists — backup before overwrite (pre-change safety)
        local _PRE_DIR="${TRASH_DIR}/pre-change"
        mkdir -p "$(dirname "${_PRE_DIR}/${ORIG}")" 2>/dev/null || true
        if cp "$ORIG" "${_PRE_DIR}/${ORIG}" 2>/dev/null; then
          printf "  BAK %s (pre-change gesichert)\n" "$ORIG"
        else
          printf "  ERR Pre-change Backup fehlgeschlagen: %s — übersprungen\n" "$ORIG"
          ((FAIL++)) || true; continue
        fi
      fi
      if [[ -e "$DEST" ]]; then
        if mv "$DEST" "$ORIG" 2>/dev/null; then
          printf "  OK  %s\n" "$ORIG"
          ((OK++)) || true
          _RESTORED_ITEMS+=("$ITEM_JSON")
        else
          printf "  ERR mv fehlgeschlagen: %s\n" "$ORIG"
          ((FAIL++)) || true
        fi
      else
        printf "  ERR Nicht im Trash: %s\n" "$DEST"
        ((FAIL++)) || true
      fi
    fi
  done < <(python3 - "$MF" <<'PYEOF'
import json, sys
for item in json.load(open(sys.argv[1])).get("moved_to_trash",[]):
    import json as j; print(j.dumps(item, ensure_ascii=False))
PYEOF
  )

  echo ""
  echo "----------------------------------------------------------------"
  printf "  OK    : %d\n" "$OK"
  printf "  Fehler: %d\n" "$FAIL"
  if [[ $FAIL -eq 0 ]]; then
    echo "  Trash-Session bleibt erhalten."
    printf "  Permanent loeschen: lia cleanup trash empty %s\n" "$SID"
  fi
  echo "================================================================"

  # P-04: Config-Validierung nach Restore — fail-closed with auto-rollback
  if [[ $OK -gt 0 ]]; then
    echo ""
    echo "  ha core check ..."
    local _HA_R
    local _HA_URL="http://supervisor/core/check"
    _HA_R=$(curl -s --max-time 30 -X POST -H "Authorization: Bearer ${SUPERVISOR_TOKEN}" "$_HA_URL" 2>/dev/null) || true
    if echo "$_HA_R" | grep -q '"result":"ok"'; then
      echo "  ✅ HA Config valide nach Restore"
    else
      echo "  ❌ HA Config-Check FEHLGESCHLAGEN nach Restore — Auto-Rollback"

      # Reverse only ACTUALLY RESTORED items (not SKIPped yaml_keys)
      local _RR_OK=0 _RR_FAIL=0
      for _RR_JSON in "${_RESTORED_ITEMS[@]}"; do
        [[ -z "$_RR_JSON" ]] && continue
        local _RR_ORIG _RR_DEST _RR_TYPE _RR_KEY _RR_DATA
        _RR_DATA=$(python3 -c "
import json,sys
d=json.loads(sys.argv[1])
print(d.get('original_path') or '', d.get('trash_path') or '', d.get('type') or 'path', d.get('key') or '', sep='\t')
" "$_RR_JSON" 2>/dev/null) || _RR_DATA=""
        IFS=$'\t' read -r _RR_ORIG _RR_DEST _RR_TYPE _RR_KEY <<< "$_RR_DATA" || { _RR_ORIG=""; _RR_DEST=""; _RR_TYPE="path"; _RR_KEY=""; }
        # Rollback path validation
        local _RR_REAL_ORIG _RR_REAL_DEST
        _RR_REAL_ORIG=$(_safe_realpath "$_RR_ORIG") || { ((_RR_FAIL++)) || true; continue; }
        _RR_REAL_DEST=$(_safe_realpath "$_RR_DEST") || { ((_RR_FAIL++)) || true; continue; }
        case "$_RR_REAL_ORIG" in /config/*) ;; *) ((_RR_FAIL++)) || true; continue ;; esac
        case "$_RR_REAL_DEST" in "${TRASH_DIR}"/*) ;; *) ((_RR_FAIL++)) || true; continue ;; esac
        if [[ "$_RR_TYPE" == "yaml_key" ]]; then
          # yaml_key rollback: restore pre-change state (before key was re-added)
          local _RR_SAFE_KEY; _RR_SAFE_KEY=$(printf '%s' "$_RR_KEY" | tr '/' '_' | sed 's/\.\./_/g')
          local _RR_YK_PRE="${TRASH_DIR}/pre-change/${_RR_ORIG##/}.pre_restore_${_RR_SAFE_KEY}"
          if [[ -f "$_RR_YK_PRE" ]]; then
            cp "$_RR_YK_PRE" "$_RR_ORIG" 2>/dev/null && { ((_RR_OK++)) || true; } || { ((_RR_FAIL++)) || true; }
          elif [[ -n "$_RR_DEST" && -f "$_RR_DEST" ]]; then
            # Fallback: no pre-change, use apply backup (better than nothing)
            cp "$_RR_DEST" "$_RR_ORIG" 2>/dev/null && { ((_RR_OK++)) || true; } || { ((_RR_FAIL++)) || true; }
          fi
        else
          # path: restore pre-change backup first, then move trash file back
          local _RR_PRE="${TRASH_DIR}/pre-change/${_RR_ORIG}"
          if [[ -f "$_RR_PRE" ]]; then
            # Pre-change Backup existiert — restored file zurueck in Trash, dann Original wiederherstellen
            if [[ -e "$_RR_ORIG" ]]; then
              mkdir -p "$(dirname "$_RR_DEST")" 2>/dev/null || true
              mv "$_RR_ORIG" "$_RR_DEST" 2>/dev/null || true
            fi
            cp "$_RR_PRE" "$_RR_ORIG" 2>/dev/null && { ((_RR_OK++)) || true; } || { ((_RR_FAIL++)) || true; }
          elif [[ -e "$_RR_ORIG" ]]; then
            # Kein Pre-change — Datei zurueck in Trash (existierte vorher nicht)
            mkdir -p "$(dirname "$_RR_DEST")" 2>/dev/null || true
            mv "$_RR_ORIG" "$_RR_DEST" 2>/dev/null && { ((_RR_OK++)) || true; } || { ((_RR_FAIL++)) || true; }
          fi
        fi
      done

      printf "  Rollback: %d OK / %d Fehler\n" "$_RR_OK" "$_RR_FAIL"
      log "INFO" "trash restore $SID -- HA CONFIG CHECK FAILED -- ROLLED BACK (OK=$_RR_OK FAIL=$_RR_FAIL)"
      send_telegram "$(printf '❌ Trash-Restore %s ROLLED BACK\nha core check fehlgeschlagen\nRollback: %d OK / %d Fehler' "$SID" "$_RR_OK" "$_RR_FAIL")"
      return 1
    fi
  fi

  log "INFO" "trash restore $SID -- OK=$OK FAIL=$FAIL"
  send_telegram "$(printf 'Trash-Restore %s\nOK: %d | Fehler: %d' "$SID" "$OK" "$FAIL")"
  [[ $FAIL -eq 0 ]] || return 1
}

_cleanup_trash_empty() {
  local ARG="${1:-}"

  # Exclusive lock
  local _LOCKFILE="${_TRASH_BASE}/.cleanup.lock"
  mkdir -p "${_TRASH_BASE}"
  exec 9>"$_LOCKFILE"
  if ! flock -n 9; then
    _cs_err "Ein anderer cleanup-Prozess läuft bereits — Abbruch"
    return 1
  fi
  trap 'exec 9>&-; rm -f "$_LOCKFILE"' RETURN

  if [[ "$ARG" == "--all" ]]; then
    [[ ! -d "$_TRASH_BASE" ]] && echo "  Trash ist leer." && return
    local SIZE; SIZE=$(du -sh "$_TRASH_BASE" 2>/dev/null | cut -f1)
    local COUNT; COUNT=$(find "$_TRASH_BASE" -maxdepth 1 -mindepth 1 -type d 2>/dev/null | wc -l)
    echo ""
    printf "  WARNUNG: %d Sessions (%s) permanent loeschen!\n" "$COUNT" "$SIZE"
    printf "  Bestaetigen mit 'ja loeschen' > "
    local CONFIRM; read -r CONFIRM </dev/tty || CONFIRM=""
    if [[ "$CONFIRM" == "ja loeschen" ]]; then
      rm -rf "${_TRASH_BASE:?}/"
      mkdir -p "$_TRASH_BASE"
      echo "  OK  Gesamter Trash geleert."
      log "INFO" "trash empty --all ausgefuehrt"
      send_telegram "Trash komplett geleert"
    else
      echo "  Abgebrochen."
    fi
    return
  fi

  [[ -z "$ARG" ]] && {
    _cs_err "Session-ID oder --all fehlt."
    echo "  lia cleanup trash empty <id>"
    echo "  lia cleanup trash empty --all"
    return 1
  }

  # Validate session ID: alphanumeric, hyphens, underscores only — no path traversal
  [[ "$ARG" =~ ^[a-zA-Z0-9_-]+$ ]] || { _cs_err "Ungueltige Session-ID: $ARG"; return 1; }
  local TRASH_DIR="${_TRASH_BASE}/${ARG}"
  [[ ! -d "$TRASH_DIR" ]] && { _cs_err "Session nicht gefunden: $ARG"; return 1; }

  local SIZE; SIZE=$(du -sh "$TRASH_DIR" 2>/dev/null | cut -f1)
  local COUNT
  COUNT=$(python3 -c "
import json, sys
try:
    d = json.load(open(sys.argv[1]))
    print(len(d.get('moved_to_trash',[])))
except Exception:
    print('?')
" "${TRASH_DIR}/MANIFEST.json" 2>/dev/null || echo "?")

  echo ""
  printf "  WARNUNG: Session %s permanent loeschen!\n" "$ARG"
  printf "  Elemente: %s | Groesse: %s\n" "$COUNT" "$SIZE"
  printf "  Bestaetigen mit 'ja loeschen' > "
  local CONFIRM; read -r CONFIRM </dev/tty || CONFIRM=""
  if [[ "$CONFIRM" == "ja loeschen" ]]; then
    rm -rf "${TRASH_DIR:?}"
    printf "  OK  Session %s permanent geloescht.\n" "$ARG"
    log "INFO" "trash empty $ARG ausgefuehrt"
    send_telegram "$(printf 'Trash-Session %s permanent geloescht' "$ARG")"
  else
    echo "  Abgebrochen."
  fi
}
