#!/bin/bash
# commands/cleanup/all.sh — lily-agent cleanup sub-command

_cleanup_all() {
  local REPORT; REPORT=$(_cs_report_path "all")
  _CANDIDATES_FILE=$(_cs_candidates_path)
  > "$_CANDIDATES_FILE"

  log "INFO" "cleanup all gestartet"
  send_telegram "LIA cleanup all gestartet..."

  {
    _cs_header "LIA cleanup-all -- Vollstaendiger Scan"
    echo "  Reihenfolge: scan -> registry -> db -> yaml -> subsystems"
    printf "  Kandidaten-JSONL: %s\n" "$_CANDIDATES_FILE"
    echo ""
  } > >(tee "$REPORT")

  local _SCAN_FAIL=0
  for SCAN in scan registry db yaml subsystems; do
    printf '\n==== %s ====\n' "$SCAN" >> "$REPORT"
    printf '\n==== %s ====\n' "$SCAN"

    # Fail-closed: abort if sub-module missing
    if ! _cleanup_load "${SCAN}.sh"; then
      echo "  ❌ Modul ${SCAN}.sh nicht ladbar — Scan abgebrochen" >> "$REPORT"
      echo "  ❌ Modul ${SCAN}.sh nicht ladbar — Scan abgebrochen"
      _SCAN_FAIL=$((_SCAN_FAIL+1))
      continue
    fi

    # Run sub-scan — process substitution keeps exit code in current shell
    local _pipe_rc=0
    "_cleanup_${SCAN}" > >(tee -a "$REPORT") 2>&1 || _pipe_rc=$?
    if [[ $_pipe_rc -ne 0 ]]; then
      echo "  ⚠️  ${SCAN} exit=${_pipe_rc}" >> "$REPORT"
      echo "  ⚠️  ${SCAN} exit=${_pipe_rc}"
      _SCAN_FAIL=$((_SCAN_FAIL+1))
    fi
  done

  local TOTAL; TOTAL=$(wc -l < "$_CANDIDATES_FILE" 2>/dev/null || echo 0)
  local _CAND_ID; _CAND_ID=$(basename "$_CANDIDATES_FILE" | sed 's/cleanup_candidates_//;s/\.jsonl//')
  {
    echo ""
    echo "================================================================"
    [[ $_SCAN_FAIL -gt 0 ]] && printf "  ⚠️  Fehlgeschlagene Scans : %d — Kandidatenliste unvollständig!\n" "$_SCAN_FAIL"
    printf "  Trash-Kandidaten : %d\n"  "$TOTAL"
    printf "  Kandidaten-ID    : %s\n"  "$_CAND_ID"
    printf "  Kandidaten-JSONL : %s\n"  "$_CANDIDATES_FILE"
    printf "  Gesamt-Report    : %s\n"  "$REPORT"
    if [[ $_SCAN_FAIL -gt 0 ]]; then
      echo "  ❌ Apply nicht empfohlen — Scan unvollständig. Zuerst Scan-Fehler beheben."
    elif [[ $TOTAL -gt 0 ]]; then
      echo "  Weiter mit: lia cleanup apply ${_CAND_ID}"
      echo "         oder: lia cleanup apply  (nimmt neueste)"
    fi
    echo "================================================================"
  } > >(tee -a "$REPORT")

  if [[ $_SCAN_FAIL -gt 0 ]]; then
    # Mark candidate file as incomplete — cleanup apply will reject it
    [[ -f "$_CANDIDATES_FILE" ]] && mv "$_CANDIDATES_FILE" "${_CANDIDATES_FILE%.jsonl}.incomplete.jsonl" 2>/dev/null || true
    send_telegram "$(printf '⚠️ cleanup all UNVOLLSTÄNDIG\n%d Scans fehlgeschlagen\nApply NICHT empfohlen' "$_SCAN_FAIL")"
    log "INFO" "cleanup all UNVOLLSTAENDIG -- $_SCAN_FAIL Scans fehlgeschlagen"
    return 1
  fi

  send_telegram "$(printf 'cleanup all fertig\n%d Kandidaten — ID %s\nlia cleanup apply %s' "$TOTAL" "$_CAND_ID" "$_CAND_ID")"
  log "INFO" "cleanup all fertig -- $TOTAL Kandidaten"
  return 0
}
