#!/bin/bash
set -euo pipefail
# lia-button-onboard.sh v2.1 — Universal HmIP/HmIPW Button-Device Onboarding
# Gilt für: WRC2, WRC6, SPDR, KRC4, HM-PBI-4-FM, BSL, BRC2, DRS4, DRS8 u.a.
# Ausführen im Claude Terminal Pro nach Anlernen in der CCU.
#
# Usage: bash /config/.lily-agent/tools/lia-button-onboard.sh [ADDR]
#   ADDR = Kurz-Adresse des Tasters (z.B. 4FCA, 0415)
#   Ohne ADDR: listet alle Button-Devices auf

TOKEN="${SUPERVISOR_TOKEN:?SUPERVISOR_TOKEN nicht gesetzt}"
API="http://supervisor/core/api"
ADDR="${1:-}"
export LIA_ADDR_FILTER
LIA_ADDR_FILTER=$(echo "$ADDR" | tr '[:upper:]' '[:lower:]')
_TMP_CCU=$(mktemp /tmp/lia_button_XXXXXX.json)
export LIA_TMP_CCU="$_TMP_CCU"
trap 'rm -f "$_TMP_CCU"' EXIT INT TERM

echo "══════════════════════════════════════════════════"
echo "  HmIP Button-Device Onboarding v2"
echo "══════════════════════════════════════════════════"

# ── 1. CCU-Verbindung + HW-Adresse aus CCU lesen ────────────
echo ""
echo "── 1. CCU-Verbindung + Geräte-Info"

python3 << 'PYEOF'
import json, os, urllib.request, sys

addr_filter = os.environ.get("LIA_ADDR_FILTER", "")
token = os.environ['SUPERVISOR_TOKEN']

with open('/config/.storage/core.config_entries') as f:
    entries = json.load(f)['data']['entries']
hmip_entry = None
for e in entries:
    if e.get('domain') == 'homematicip_local':
        hmip_entry = e
        break

if not hmip_entry:
    print("  FEHLER: Keine homematicip_local Integration gefunden.")
    sys.exit(1)

ccu_host = hmip_entry.get('data', {}).get('host', 'unbekannt')
entry_id = hmip_entry.get('entry_id', '')
username = hmip_entry.get('data', {}).get('username', '')
password = hmip_entry.get('data', {}).get('password', '')

print(f"  CCU: {ccu_host}")
print(f"  Entry-ID: {entry_id}")

if ccu_host and not ccu_host.startswith("https"):
    print("  \u26a0\ufe0f  CCU-Verbindung: HTTP uebertraegt Credentials unverschluesselt.")

try:
    login_payload = json.dumps({
        "method": "Session.login",
        "params": {"username": username, "password": password}
    }).encode()
    req = urllib.request.Request(
        f"http://{ccu_host}/api/homematic.cgi",
        headers={"Content-Type": "application/json"},
        data=login_payload
    )
    resp = urllib.request.urlopen(req, timeout=10)
    session_id = json.loads(resp.read()).get("result")

    if not session_id:
        print("  FEHLER: CCU Login fehlgeschlagen.")
        sys.exit(1)

    list_payload = json.dumps({
        "method": "Device.listAllDetail",
        "params": {"_session_id_": session_id}
    }).encode()
    req = urllib.request.Request(
        f"http://{ccu_host}/api/homematic.cgi",
        headers={"Content-Type": "application/json"},
        data=list_payload
    )
    resp = urllib.request.urlopen(req, timeout=30)
    devices = json.loads(resp.read()).get("result", [])

    BUTTON_TYPES = ["WRC6", "WRC2", "SPDR", "KRC4", "PBI", "BSL", "BRC2", "DRS4", "DRS8"]
    found_ccu = []

    for d in devices:
        dtype = d.get("type", "")
        addr_full = d.get("address", "")
        name = d.get("name", "")
        is_button = any(bt in dtype for bt in BUTTON_TYPES)
        if not is_button:
            continue
        addr_short = addr_full[-4:].lower() if len(addr_full) >= 4 else addr_full.lower()
        if addr_filter and addr_filter not in addr_full.lower() and addr_filter not in addr_short:
            continue
        found_ccu.append({
            "name": name, "type": dtype, "address": addr_full,
            "addr_short": addr_short.upper(),
            "firmware": d.get("firmware", "?"),
            "children": len(d.get("children", [])),
        })

    urllib.request.urlopen(urllib.request.Request(
        f"http://{ccu_host}/api/homematic.cgi",
        headers={"Content-Type": "application/json"},
        data=json.dumps({"method": "Session.logout", "params": {"_session_id_": session_id}}).encode()
    ), timeout=5)

    if not found_ccu:
        if addr_filter:
            print(f"\n  Kein Button-Device mit '{addr_filter.upper()}' in CCU gefunden.")
        else:
            print("\n  Keine Button-Devices in CCU gefunden.")
        sys.exit(1)

    print(f"\n  {len(found_ccu)} Button-Device(s) in CCU:\n")
    for d in found_ccu:
        print(f"  [{d['addr_short']}] {d['name']}")
        print(f"      Typ: {d['type']} | FW: {d['firmware']} | Adresse: {d['address']} | Kanaele: {d['children']}")
        print()

    tmp_path = os.environ.get("LIA_TMP_CCU", "/tmp/lia_button_ccu.json")
    with open(tmp_path, "w") as f:
        json.dump({"entry_id": entry_id, "ccu_host": ccu_host, "devices": found_ccu}, f, indent=2)

except Exception as e:
    print(f"  FEHLER CCU-Verbindung: {e}")
    print(f"  Abbruch — ohne CCU-Daten kein Onboarding moeglich.")
    sys.exit(1)
PYEOF

if [ -z "$ADDR" ]; then
    echo "── Kein ADDR angegeben. Aufruf mit: bash /config/.lily-agent/tools/lia-button-onboard.sh <ADDR>"
    exit 0
fi

# ── 2. Naming-Check ─────────────────────────────────────────
echo "── 2. Naming-Check (CCU)"
python3 << 'PYEOF'
import json, re, os
tmp_path = os.environ.get("LIA_TMP_CCU", "/tmp/lia_button_ccu.json")
with open(tmp_path) as f:
    data = json.load(f)
addr_filter = os.environ.get("LIA_ADDR_FILTER", "")
for d in data["devices"]:
    if addr_filter not in d["address"].lower():
        continue
    name = d["name"]
    if re.match(r"^\d{2}_\w+_\d{2}_\d{2}_\d{2}_", name):
        print(f"  OK: '{name}' folgt dem Schema XX_Raum_YY_ZZ_VV_...")
    else:
        print(f"  WARNUNG: '{name}' folgt NICHT dem Schema.")
        print(f"  → In CCU umbenennen BEVOR Integration reload!")
        print(f"  → Beispiel: 01_Flur_08_03_00_6fach-Taster:{d['addr_short']}")
    print(f"  HW-Adresse (aus CCU): {d['address']}")
PYEOF

# ── 3. Central Links ────────────────────────────────────────
echo ""
echo "── 3. Central Links"
python3 << 'PYEOF'
import json, os, urllib.request
tmp_path = os.environ.get("LIA_TMP_CCU", "/tmp/lia_button_ccu.json")
with open(tmp_path) as f:
    data = json.load(f)
token = os.environ["SUPERVISOR_TOKEN"]
entry_id = data["entry_id"]
print(f"  Erstelle Central Links (entry_id: {entry_id})...")
payload = json.dumps({"entry_id": entry_id}).encode()
req = urllib.request.Request(
    "http://supervisor/core/api/services/homematicip_local/create_central_links",
    headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
    data=payload
)
try:
    resp = urllib.request.urlopen(req, timeout=30)
    print(f"  Central Links erstellt (HTTP {resp.status}).")
except Exception as e:
    print(f"  FEHLER: {e}")
    print(f"  → Manuell: script.hmip_create_central_links oder CCU WebUI")
    print(f"  ⚠️  HA-Service braucht Online-Device. Fallback bei unavailable:")
    print(f"     CCU WebUI → Geräte → Central Links anlegen")
    print(f"     Oder: CCU JSON-RPC Interface.addLink (braucht CCU-IP + Credentials)")
PYEOF

# ── 4. Entity-Check ─────────────────────────────────────────
echo ""
echo "── 4. Entity-Check in HA"
python3 << 'PYEOF'
import json, os, urllib.request
addr_filter = os.environ.get("LIA_ADDR_FILTER", "")
token = os.environ["SUPERVISOR_TOKEN"]
req = urllib.request.Request(
    "http://supervisor/core/api/states",
    headers={"Authorization": f"Bearer {token}"}
)
with urllib.request.urlopen(req) as r:
    states = json.loads(r.read())
found = unavail = restored = 0
for s in states:
    eid = s["entity_id"]
    if addr_filter not in eid.lower():
        continue
    state = s["state"]
    is_restored = s.get("attributes", {}).get("restored", False)
    if state == "unavailable": unavail += 1; status = "UNAVAILABLE"
    elif is_restored: restored += 1; status = "RESTORED (stale)"
    else: status = "OK"
    found += 1
    print(f"  [{status}] {eid}: {state}")
if found == 0:
    print(f"  Keine Entities mit '{addr_filter.upper()}' gefunden.")
    print(f"  → Integration reload noetig")
elif unavail > 0 or restored > 0:
    print(f"\n  {found} Entities: {found-unavail-restored} OK, {unavail} unavailable, {restored} restored")
    print(f"  → Integration reload noetig")
else:
    print(f"\n  Alle {found} Entities verfuegbar.")
PYEOF

# ── 5. device_id + Automations-Abgleich ─────────────────────
echo ""
echo "── 5. device_id + Automations-Check"
python3 << 'PYEOF'
import json, os
addr_filter = os.environ.get("LIA_ADDR_FILTER", "")
with open("/config/.storage/core.device_registry") as f:
    devices = json.load(f)["data"]["devices"]
dev_id = dev_name = None
for d in devices:
    if addr_filter in str(d.get("identifiers", "")).lower():
        dev_id = d.get("id")
        dev_name = d.get("name_by_user") or d.get("name")
        break
if not dev_id:
    print(f"  Keine device_id fuer {addr_filter.upper()} — Integration reload noetig")
else:
    print(f"  Device: {dev_name}")
    print(f"  device_id: {dev_id}")
    if not os.path.isfile("/config/automations.yaml"):
        print(f"  /config/automations.yaml nicht vorhanden — device_id in Package-Dateien manuell suchen")
    else:
        with open("/config/automations.yaml") as f:
            lines = f.readlines()
        refs_match = refs_mismatch = 0
        old_ids = set()
        for i, line in enumerate(lines):
            if "device_id:" not in line:
                continue
            context = "".join(lines[max(0,i-10):min(len(lines),i+10)]).lower()
            if addr_filter in context:
                did = line.strip().split("device_id:")[-1].strip().strip("'\"")
                if did == dev_id: refs_match += 1
                else: refs_mismatch += 1; old_ids.add(did)
        print(f"\n  Automations-Referenzen:")
        if refs_match: print(f"    {refs_match}x device_id MATCH")
        if refs_mismatch:
            print(f"    {refs_mismatch}x device_id MISMATCH — tauschen!")
            for oid in old_ids:
                print(f"      Alt: {oid}  →  Neu: {dev_id}")
        if not refs_match and not refs_mismatch:
            print(f"    Keine device_id-Referenzen fuer {addr_filter.upper()} gefunden")
PYEOF

# ── 6. Event-Test Anleitung ─────────────────────────────────
echo ""
echo "── 6. Event-Test"
echo "  1. HA → Developer Tools → Events → 'homematic.keypress' lauschen"
echo "  2. Jede Taste kurz + lang druecken → Event muss erscheinen"
echo "  3. Pruefen: address im Event = HW-Adresse aus Schritt 1"

echo ""
echo "══════════════════════════════════════════════════"
echo "  Checkliste"
echo "══════════════════════════════════════════════════"
echo "  [ ] CCU-Name korrekt (XX_Raum_YY_ZZ_VV_...)"
echo "  [ ] HW-Adresse aus CCU gelesen"
echo "  [ ] Central Links erstellt"
echo "  [ ] Integration reloaded"
echo "  [ ] Entities verfuegbar"
echo "  [ ] device_id in Event-Triggern korrekt"
echo "  [ ] Event-Test bestanden"
echo "  [ ] LED-Feedback getestet"
echo "══════════════════════════════════════════════════"

# cleanup via trap EXIT
