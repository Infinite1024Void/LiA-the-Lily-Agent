#!/bin/bash
# chronicler.sh — System-Snapshot Collector for LIA
# Writes /config/.lily-agent/system-snapshot.json (Supervisor API based).
# Mandatory fields (hostname, ha_core, supervisor) validated; abort on missing.
# system-info.md stays untouched — LIA maintains that.
#
# Trigger: install.sh, reinstall.sh, manually in LIA session.
# No daemon, no long-running process.
set -euo pipefail

STATE_DIR="/config/.lily-agent"
SNAPSHOT="${STATE_DIR}/system-snapshot.json"

# ── Guard: SUPERVISOR_TOKEN required ─────────────────────────────────────────
if [[ -z "${SUPERVISOR_TOKEN:-}" ]]; then
  echo "[$(date '+%H:%M:%S')] chronicler: SUPERVISOR_TOKEN nicht gesetzt — Snapshot uebersprungen"
  exit 1
fi

# ── Collect all data, pass via tempfile (avoids ARG_MAX on large responses) ──
_TMP=$(mktemp /tmp/lia-chronicler-XXXXXX)
export _TMP
trap "rm -f '$_TMP'" EXIT

python3 -c "
import urllib.request, json, os
token = os.environ['SUPERVISOR_TOKEN']
tmp_path = os.environ['_TMP']
def api(ep, timeout=5):
    try:
        req = urllib.request.Request(f'http://supervisor/{ep}', headers={'Authorization': f'Bearer {token}'})
        return json.loads(urllib.request.urlopen(req, timeout=timeout).read())
    except Exception as e:
        import sys; print(f'[WARN] {ep}: {e}', file=sys.stderr)
        return {}
data = {'core': api('core/info'), 'host': api('host/info'), 'os': api('os/info'), 'sup': api('supervisor/info'), 'addons': api('addons')}
# Extended: entities + integrations for lia health --diff
for ep, key in [('core/api/states', 'states'), ('core/api/config/config_entries', 'config_entries')]:
    try:
        req = urllib.request.Request(f'http://supervisor/{ep}', headers={'Authorization': f'Bearer {token}'})
        data[key] = json.loads(urllib.request.urlopen(req, timeout=15).read())
    except Exception as e:
        data[key] = []  # skip silently — endpoint may not exist on this HA version
with open(tmp_path, 'w') as _wf:
    json.dump(data, _wf)
"

python3 - "$_TMP" "$SNAPSHOT" << 'PYEOF'
import sys, json, os, glob, tempfile
from datetime import datetime, timezone

def safe(data, *keys, default="\u2014"):
    d = data
    for k in keys:
        if isinstance(d, dict):
            d = d.get(k, default)
        else:
            return default
    return d if d is not None else default

data_file = sys.argv[1]
outpath   = sys.argv[2]

with open(data_file) as _rf:
    raw = json.load(_rf)
core    = raw.get("core", {})
host    = raw.get("host", {})
osinfo  = raw.get("os", {})
sup     = raw.get("sup", {})
addons  = raw.get("addons", {})
states_raw       = raw.get("states", [])
config_entries   = raw.get("config_entries", [])

# ── System ────────────────────────────────────────────────────────
snapshot = {
    "timestamp": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    "system": {
        "hostname":    safe(host, "data", "hostname"),
        "hardware":    safe(host, "data", "chassis"),
        "haos":        safe(osinfo, "data", "version"),
        "ha_core":     safe(core, "data", "version"),
        "ha_latest":   safe(core, "data", "version_latest"),
        "supervisor":  safe(sup, "data", "version") if safe(sup, "data", "version") != "\u2014" else safe(sup, "data", "supervisor"),
        "kernel":      safe(host, "data", "kernel"),
        "timezone":    safe(host, "data", "timezone"),
    },
    "disk": {},
    "addons": [],
    "entities": [],
    "automations": [],
    "integrations": [],
    "custom_components": [],
    "lily_agent": "?",
}

# ── Validate mandatory fields (P-01 — no silent placeholder data) ─
_sys = snapshot["system"]
_missing = [k for k in ("hostname", "ha_core", "supervisor") if _sys.get(k) in (None, "\u2014", "")]
if _missing:
    print(f"[{datetime.now(timezone.utc).strftime('%H:%M:%S')}] chronicler: ABBRUCH — Pflichtfelder fehlen: {', '.join(_missing)}")
    sys.exit(1)

# ── Disk ──────────────────────────────────────────────────────────
try:
    st = os.statvfs("/config")
    total_mb = (st.f_blocks * st.f_frsize) // (1024*1024)
    free_mb  = (st.f_bavail * st.f_frsize) // (1024*1024)
    used_pct = round((1 - st.f_bavail / st.f_blocks) * 100) if st.f_blocks > 0 else 0
    snapshot["disk"] = {"total_mb": total_mb, "free_mb": free_mb, "used_pct": used_pct}
except Exception:
    pass

# ── Add-ons ───────────────────────────────────────────────────────
try:
    for a in safe(addons, "data", "addons", default=[]):
        snapshot["addons"].append({
            "name":    a.get("name", "\u2014"),
            "slug":    a.get("slug", ""),
            "version": a.get("version", "\u2014"),
            "state":   a.get("state", a.get("status", "\u2014")),
        })
    snapshot["addons"].sort(key=lambda x: x["name"])
except Exception:
    pass

# ── Entities (slim: entity_id + state for health --diff) ─────────
_states = states_raw if isinstance(states_raw, list) else []
for e in _states:
    eid = e.get("entity_id", "")
    if eid:
        snapshot["entities"].append({
            "entity_id": eid,
            "state":     e.get("state", "?"),
        })

# ── Automations (from states, domain=automation) ─────────────────
for e in _states:
    eid = e.get("entity_id", "")
    if eid.startswith("automation."):
        attrs = e.get("attributes", {})
        snapshot["automations"].append({
            "entity_id":     eid,
            "id":            attrs.get("id", eid),
            "friendly_name": attrs.get("friendly_name", eid),
            "state":         e.get("state", "?"),
        })

# ── Integrations (config entries) ────────────────────────────────
_entries = config_entries if isinstance(config_entries, list) else []
for i in _entries:
    snapshot["integrations"].append({
        "domain":   i.get("domain", ""),
        "entry_id": i.get("entry_id", ""),
        "title":    i.get("title", ""),
    })

# ── Custom Components ─────────────────────────────────────────────
cc_dir = "/config/custom_components"
if os.path.isdir(cc_dir):
    for name in sorted(os.listdir(cc_dir)):
        mf = os.path.join(cc_dir, name, "manifest.json")
        ver = "\u2014"
        try:
            ver = json.load(open(mf)).get("version", "\u2014")
        except Exception:
            pass
        snapshot["custom_components"].append({"name": name, "version": ver})

# ── lily-agent version ────────────────────────────────────────────
try:
    iv = os.path.join(os.path.dirname(outpath), "installed_version")
    snapshot["lily_agent"] = open(iv).read().strip()
except Exception:
    try:
        with open("/usr/local/bin/lily-agent") as f:
            for line in f:
                if line.startswith("VERSION="):
                    snapshot["lily_agent"] = line.split('"')[1]
                    break
    except Exception:
        pass

# ── Atomic write (temp → rename, keeps old snapshot on failure) ───
os.makedirs(os.path.dirname(outpath), exist_ok=True)
fd, tmppath = tempfile.mkstemp(dir=os.path.dirname(outpath), suffix=".tmp")
try:
    with os.fdopen(fd, "w") as f:
        json.dump(snapshot, f, indent=2, ensure_ascii=False)
    os.replace(tmppath, outpath)
except Exception:
    os.unlink(tmppath)
    raise

_e = len(snapshot["entities"])
_a = len(snapshot["automations"])
_i = len(snapshot["integrations"])
print(f"[{datetime.now(timezone.utc).strftime('%H:%M:%S')}] chronicler: {outpath} ({len(snapshot['addons'])} addons, {_e} entities, {_a} automations, {_i} integrations, {len(snapshot['custom_components'])} cc)")
PYEOF
