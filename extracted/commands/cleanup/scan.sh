#!/bin/bash
# commands/cleanup/scan.sh — lily-agent cleanup sub-command


_cleanup_scan() {
  _cs_require_python "scan" || return 1
  local REPORT; REPORT=$(_cs_report_path "scan")
  _CANDIDATES_FILE="${_CANDIDATES_FILE:-$(_cs_candidates_path)}"
  local DEL=0 WARN=0

  log "INFO" "cleanup scan gestartet"
  send_telegram "LIA cleanup scan gestartet..."

  {
    _cs_header "LIA cleanup-scan -- Dateisystem"
    _cs_scan_hacs
    _cs_scan_custom_components DEL WARN
    _cs_scan_www               DEL WARN
    _cs_scan_media
    _cs_footer "$DEL" "$WARN" "$REPORT"
  } > >(tee "$REPORT")

  send_telegram "$(printf 'cleanup scan fertig\nKandidaten: %d | Warn: %d\nJSONL: %s' \
    "$DEL" "$WARN" "$_CANDIDATES_FILE")"
  log "INFO" "cleanup scan fertig (DEL=$DEL WARN=$WARN)"
}

_cs_scan_hacs() {
  echo "## 1. HACS -- Installierte Repositories"
  _cs_hr
  local F="/config/.storage/hacs.repositories"
  [[ ! -f "$F" ]] && _cs_warn "HACS-Storage nicht gefunden" && echo "" && return
  python3 - "$F" <<'PYEOF'
import json, sys
with open(sys.argv[1]) as f:
    d = json.load(f)
data = d.get("data") or {}
repos = data.get("repositories") or {}
items = repos.values() if isinstance(repos, dict) else repos
installed = [r for r in items if r.get("installed")]
print(f"  Installiert: {len(installed)} Repositories")
for r in sorted(installed, key=lambda x: x.get("category") or ""):
    print(f"  + [{r.get('category') or '?':12s}] {r.get('full_name') or r.get('name') or '?'}  v{r.get('installed_version') or '?'}")
PYEOF
  echo ""
}

_cs_scan_custom_components() {
  local -n __DEL=$1 __WARN=$2
  echo "## 2. custom_components -- Alters- und Manifest-Check"
  _cs_hr
  [[ ! -d /config/custom_components ]] && echo "  (nicht vorhanden)" && echo "" && return

  while IFS= read -r FILE; do
    _cs_candidate "$FILE" "DATEI statt Ordner in custom_components: $(basename "$FILE")"
    ((__DEL++)) || true
  done < <(find /config/custom_components -maxdepth 1 -type f 2>/dev/null)

  for COMP in /config/custom_components/*/; do
    [[ ! -d "$COMP" ]] && continue
    local NAME; NAME=$(basename "$COMP")
    local DAYS; DAYS=$(_cs_dir_age_days "$COMP")
    local MANIFEST="$COMP/manifest.json"
    if [[ ! -f "$MANIFEST" ]]; then
      _cs_candidate "$COMP" "KEIN manifest.json: $NAME (${DAYS}d)"
      ((__DEL++)) || true; continue
    fi
    local DOMAIN VER _MDATA
    _MDATA=$(python3 -c "
import json,sys
with open(sys.argv[1]) as f: d=json.load(f)
print(d.get('domain') or '?', d.get('version') or '?', sep='\t')
" "$MANIFEST" 2>/dev/null) || _MDATA="?\t?"
    IFS=$'\t' read -r DOMAIN VER <<< "$_MDATA" || { DOMAIN="?"; VER="?"; }
    local IN_CFG="nein"
    # Search all YAML config sources + integration registry for references
    grep -qrF "$NAME" /config/configuration.yaml /config/automations.yaml \
      /config/scripts.yaml /config/scenes.yaml /config/packages/ 2>/dev/null && IN_CFG="ja"
    [[ "$IN_CFG" == "nein" ]] && \
      grep -qrF "$DOMAIN" /config/configuration.yaml /config/automations.yaml \
        /config/scripts.yaml /config/scenes.yaml /config/packages/ 2>/dev/null && IN_CFG="ja"
    # Also check HA integration registry (domain must be registered)
    [[ "$IN_CFG" == "nein" ]] && \
      grep -qF "\"domain\": \"$DOMAIN\"" /config/.storage/core.config_entries 2>/dev/null && IN_CFG="ja"
    if [[ $DAYS -gt 365 && "$IN_CFG" == "nein" ]]; then
      _cs_candidate "$COMP" "ALT + UNREFERENZIERT (${DAYS}d): $NAME v$VER"
      ((__DEL++)) || true
    elif [[ $DAYS -gt 365 && "$IN_CFG" == "ja" ]]; then
      _cs_warn "ALT aber REFERENZIERT (${DAYS}d): $NAME v$VER -- in config: $IN_CFG"
      ((__WARN++)) || true
    elif [[ $DAYS -gt 180 ]]; then
      _cs_warn "VERALTET (${DAYS}d): $NAME v$VER -- in config: $IN_CFG"
      ((__WARN++)) || true
    else
      _cs_ok "$NAME v$VER (${DAYS}d)"
    fi
  done
  echo ""
}

_cs_scan_www() {
  local -n __DEL=$1 __WARN=$2
  echo "## 3. /config/www -- Ordner-Abgleich"
  _cs_hr
  local KNOWN=("community" "hacsfiles" "images" "fonts" "media")
  [[ ! -d /config/www ]] && echo "  (nicht vorhanden)" && echo "" && return
  while IFS= read -r DIR; do
    local NAME SIZE COUNT DAYS SKIP=0
    NAME=$(basename "$DIR")
    SIZE=$(du -sh "$DIR" 2>/dev/null | cut -f1)
    COUNT=$(find "$DIR" -type f 2>/dev/null | wc -l)
    DAYS=$(_cs_dir_age_days "$DIR")
    for K in "${KNOWN[@]}"; do [[ "$NAME" == "$K" ]] && SKIP=1 && break; done
    [[ $SKIP -eq 1 ]] && { _cs_ok "$NAME ($SIZE, $COUNT Dateien)"; continue; }
    [[ -d "/config/custom_components/$NAME" ]] && {
      _cs_ok "$NAME ($SIZE, $COUNT Dateien) -> custom_component OK"; continue; }
    if [[ $DAYS -gt 180 ]]; then
      _cs_candidate "$DIR" "$NAME ($SIZE, $COUNT Dateien, ${DAYS}d) -- kein custom_component"
      ((__DEL++)) || true
    else
      _cs_warn "$NAME ($SIZE, $COUNT Dateien, ${DAYS}d) -- kein custom_component"
      ((__WARN++)) || true
    fi
  done < <(find /config/www -maxdepth 1 -mindepth 1 -type d 2>/dev/null | sort)
  echo ""
}

_cs_scan_media() {
  echo "## 4. /config/www/media -- Detailanalyse"
  _cs_hr
  [[ ! -d /config/www/media ]] && echo "  (nicht vorhanden)" && echo "" && return
  while IFS= read -r DIR; do
    local NAME SIZE COUNT NEWEST OLDEST
    NAME=$(basename "$DIR")
    SIZE=$(du -sh "$DIR" 2>/dev/null | cut -f1)
    COUNT=$(find "$DIR" -type f 2>/dev/null | wc -l)
    NEWEST=$(_cs_epoch_to_date "$(_cs_dir_newest_epoch "$DIR")")
    OLDEST=$(_cs_epoch_to_date "$(_cs_dir_oldest_epoch "$DIR")")
    echo "  DIR $NAME | $SIZE | $COUNT Dateien | $OLDEST -> $NEWEST"
  done < <(find /config/www/media -maxdepth 2 -mindepth 1 -type d 2>/dev/null | sort)
  echo "  Dateien >1MB:"
  find /config/www/media -type f -size +1M -exec du -sh {} + 2>/dev/null | sort -rh | head -10 || true
  echo ""
}

# ════════════════════════════════════════════════════════════
# REGISTRY -- .storage Zombie-Analyse (READ-ONLY)
# ════════════════════════════════════════════════════════════

