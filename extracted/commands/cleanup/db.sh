#!/bin/bash
# commands/cleanup/db.sh — lily-agent cleanup sub-command

_cleanup_db() {
  local REPORT; REPORT=$(_cs_report_path "db")
  local DEL=0 WARN=0
  log "INFO" "cleanup db gestartet"
  send_telegram "LIA cleanup db gestartet..."
  {
    _cs_header "LIA cleanup-db -- Datenbank-Analyse"
    echo "  READ-ONLY -- keine DB-Modifikation durch LIA."
    echo "  Bereinigung: service: recorder.purge | repack: true"
    echo ""
    _cs_db_size           DEL WARN
    _cs_db_orphaned_stats DEL WARN
    _cs_db_age_stats      DEL WARN
    _cs_db_recorder_config
    echo "----------------------------------------------------------------"
    printf "  Report: %s\n" "$REPORT"
    echo "  Bereinigung: Developer Tools -> recorder.purge (repack: true)"
    echo "================================================================"
  } > >(tee "$REPORT")
  send_telegram "$(printf 'cleanup db\n%s' "$REPORT")"
  log "INFO" "cleanup db fertig"
}

_cs_db_size() {
  local -n __DEL=$1 __WARN=$2
  echo "## 1. Datenbankgroesse"
  _cs_hr
  local DB="/config/home-assistant_v2.db"
  [[ ! -f "$DB" ]] && _cs_warn "DB nicht gefunden" && echo "" && return
  echo "  DB  : $(du -sh "$DB" | cut -f1)"
  [[ -f "${DB}-wal" ]] && echo "  WAL : $(du -sh "${DB}-wal" | cut -f1)"
  [[ -f "${DB}-shm" ]] && echo "  SHM : $(du -sh "${DB}-shm" | cut -f1)"
  echo ""
}

_cs_db_orphaned_stats() {
  local -n __DEL=$1 __WARN=$2
  echo "## 2. Verwaiste statistics_meta"
  _cs_hr
  local DB="/config/home-assistant_v2.db"
  [[ ! -f "$DB" ]] && echo "  (DB nicht gefunden)" && echo "" && return
  _cs_require_sqlite || { echo ""; return; }
  sqlite3 "$DB" <<'SQL' 2>/dev/null || { _cs_warn "DB evtl. gesperrt (HA laeuft)"; echo ""; return; }
.mode column
.headers on
SELECT sm.statistic_id, sm.unit_of_measurement, COUNT(s.id) AS datenpunkte
FROM statistics_meta sm
LEFT JOIN statistics s ON s.metadata_id = sm.id
LEFT JOIN states_meta stm ON stm.entity_id = sm.statistic_id
WHERE stm.entity_id IS NULL AND sm.statistic_id NOT LIKE 'recorder.%'
GROUP BY sm.id ORDER BY datenpunkte DESC LIMIT 30;
SQL
  local COUNT
  COUNT=$(sqlite3 "$DB" \
    "SELECT COUNT(*) FROM statistics_meta sm
     LEFT JOIN states_meta stm ON stm.entity_id = sm.statistic_id
     WHERE stm.entity_id IS NULL AND sm.statistic_id NOT LIKE 'recorder.%';" \
    2>/dev/null || echo "?")
  echo ""; echo "  Gesamt verwaiste statistics_meta: $COUNT"; echo ""
}

_cs_db_age_stats() {
  local -n __DEL=$1 __WARN=$2
  echo "## 3. Aeltester / Neuester Eintrag"
  _cs_hr
  local DB="/config/home-assistant_v2.db"
  [[ ! -f "$DB" ]] && echo "  (DB nicht gefunden)" && echo "" && return
  _cs_require_sqlite || { echo ""; return; }
  sqlite3 "$DB" <<'SQL' 2>/dev/null || _cs_warn "DB evtl. gesperrt"
.mode column
SELECT datetime(MIN(created_ts),'unixepoch','localtime') AS aeltester,
       datetime(MAX(created_ts),'unixepoch','localtime') AS neuester,
       COUNT(*) AS gesamt, ROUND(COUNT(*)/((MAX(created_ts)-MIN(created_ts))/86400.0),0) AS pro_tag
FROM statistics;
SQL
  echo ""
}

_cs_db_recorder_config() {
  echo "## 4. Recorder-Konfiguration"
  _cs_hr
  if grep -q "^recorder:" /config/configuration.yaml 2>/dev/null; then
    awk '/^recorder:/,/^[a-z]/' /config/configuration.yaml | head -20
  else
    _cs_info "Kein recorder:-Block -> HA-Standard: 10 Tage History"
  fi
  echo ""
}

# ════════════════════════════════════════════════════════════
# YAML -- Konsistenz-Check
# ════════════════════════════════════════════════════════════

