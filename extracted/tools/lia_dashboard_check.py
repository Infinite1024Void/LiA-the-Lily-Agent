#!/usr/bin/env python3
"""lia_dashboard_check.py — Dashboard-Audit for lily-agent.

Basic: Regex-based entity detection + live state check.
Deep (D1-D5): Structural analysis with field-level reference extraction,
              resource checks, plausibility checks.

Usage:
  python3 lia_dashboard_check.py [--json]
  python3 lia_dashboard_check.py --deep [--json]
  python3 lia_dashboard_check.py --deep --dashboard <n> [--json]
  python3 lia_dashboard_check.py --deep --file <path> [--json]

Exitcodes: 0=clean, 1=CRITICAL/HIGH, 2=parse error, 3=API unavailable
"""
import glob, json, os, re, sys
from collections import Counter
from pathlib import Path

TOKEN = os.environ.get("SUPERVISOR_TOKEN", "")
CONFIG_DIR = "/config"
STORAGE_DIR = f"{CONFIG_DIR}/.storage"

ENTITY_RE = re.compile(
    r'\b((?:light|switch|sensor|binary_sensor|climate|cover|fan|media_player|'
    r'input_boolean|input_select|input_number|input_text|timer|counter|'
    r'person|device_tracker|alarm_control_panel|lock|vacuum|scene|script|'
    r'automation|camera|weather|sun|zone|number|select|button|'
    r'update|calendar|text|image|event|todo|valve|lawn_mower|water_heater)'
    r'\.[a-z0-9_]+)\b')

_REF_FIELDS = {"entity","entities","entity_id","camera_image","camera_view","state_image","image_entity"}
_ACTION_FIELDS = {"tap_action","hold_action","double_tap_action"}
_TARGET_FIELDS = {"entity_id","device_id","area_id"}
_NATIVE_CARDS = {
    "alarm-panel","area","button","calendar","conditional","entities","entity",
    "entity-filter","gauge","glance","grid","heading","history-graph",
    "horizontal-stack","humidifier","iframe","light","logbook","map","markdown",
    "media-control","picture","picture-elements","picture-entity","picture-glance",
    "plant-status","sensor","shopping-list","statistics-graph","thermostat","tile",
    "todo-list","vertical-stack","weather-forecast","webpage",
    "energy-date-selection","energy-devices-detail-graph","energy-devices-graph",
    "energy-distribution","energy-gas-graph","energy-grid-neutrality-gauge",
    "energy-self-sufficiency-gauge","energy-solar-consumed-gauge",
    "energy-solar-graph","energy-sources-table","energy-usage-graph","energy-water-graph",
}

# ── API ──────────────────────────────────────────────────────────────────────
def _api_get(endpoint):
    if not TOKEN: return None
    try:
        import urllib.request
        req = urllib.request.Request(f"http://supervisor/core/api/{endpoint}",
            headers={"Authorization":f"Bearer {TOKEN}","Content-Type":"application/json"})
        with urllib.request.urlopen(req, timeout=15) as r: return json.load(r)
    except Exception: return None

def _load_live():
    live = {"entities":{},"devices":{},"areas":{}}
    states = _api_get("states")
    if states: live["entities"] = {s["entity_id"]:s.get("state","?") for s in states}
    for reg, key, id_f, name_f in [
        ("core.device_registry","devices","id",lambda d:d.get("name_by_user") or d.get("name","?")),
        ("core.area_registry","areas","id",lambda d:d.get("name","?")),
    ]:
        p = Path(STORAGE_DIR)/reg
        if p.exists():
            try:
                with open(p) as f: data = json.load(f)
                for item in data.get("data",{}).get(key,[]):
                    live[key][item[id_f]] = name_f(item)
            except Exception: pass
    return live

def _load_resources():
    resources = []
    p = Path(STORAGE_DIR)/"lovelace_resources"
    if p.exists():
        try:
            with open(p) as f: data = json.load(f)
            for item in data.get("data",{}).get("items",[]): 
                if isinstance(item,dict): resources.append(item)
        except Exception: pass
    return resources

# ── Dashboard Loading ────────────────────────────────────────────────────────
def _parse_storage(fpath):
    try:
        with open(fpath,"r",errors="replace") as f: raw = json.load(f)
        config = raw.get("data",{}).get("config",{})
        if not config: return None
        name = os.path.basename(fpath).replace("lovelace.","").replace("lovelace","default")
        return {"name":name,"source":"storage","file":fpath,"config":config}
    except Exception: return None

def _parse_yaml(fpath):
    try:
        with open(fpath,"r",errors="replace") as f: raw = f.read()
        config = None
        try:
            import yaml; config = yaml.safe_load(raw)
        except ImportError: pass
        name = os.path.basename(fpath).replace("ui-lovelace","yaml").replace(".yaml","")
        return {"name":name,"source":"yaml","file":fpath,"config":config or {}}
    except Exception: return None

def _load_dashboards(db_filter="",file_filter=""):
    dbs = []
    if file_filter:
        if not os.path.exists(file_filter):
            return [{"_error": {"severity":"CRITICAL","rule":"D-IO-01","dashboard":"","path":file_filter,
                "card_type":"","message":f"Dashboard-Datei nicht gefunden: {file_filter}",
                "fix":"Pfad pruefen","problem_ref":file_filter}}]
        d = _parse_yaml(file_filter) if file_filter.endswith((".yaml",".yml")) else _parse_storage(file_filter)
        if not d:
            return [{"_error": {"severity":"CRITICAL","rule":"D-IO-02","dashboard":"","path":file_filter,
                "card_type":"","message":f"Dashboard-Datei nicht parsebar: {file_filter}",
                "fix":"JSON/YAML reparieren","problem_ref":file_filter}}]
        dbs.append(d)
        return dbs
    if os.path.isdir(STORAGE_DIR):
        for fn in sorted(os.listdir(STORAGE_DIR)):
            if fn.startswith("lovelace") and fn != "lovelace_resources":
                d = _parse_storage(os.path.join(STORAGE_DIR,fn))
                if d and (not db_filter or d["name"]==db_filter): dbs.append(d)
    for fp in sorted(glob.glob(f"{CONFIG_DIR}/ui-lovelace*.yaml")):
        d = _parse_yaml(fp)
        if d and (not db_filter or d["name"]==db_filter): dbs.append(d)
    return dbs

# ── D1: Structure Inventory ──────────────────────────────────────────────────
def _inventory(db):
    config = db.get("config",{})
    inv = {"views":0,"sections":0,"cards":0,"badges":0,"resources":0,"card_types":Counter()}
    res = config.get("resources",[])
    if isinstance(res,list): inv["resources"] = len(res)
    views = config.get("views",[])
    if isinstance(views,list):
        inv["views"] = len(views)
        for v in views: _count(v,inv)
    return inv

def _count(node,inv):
    if isinstance(node,list):
        for i in node: _count(i,inv)
        return
    if not isinstance(node,dict): return
    for s in node.get("sections",[]) if isinstance(node.get("sections"),list) else []:
        inv["sections"] += 1; _count(s,inv)
    for c in node.get("cards",[]) if isinstance(node.get("cards"),list) else []:
        inv["cards"] += 1
        if isinstance(c,dict): inv["card_types"][c.get("type","unknown")] += 1; _count(c,inv)
    badges = node.get("badges",[])
    if isinstance(badges,list): inv["badges"] += len(badges)
    nested = node.get("card")
    if isinstance(nested,dict):
        inv["cards"] += 1; inv["card_types"][nested.get("type","unknown")] += 1; _count(nested,inv)

# ── D2: Recursive Reference Extraction ───────────────────────────────────────
def _extract_refs(node,path="",db_name=""):
    refs = []
    if isinstance(node,list):
        for i,item in enumerate(node): refs.extend(_extract_refs(item,f"{path}[{i}]",db_name))
        return refs
    if not isinstance(node,dict):
        if isinstance(node,str):
            for m in ENTITY_RE.finditer(node):
                refs.append({"type":"entity","ref":m.group(1),"path":path,"dashboard":db_name,"field":"value","card_type":""})
        return refs
    ct = node.get("type","")
    for field in _REF_FIELDS:
        val = node.get(field)
        if isinstance(val,str) and "." in val:
            refs.append({"type":"entity","ref":val,"path":f"{path}.{field}","dashboard":db_name,"field":field,"card_type":ct})
        elif isinstance(val,list):
            for i,v in enumerate(val):
                if isinstance(v,str) and "." in v:
                    refs.append({"type":"entity","ref":v,"path":f"{path}.{field}[{i}]","dashboard":db_name,"field":field,"card_type":ct})
                elif isinstance(v,dict) and "entity" in v:
                    refs.append({"type":"entity","ref":v["entity"],"path":f"{path}.{field}[{i}].entity","dashboard":db_name,"field":field,"card_type":ct})
    for af in _ACTION_FIELDS:
        action = node.get(af)
        if not isinstance(action,dict): continue
        target = action.get("target",{})
        if isinstance(target,dict):
            for tf in _TARGET_FIELDS:
                tv = target.get(tf)
                if isinstance(tv,str) and tv:
                    rt = "entity" if tf=="entity_id" else tf.replace("_id","")
                    refs.append({"type":rt,"ref":tv,"path":f"{path}.{af}.target.{tf}","dashboard":db_name,"field":f"{af}.target","card_type":ct})
                elif isinstance(tv,list):
                    for i,item in enumerate(tv):
                        if isinstance(item,str):
                            rt = "entity" if tf=="entity_id" else tf.replace("_id","")
                            refs.append({"type":rt,"ref":item,"path":f"{path}.{af}.target.{tf}[{i}]","dashboard":db_name,"field":f"{af}.target","card_type":ct})
        aeid = action.get("entity_id")
        if isinstance(aeid,str) and "." in aeid:
            refs.append({"type":"entity","ref":aeid,"path":f"{path}.{af}.entity_id","dashboard":db_name,"field":af,"card_type":ct})
    for cf in ("visibility","conditions"):
        conds = node.get(cf,[])
        if isinstance(conds,list):
            for i,c in enumerate(conds):
                if isinstance(c,dict):
                    ce = c.get("entity")
                    if isinstance(ce,str) and "." in ce:
                        refs.append({"type":"entity","ref":ce,"path":f"{path}.{cf}[{i}].entity","dashboard":db_name,"field":cf,"card_type":ct})
    badges = node.get("badges",[])
    if isinstance(badges,list):
        for i,b in enumerate(badges):
            if isinstance(b,str) and "." in b:
                refs.append({"type":"entity","ref":b,"path":f"{path}.badges[{i}]","dashboard":db_name,"field":"badges","card_type":"badge"})
            elif isinstance(b,dict): refs.extend(_extract_refs(b,f"{path}.badges[{i}]",db_name))
    for key in ("cards","sections","card","elements","views"):
        child = node.get(key)
        if child is not None: refs.extend(_extract_refs(child,f"{path}.{key}",db_name))
    return refs

# ── D3: Validate Against Live HA ─────────────────────────────────────────────
def _check_refs(refs,live):
    findings = []; seen = set()
    for ref in refs:
        key = (ref["type"],ref["ref"],ref.get("dashboard",""))
        if key in seen: continue
        seen.add(key)
        rt,rv = ref["type"],ref["ref"]
        if rt == "entity":
            if rv.startswith(("sun.","zone.","persistent_notification.")): continue
            state = live["entities"].get(rv)
            if state is None:
                findings.append(_f("CRITICAL","D-REF-01",ref,f"Entity {rv} existiert nicht","Entity-ID korrigieren oder Karte entfernen"))
            elif state == "unavailable":
                findings.append(_f("MEDIUM","D-REF-02",ref,f"Entity {rv} ist unavailable","Geraet pruefen"))
            elif state == "unknown":
                findings.append(_f("MEDIUM","D-REF-03",ref,f"Entity {rv} ist unknown","Entity-Status pruefen"))
        elif rt == "device":
            if rv and rv not in live["devices"]:
                findings.append(_f("CRITICAL","D-ACT-02",ref,f"Device {rv} existiert nicht","Device-ID korrigieren"))
        elif rt == "area":
            if rv and rv not in live["areas"]:
                findings.append(_f("CRITICAL","D-ACT-03",ref,f"Area {rv} existiert nicht","Area-ID korrigieren"))
    return findings

# ── D4: Resource / Custom Card Check ─────────────────────────────────────────
def _check_resources(card_types,resources):
    findings = []; urls = {r.get("url","") for r in resources}
    for cc in (ct for ct in card_types if ct.startswith("custom:")):
        cn = cc.replace("custom:","")
        has = any(cn.replace("-","").replace("_","") in u.replace("-","").replace("_","") for u in urls if u)
        if not has:
            found = False
            for base in ["www/community","www"]:
                for pat in [cn, f"{cn}/{cn}.js", f"{cn}.js"]:
                    if (Path(CONFIG_DIR)/base/pat).exists(): found = True; break
                if found: break
            if not found:
                findings.append({"severity":"HIGH","rule":"D-RES-01","dashboard":"","path":"","card_type":cc,
                    "message":f"Custom Card {cc} wird verwendet, aber Resource fehlt",
                    "fix":"HACS installieren oder nativen Card-Typ verwenden","problem_ref":cc})
    for r in resources:
        url = r.get("url","")
        if url.startswith(("/local/","/hacsfiles/")):
            local = url.replace("/local/",f"{CONFIG_DIR}/www/").replace("/hacsfiles/",f"{CONFIG_DIR}/www/community/").split("?")[0]
            if not Path(local).exists():
                findings.append({"severity":"HIGH","rule":"D-RES-03","dashboard":"","path":url,"card_type":"",
                    "message":f"Resource-Datei fehlt: {local}","fix":"Neu installieren oder entfernen","problem_ref":url})
    return findings

# ── D5: Structure / Plausibility ─────────────────────────────────────────────
def _check_structure(dashboards):
    findings = []
    for db in dashboards:
        config = db.get("config",{}); dn = db["name"]
        views = config.get("views",[])
        if not isinstance(views,list): continue
        for vi,view in enumerate(views):
            if not isinstance(view,dict): continue
            vt = view.get("title",f"view_{vi}")
            cards = view.get("cards",[]); sections = view.get("sections",[])
            if not cards and not sections:
                findings.append({"severity":"LOW","rule":"D-STR-01","dashboard":dn,"path":f"views[{vi}]",
                    "card_type":"","message":f"Leere View '{vt}'","fix":"Entfernen oder Cards hinzufuegen","problem_ref":vt})
            if isinstance(sections,list):
                for si,sec in enumerate(sections):
                    if isinstance(sec,dict) and not sec.get("cards"):
                        findings.append({"severity":"LOW","rule":"D-STR-02","dashboard":dn,
                            "path":f"views[{vi}].sections[{si}]","card_type":"",
                            "message":f"Leere Section in '{vt}'","fix":"Entfernen oder Cards hinzufuegen","problem_ref":f"section_{si}"})
            all_cards = list(cards or [])
            for sec in (sections if isinstance(sections,list) else []):
                if isinstance(sec,dict): all_cards.extend(sec.get("cards",[]))
            seen_ents = {}
            for ci,card in enumerate(all_cards):
                if not isinstance(card,dict): continue
                ct = card.get("type","unknown")
                if ct == "conditional" and not card.get("card",{}).get("type"):
                    findings.append({"severity":"MEDIUM","rule":"D-STR-05","dashboard":dn,
                        "path":f"views[{vi}].card_{ci}","card_type":ct,
                        "message":f"Conditional ohne innere Card in '{vt}'","fix":"Entfernen oder Card definieren","problem_ref":f"card_{ci}"})
                if ct in ("entities","glance") and not card.get("entities"):
                    findings.append({"severity":"LOW","rule":"D-STR-04","dashboard":dn,
                        "path":f"views[{vi}].card_{ci}","card_type":ct,
                        "message":f"{ct}-Card ohne Entities in '{vt}'","fix":"Entities hinzufuegen oder entfernen","problem_ref":f"card_{ci}"})
                if ct and not ct.startswith("custom:") and ct not in _NATIVE_CARDS and ct != "unknown":
                    findings.append({"severity":"LOW","rule":"D-PL-01","dashboard":dn,
                        "path":f"views[{vi}].card_{ci}","card_type":ct,
                        "message":f"Unbekannter Card-Typ '{ct}'","fix":"Pruefen","problem_ref":ct})
                eid = card.get("entity","")
                if eid and isinstance(eid,str):
                    if eid in seen_ents:
                        findings.append({"severity":"LOW","rule":"D-STR-03","dashboard":dn,
                            "path":f"views[{vi}].card_{ci}","card_type":ct,
                            "message":f"Entity {eid} doppelt in View '{vt}' (auch card_{seen_ents[eid]})",
                            "fix":"Zusammenfuehren oder entfernen","problem_ref":eid})
                    else: seen_ents[eid] = ci
    return findings

# ── Finding Helper ───────────────────────────────────────────────────────────
def _f(sev,rule,ref,msg,fix):
    return {"severity":sev,"rule":rule,"dashboard":ref.get("dashboard",""),"path":ref.get("path",""),
        "card_type":ref.get("card_type",""),"field":ref.get("field",""),"message":msg,"fix":fix,"problem_ref":ref.get("ref","")}

# ── Basic Check (legacy) ────────────────────────────────────────────────────
def check_basic():
    result = {"mode":"basic","dashboards_scanned":0,"total_entity_refs":0,"findings":[],
        "dead_entities":[],"unavailable_entities":[],"duplicate_refs":[],"summary":{},"api_available":bool(TOKEN)}
    live = {}
    if TOKEN:
        states = _api_get("states")
        if states: live = {s["entity_id"]:s.get("state","?") for s in states}
        else: result["findings"].append({"severity":"INFO","message":"API nicht erreichbar"})
    all_refs = Counter(); per_db = {}; per_db_c = {}; db_count = 0
    for src_fn in [_scan_regex_storage,_scan_regex_yaml]:
        for name,erefs in src_fn():
            db_count += 1; per_db[name] = set(erefs); per_db_c[name] = Counter(erefs)
            all_refs.update(erefs); result["total_entity_refs"] += len(erefs)
    result["dashboards_scanned"] = db_count
    if not db_count:
        result["findings"].append({"severity":"INFO","message":"Keine Dashboards gefunden"}); return result
    if live:
        result["api_available"] = True
        for eid,cnt in all_refs.items():
            if eid not in live and not eid.startswith(("sun.","zone.","weather.")):
                result["dead_entities"].append({"entity_id":eid,"dashboards":[n for n,e in per_db.items() if eid in e],"references":cnt})
            elif live.get(eid) in ("unavailable","unknown"):
                result["unavailable_entities"].append({"entity_id":eid,"state":live[eid],"dashboards":[n for n,e in per_db.items() if eid in e]})
    for eid,cnt in all_refs.items():
        dbs = [n for n,e in per_db.items() if eid in e]; pc = {n:per_db_c[n][eid] for n in dbs}
        rpt = {n:c for n,c in pc.items() if c>1}
        if rpt: result["duplicate_refs"].append({"entity_id":eid,"total_references":cnt,"dashboards":dbs,"per_dashboard_counts":pc,"repeated_in_dashboard":rpt})
    result["summary"] = {"dashboards":db_count,"total_entity_refs":result["total_entity_refs"],
        "dead":len(result["dead_entities"]),"unavailable":len(result["unavailable_entities"]),"duplicate_refs":len(result["duplicate_refs"])}
    return result

def _scan_regex_storage():
    if not os.path.isdir(STORAGE_DIR): return
    for fn in os.listdir(STORAGE_DIR):
        if fn.startswith("lovelace") and fn != "lovelace_resources":
            try:
                with open(os.path.join(STORAGE_DIR,fn),"r",errors="replace") as f: raw = f.read()
                yield fn.replace("lovelace.","").replace("lovelace","default"), ENTITY_RE.findall(raw)
            except Exception: pass

def _scan_regex_yaml():
    for fp in glob.glob(f"{CONFIG_DIR}/ui-lovelace*.yaml"):
        try:
            with open(fp,"r",errors="replace") as f: raw = f.read()
            yield os.path.basename(fp).replace("ui-lovelace","yaml").replace(".yaml",""), ENTITY_RE.findall(raw)
        except Exception: pass

# ── Deep Check (D1-D5) ──────────────────────────────────────────────────────
def check_deep(db_filter="",file_filter=""):
    result = {"mode":"deep","api_available":bool(TOKEN),"dashboards_scanned":0,"views_scanned":0,
        "cards_scanned":0,"badges_scanned":0,"resources_scanned":0,
        "summary":{"critical":0,"high":0,"medium":0,"low":0,"info":0},"findings":[],"dashboards":[]}
    dashboards = _load_dashboards(db_filter,file_filter)
    result["dashboards_scanned"] = len(dashboards)
    # Handle IO errors from _load_dashboards
    io_errors = [d["_error"] for d in dashboards if "_error" in d]
    dashboards = [d for d in dashboards if "_error" not in d]
    result["findings"].extend(io_errors)
    if not dashboards and not io_errors:
        result["findings"].append({"severity":"INFO","rule":"D-INFO-01","dashboard":"","path":"","card_type":"",
            "message":"Keine Dashboards gefunden","fix":"","problem_ref":""})
        result["summary"]["info"] = 1; return result
    if not dashboards and io_errors:
        for f in result["findings"]:
            s = f.get("severity","").lower()
            if s in result["summary"]: result["summary"][s] += 1
        return result
    live = _load_live()
    if not live["entities"]:
        result["api_available"] = False
        result["findings"].append({"severity":"INFO","rule":"D-INFO-02","dashboard":"","path":"","card_type":"",
            "message":"API nicht verfuegbar — nur Struktur-Check","fix":"Im Claude Terminal ausfuehren","problem_ref":""})
    resources = _load_resources()
    total_ct = Counter()
    for db in dashboards:
        inv = _inventory(db)
        result["views_scanned"] += inv["views"]; result["cards_scanned"] += inv["cards"]
        result["badges_scanned"] += inv["badges"]; total_ct.update(inv["card_types"])
        cr = db.get("config",{}).get("resources",[])
        if isinstance(cr,list): resources.extend(cr)
        result["dashboards"].append({"name":db["name"],"source":db["source"],"file":db["file"],
            "views":inv["views"],"cards":inv["cards"],"badges":inv["badges"],"resources":inv["resources"]})
    result["resources_scanned"] = len(resources)
    all_refs = []
    for db in dashboards: all_refs.extend(_extract_refs(db.get("config",{}),db_name=db["name"]))
    if live["entities"]: result["findings"].extend(_check_refs(all_refs,live))
    result["findings"].extend(_check_resources(total_ct,resources))
    result["findings"].extend(_check_structure(dashboards))
    for f in result["findings"]:
        s = f.get("severity","INFO").lower()
        if s in result["summary"]: result["summary"][s] += 1
    return result

# ── Output ───────────────────────────────────────────────────────────────────
def _print_human(result):
    mode = result.get("mode","basic")
    print(f"\n  {'='*46}\n  📊 Dashboard Check ({mode})\n  {'='*46}\n")
    if mode == "deep":
        print(f"  Dashboards: {result['dashboards_scanned']}  Views: {result['views_scanned']}  Cards: {result['cards_scanned']}  Badges: {result['badges_scanned']}  Resources: {result['resources_scanned']}\n")
        by_sev = {"CRITICAL":[],"HIGH":[],"MEDIUM":[],"LOW":[],"INFO":[]}
        for f in result["findings"]: by_sev.get(f.get("severity","INFO"),by_sev["INFO"]).append(f)
        for sev,icon in [("CRITICAL","❌"),("HIGH","🔴"),("MEDIUM","⚠️"),("LOW","ℹ️"),("INFO","💬")]:
            items = by_sev[sev]
            if not items: continue
            print(f"  ── {icon} {sev} ({len(items)}) ──")
            for f in items[:20]:
                rule = f"[{f['rule']}] " if f.get("rule") else ""
                loc = f.get("dashboard","")
                if f.get("path"): loc += f":{f['path']}"
                print(f"  {icon} {loc} {rule}{f['message']}")
                if f.get("fix"): print(f"     → {f['fix']}")
            if len(items)>20: print(f"     ... und {len(items)-20} weitere")
            print()
        s = result["summary"]
        if s["critical"]+s["high"]>0: print(f"  ❌ {s['critical']} CRITICAL + {s['high']} HIGH")
        elif sum(s.values())>0: print(f"  ⚠️  {sum(s.values())} Findings (keine CRITICAL/HIGH)")
        else: print("  ✅ Keine Findings")
    else:
        s = result.get("summary",{})
        print(f"  Dashboards: {s.get('dashboards',0)}  Refs: {s.get('total_entity_refs',0)}\n")
        dead = result.get("dead_entities",[])
        if dead:
            print(f"  ── ❌ Tote Entities ({len(dead)}) ──")
            for d in dead[:15]: print(f"  ❌ {d['entity_id']} — in {', '.join(d['dashboards'])}")
            if len(dead)>15: print(f"     ... +{len(dead)-15}")
        else: print("  ✅ Keine toten Entities")
        print()
        unavail = result.get("unavailable_entities",[])
        if unavail:
            print(f"  ── ⚠️  Unavailable ({len(unavail)}) ──")
            for u in unavail[:10]: print(f"  ⚠️  {u['entity_id']} ({u['state']})")
            print()
        dups = result.get("duplicate_refs",[])
        if dups:
            print(f"  ── 🔁 Duplikate ({len(dups)}) ──")
            for d in dups[:10]:
                rpt = d.get("repeated_in_dashboard",{})
                if rpt: print(f"  🔁 {d['entity_id']} — {', '.join(f'{n}={c}x' for n,c in rpt.items())}")
            print()
        for f in result.get("findings",[]): print(f"  {'⚠️' if f.get('severity')=='WARN' else 'ℹ️'} {f.get('message','')}")
    print()

# ── Main ─────────────────────────────────────────────────────────────────────
def main():
    args = sys.argv[1:]; json_mode = "--json" in args; deep = "--deep" in args
    db_f = file_f = ""
    i = 0
    while i < len(args):
        if args[i] == "--dashboard" and i+1 < len(args): db_f = args[i+1]; i += 2
        elif args[i] == "--file" and i+1 < len(args): file_f = args[i+1]; i += 2
        else: i += 1
    result = check_deep(db_f,file_f) if deep else check_basic()
    if json_mode: print(json.dumps(result,indent=2,ensure_ascii=False,default=str))
    else: _print_human(result)
    if deep:
        s = result.get("summary",{})
        io_err = any(f.get("rule","").startswith("D-IO") for f in result.get("findings",[]))
        if io_err: sys.exit(2)
        if s.get("critical",0)+s.get("high",0)>0: sys.exit(1)
        if not result.get("api_available"): sys.exit(3)
    else:
        if len(result.get("dead_entities",[]))>0: sys.exit(1)

if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.exit(130)
    except SystemExit:
        raise
    except Exception as _e:
        print(f"\u274c Interner Fehler: {_e}", file=sys.stderr)
        print(f"   Bitte melden: gitlab.com/smarthomelily/lily-agent/-/issues", file=sys.stderr)
        try:
            import json as _j, datetime as _dt
            from pathlib import Path as _P
            _log = _P(os.environ.get("LIA_LOG_DIR", "/config/logs/lily-agent")) / "lia-activity.jsonl"
            _log.parent.mkdir(parents=True, exist_ok=True)
            with open(_log, "a") as _f:
                _f.write(_j.dumps({"ts": _dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                    "cmd": os.path.basename(__file__), "rc": 1,
                    "detail": {"error": str(_e)[:200]}}, ensure_ascii=False) + "\n")
        except Exception:
            pass
        sys.exit(1)
