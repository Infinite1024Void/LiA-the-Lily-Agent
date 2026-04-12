#!/bin/bash
# commands/fsm/audit.sh — lily-agent FSM sub-command



_fsm_audit() {
    _fsm_header

    # Argument-Parsing (--all | --area <n> [--cluster <n>] [--include-devices])
    AUDIT_ALL=false; AUDIT_AREA=""; AUDIT_CLUSTER=""; AUDIT_DEVICES=false
    _ARGV=("$@"); _IDX=2
    while [[ $_IDX -lt ${#_ARGV[@]} ]]; do
      case "${_ARGV[$_IDX]}" in
        --all)             AUDIT_ALL=true ;;
        --area)            _IDX=$((_IDX+1)); AUDIT_AREA="${_ARGV[$_IDX]:-}" ;;
        --cluster)         _IDX=$((_IDX+1)); AUDIT_CLUSTER="${_ARGV[$_IDX]:-}" ;;
        --include-devices) AUDIT_DEVICES=true ;;
      esac
      _IDX=$((_IDX+1))
    done

    if [[ "$AUDIT_ALL" == false && -z "$AUDIT_AREA" ]]; then
      echo "  Usage:"
      echo "    lia fsm audit --all                          Alle Areas + Cluster"
      echo "    lia fsm audit --area <n>                     Einzelne Area (z.B. 01_Flur)"
      echo "    lia fsm audit --area <n> --cluster <typ>     Einzelner Cluster"
      echo "    lia fsm audit --all --include-devices        + Geraete-Achse (DO-01..DO-05)"
      echo "    lia fsm audit --area <n> --include-devices   + Sollbild-Pruefung fuer den Raum"
      echo ""
      echo "  Bewertungshierarchie: Automation > Cluster > Area > Portfolio"
      echo "  Drei Bewertungsachsen: Code-Achse / Cluster-Achse / Geraete-Achse"
      echo "  Grundregel: Keine FSM-Level-Empfehlung aus einer Einzelautomation,"
      echo "  wenn mehrere Automationen denselben Use Case oder Raumkontext teilen."
      return 1
    fi

    # Scan-Verzeichnisse bestimmen
    SCAN_DIRS=()
    [[ -d /config/packages    ]] && SCAN_DIRS+=("/config/packages")
    [[ -d /config/automations ]] && SCAN_DIRS+=("/config/automations")
    if [[ ${#SCAN_DIRS[@]} -eq 0 ]]; then
      _err "Keine Automations-Verzeichnisse gefunden (/config/packages, /config/automations)"
      return 1
    fi

    # ── Python3-Analyse-Engine ────────────────────────────────────
    if [[ $_HAS_PYYAML -eq 0 ]]; then
      _err "PyYAML nicht installiert — lia fsm scan/audit benötigt PyYAML"
      echo "  Fix: pip install pyyaml --break-system-packages"
      return 1
    fi
    local AUDIT_EXIT=0
    python3 - "${AUDIT_ALL}" "${AUDIT_AREA:-}" "${AUDIT_CLUSTER:-}" "${AUDIT_DEVICES}" "${SCAN_DIRS[@]}" <<'AUDIT_PY' || AUDIT_EXIT=$?
import sys, os, re, glob, yaml
from collections import defaultdict

audit_all      = sys.argv[1].lower() == "true"
filter_area    = sys.argv[2].lower().strip()
filter_cluster = sys.argv[3].lower().strip()
include_devices= sys.argv[4].lower() == "true"
scan_dirs      = sys.argv[5:]

G='\033[0;32m'; R='\033[0;31m'; Y='\033[1;33m'; C='\033[0;36m'; NC='\033[0m'; BOLD='\033[1m'
def ok(s):  return f"{G}[OK]{NC} {s}"
def err(s): return f"{R}[FAIL]{NC} {s}"
def wrn(s): return f"{Y}[WARN]{NC} {s}"
def hdr(s): return f"{BOLD}{s}{NC}"
def lvl(n): return f"{G}L{n}{NC}" if n >= 2 else (f"{Y}L{n}{NC}" if n == 1 else f"L{n}")

# --- 1. YAML-Dateien einlesen ---
files_found = []
for d in scan_dirs:
    files_found += glob.glob(os.path.join(d, "**", "*.yaml"), recursive=True)
    files_found += glob.glob(os.path.join(d, "**", "*.yml"),  recursive=True)
files_found = sorted(set(files_found))

def extract_entities(obj, out=None):
    if out is None: out = set()
    if isinstance(obj, str):
        for m in re.finditer(r'\b([a-z_]+\.[a-z0-9_]+(?:\.[a-z0-9_]+)?)\b', obj):
            e = m.group(1)
            if e.split('.')[0] in {
                'light','switch','cover','climate','fan','media_player','sensor',
                'binary_sensor','input_select','input_boolean','input_number',
                'timer','scene','script','automation','person','device_tracker',
                'sun','weather','calendar','number','button','select','text','event'
            }:
                out.add(e)
    elif isinstance(obj, dict):
        for v in obj.values(): extract_entities(v, out)
    elif isinstance(obj, list):
        for i in obj: extract_entities(i, out)
    return out

def detect_area(fpath, automations, raw_text):
    basename = os.path.basename(fpath).lower()
    parent   = os.path.basename(os.path.dirname(fpath))
    if re.match(r'^\d{2}_\w', parent) or (
        len(parent) >= 3 and parent.lower() not in
        {'packages', 'automations', 'config', 'includes', 'custom_components'}
    ):
        return parent.lower().replace(' ', '_')
    m = re.match(r'^(\d{2}_[a-z]+)[\._-]', basename)
    if m: return m.group(1)
    m = re.match(r'^([a-z]{3,})_', basename)
    if m and m.group(1) not in {'auto','automation','fsm','lia','test','template',
                                 'package','pkg','common','global','shared'}:
        return m.group(1)
    for a in (automations or []):
        alias = str(a.get('alias', a.get('id', ''))).lower().replace(' ', '_')
        m = re.match(r'^(\d{2}_[a-z]+)[\._-]', alias)
        if m: return m.group(1)
        m = re.match(r'^([a-z]{3,})[\._-]', alias)
        if m and m.group(1) not in {'auto','fsm','lia','test','light','switch'}:
            return m.group(1)
    return 'unknown'

def detect_cluster(entities, basename, automations, raw_text):
    domains = defaultdict(list)
    for e in entities:
        p = e.split('.')
        if len(p) >= 2: domains[p[0]].append(p[1])
    kw_map = [
        (['licht','light'],                    'light'),
        (['rollo','rolladen','cover','shutter'],'cover'),
        (['heizung','klima','climate','therm'], 'climate'),
        (['szene','scene'],                    'scene'),
        (['praesenz','presence','motion','pir'],'presence'),
        (['nacht','night'],                    'night'),
        (['luft','vent','fan'],                'ventilation'),
        (['benach','notif','alert'],           'notification'),
        (['media','tv','audio'],               'media'),
        (['tuer','door','fenster','window'],   'door_window'),
    ]
    bn = basename.lower()
    for keywords, cname in kw_map:
        if any(kw in bn for kw in keywords):
            return cname
    domain_priority = ['light','cover','climate','fan','media_player','switch','scene','script']
    for d in domain_priority:
        if d in domains: return d
    return 'misc'

def classify_devices(entities):
    """Classify entities into device categories for Geraete-Achse (Addendum v0.9.2)."""
    motion=[]; lux=[]; lights=[]; buttons=[]; helpers=[]; timers=[]
    for e in entities:
        p = e.split('.')
        if len(p) < 2: continue
        domain, name = p[0], p[1]
        nl = name.lower()
        if domain == 'binary_sensor':
            if any(kw in nl for kw in ['motion','pir','presence','praesenz',
                                        'bewegung','occupancy','bewohner']):
                motion.append(e)
        elif domain == 'sensor':
            if any(kw in nl for kw in ['lux','illuminance','helligkeit','brightness']):
                lux.append(e)
        elif domain == 'light':
            lights.append(e)
        elif domain in ('event', 'input_button'):
            if any(kw in nl for kw in ['taster','button','schalter','switch',
                                        'remote','key','taste']):
                buttons.append(e)
        elif domain == 'switch':
            if any(kw in nl for kw in ['taster','button','schalter','remote']):
                buttons.append(e)
        elif domain in ('input_select','input_boolean'):
            helpers.append(e)
        elif domain == 'timer':
            timers.append(e)
    return {
        'motion':  list(set(motion)),
        'lux':     list(set(lux)),
        'lights':  list(set(lights)),
        'buttons': list(set(buttons)),
        'helpers': list(set(helpers)),
        'timers':  list(set(timers)),
    }

def score_do_opportunities(devices):
    """Score Device-derived Opportunity rules DO-01 through DO-05."""
    has_motion = len(devices['motion']) > 0
    has_lux    = len(devices['lux'])    > 0
    has_light  = len(devices['lights']) > 0
    has_button = len(devices['buttons'])> 0
    return {
        'DO-01': has_motion and has_light,
        'DO-02': has_lux and has_light,
        'DO-03': has_button,
        'DO-04': has_button and has_motion,
        'DO-05': has_motion and has_lux and has_light and has_button,
    }

def derive_sollbild(devices, ev, do):
    """Derive target architecture model from device inventory."""
    if not (do.get('DO-01') and do.get('DO-03')):
        return None
    deviations = []
    if ev['ap14']:
        deviations.append(
            f"  {R}[AP-14]{NC}  AN/AUS auf separate Dateien verteilt - kein gemeinsamer Zustandspfad")
    if not ev['shared_help']:
        deviations.append(
            f"  {Y}[WARN]{NC}   Kein gemeinsamer Zustandsspeicher (input_select fehlt)")
    if not ev['has_override'] and do.get('DO-03'):
        deviations.append(
            f"  {Y}[WARN]{NC}   Taster erkannt, aber MANUAL_ON/OFF nicht modelliert")
    if not ev['shared_timer'] and do.get('DO-01'):
        deviations.append(
            f"  {Y}[WARN]{NC}   Kein timer.* - COOLDOWN ohne Timer-Entity nicht stabil")
    if not ev['has_queued']:
        deviations.append(
            f"  {Y}[WARN]{NC}   mode: queued fehlt - Taster-Bounce kann Race erzeugen (AP-01)")
    if not deviations:
        deviations.append(f"  {G}[OK]{NC}   Bestand entspricht weitgehend dem Sollbild")
    target = 3 if (ev['total_autos'] >= 2 and (do.get('DO-05') or ev['has_override'])) else 2
    return {'deviations': deviations, 'target_level': target}

def classify_fil(raw):
    has_is    = 'input_select' in raw
    has_timer = 'timer.' in raw
    has_queue = 'mode: queued' in raw
    has_cancel= 'timer.cancel' in raw
    has_hast  = 'homeassistant_started' in raw
    has_nf    = 'not_from:' in raw
    has_cond  = bool(re.search(r'\bcondition:', raw))
    has_ft    = bool(re.search(r'\b(from:|to:)\s', raw))
    if has_is and has_timer and has_queue and has_cancel:
        if has_hast and has_nf: return 3
        return 2
    if has_cond or has_ft: return 1
    return 0

# --- 2. Dateien analysieren ---
file_data = []
for fpath in files_found:
    try:
        with open(fpath, 'r', errors='replace') as f:
            raw = f.read()
        doc = yaml.safe_load(raw)
    except Exception:
        continue
    if not isinstance(doc, dict): continue
    autos = doc.get('automation', [])
    if isinstance(autos, dict): autos = [autos]
    if not autos: continue

    entities = extract_entities(doc)
    area     = detect_area(fpath, autos, raw)
    cluster  = detect_cluster(entities, os.path.basename(fpath), autos, raw)
    fil      = classify_fil(raw)
    turn_on_only  = bool(re.search(r'turn_on|ACTIVE|MANUAL_ON', raw)) and \
                    not bool(re.search(r'turn_off|COOLDOWN|MANUAL_OFF\b|(?<![A-Z])OFF\b', raw))
    turn_off_only = bool(re.search(r'turn_off|COOLDOWN|OFF\b', raw)) and \
                    not bool(re.search(r'turn_on|ACTIVE|MANUAL_ON', raw))
    has_helper    = bool(re.search(r'\binput_select\.\w|input_boolean\.\w', raw))
    has_timer     = 'timer.' in raw
    has_delay     = bool(re.search(r'\bdelay:', raw))
    has_queued    = 'mode: queued' in raw
    has_override  = bool(re.search(r'MANUAL_ON|MANUAL_OFF|override', raw, re.I))
    num_autos     = len(autos)
    aliases       = [str(a.get('alias', a.get('id', '?'))) for a in autos]
    devices       = classify_devices(entities) if include_devices else None

    file_data.append({
        'path': fpath, 'basename': os.path.basename(fpath),
        'area': area, 'cluster': cluster,
        'entities': entities, 'num_autos': num_autos,
        'aliases': aliases, 'fil': fil,
        'turn_on_only': turn_on_only, 'turn_off_only': turn_off_only,
        'has_helper': has_helper, 'has_timer': has_timer,
        'has_delay': has_delay, 'has_queued': has_queued,
        'has_override': has_override, 'devices': devices,
    })

# --- 3. Gruppieren ---
areas = defaultdict(lambda: defaultdict(list))
for fd in file_data:
    areas[fd['area']][fd['cluster']].append(fd)

if not audit_all and filter_area:
    areas = {k: v for k, v in areas.items() if filter_area in k.lower()}
if filter_cluster:
    areas = {k: {ck: cv for ck, cv in v.items() if filter_cluster in ck.lower()}
             for k, v in areas.items()}
    areas = {k: v for k, v in areas.items() if v}

if not areas:
    print(f"\n{wrn('Keine Automationen gefunden.')}")
    if filter_area:
        print(f"   Filter: --area '{filter_area}'" +
              (f" --cluster '{filter_cluster}'" if filter_cluster else ""))
    sys.exit(0)

# --- 4. Cluster bewerten ---
def evaluate_cluster(cluster_files):
    total_autos = sum(f['num_autos'] for f in cluster_files)
    max_fil     = max(f['fil'] for f in cluster_files)
    on_files    = [f for f in cluster_files if f['turn_on_only']]
    off_files   = [f for f in cluster_files if f['turn_off_only']]
    ap14        = len(on_files) > 0 and len(off_files) > 0
    shared_help = any(f['has_helper'] for f in cluster_files)
    shared_tim  = any(f['has_timer'] for f in cluster_files)
    has_delay   = any(f['has_delay'] for f in cluster_files)
    has_queued  = any(f['has_queued'] for f in cluster_files)
    has_override= any(f['has_override'] for f in cluster_files)
    overlap = 0
    if len(cluster_files) > 1:
        for i, f1 in enumerate(cluster_files):
            for f2 in cluster_files[i+1:]:
                if f1['entities'] & f2['entities']:
                    overlap += 1
        max_p = len(cluster_files) * (len(cluster_files) - 1) / 2
        overlap_pct = round(overlap / max_p * 100) if max_p else 0
    else:
        overlap_pct = 100
    fsm_worthy = (
        total_autos >= 3 or ap14 or
        (has_delay and total_autos >= 2) or
        (total_autos >= 2 and overlap_pct >= 50)
    )
    if not fsm_worthy:
        target = None; rec = "Kein FSM-Kandidat - L0/L1 ausreichend"
    elif has_override or (shared_tim and total_autos >= 3):
        target = 3; rec = "FSM-Kandidat -> Ziel L3 (Robuste FSM + Neustart-Recovery)"
    else:
        target = 2; rec = "FSM-Kandidat -> Ziel L2 (Flache FSM)"
    findings = []
    if ap14:
        findings.append(("AP-14","KRITISCH",
            f"AN/AUS auf separate Dateien verteilt ({len(on_files)} AN, {len(off_files)} AUS)"))
    if total_autos >= 3 and not shared_help:
        findings.append(("AP-14","HOCH","Kein gemeinsamer Zustandsspeicher (input_select fehlt)"))
    if has_delay and not has_queued:
        findings.append(("AP-01","HOCH","delay: ohne mode: queued - Race Condition moeglich"))
    if total_autos >= 2 and overlap_pct < 30 and len(cluster_files) > 1:
        findings.append(("INFO","MITTEL",
            f"Geringe Entity-Ueberlappung ({overlap_pct}%) - evtl. kein gemeinsamer Use Case"))
    merged_devices = None
    if include_devices:
        merged = {'motion':[],'lux':[],'lights':[],'buttons':[],'helpers':[],'timers':[]}
        for f in cluster_files:
            if f['devices']:
                for k in merged:
                    merged[k] = list(set(merged[k] + f['devices'].get(k,[])))
        merged_devices = merged
    return {
        'total_autos': total_autos, 'max_fil': max_fil,
        'ap14': ap14, 'shared_help': shared_help, 'shared_timer': shared_tim,
        'has_delay': has_delay, 'has_queued': has_queued, 'has_override': has_override,
        'overlap_pct': overlap_pct, 'fsm_worthy': fsm_worthy,
        'target': target, 'rec': rec, 'findings': findings, 'devices': merged_devices,
    }

# --- 5. Ausgabe ---
print()
print(hdr('=' * 60))
print(hdr('  lia fsm audit - Use-Case-Cluster-Analyse'))
if include_devices:
    print(hdr('  + Geraete-Achse aktiv: DO-01..DO-05 / Sollbild-Pruefung'))
print(hdr('=' * 60))
print()

# Sektion A
print(hdr('-' * 60))
print(hdr('  A | AREA-ZUSAMMENFASSUNG'))
print(hdr('-' * 60))
for aname in sorted(areas):
    clusters = areas[aname]
    total_f  = sum(len(v) for v in clusters.values())
    total_a  = sum(sum(f['num_autos'] for f in v) for v in clusters.values())
    evals    = {cn: evaluate_cluster(cf) for cn, cf in clusters.items()}
    print(f"\n  {C}Area:{NC} {BOLD}{aname}{NC}   "
          f"({total_f} Datei{'en' if total_f!=1 else ''}, "
          f"{total_a} Automation{'en' if total_a!=1 else ''}, "
          f"{len(clusters)} Cluster)")
    for cn, ev in sorted(evals.items()):
        a_cnt  = ev['total_autos']
        badge  = (f"{G}[FSM->L{ev['target']}]{NC}" if ev['fsm_worthy']
                  else f"[L{ev['max_fil']} genuegt]")
        ap14m  = f"  {Y}[AP-14]{NC}" if ev['ap14'] else ""
        do_badge = ""
        if include_devices and ev['devices']:
            do = score_do_opportunities(ev['devices'])
            if do.get('DO-05'):
                do_badge = f"  {C}[DO-05]{NC}"
            elif do.get('DO-01') and do.get('DO-03'):
                do_badge = f"  {C}[DO-01+03]{NC}"
        print(f"    -> {cn:<18} {a_cnt:>2} Autos  {badge}{ap14m}{do_badge}")
print()

# Sektion B
print(hdr('-' * 60))
print(hdr('  B | CLUSTER-BEWERTUNG'))
print(hdr('-' * 60))
for aname in sorted(areas):
    for cname in sorted(areas[aname]):
        cf = areas[aname][cname]
        ev = evaluate_cluster(cf)
        print()
        print(f"  {C}{'--' * 28}{NC}")
        print(f"  {C}Area:{NC} {BOLD}{aname}{NC}  /  {C}Cluster:{NC} {BOLD}{cname}{NC}")
        print(f"  {C}{'--' * 28}{NC}")
        print()
        print(f"  Code-Achse:")
        print(f"    Dateien          : {len(cf)}")
        print(f"    Automationen     : {ev['total_autos']}")
        print(f"    Max FIL-Level    : {lvl(ev['max_fil'])}")
        print(f"    Entity-Kohaesion : {ev['overlap_pct']}%"
              + (" (hoch)" if ev['overlap_pct'] >= 60 else
                 " (mittel)" if ev['overlap_pct'] >= 30 else
                 f" {Y}(niedrig - Use Case pruefen){NC}"))
        print()
        print(f"  Cluster-Achse:")
        print(f"    AP-14 (AN/AUS-Split) : "
              + (wrn("erkannt") if ev['ap14'] else ok("nicht erkannt")))
        print(f"    Gemeins. Zustand     : "
              + (ok("vorhanden") if ev['shared_help'] else err("fehlt")))
        print(f"    Timer-Entity         : "
              + (ok("vorhanden") if ev['shared_timer'] else "  --"))
        print(f"    mode: queued         : "
              + (ok("vorhanden") if ev['has_queued'] else
                 (wrn("fehlt (delay:->AP-01)") if ev['has_delay'] else "  --")))
        print(f"    Override-Faehigkeit  : "
              + (ok("vorhanden") if ev['has_override'] else "  --"))

        # Geraete-Achse
        if include_devices and ev['devices']:
            dev = ev['devices']
            do  = score_do_opportunities(dev)
            sb  = derive_sollbild(dev, ev, do)
            print()
            print(f"  Geraete-Achse:")
            def fmt_inv(label, lst):
                if lst:
                    items = ', '.join(lst[:3]) + (f' +{len(lst)-3}' if len(lst) > 3 else '')
                    print(f"    {label:<22}: {G}{len(lst)}x{NC}  {items}")
                else:
                    print(f"    {label:<22}:  --")
            fmt_inv("Bewegungsmelder (BW/PM)", dev['motion'])
            fmt_inv("Lux-/Helligkeitssensor", dev['lux'])
            fmt_inv("Leuchten / Gruppen",     dev['lights'])
            fmt_inv("Taster / Bediengeraet",  dev['buttons'])
            fmt_inv("Helper (input_select)",  dev['helpers'])
            fmt_inv("Timer-Entities",         dev['timers'])
            print()
            print(f"  Device-derived Opportunities:")
            do_desc = [
                ('DO-01','Praesenzlicht-Opportunity (BW/PM + Licht)'),
                ('DO-02','Lux-gesteuerte Automatik (Lux + Licht)'),
                ('DO-03','Override-faehiger Taster vorhanden'),
                ('DO-04','Manual-On/Off-FSM naheliegend (Taster + BW/PM)'),
                ('DO-05','Vollstaend. Geraetepaket (BW/PM+Lux+Licht+Taster)'),
            ]
            for code, desc in do_desc:
                marker = ok(desc) if do.get(code) else f"  --  {desc}"
                print(f"    {code}: {marker}")
            if sb:
                print()
                print(f"  Sollbild-Pruefung:")
                print(f"    Zielarchitektur : Praesenzlicht mit temporaerem Override")
                print(f"    Zielzustaende   : OFF / ACTIVE / COOLDOWN / MANUAL_ON / MANUAL_OFF")
                if do.get('DO-02'):
                    print(f"    Lux-Gate        : Einschalten nur wenn Helligkeit < Schwellwert")
                print(f"    MANUAL_OFF      : Taster AUS -> deaktiviert BW/PM temporaer")
                print(f"    MANUAL_ON       : Taster EIN -> deaktiviert Sensor-Automatik temporaer")
                print(f"    Rueckkehr       : kontrollierter Timeout -> OFF / Auto-Pfad")
                print()
                print(f"  Abweichungsanalyse (Ist vs. Sollbild):")
                for d in sb['deviations']:
                    print(d)
                print()
                print(f"  {G}Geraetemotiviertes Ziel-Level : L{sb['target_level']}{NC}")
            elif do.get('DO-01') or do.get('DO-03'):
                print()
                print(f"  {Y}[INFO]{NC} Geraetebestand erlaubt Praesenzlicht-FSM,")
                print(f"        aber vorhandene Nutzung spricht aktuell nicht eindeutig dafuer.")

        # Befunde
        if ev['findings']:
            print()
            print(f"  Befunde:")
            for code, sev, msg in ev['findings']:
                if sev == "KRITISCH":
                    print(f"    {R}[KRITISCH]{NC} {code} -- {msg}")
                elif sev == "HOCH":
                    print(f"    {Y}[HOCH]{NC}     {code} -- {msg}")
                else:
                    print(f"    [MITTEL]    {code} -- {msg}")
        print()
        if ev['fsm_worthy']:
            print(f"  {G}Empfehlung:{NC} {ev['rec']}")
            print(f"  Aktion    : {len(cf)} Datei{'en' if len(cf)!=1 else ''} -> 1 konsolidiertes FSM-Package")
            print(f"  Naechster Schritt: lia fsm scaffold --level L{ev['target']} --room {aname}")
        else:
            print(f"  Empfehlung: {ev['rec']}")

# Sektion C
print()
print(hdr('-' * 60))
print(hdr('  C | EINZELAUTOMATIONEN (Belege)'))
print(hdr('-' * 60))
for aname in sorted(areas):
    for cname in sorted(areas[aname]):
        cf = areas[aname][cname]
        print()
        print(f"  {C}{aname} / {cname}{NC}")
        for f in sorted(cf, key=lambda x: x['basename']):
            indicators = []
            if f['turn_on_only']:  indicators.append(f"{Y}AP-14:AN{NC}")
            if f['turn_off_only']: indicators.append(f"{Y}AP-14:AUS{NC}")
            if f['has_helper']:    indicators.append(f"{G}helper{NC}")
            if f['has_timer']:     indicators.append(f"{G}timer{NC}")
            if include_devices and f['devices']:
                do = score_do_opportunities(f['devices'])
                if do.get('DO-05'):   indicators.append(f"{C}DO-05{NC}")
                elif do.get('DO-01'): indicators.append(f"{C}DO-01{NC}")
            ind_str = "  " + "  ".join(indicators) if indicators else ""
            print(f"    {f['basename']:<40} {lvl(f['fil'])}{ind_str}")
            for alias in f['aliases'][:3]:
                print(f"      -> {alias}")
            if len(f['aliases']) > 3:
                print(f"      -> ... +{len(f['aliases'])-3} weitere")

print()
print(hdr('=' * 60))
total_files = sum(len(v) for a in areas.values() for v in a.values())
total_autos = sum(sum(f['num_autos'] for f in v) for a in areas.values() for v in a.values())
mode_str = " | Geraete-Achse aktiv" if include_devices else ""
print(f"  Analyse: {total_files} Dateien | {total_autos} Automationen{mode_str}")
print(hdr('=' * 60))
print()

AUDIT_PY
    [[ $AUDIT_EXIT -ne 0 ]] && _err "Audit-Engine fehlgeschlagen (Exit ${AUDIT_EXIT})"
    return $AUDIT_EXIT

}

