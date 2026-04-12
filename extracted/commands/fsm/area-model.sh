#!/bin/bash
# commands/fsm/area-model.sh — lily-agent FSM sub-command



_fsm_area_model() {
    _fsm_header
    AMODEL_AREA=""
    _ARGV=("$@"); _IDX=2
    while [[ $_IDX -lt ${#_ARGV[@]} ]]; do
      case "${_ARGV[$_IDX]}" in
        --area) _IDX=$((_IDX+1)); AMODEL_AREA="${_ARGV[$_IDX]:-}" ;;
      esac
      _IDX=$((_IDX+1))
    done
    [[ -z "$AMODEL_AREA" ]] && { _err "Usage: lia fsm area-model --area <raum>"; return 1; }

    echo "  Area-Modell fuer: ${CYAN}${AMODEL_AREA}${NC}"
    echo ""

    # ── HA-API: Entitaeten dieser Area live abfragen ──────────────
    echo "  Schritt 1: HA-Live-Inventar"
    # H-01 Fix: curl-Output erst in Variable, dann via argv — pipe+heredoc-Konflikt vermieden
    if [[ -z "${SUPERVISOR_TOKEN:-}" ]]; then
      _err "SUPERVISOR_TOKEN nicht gesetzt — API nicht erreichbar"
      return 1
    fi
    _AMODEL_JSON=$(curl -sf -H "Authorization: Bearer ${SUPERVISOR_TOKEN}" \
      "http://supervisor/core/api/states" 2>/dev/null) || {
      _err "HA API nicht erreichbar"
      return 1
    }
    if [[ -z "$_AMODEL_JSON" || "$_AMODEL_JSON" == "[]" ]]; then
      _err "HA API nicht erreichbar oder leer — area-model abgebrochen"
      return 1
    fi
    local _AM_TMP; _AM_TMP=$(mktemp /tmp/lia-amodel-XXXXXX)
    trap "rm -f '$_AM_TMP'" RETURN
    printf '%s\n' "$_AMODEL_JSON" > "$_AM_TMP"
    HA_ENTITIES=$(python3 - "$AMODEL_AREA" "$_AM_TMP" << 'AMODEL_FILTER'
import sys, json, re
area = sys.argv[1].lower().replace(" ", "_")
try:
    states = json.loads(open(sys.argv[2]).read())
    matched = []
    for s in states:
        eid = s['entity_id'].lower()
        aname = re.sub(r'^\d{2}_','', area)  # strip numeric prefix for matching
        if aname in eid or area in eid:
            matched.append(s['entity_id'])
    for e in sorted(matched):
        print(e)
except Exception:
    pass
AMODEL_FILTER
)

    rm -f "$_AM_TMP"
    if [[ -z "$HA_ENTITIES" ]]; then
      _wrn "Keine HA-API-Entitaeten gefunden fuer Area '${AMODEL_AREA}'"
      echo "  Fallback: Auswertung aus YAML-Bestand (lia fsm audit --area ...)"
    else
      echo ""
      python3 - "$HA_ENTITIES" << 'AMODEL_PY'
import sys, re
from collections import defaultdict

G='\033[0;32m'; R='\033[0;31m'; Y='\033[1;33m'; C='\033[0;36m'; NC='\033[0m'; BOLD='\033[1m'

entities = [l.strip() for l in sys.argv[1].splitlines() if l.strip()]
dev = {'motion':[], 'lux':[], 'lights':[], 'buttons':[], 'helpers':[], 'timers':[], 'other':[]}

for e in entities:
    p = e.split('.')
    if len(p) < 2: continue
    domain, name = p[0], p[1]
    nl = name.lower()
    if domain == 'binary_sensor' and any(kw in nl for kw in
            ['motion','pir','presence','praesenz','bewegung','occupancy']):
        dev['motion'].append(e)
    elif domain == 'sensor' and any(kw in nl for kw in
            ['lux','illuminance','helligkeit','brightness']):
        dev['lux'].append(e)
    elif domain == 'light':
        dev['lights'].append(e)
    elif domain in ('event','input_button') and any(kw in nl for kw in
            ['taster','button','schalter','remote','taste']):
        dev['buttons'].append(e)
    elif domain in ('input_select','input_boolean'):
        dev['helpers'].append(e)
    elif domain == 'timer':
        dev['timers'].append(e)
    else:
        dev['other'].append(e)

print(f"  {BOLD}Live-Inventar aus HA-API:{NC}")
for label, key in [
    ('Bewegungsmelder (BW/PM)', 'motion'),
    ('Lux-/Helligkeitssensor',  'lux'),
    ('Leuchten / Gruppen',      'lights'),
    ('Taster / Bediengeraet',   'buttons'),
    ('Helper (input_select)',   'helpers'),
    ('Timer-Entities',          'timers'),
]:
    lst = dev[key]
    if lst:
        items = ', '.join(lst[:4]) + (f' +{len(lst)-4}' if len(lst) > 4 else '')
        print(f"    {label:<24}: {G}{len(lst)}x{NC}  {items}")
    else:
        print(f"    {label:<24}:  --")

# DO scoring
has_motion = bool(dev['motion'])
has_lux    = bool(dev['lux'])
has_light  = bool(dev['lights'])
has_button = bool(dev['buttons'])
do = {
    'DO-01': has_motion and has_light,
    'DO-02': has_lux and has_light,
    'DO-03': has_button,
    'DO-04': has_button and has_motion,
    'DO-05': has_motion and has_lux and has_light and has_button,
}
print()
print(f"  {BOLD}Device-derived Opportunities:{NC}")
do_desc = [
    ('DO-01','Praesenzlicht-Opportunity (BW/PM + Licht)'),
    ('DO-02','Lux-gesteuerte Automatik (Lux + Licht)'),
    ('DO-03','Override-faehiger Taster vorhanden'),
    ('DO-04','Manual-On/Off-FSM naheliegend'),
    ('DO-05','Vollstaend. Geraetepaket (BW/PM+Lux+Licht+Taster)'),
]
for code, desc in do_desc:
    if do[code]:
        print(f"    {G}[JA]{NC}  {code}: {desc}")
    else:
        print(f"    {Y}[--]{NC}  {code}: {desc}")

if do['DO-05'] or (do['DO-01'] and do['DO-03']):
    print()
    print(f"  {BOLD}Architektur-Empfehlung:{NC}")
    print(f"    Standard-Sollbild: Praesenzlicht mit temporaerem Override")
    print(f"    Zielzustaende    : OFF | ACTIVE | COOLDOWN | MANUAL_ON | MANUAL_OFF")
    if do['DO-02']:
        print(f"    Lux-Gate         : Einschaltbedingung Helligkeit < Schwellwert")
    print(f"    MANUAL_OFF       : Taster AUS -> deaktiviert BW/PM temporaer")
    print(f"    MANUAL_ON        : Taster EIN -> deaktiviert Sensor-Automatik temporaer")
    print(f"    Rueckkehr        : kontrollierter Timeout -> OFF / Auto-Pfad")
    print()
    target = 3 if (has_button and has_motion) else 2
    print(f"    {G}Ziel-Level : L{target}{NC}")
    print(f"    Naechster Schritt: lia fsm audit --area <area> --include-devices")
elif do['DO-01']:
    print()
    print(f"  {Y}[INFO]{NC} BW/PM + Licht erkannt, aber kein Taster.")
    print(f"        Einfache Praesenzautomatik (L2) ohne Override-Pfad moeglich.")
else:
    print()
    print(f"  Kein Praesenzlicht-Muster erkannt.")
    print(f"  Tipp: lia fsm audit --area <area> fuer Cluster-Analyse")
AMODEL_PY
    fi
    echo ""
    return 0

}


