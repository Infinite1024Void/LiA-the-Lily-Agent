#!/bin/bash
# commands/cleanup/yaml.sh — lily-agent cleanup sub-command

_cleanup_yaml() {
  _cs_require_python "yaml" || return 1
  local REPORT; REPORT=$(_cs_report_path "yaml")
  _CANDIDATES_FILE="${_CANDIDATES_FILE:-$(_cs_candidates_path)}"
  local DEL=0 WARN=0
  log "INFO" "cleanup yaml gestartet"
  send_telegram "LIA cleanup yaml gestartet..."
  {
    _cs_header "LIA cleanup-yaml -- YAML Konsistenz"
    _cs_yaml_secrets       DEL WARN
    _cs_yaml_includes      DEL WARN
    _cs_yaml_blueprints    DEL WARN
    _cs_yaml_known_devices DEL WARN
    _cs_footer "$DEL" "$WARN" "$REPORT"
  } > >(tee "$REPORT")
  send_telegram "$(printf 'cleanup yaml\nKandidaten: %d | Warn: %d' "$DEL" "$WARN")"
  log "INFO" "cleanup yaml fertig (DEL=$DEL WARN=$WARN)"
}

_cs_yaml_secrets() {
  local -n __DEL=$1 __WARN=$2
  echo "## 1. secrets.yaml -- Verwaiste & fehlende Eintraege"
  _cs_hr
  [[ ! -f /config/secrets.yaml ]] && _cs_info "Keine secrets.yaml" && echo "" && return
  local LINES=()
  readarray -t LINES < <(python3 <<'PYEOF'
import os, re
secrets = {}
with open("/config/secrets.yaml") as f:
    for line in f:
        m = re.match(r'^([a-zA-Z0-9_][a-zA-Z0-9_-]*)\s*:', line)
        if m: secrets[m.group(1)] = True
used = set()
pat  = re.compile(r'!secret\s+(\S+)')
for root, dirs, files in os.walk("/config"):
    dirs[:] = [d for d in dirs if not d.startswith(".") and d not in ("deps","node_modules")]
    for fname in files:
        if not fname.endswith((".yaml",".yml")): continue
        fpath = os.path.join(root, fname)
        if fpath.endswith("secrets.yaml"): continue
        try:
            for m in pat.finditer(open(fpath).read()): used.add(m.group(1))
        except Exception: pass
defined  = set(secrets.keys())
unused   = defined - used
missing  = used    - defined
print(f"  Definierte  : {len(defined)}")
print(f"  Verwendete  : {len(used)}")
print(f"  Ungenutzt   : {len(unused)}")
print(f"  Fehlen      : {len(missing)}")
if missing:
    print("\n  FEHLT (bricht HA-Start):")
    for s in sorted(missing): print(f"  WARN_MISSING:{s}")
if unused:
    print("\n  Ungenutzte secrets:")
    for s in sorted(unused): print(f"  __UNUSED__:{s}")
PYEOF
  )
  for LINE in "${LINES[@]}"; do
    if [[ "$LINE" == *__UNUSED__:* ]]; then
      local KEY="${LINE#*__UNUSED__:}"
      _cs_candidate_yaml_key "/config/secrets.yaml" "$KEY" "Ungenutzter secret: $KEY"
      ((__DEL++)) || true
    elif [[ "$LINE" == "  WARN_MISSING:"* ]]; then
      echo "  WARN ${LINE#  WARN_MISSING:}"
      ((__WARN++)) || true
    else
      echo "$LINE"
    fi
  done
  echo ""
}

_cs_yaml_includes() {
  local -n __DEL=$1 __WARN=$2
  echo "## 2. !include-Referenzen -- tote Links"
  _cs_hr
  local _OUT
  _OUT=$(python3 <<'PYEOF'
import os, re
pat    = re.compile(r'!include(?:_dir_\w+)?\s+(\S+)')
broken = []; ok = 0
for root, dirs, files in os.walk("/config"):
    dirs[:] = [d for d in dirs if not d.startswith(".") and d not in ("deps","node_modules")]
    for fname in files:
        if not fname.endswith((".yaml",".yml")): continue
        fpath = os.path.join(root, fname)
        try: content = open(fpath).read()
        except Exception: continue
        for m in pat.finditer(content):
            ref  = m.group(1)
            full = os.path.join(root, ref) if not os.path.isabs(ref) else ref
            if os.path.exists(full): ok += 1
            else: broken.append((fpath.replace("/config/",""), ref))
print(f"  OK             : {ok}")
print(f"  Tote Referenzen: {len(broken)}")
if broken:
    print()
    for src, ref in broken:
        print(f"  WARN {src}: !include {ref}")
PYEOF
  )
  echo "$_OUT"
  local _W; _W=$(echo "$_OUT" | grep -c '  WARN' || true)
  ((__WARN += _W)) || true
  echo ""
}

_cs_yaml_blueprints() {
  local -n __DEL=$1 __WARN=$2
  echo "## 3. Blueprints -- ungenutzte Downloads"
  _cs_hr
  [[ ! -d /config/blueprints ]] && echo "  (kein blueprints-Ordner)" && echo "" && return
  local LINES=()
  readarray -t LINES < <(python3 <<'PYEOF'
import os, re, glob, json
used = set()
# YAML-based automations + scripts
for yaml_src in ["/config/automations.yaml", "/config/scripts.yaml"]:
    if os.path.exists(yaml_src):
        for m in re.finditer(r'use_blueprint:\s*\n\s+path:\s*(\S+)',
                             open(yaml_src).read()):
            used.add(m.group(1))
# Package-based automations
for pkg in glob.glob("/config/packages/**/*.yaml", recursive=True):
    try:
        for m in re.finditer(r'use_blueprint:\s*\n\s+path:\s*(\S+)',
                             open(pkg).read()):
            used.add(m.group(1))
    except Exception: pass
# UI-mode automations (.storage)
for storage in ["/config/.storage/automations", "/config/.storage/script"]:
    if os.path.exists(storage):
        try:
            _d = json.load(open(storage)); data = (_d.get("data") or {}).get("items") or []
            for item in data:
                bp = (item.get("use_blueprint") or {}).get("path") or ""
                if bp: used.add(bp)
        except Exception: pass
all_bp = [f.replace("/config/blueprints/","")
          for f in glob.glob("/config/blueprints/**/*.yaml", recursive=True)]
unused = [b for b in all_bp if b not in used]
print(f"  Blueprints gesamt: {len(all_bp)}")
print(f"  In Automationen  : {len(used)}")
print(f"  Ungenutzt        : {len(unused)}")
for b in unused: print(f"  __BP__:{b}")
PYEOF
  )
  for LINE in "${LINES[@]}"; do
    if [[ "$LINE" == __BP__:* ]]; then
      local REL="${LINE#__BP__:}"
      _cs_candidate "/config/blueprints/$REL" "Ungenutzter Blueprint: $REL" "yaml"
      ((__DEL++)) || true
    else
      echo "$LINE"
    fi
  done
  echo ""
}

_cs_yaml_known_devices() {
  local -n __DEL=$1 __WARN=$2
  echo "## 4. known_devices.yaml"
  _cs_hr
  local F="/config/known_devices.yaml"
  [[ ! -f "$F" ]] && _cs_info "Nicht vorhanden" && echo "" && return
  local COUNT; COUNT=$(grep -c "^[a-zA-Z]" "$F" 2>/dev/null || true)
  local HIDDEN; HIDDEN=$(grep -c "hide: true" "$F" 2>/dev/null || true)
  echo "  Eintraege: $COUNT  |  hide: true: $HIDDEN"
  [[ $COUNT  -gt 20 ]] && { _cs_warn "Viele Eintraege ($COUNT) -- manuell pruefen"; ((__WARN++)) || true; }
  [[ $HIDDEN -gt 0  ]] && { _cs_warn "$HIDDEN Eintraege mit 'hide: true'";           ((__WARN++)) || true; }
  echo ""
}

# ════════════════════════════════════════════════════════════
# SUBSYSTEMS -- Z2M / ESPHome / HomematicIP
# ════════════════════════════════════════════════════════════

