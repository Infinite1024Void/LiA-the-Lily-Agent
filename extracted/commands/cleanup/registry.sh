#!/bin/bash
# commands/cleanup/registry.sh — lily-agent cleanup sub-command

_cleanup_registry() {
  _cs_require_python "registry" || return 1
  local REPORT; REPORT=$(_cs_report_path "registry")
  local DEL=0 WARN=0
  log "INFO" "cleanup registry gestartet"
  send_telegram "LIA cleanup registry gestartet..."
  {
    _cs_header "LIA cleanup-registry -- .storage Zombie-Analyse"
    echo "  READ-ONLY -- Bereinigung nur via HA-UI oder bei gestopptem HA."
    echo ""
    _cs_reg_config_entries  DEL WARN
    _cs_reg_entity_registry DEL WARN
    _cs_reg_device_registry DEL WARN
    _cs_reg_restore_state   DEL WARN
    _cs_reg_lovelace        DEL WARN
    echo "----------------------------------------------------------------"
    printf "  Zu pruefen: %d\n" "$WARN"
    printf "  Report    : %s\n" "$REPORT"
    echo "  Bereinigung: HA-Einstellungen -> Geraete & Dienste"
    echo "               Developer Tools -> recorder.purge (repack: true)"
    echo "================================================================"
  } > >(tee "$REPORT")
  send_telegram "$(printf 'cleanup registry\nWarn: %d\n%s' "$WARN" "$REPORT")"
  log "INFO" "cleanup registry fertig (WARN=$WARN)"
}

_cs_reg_config_entries() {
  local -n __DEL=$1 __WARN=$2
  echo "## 1. core.config_entries"
  _cs_hr
  local F="/config/.storage/core.config_entries"
  [[ ! -f "$F" ]] && _cs_warn "Datei nicht gefunden" && echo "" && return
  local _OUT
  _OUT=$(python3 - "$F" <<'PYEOF'
import json, os, sys
with open(sys.argv[1]) as f:
    d = json.load(f)
data = d.get("data") or {}
entries = data.get("entries") or []
print(f"  Gesamt Config-Entries: {len(entries)}")
not_loaded = []
for e in entries:
    domain = e.get("domain") or "?"; title = e.get("title") or "?"
    state  = e.get("state") or "?";  eid   = (e.get("entry_id") or "?")[:8]
    marker = "  core" if not os.path.isdir(f"/config/custom_components/{domain}") else ""
    if state in ("not_loaded","failed_unload","setup_error"):
        marker = "  WARN NICHT GELADEN"; not_loaded.append(domain)
    print(f"  [{eid}] {domain:25s} | {state:15s} | {title}{marker}")
if not_loaded:
    print(f"\n  WARN {len(not_loaded)} nicht geladen: {', '.join(not_loaded)}")
PYEOF
  )
  echo "$_OUT"
  local _W; _W=$(echo "$_OUT" | grep -c '  WARN' || true)
  ((__WARN += _W)) || true
  echo ""
}

_cs_reg_entity_registry() {
  local -n __DEL=$1 __WARN=$2
  echo "## 2. core.entity_registry -- Zombie-Entitaeten"
  _cs_hr
  local F="/config/.storage/core.entity_registry"
  [[ ! -f "$F" ]] && _cs_warn "Datei nicht gefunden" && echo "" && return
  local _OUT
  _OUT=$(python3 - "$F" <<'PYEOF'
import json, sys
SAFE = {"template","group","person","zone","input_boolean","input_text",
        "input_number","input_select","input_datetime","input_button","timer","counter"}
with open(sys.argv[1]) as f:
    d = json.load(f)
data = d.get("data") or {}
entities = data.get("entities") or []
disabled = [e for e in entities if e.get("disabled_by")]
orphaned = [e for e in entities
            if not e.get("config_entry_id") and (e.get("platform") or "") not in SAFE]
print(f"  Gesamt          : {len(entities)}")
print(f"  Deaktivierte    : {len(disabled)}")
print(f"  Ohne cfg_entry  : {len(orphaned)}")
if disabled:
    print("\n  Deaktivierte (in HA-UI entfernbar):")
    for e in disabled[:25]:
        print(f"    WARN {e.get('entity_id') or '?':50s} by={e.get('disabled_by') or '?'}")
    if len(disabled) > 25: print(f"    ... +{len(disabled)-25} weitere")
if orphaned:
    print("\n  Ohne config_entry:")
    for e in orphaned[:20]:
        print(f"    WARN {e.get('entity_id') or '?':50s} platform={e.get('platform') or '?'}")
    if len(orphaned) > 20: print(f"    ... +{len(orphaned)-20} weitere")
PYEOF
  )
  echo "$_OUT"
  local _W; _W=$(echo "$_OUT" | grep -c '  WARN' || true)
  ((__WARN += _W)) || true
  echo ""
}

_cs_reg_device_registry() {
  local -n __DEL=$1 __WARN=$2
  echo "## 3. core.device_registry -- Geloeschte & verwaiste Geraete"
  _cs_hr
  local F="/config/.storage/core.device_registry"
  [[ ! -f "$F" ]] && _cs_warn "Datei nicht gefunden" && echo "" && return
  local _OUT
  _OUT=$(python3 - "$F" <<'PYEOF'
import json, sys
with open(sys.argv[1]) as f:
    d = json.load(f)
data    = d.get("data") or {}
devices = data.get("devices") or []; deleted = data.get("deleted_devices") or []
orphan  = [dv for dv in devices if not dv.get("config_entries")]
print(f"  Aktive Geraete     : {len(devices)}")
print(f"  deleted_devices[]  : {len(deleted)}  (waechst unbegrenzt)")
print(f"  Ohne config_entry  : {len(orphan)}")
if deleted:
    print(f"\n  deleted_devices (via recorder.purge bereinigbar):")
    for dv in deleted[:20]:
        print(f"    WARN [{(dv.get('id') or '?')[:8]}] {dv.get('name_by_user') or dv.get('name') or '?'}")
    if len(deleted) > 20: print(f"    ... +{len(deleted)-20} weitere")
PYEOF
  )
  echo "$_OUT"
  local _W; _W=$(echo "$_OUT" | grep -c '  WARN' || true)
  ((__WARN += _W)) || true
  echo ""
}

_cs_reg_restore_state() {
  local -n __DEL=$1 __WARN=$2
  echo "## 4. core.restore_state -- dauerhaft unavailable"
  _cs_hr
  local F="/config/.storage/core.restore_state"
  [[ ! -f "$F" ]] && _cs_warn "Datei nicht gefunden" && echo "" && return
  local _OUT
  _OUT=$(python3 - "$F" <<'PYEOF'
import json, sys
with open(sys.argv[1]) as f:
    d = json.load(f)
data     = d.get("data") or {}
states   = data.get("states") or []
suspects = [s for s in states
            if ((s.get("state") or {}).get("state") or "") in ("unavailable","unknown","")]
print(f"  Gespeicherte Zustaende: {len(states)}")
print(f"  Unavailable/Unknown   : {len(suspects)}")
if suspects:
    print("\n  Dauerhaft unavailable:")
    for s in suspects[:20]:
        _st = s.get("state") or {}
        eid = _st.get("entity_id") or "?"
        st  = _st.get("state") or "?"
        print(f"    WARN {eid:50s} [{st}]")
    if len(suspects) > 20: print(f"    ... +{len(suspects)-20} weitere")
PYEOF
  )
  echo "$_OUT"
  local _W; _W=$(echo "$_OUT" | grep -c '  WARN' || true)
  ((__WARN += _W)) || true
  echo ""
}

_cs_reg_lovelace() {
  local -n __DEL=$1 __WARN=$2
  echo "## 5. lovelace_resources -- tote www-Referenzen"
  _cs_hr
  local F="/config/.storage/lovelace_resources"
  [[ ! -f "$F" ]] && _cs_info "Nicht vorhanden (evtl. YAML-Mode)" && echo "" && return
  local _OUT
  _OUT=$(python3 - "$F" <<'PYEOF'
import json, os, sys
with open(sys.argv[1]) as f:
    d = json.load(f)
data = d.get("data") or {}
for r in (data.get("items") or []):
    url = r.get("url") or ""
    lp  = url.replace("/local/","/config/www/",1).split("?")[0]
    if url.startswith("/local/") and not os.path.exists(lp):
        print(f"  WARN DATEI FEHLT: {url}")
    elif url.startswith("/local/"):
        print(f"  OK   {url}")
    else:
        print(f"  INFO Extern: {url}")
PYEOF
  )
  echo "$_OUT"
  local _W; _W=$(echo "$_OUT" | grep -c '  WARN' || true)
  ((__WARN += _W)) || true
  echo ""
}

# ════════════════════════════════════════════════════════════
# DB -- Datenbank-Analyse (READ-ONLY)
# ════════════════════════════════════════════════════════════

