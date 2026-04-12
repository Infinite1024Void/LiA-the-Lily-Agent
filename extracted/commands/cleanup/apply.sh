#!/bin/bash
# commands/cleanup/apply.sh — lily-agent cleanup sub-command

_cleanup_apply() {
  local FORCE=0 CANDIDATE_ID=""
  while [[ $# -gt 0 ]]; do
    case "${1:-}" in
      --force)  FORCE=1 ;;
      *)        [[ -z "$CANDIDATE_ID" ]] && CANDIDATE_ID="$1" ;;
    esac
    shift 2>/dev/null || true
  done

  # P-01: SUPERVISOR_TOKEN Pflicht für destruktive Pfade (fail-closed)
  if [[ -z "${SUPERVISOR_TOKEN:-}" ]]; then
    _cs_err "SUPERVISOR_TOKEN fehlt — ha core check nicht möglich."
    echo "  Destruktive Operationen ohne HA-Validierung sind nicht erlaubt ohne HA-Validierung."
    return 1
  fi

  # Exclusive lock — prevent parallel apply/restore/empty
  local _LOCKFILE="${_TRASH_BASE}/.cleanup.lock"
  mkdir -p "${_TRASH_BASE}"
  exec 9>"$_LOCKFILE"
  if ! flock -n 9; then
    _cs_err "Ein anderer cleanup-Prozess läuft bereits — Abbruch (Lock: $_LOCKFILE)"
    return 1
  fi
  trap 'exec 9>&-; rm -f "$_LOCKFILE"' EXIT INT TERM

  # Kandidaten-Datei finden — explizite ID oder neueste
  local CFILE
  if [[ -n "$CANDIDATE_ID" ]]; then
    # Exact match — only active candidates (not .applied or .incomplete)
    CFILE=$(ls "${LOG_DIR}/cleanup_candidates_${CANDIDATE_ID}.jsonl" 2>/dev/null || echo "")
    if [[ -z "$CFILE" || ! -s "$CFILE" ]]; then
      _cs_err "Kandidaten-ID '${CANDIDATE_ID}' nicht gefunden."
      echo "  Verfuegbare Kandidaten:"
      { ls -t "${LOG_DIR}"/cleanup_candidates_*.jsonl 2>/dev/null | grep -v '\.applied\.\|\.incomplete\.' || true; } | while IFS= read -r f; do
        local _id; _id=$(basename "$f" | sed 's/cleanup_candidates_//;s/\.jsonl//')
        printf "    %s  (%s)\n" "$_id" "$(stat -c "%Y" "$f" 2>/dev/null | awk '{print strftime("%H:%M:%S",$1)}' 2>/dev/null || echo "?")"
      done
      return 1
    fi
  else
    CFILE=$(ls -t "${LOG_DIR}"/cleanup_candidates_*.jsonl 2>/dev/null | grep -v '\.applied\.\|\.incomplete\.' | head -1 || true)
    if [[ -z "$CFILE" || ! -s "$CFILE" ]]; then
      _cs_err "Keine Kandidaten. Zuerst: lia cleanup all"
      return 1
    fi
  fi

  # Show which file is being used (traceability)
  local _CF_ID; _CF_ID=$(basename "$CFILE" | sed 's/cleanup_candidates_//;s/\.jsonl//')
  local _CF_HASH; _CF_HASH=$(sha256sum "$CFILE" | cut -c1-16)
  printf "  Kandidaten-ID : %s (SHA256: %s…)\n" "$_CF_ID" "$_CF_HASH"

  # Age guard: warn if candidate file is older than 1 hour
  local _CF_AGE
  _CF_AGE=$(( $(date +%s) - $(stat -c '%Y' "$CFILE" 2>/dev/null || echo 0) ))
  if [[ $_CF_AGE -gt 3600 && $FORCE -eq 0 ]]; then
    printf "  ⚠️  Kandidaten-Datei ist %d Minuten alt: %s\n" "$((_CF_AGE / 60))" "$(basename "$CFILE")"
    printf "  Empfehlung: zuerst 'lia cleanup all' für frische Kandidaten.\n"
    return 1
  fi

  # Deduplicate candidates by path+type (last entry wins)
  local CFILE_DEDUP="${CFILE}.dedup"
  local _TOTAL_BEFORE; _TOTAL_BEFORE=$(wc -l < "$CFILE")
  local _DEDUP_RC
  python3 -c "
import json, sys
seen, errors = {}, 0
with open(sys.argv[1]) as fh:
    for i, line in enumerate(fh, 1):
        line = line.strip()
        if not line: continue
        try:
            c = json.loads(line)
            key = (c.get('path') or '') + '|' + (c.get('type') or 'path') + '|' + (c.get('key') or '')
            seen[key] = line
        except Exception as e:
            print(f'  WARN Zeile {i}: JSON-Parse-Fehler: {e}', file=sys.stderr)
            errors += 1
if errors:
    print(f'  {errors} korrupte Zeilen in Kandidatendatei', file=sys.stderr)
for line in seen.values():
    print(line)
sys.exit(2 if errors else 0)
" "$CFILE" > "$CFILE_DEDUP" && _DEDUP_RC=0 || _DEDUP_RC=$?
  if [[ $_DEDUP_RC -eq 1 ]]; then
    _cs_err "JSONL-Dedup komplett fehlgeschlagen — Abbruch"
    rm -f "$CFILE_DEDUP"
    return 1
  elif [[ $_DEDUP_RC -eq 2 ]]; then
    _cs_warn "Korrupte Zeilen in Kandidatendatei übersprungen — valide Einträge verarbeitet"
  fi
# Validate dedup output before replace (atomic: only mv if complete)
    if [[ -s "$CFILE_DEDUP" ]] || [[ ! -s "$CFILE" ]]; then
      local _TOTAL_AFTER; _TOTAL_AFTER=$(wc -l < "$CFILE_DEDUP")
      mv "$CFILE_DEDUP" "$CFILE"
      if [[ "$_TOTAL_BEFORE" -ne "$_TOTAL_AFTER" ]]; then
        printf "  Dedup: %d → %d Kandidaten (%d Duplikate entfernt)\n" "$_TOTAL_BEFORE" "$_TOTAL_AFTER" "$((_TOTAL_BEFORE - _TOTAL_AFTER))"
      fi
    else
      echo "  ⚠️  Dedup fehlgeschlagen — Originaldatei beibehalten" >&2
      rm -f "$CFILE_DEDUP"
    fi

  local TOTAL; TOTAL=$(wc -l < "$CFILE")
  if [[ "$TOTAL" -eq 0 ]]; then
    echo "  Keine Kandidaten -- System ist sauber."
    return 0
  fi

  # Trash-Session initialisieren
  local TS; TS="$(date '+%Y%m%d_%H%M%S')_$$"
  local TRASH_DIR="${_TRASH_BASE}/${TS}"
  local TRASH_FILES="${TRASH_DIR}/files"
  local MANIFEST="${TRASH_DIR}/MANIFEST.json"
  local APPLY_LOG="${TRASH_DIR}/APPLY_LOG.txt"
  local APPLY_REPORT; APPLY_REPORT=$(_cs_report_path "apply")
  mkdir -p "$TRASH_FILES"

  # MANIFEST initialisieren
  python3 - "$TS" "$CFILE" "$TOTAL" <<'PYEOF' > "$MANIFEST"
import json, sys
ts, cfile, total = sys.argv[1], sys.argv[2], int(sys.argv[3])
print(json.dumps({
    "session_id":       ts,
    "created":          ts[:8]+"T"+ts[9:11]+":"+ts[11:13]+":"+ts[13:15],
    "candidates_file":  cfile,
    "total_candidates": total,
    "moved_to_trash":   [],
    "skipped":          [],
    "errors":           [],
    "status":           "in_progress"
}, indent=2, ensure_ascii=False))
PYEOF

  # APPLY_LOG Header
  {
    echo "=================================================================="
    printf " LIA cleanup apply -- Session %s\n" "$TS"
    printf " Gestartet       : %s\n"   "$(date '+%Y-%m-%d %H:%M:%S')"
    printf " Kandidaten      : %d\n"   "$TOTAL"
    printf " Kandidaten-JSONL: %s\n"   "$CFILE"
    printf " Trash-Pfad      : %s\n"   "$TRASH_DIR"
    [[ $FORCE -eq 1 ]] && printf " Modus           : --force (Bulk)\n"
    echo "=================================================================="
    echo ""
  } > "$APPLY_LOG"

  log "INFO" "cleanup apply gestartet -- Session $TS ($TOTAL Kandidaten)"
  send_telegram "$(printf 'cleanup apply\n%d Kandidaten -- Session %s' "$TOTAL" "$TS")"

  local IDX=0 MOVED=0 SKIPPED=0 ERRORS=0 BULK_YES=0 ABORTED=0

  echo ""
  echo "================================================================"
  printf " LIA cleanup apply -- %d Kandidaten\n" "$TOTAL"
  [[ $FORCE -eq 1 ]] && echo " Modus: --force (Bulk ohne Einzelbestaetigung)"
  echo "================================================================"

  # Batch pre-parse: 1 python3 call for ALL candidates (not N calls)
  local _PARSED_TSV; _PARSED_TSV=$(mktemp)
  trap 'rm -f "$_PARSED_TSV"; exec 9>&-; rm -f "$_LOCKFILE"' EXIT INT TERM
  python3 -c "
import json, sys
errors = 0
with open(sys.argv[1]) as fh:
    for i, line in enumerate(fh, 1):
        line = line.strip()
        if not line: continue
        try:
            d = json.loads(line)
            key = d.get('key') or ''
            print(d.get('path') or '', d.get('reason') or '', d.get('type') or '', d.get('size') or '?', d.get('scan') or '', key if key else '-', line, sep='\t')
        except Exception as e:
            print(f'Parse-Fehler Zeile {i}: {e}', file=sys.stderr)
            errors += 1
if errors:
    print(f'{errors} Zeilen nicht parsebar', file=sys.stderr)
    sys.exit(2)
" "$CFILE" > "$_PARSED_TSV" 2>/dev/null
  local _PP_RC=$?
  if [[ $_PP_RC -eq 1 ]]; then
    _cs_err "JSONL-Preparse komplett fehlgeschlagen — Abbruch"
    rm -f "$_PARSED_TSV"
    return 1
  elif [[ $_PP_RC -eq 2 ]]; then
    _cs_warn "Korrupte Zeilen in Preparse übersprungen — valide Einträge verarbeitet"
  fi

  while IFS=$'\t' read -r FPATH REASON FTYPE FSIZE SCAN FKEY JSON_LINE; do
    [[ -z "$FPATH" ]] && continue
    ((IDX++)) || true

    echo ""
    printf "[%d/%d] %s\n"               "$IDX" "$TOTAL" "$FPATH"
    printf "       Grund  : %s\n"        "$REASON"
    printf "       Typ    : %-8s Groesse: %s\n" "$FTYPE" "$FSIZE"
    [[ -n "$FKEY" && "$FKEY" != "-" ]] && printf "       Key    : %s\n" "$FKEY"

    # Nicht-existente Pfade abfangen
    if [[ "$FTYPE" == "missing" ]]; then
      printf "       SKIP: Pfad existiert nicht mehr\n"
      printf "[%s] SKIP (nicht vorhanden): %s\n\n" "$(date '+%H:%M:%S')" "$FPATH" >> "$APPLY_LOG"
      ((SKIPPED++)) || true; continue
    fi

    # Entscheidung
    local ANSWER="n"
    if [[ $BULK_YES -eq 1 || $FORCE -eq 1 ]]; then
      ANSWER="j"
      printf "       -> Trash (--force/alle)\n"
    else
      printf "       [j]a Trash  [n]ein  [a]lle in Trash  [q]uit  > "
      read -r ANSWER </dev/tty || ANSWER="q"
      if [[ "${ANSWER,,}" == "a" ]]; then
        BULK_YES=1; ANSWER="j"
        echo "       Bulk-Modus aktiv -- alle verbleibenden in Trash"
      fi
      if [[ "${ANSWER,,}" == "q" ]]; then
        echo ""
        printf " Abgebrochen nach %d/%d\n" "$IDX" "$TOTAL"
        printf "[%s] ABBRUCH durch Nutzer nach %d/%d\n\n" \
          "$(date '+%H:%M:%S')" "$IDX" "$TOTAL" >> "$APPLY_LOG"
        ABORTED=1
        break
      fi
    fi

    if [[ "${ANSWER,,}" == "j" ]]; then
      if [[ "$FTYPE" == "yaml_key" ]]; then
        if _cs_apply_yaml_key "$FPATH" "$FKEY" "$REASON" "$FSIZE" \
            "$TRASH_FILES" "$APPLY_LOG" "$MANIFEST"; then
          printf "       OK  Secret entfernt: %s\n" "$FKEY"
          ((MOVED++)) || true
        else
          printf "       ERR Fehler bei: %s\n" "$FKEY"
          ((ERRORS++)) || true
          _cs_manifest_error "$MANIFEST" "$FPATH" "yaml_key remove fehlgeschlagen" "$FKEY"
        fi
      elif [[ "$FPATH" == "/config/secrets.yaml" ]]; then
        printf "       SKIP secrets.yaml darf nicht als Datei in Trash verschoben werden (P-01)\n"
        printf "[%s] SKIP (secrets.yaml Guard): %s\n\n" "$(date '+%H:%M:%S')" "$FPATH" >> "$APPLY_LOG"
        ((SKIPPED++)) || true
      else
        if _cs_apply_move "$FPATH" "$REASON" "$FSIZE" \
            "$TRASH_FILES" "$APPLY_LOG" "$MANIFEST"; then
          printf "       OK  In Trash: %s\n" "$FPATH"
          ((MOVED++)) || true
        else
          printf "       ERR Fehler bei: %s\n" "$FPATH"
          ((ERRORS++)) || true
          _cs_manifest_error "$MANIFEST" "$FPATH" "mv fehlgeschlagen" ""
        fi
      fi
    else
      printf "       SKIP Uebersprungen\n"
      printf "[%s] SKIP: %s\n    Grund: %s\n\n" \
        "$(date '+%H:%M:%S')" "$FPATH" "$REASON" >> "$APPLY_LOG"
      _cs_manifest_skip "$MANIFEST" "$FPATH" "$REASON"
      ((SKIPPED++)) || true
    fi

  done < "$_PARSED_TSV"
  rm -f "$_PARSED_TSV"

  # APPLY_LOG Footer
  {
    echo ""
    echo "=================================================================="
    printf " Zusammenfassung -- %s\n"  "$(date '+%Y-%m-%d %H:%M:%S')"
    printf " Kandidaten  : %d\n"        "$TOTAL"
    printf " In Trash    : %d\n"        "$MOVED"
    printf " Uebersprungen: %d\n"        "$SKIPPED"
    printf " Fehler      : %d\n"        "$ERRORS"
    printf " Trash-Pfad  : %s\n"        "$TRASH_DIR"
    echo "=================================================================="
  } >> "$APPLY_LOG"

  # MANIFEST finalisieren — merge JSONL staging files (0 python3 in loop, 1 here)
  python3 - "$MANIFEST" "$MOVED" "$SKIPPED" "$ERRORS" "$ABORTED" <<'PYEOF'
import json, os, sys, datetime
d = json.load(open(sys.argv[1]))
mf = sys.argv[1]
# Merge staged JSONL files into manifest arrays (keep files — rollback may need .moved)
for suffix, key in [('.moved', 'moved_to_trash'), ('.skipped', 'skipped'), ('.errors', 'errors')]:
    staging = mf + suffix
    if os.path.isfile(staging):
        for line in open(staging):
            line = line.strip()
            if line:
                try: d.setdefault(key, []).append(json.loads(line))
                except: pass
d["moved_to_trash_count"] = int(sys.argv[2])
d["skipped_count"]        = int(sys.argv[3])
d["error_count"]          = int(sys.argv[4])
d["status"]   = "aborted" if int(sys.argv[5]) == 1 else ("complete" if int(sys.argv[4]) == 0 else "partial")
d["finished"] = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
_t=sys.argv[1]+'.tmp'; json.dump(d, open(_t,'w'), indent=2, ensure_ascii=False); os.replace(_t, sys.argv[1])
PYEOF

  # Kandidatendatei wird erst nach erfolgreichem ha core check archiviert (siehe unten)

  # Zusammenfassung Terminal
  echo ""
  echo "================================================================"
  printf "  In Trash    : %d\n"  "$MOVED"
  printf "  Uebersprungen: %d\n"  "$SKIPPED"
  [[ $ERRORS -gt 0 ]] && printf "  Fehler       : %d\n" "$ERRORS"
  printf "  Trash-ID    : %s\n"  "$TS"
  printf "  Apply-Log   : %s\n"  "$APPLY_LOG"
  echo ""
  echo "  Naechste Schritte:"
  printf "    lia cleanup trash list\n"
  printf "    lia cleanup trash restore %s\n"   "$TS"
  printf "    lia cleanup trash empty   %s\n"   "$TS"
  echo "================================================================"

  # P-04: Config-Validierung nach Dateientfernung — auto-rollback bei Fehler
  if [[ $MOVED -gt 0 ]]; then
    echo ""
    echo "  ha core check ..."
    local _HA_R
    local _HA_URL="http://supervisor/core/check"
    _HA_R=$(curl -s --max-time 30 -X POST -H "Authorization: Bearer ${SUPERVISOR_TOKEN}" "$_HA_URL" 2>/dev/null) || true
    if echo "$_HA_R" | grep -q '"result":"ok"'; then
      echo "  ✅ HA Config weiterhin valide"
      # Kandidatendatei archivieren — nur wenn Änderungen, keine Fehler, kein Abbruch
      if [[ $MOVED -gt 0 && $ERRORS -eq 0 && $ABORTED -eq 0 ]]; then
        mv "$CFILE" "${CFILE%.jsonl}.applied.jsonl" 2>/dev/null || _cs_warn "Kandidatendatei-Archivierung fehlgeschlagen: $CFILE"
      else
        _cs_warn "ERRORS=$ERRORS — Kandidatendatei bleibt für Retry erhalten"
      fi
    else
      echo "  ❌ HA Config-Check FEHLGESCHLAGEN — Auto-Rollback"
      printf "[%s] HA CONFIG CHECK FAILED — Auto-Rollback\n" "$(date '+%H:%M:%S')" >> "$APPLY_LOG"

      # Auto-Rollback: alle moved_to_trash Einträge zurückholen (from staging JSONL)
      local _RB_OK=0 _RB_FAIL=0 _RB_YAML_SEEN="" _RB_YAML_OK=""
      local _RB_STAGED="${MANIFEST}.moved"
      if [[ ! -f "$_RB_STAGED" || ! -s "$_RB_STAGED" ]]; then
        echo "  ⚠️  Keine staged Moves gefunden — Rollback übersprungen"
      else
      # Batch-parse: 1 python3 call for all rollback items → TSV
      local _RB_TSV; _RB_TSV=$(mktemp)
      trap 'rm -f "$_RB_TSV"; rm -f "$_PARSED_TSV"; exec 9>&-; rm -f "$_LOCKFILE"' EXIT INT TERM
      python3 -c "
import json, sys
with open(sys.argv[1]) as fh:
    for line in fh:
        line = line.strip()
        if not line: continue
        try:
            d = json.loads(line)
            print(d.get('original_path') or '', d.get('trash_path') or '', d.get('type') or 'path', sep='\t')
        except: pass
" "$_RB_STAGED" > "$_RB_TSV" 2>/dev/null
      while IFS=$'\t' read -r _RB_ORIG _RB_DEST _RB_TYPE; do
        [[ -z "$_RB_ORIG" ]] && continue
        if [[ "$_RB_TYPE" == "yaml_key" ]]; then
          # First backup per file has complete original state — skip duplicates
          if [[ "$_RB_YAML_SEEN" == *"|${_RB_ORIG}|"* ]]; then
            # Count as OK only if first restore of this file succeeded
            if [[ "$_RB_YAML_OK" == *"|${_RB_ORIG}|"* ]]; then
              ((_RB_OK++)) || true
            else
              ((_RB_FAIL++)) || true
            fi
            continue
          fi
          _RB_YAML_SEEN="${_RB_YAML_SEEN}|${_RB_ORIG}|"
          if [[ -n "$_RB_DEST" && -f "$_RB_DEST" ]]; then
            if cp "$_RB_DEST" "$_RB_ORIG" 2>/dev/null; then
              printf "  ↩️  %s (yaml_key restored)\n" "$_RB_ORIG"
              _RB_YAML_OK="${_RB_YAML_OK}|${_RB_ORIG}|"
              ((_RB_OK++)) || true
            else
              printf "  ERR yaml_key Rollback fehlgeschlagen: %s\n" "$_RB_ORIG"
              ((_RB_FAIL++)) || true
            fi
          else
            printf "  ERR yaml_key Backup fehlt: %s\n" "${_RB_DEST:-?}"
            ((_RB_FAIL++)) || true
          fi
          continue
        fi
        if [[ -n "$_RB_DEST" && -e "$_RB_DEST" ]]; then
          mkdir -p "$(dirname "$_RB_ORIG")" 2>/dev/null || true
          if mv "$_RB_DEST" "$_RB_ORIG" 2>/dev/null; then
            printf "  ↩️  %s\n" "$_RB_ORIG"
            ((_RB_OK++)) || true
          else
            printf "  ERR Rollback fehlgeschlagen: %s\n" "$_RB_ORIG"
            ((_RB_FAIL++)) || true
          fi
        fi
      done < "$_RB_TSV"
      rm -f "$_RB_TSV"
      fi  # _RB_STAGED exists

      # MANIFEST: update status (entries already merged at finalize step above)
      python3 -c "
import json, os, sys
mf, rb_ok, rb_fail = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
d = json.load(open(mf)) if os.path.isfile(mf) else {}
d['status'] = 'rolled_back' if rb_fail == 0 else 'rollback_failed'
d['rollback_ok'] = rb_ok
d['rollback_fail'] = rb_fail
# Clean up staging files
for suffix in ['.moved', '.skipped', '.errors']:
    staging = mf + suffix
    if os.path.isfile(staging): os.remove(staging)
_t=mf+'.tmp'; json.dump(d, open(_t,'w'), indent=2, ensure_ascii=False); os.replace(_t, mf)
" "$MANIFEST" "$_RB_OK" "$_RB_FAIL" 2>/dev/null || true

      printf "  Rollback: %d OK / %d Fehler\n" "$_RB_OK" "$_RB_FAIL"
      send_telegram "$(printf '❌ cleanup apply ROLLED BACK\nha core check fehlgeschlagen\nTrash-ID: %s' "$TS")"
      log "INFO" "cleanup apply ROLLED BACK -- Trash $TS (RB_OK=$_RB_OK RB_FAIL=$_RB_FAIL)"
      cp "$APPLY_LOG" "$APPLY_REPORT" 2>/dev/null || true
      return 1
    fi
  fi

  # Clean up staging files (rollback has already read .moved if needed)
  rm -f "${MANIFEST}.moved" "${MANIFEST}.skipped" "${MANIFEST}.errors" 2>/dev/null

  # Apply-Report in Log-Verzeichnis kopieren
  cp "$APPLY_LOG" "$APPLY_REPORT" 2>/dev/null || true

  send_telegram "$(printf 'cleanup apply fertig\nIn Trash: %d | Skip: %d\nTrash-ID: %s' \
    "$MOVED" "$SKIPPED" "$TS")"
  log "INFO" "cleanup apply fertig -- Trash $TS (MOVED=$MOVED SKIP=$SKIPPED ERR=$ERRORS)"
  [[ $ERRORS -eq 0 ]] || return 1
}

# ── Apply-Helfer: Datei/Ordner in Trash verschieben ───────
_cs_apply_move() {
  local FPATH="$1" REASON="$2" FSIZE="$3"
  local TRASH_FILES="$4" APPLY_LOG="$5" MANIFEST="$6"
  local TS; TS=$(date '+%H:%M:%S')

  # Path validation: FPATH must resolve under /config (P-10)
  local REAL_FPATH
  REAL_FPATH=$(_safe_realpath "$FPATH") || { _cs_err "Pfad nicht auflösbar: $FPATH"; return 1; }
  case "$REAL_FPATH" in
    /config/*) ;;
    *) printf "[%s] FEHLER: Pfad ausserhalb /config: %s\n\n" "$TS" "$FPATH" >> "$APPLY_LOG"; return 1 ;;
  esac

  local REL="${FPATH#/}"
  local DEST="${TRASH_FILES}/${REL}"
  mkdir -p "$(dirname "$DEST")" 2>/dev/null || true
  if mv "$FPATH" "$DEST" 2>/dev/null; then
    {
      printf "[%s] IN TRASH : %s\n"     "$TS" "$FPATH"
      printf "           Grund  : %s\n" "$REASON"
      printf "           Groesse: %s\n" "$FSIZE"
      printf "           Trash  : %s\n" "$DEST"
      echo ""
    } >> "$APPLY_LOG"
    # Append to JSONL staging file (proper JSON escaping via python3 json.dumps)
    python3 -c "import json,sys; print(json.dumps({'original_path':sys.argv[1],'trash_path':sys.argv[2],'reason':sys.argv[3],'size':sys.argv[4],'type':'path'}))" \
      "$FPATH" "$DEST" "$REASON" "$FSIZE" >> "${MANIFEST}.moved"
    return 0
  else
    printf "[%s] FEHLER   : mv gescheitert: %s\n\n" "$TS" "$FPATH" >> "$APPLY_LOG"
    return 1
  fi
}

# ── Apply-Helfer: YAML-Key aus secrets.yaml entfernen ─────
_cs_apply_yaml_key() {
  local FILE="$1" KEY="$2" REASON="$3" FSIZE="$4"
  local TRASH_FILES="$5" APPLY_LOG="$6" MANIFEST="$7"
  local TS; TS=$(date '+%H:%M:%S')

  # Path validation: FILE must resolve under /config (P-10)
  local REAL_FILE
  REAL_FILE=$(_safe_realpath "$FILE") || { printf "[%s] FEHLER: Pfad nicht auflösbar: %s\n\n" "$TS" "$FILE" >> "$APPLY_LOG"; return 1; }
  case "$REAL_FILE" in
    /config/*) ;;
    *) printf "[%s] FEHLER: Ziel ausserhalb /config: %s\n\n" "$TS" "$FILE" >> "$APPLY_LOG"
       return 1 ;;
  esac

  local REL="${FILE#/}"
  # Sanitize KEY for filesystem path (replace / and .. with _)
  local SAFE_KEY; SAFE_KEY=$(printf '%s' "$KEY" | tr '/' '_' | sed 's/\.\./_/g')
  local BAK="${TRASH_FILES}/${REL}.before_${SAFE_KEY}"
  # Validate BAK stays under TRASH_FILES
  local REAL_BAK
  REAL_BAK=$(_safe_realpath "$BAK") || { printf "[%s] FEHLER: Backup-Pfad nicht auflösbar: %s\n\n" "$TS" "$BAK" >> "$APPLY_LOG"; return 1; }
  case "$REAL_BAK" in
    "${TRASH_FILES}"/*) ;;
    *) printf "[%s] FEHLER: Backup-Pfad ausserhalb Trash: %s\n\n" "$TS" "$BAK" >> "$APPLY_LOG"
       return 1 ;;
  esac
  mkdir -p "$(dirname "$BAK")" 2>/dev/null || true

  # F-007: use lia_yaml_write.py patch instead of regex rewrite — preserves comments
  local YAML_WRITE_TOOL
  YAML_WRITE_TOOL=$(_find_tool "lia_yaml_write.py" 2>/dev/null) || YAML_WRITE_TOOL=""

  if [[ -n "$YAML_WRITE_TOOL" ]]; then
    # Build search pattern: "KEY: value" line (with possible trailing content)
    local SEARCH_LINE
    SEARCH_LINE=$(python3 -c "
import sys, re
key, path = sys.argv[1], sys.argv[2]
with open(path) as f:
    for line in f:
        if re.match(rf'^{re.escape(key)}\s*:', line):
            print(line.rstrip()); break
" "$KEY" "$FILE" 2>/dev/null || true)
    if [[ -z "$SEARCH_LINE" ]]; then
      printf "[%s] FEHLER: Key '%s' nicht in %s gefunden\n\n" "$TS" "$KEY" "$FILE" >> "$APPLY_LOG"
      return 1
    fi
    # Use lia_yaml_write patch — backup is handled internally by the tool
    local RESULT
    local RC=0
    RESULT=$(python3 "$YAML_WRITE_TOOL" patch "$FILE" \
      --search "$SEARCH_LINE" --replace "" --json 2>&1) || RC=$?
    local STATUS
    STATUS=$(echo "$RESULT" | python3 -c "import json,sys; print(json.load(sys.stdin).get('status','error'))" 2>/dev/null || echo "error")
    if [[ "$STATUS" == "ok" ]]; then
      local TOOL_BAK
      TOOL_BAK=$(echo "$RESULT" | python3 -c "import json,sys; print(json.load(sys.stdin).get('backup',''))" 2>/dev/null || echo "")
      # Copy tool backup into TRASH_FILES so restore can find it under TRASH_DIR
      if [[ -n "$TOOL_BAK" && -f "$TOOL_BAK" ]]; then
        cp "$TOOL_BAK" "$BAK" 2>/dev/null || true
      fi
    else
      printf "[%s] FEHLER: lia_yaml_write patch fehlgeschlagen fuer %s :: %s\n\n" "$TS" "$FILE" "$KEY" >> "$APPLY_LOG"
      return 1
    fi
  else
    # Fallback: copy backup manually then regex (tool not available)
    cp "$FILE" "$BAK" 2>/dev/null || { printf "[%s] FEHLER: Backup fehlgeschlagen: %s\n\n" "$TS" "$FILE" >> "$APPLY_LOG"; return 1; }
    local _py_rc=0
    python3 - "$FILE" "$KEY" <<'PYEOF' || _py_rc=$?
import sys, re
path, key = sys.argv[1], sys.argv[2]
content = open(path).read()
new_content = re.sub(rf'^{re.escape(key)}\s*:.*?(?:\n|$)(?:[ \t]+.*(?:\n|$))*', '', content, flags=re.MULTILINE)
if new_content != content:
    import os; _t=path+'.tmp'; open(_t, 'w').write(new_content); os.replace(_t, path); sys.exit(0)
sys.exit(1)
PYEOF
    [[ $_py_rc -eq 0 ]] || { rm -f "$BAK"; printf "[%s] FEHLER: Key '%s' nicht in %s gefunden\n\n" "$TS" "$KEY" "$FILE" >> "$APPLY_LOG"; return 1; }
  fi

  {
    printf "[%s] YAML-KEY: %s :: %s\n"   "$TS" "$FILE" "$KEY"
    printf "           Grund  : %s\n"    "$REASON"
    printf "           Backup : %s\n"    "$BAK"
    echo ""
  } >> "$APPLY_LOG"
  python3 -c "import json,sys; print(json.dumps({'original_path':sys.argv[1],'trash_path':sys.argv[2],'key':sys.argv[3],'reason':sys.argv[4],'size':'-','type':'yaml_key'}))" \
    "$FILE" "$BAK" "$KEY" "$REASON" >> "${MANIFEST}.moved"
  return 0
}

# ── Manifest-Hilfsfunktionen ──────────────────────────────
_cs_manifest_skip() {
  local MF="$1" PATH_="$2" REASON="$3"
  python3 -c "import json,sys; print(json.dumps({'path':sys.argv[1],'reason':sys.argv[2]}))" \
    "$PATH_" "$REASON" >> "${MF}.skipped"
}

_cs_manifest_error() {
  local MF="$1" PATH_="$2" REASON="$3" KEY="${4:-}"
  if [[ -n "$KEY" ]]; then
    python3 -c "import json,sys; print(json.dumps({'path':sys.argv[1],'reason':sys.argv[2],'key':sys.argv[3]}))" \
      "$PATH_" "$REASON" "$KEY" >> "${MF}.errors"
  else
    python3 -c "import json,sys; print(json.dumps({'path':sys.argv[1],'reason':sys.argv[2]}))" \
      "$PATH_" "$REASON" >> "${MF}.errors"
  fi
}

# ════════════════════════════════════════════════════════════
# TRASH -- Verwaltung
# ════════════════════════════════════════════════════════════

