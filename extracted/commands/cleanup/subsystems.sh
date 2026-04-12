#!/bin/bash
# commands/cleanup/subsystems.sh — lily-agent cleanup sub-command

_cleanup_subsystems() {
  local REPORT; REPORT=$(_cs_report_path "subsystems")
  _CANDIDATES_FILE="${_CANDIDATES_FILE:-$(_cs_candidates_path)}"
  local DEL=0 WARN=0
  log "INFO" "cleanup subsystems gestartet"
  send_telegram "LIA cleanup subsystems gestartet..."
  {
    _cs_header "LIA cleanup-subsystems"
    _cs_sub_z2m       DEL WARN
    _cs_sub_esphome   DEL WARN
    _cs_sub_homematic DEL WARN
    _cs_footer "$DEL" "$WARN" "$REPORT"
  } > >(tee "$REPORT")
  send_telegram "$(printf 'cleanup subsystems\nKandidaten: %d | Warn: %d' "$DEL" "$WARN")"
  log "INFO" "cleanup subsystems fertig (DEL=$DEL WARN=$WARN)"
}

_cs_sub_z2m() {
  local -n __DEL=$1 __WARN=$2
  echo "## 1. Zigbee2MQTT"
  _cs_hr
  local Z2M="/config/zigbee2mqtt"
  [[ ! -d "$Z2M" ]] && _cs_info "Kein Z2M-Verzeichnis" && echo "" && return
  local DB="$Z2M/database.db"
  if [[ -f "$DB" ]]; then
    _cs_require_python "z2m" && { python3 - "$DB" <<'PYEOF' || true; }
import json, sys
devices = {}
with open(sys.argv[1]) as f:
    for line in f:
        line = line.strip()
        if not line: continue
        try:
            d = json.loads(line)
            if "ieeeAddr" in d or "IEEE" in d:
                addr = d.get("ieeeAddr") or d.get("IEEE") or "?"
                devices[addr] = {"name": d.get("friendlyName") or d.get("friendly_name") or "?",
                                 "type": d.get("type") or "?"}
        except Exception: pass
print(f"  Geraete in database.db: {len(devices)}")
for addr, dev in sorted(devices.items(), key=lambda x: x[1]['name']):
    print(f"  + {dev['name']:35s} [{dev['type']:12s}] {addr}")
PYEOF
  fi
  while IFS= read -r BAK; do
    _cs_candidate "$BAK" "Z2M Backup-Datei: $(basename "$BAK")" "subsystems"
    ((__DEL++)) || true
  done < <(find "$Z2M" \( -name "*.bak" -o -name "configuration.yaml.*" \) 2>/dev/null)
  echo ""
}

_cs_sub_esphome() {
  local -n __DEL=$1 __WARN=$2
  echo "## 2. ESPHome"
  _cs_hr
  local ESP="/config/esphome"
  [[ ! -d "$ESP" ]] && _cs_info "Kein ESPHome-Verzeichnis" && echo "" && return
  local COUNT=0
  while IFS= read -r YAML; do
    local NAME; NAME=$(basename "$YAML" .yaml)
    local DAYS; DAYS=$(_cs_file_age_days "$YAML")
    if [[ $DAYS -gt 365 ]]; then
      _cs_candidate "$YAML" "ALT (${DAYS}d): $NAME.yaml" "subsystems"
      ((__DEL++)) || true
    elif [[ $DAYS -gt 180 ]]; then
      _cs_warn "VERALTET (${DAYS}d): $NAME.yaml"
      ((__WARN++)) || true
    else
      _cs_ok "$NAME.yaml (${DAYS}d)"
    fi
    ((COUNT++)) || true
  done < <(find "$ESP" -maxdepth 1 -name "*.yaml" ! -name "secrets.yaml" 2>/dev/null)
  echo "  Gesamt: $COUNT Konfigurationen"
  [[ -d "$ESP/.esphome" ]] && \
    _cs_info "Build-Cache: $(du -sh "$ESP/.esphome" 2>/dev/null | cut -f1) -- bei Platzmangel loeschbar"
  echo ""
}

_cs_sub_homematic() {
  local -n __DEL=$1 __WARN=$2
  echo "## 3. HomematicIP Local"
  _cs_hr
  local HM="/config/homematicip_local"
  [[ ! -d "$HM" ]] && _cs_info "Kein homematicip_local-Verzeichnis" && echo "" && return
  echo "  Groesse  : $(du -sh "$HM" 2>/dev/null | cut -f1)"
  echo "  Dateien  : $(find "$HM" -type f 2>/dev/null | wc -l)"
  local OLD; OLD=$(find "$HM" -name "*.json" -mtime +90 2>/dev/null | wc -l)
  [[ $OLD -gt 0 ]] && { _cs_warn "$OLD JSON-Dateien aelter als 90 Tage"; ((__WARN++)) || true; }
  echo ""
}

# ════════════════════════════════════════════════════════════
# ALL -- Alle Scans nacheinander
# ════════════════════════════════════════════════════════════

