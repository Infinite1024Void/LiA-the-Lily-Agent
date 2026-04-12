#!/usr/bin/env python3
"""lia_room_scan.py — Area/room scan with automation suggestions for lily-agent.

Scans a room/area for installed hardware, matches against capability-map,
and suggests automation patterns with complexity level fork (L0 vs L2/L3).

Usage:
  python3 lia_room_scan.py --area <name>         # scan single area
  python3 lia_room_scan.py --all                  # scan all areas
  python3 lia_room_scan.py --area <name> --json   # JSON for Claude

Exit 0 = suggestions found. Exit 1 = no devices in area. Exit 2 = area not found.
"""

import json
import os
import re
import sys
from collections import defaultdict
import importlib.util

# ── Load shared infrastructure ───────────────────────────────────────────────
_SELF_DIR = os.path.dirname(os.path.abspath(__file__))
_spec = importlib.util.spec_from_file_location("common", os.path.join(_SELF_DIR, "lia_common.py"))
common = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(common)

# ── Load capability-map ──────────────────────────────────────────────────────

def load_capability_map() -> dict:
    """Load all capability-map-*.json files from tools/data/."""
    merged = {"devices": {}, "room_patterns": {}}
    try:
        for fname in sorted(os.listdir(common.DATA_DIR)):
            if not fname.startswith("capability-map-") or not fname.endswith(".json"):
                continue
            fpath = os.path.join(common.DATA_DIR, fname)
            try:
                with open(fpath, encoding="utf-8") as f:
                    data = json.load(f)
                merged["devices"].update(data.get("devices", {}))
                merged["room_patterns"].update(data.get("room_patterns", {}))
            except Exception:
                continue
    except Exception:
        return {"devices": {}, "room_patterns": {}}
    return merged


# ── Device Classification ────────────────────────────────────────────────────

# Generic (non-HmIP) device categories by domain + name heuristics
GENERIC_CATEGORIES = {
    "binary_sensor": [
        (["motion", "bewegung", "pir", "presence", "praesenz", "occupancy"], "motion_sensor"),
        (["door", "window", "fenster", "tuer", "kontakt", "contact"], "door_window_contact"),
        (["smoke", "rauch"], "smoke_detector"),
        (["water", "wasser", "leak"], "water_leak_sensor"),
    ],
    "sensor": [
        (["temperature", "temperatur", "temp"], "temperature_sensor"),
        (["humidity", "feuchte", "luftfeucht"], "humidity_sensor"),
        (["illuminance", "lux", "helligkeit", "brightness"], "lux_sensor"),
        (["power", "leistung", "watt"], "power_sensor"),
        (["energy", "energie", "kwh"], "energy_sensor"),
        (["wind"], "weather_station"),
    ],
    "climate": [
        (["thermostat", "trv", "etrv", "heizk"], "radiator_thermostat"),
        (["fal", "fbh", "floor", "fussb"], "floor_heating_actuator"),
        (["falmot"], "floor_heating_actuator_motorized"),
        (["bwth"], "wall_thermostat_relay"),
        (["wth"], "wall_thermostat"),
    ],
    "cover": [
        (["rollo", "rolladen", "shutter", "roll"], "roller_shutter"),
        (["jalousie", "blind", "bbl"], "blind"),
    ],
    "light": [
        ([], "light"),  # all lights
    ],
    "switch": [
        ([], "switch"),  # all switches
    ],
    "fan": [
        ([], "fan"),
    ],
}

CATEGORY_ALIASES = {
    "door_window_contact": ["window_contact"],
    "window_contact": ["door_window_contact"],
    "water_leak_sensor": ["water_leak"],
    "water_leak": ["water_leak_sensor"],
}


def _normalize_model_token(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", str(value).lower())


def _expand_category_keys(categories) -> set[str]:
    expanded = set(categories)
    for cat in list(expanded):
        expanded.update(CATEGORY_ALIASES.get(cat, []))
    return expanded


def _candidate_model_tokens(entity_id: str, device_info: dict, map_key: str, map_info: dict) -> list[str]:
    candidates = [
        map_key,
        map_info.get("model", ""),
        f"{map_info.get('manufacturer', '')} {map_info.get('model', '')}",
    ]
    for extra_key in ("match", "matches", "alias", "aliases"):
        extra = map_info.get(extra_key, [])
        if isinstance(extra, str):
            extra = [extra]
        candidates.extend(extra)
    if "." in entity_id:
        candidates.append(entity_id.split(".", 1)[1])
    return [c for c in candidates if str(c).strip()]


def _manufacturer_compatible(device_info: dict, map_info: dict) -> bool:
    expected = _normalize_model_token(map_info.get("manufacturer", ""))
    actual = _normalize_model_token(device_info.get("manufacturer", ""))
    return not expected or not actual or expected in actual or actual in expected


def _match_capability_device(entity_id: str, device_info: dict, cap_map: dict) -> dict | None:
    model = str(device_info.get("model", "") or "")
    if not model and not device_info.get("manufacturer"):
        return None

    actual_tokens = [
        _normalize_model_token(model),
        _normalize_model_token(f"{device_info.get('manufacturer', '')} {model}"),
    ]
    actual_tokens = [t for t in actual_tokens if t]

    for map_key, map_info in cap_map.get("devices", {}).items():
        if not _manufacturer_compatible(device_info, map_info):
            continue
        for cand in _candidate_model_tokens(entity_id, device_info, map_key, map_info):
            cand_norm = _normalize_model_token(cand)
            if not cand_norm:
                continue
            if any(tok == cand_norm or tok in cand_norm or cand_norm in tok for tok in actual_tokens):
                return map_info
    return None


def _collect_global_categories(entity_registry: dict, device_registry: dict, cap_map: dict) -> set[str]:
    cats = set()
    for eid, einfo in entity_registry.items():
        device_id = einfo.get("device_id", "")
        dev_info = device_registry.get(device_id, {})
        cl = classify_entity(eid, dev_info, cap_map)
        if cl.get("category") and cl["category"] != "unknown":
            cats.add(cl["category"])
    return _expand_category_keys(cats)


def classify_entity(entity_id: str, device_info: dict, cap_map: dict) -> dict:
    """Classify an entity into a device category.

    Uses capability-map for HmIP devices, generic heuristics for others.
    Returns: {category, model, manufacturer, features, battery, anti_patterns}
    """
    domain = entity_id.split(".")[0]
    name = entity_id.split(".", 1)[1] if "." in entity_id else ""
    nl = name.lower()

    manufacturer = device_info.get("manufacturer", "").lower()
    model = device_info.get("model", "")

    result = {
        "entity_id": entity_id,
        "category": "unknown",
        "model": model,
        "manufacturer": device_info.get("manufacturer", ""),
        "features": [],
        "battery": False,
        "anti_patterns": [],
        "notes": "",
    }

    # Try capability-map match (HmIP + non-HmIP devices)
    matched_device = _match_capability_device(entity_id, device_info, cap_map)
    if matched_device:
        result["category"] = matched_device.get("category", "unknown")
        result["features"] = matched_device.get("features", [])
        result["battery"] = matched_device.get("battery", False)
        result["anti_patterns"] = matched_device.get("anti_patterns", [])
        result["notes"] = matched_device.get("notes", "")
        return result

    # Generic classification by domain + name
    if domain in GENERIC_CATEGORIES:
        for keywords, category in GENERIC_CATEGORIES[domain]:
            if not keywords or any(kw in nl for kw in keywords):
                result["category"] = category
                break

    # Guess battery from common patterns
    if any(kw in nl for kw in ("battery", "batterie", "batt")):
        result["battery"] = True

    return result


def scan_area(area_name: str, area_id: str, entity_registry: dict,
              device_registry: dict, cap_map: dict, automations: list,
              global_cat_set: set[str]) -> dict:
    """Scan an area for devices and generate automation suggestions."""

    # Find all entities in this area
    area_entities = {}
    for eid, einfo in entity_registry.items():
        entity_area = einfo.get("area_id", "")
        device_id = einfo.get("device_id", "")
        # Check entity area or device area
        if entity_area == area_id:
            area_entities[eid] = einfo
        elif device_id and device_id in device_registry:
            if device_registry[device_id].get("area_id") == area_id:
                area_entities[eid] = einfo

    if not area_entities:
        return {"area": area_name, "area_id": area_id, "devices": [], "suggestions": [],
                "existing_automations": [], "warning": "Keine Entities in dieser Area"}

    # Classify all entities
    classified = []
    for eid, einfo in area_entities.items():
        device_id = einfo.get("device_id", "")
        dev_info = device_registry.get(device_id, {})
        cl = classify_entity(eid, dev_info, cap_map)
        classified.append(cl)

    # Group by category
    categories = defaultdict(list)
    for c in classified:
        categories[c["category"]].append(c)

    # Collect anti-patterns
    all_anti_patterns = set()
    for c in classified:
        all_anti_patterns.update(c.get("anti_patterns", []))

    # Match against room patterns
    suggestions = []
    room_patterns = cap_map.get("room_patterns", {})
    cat_set = _expand_category_keys(categories.keys())

    for pattern_name, pattern in room_patterns.items():
        matched = False

        requires = pattern.get("requires", [])
        requires_any = pattern.get("requires_any", [])
        requires_also = pattern.get("requires_also", [])
        requires_outside = pattern.get("requires_outside", [])
        optional = pattern.get("optional", [])

        def _ensure_list(value):
            if not value:
                return []
            return value if isinstance(value, list) else [value]

        def _matches_requirement(req, cats):
            req = str(req)
            if " OR " in req:
                options = [r.strip() for r in req.split(" OR ")]
                return any(o in cats for o in options)
            return req in cats

        requires = _ensure_list(requires)
        requires_any = _ensure_list(requires_any)
        requires_also = _ensure_list(requires_also)
        requires_outside = _ensure_list(requires_outside)
        optional = _ensure_list(optional)

        if requires:
            matched = all(_matches_requirement(req, cat_set) for req in requires)
        if requires_any:
            matched = matched or any(_matches_requirement(req, cat_set) for req in requires_any)
        if requires_also and matched:
            matched = matched and all(_matches_requirement(req, cat_set) for req in requires_also)
        if requires_outside and matched:
            matched = matched and all(_matches_requirement(req, global_cat_set) for req in requires_outside)

        if not matched:
            continue

        missing_outside = [req for req in requires_outside if not _matches_requirement(req, global_cat_set)]
        suggestion = {
            "pattern": pattern_name,
            "suggestion": pattern.get("suggestion", ""),
            "levels": pattern.get("levels", []),
            "template": pattern.get("template", ""),
            "warnings": [w for w in pattern.get("warnings", [])],
            "matched_devices": [],
            "outside_requirements": requires_outside,
            "missing_outside_requirements": missing_outside,
            "optional_matches": [],
        }

        for req_cat in list(requires) + list(requires_any) + list(requires_also) + list(requires_outside) + list(optional):
            req_cat = str(req_cat)
            if " OR " in req_cat:
                options = [r.strip() for r in req_cat.split(" OR ")]
                for o in options:
                    if o in categories:
                        if req_cat in optional:
                            suggestion["optional_matches"].extend([c["entity_id"] for c in categories[o]])
                        else:
                            suggestion["matched_devices"].extend([c["entity_id"] for c in categories[o]])
            elif req_cat in categories:
                if req_cat in optional:
                    suggestion["optional_matches"].extend([c["entity_id"] for c in categories[req_cat]])
                else:
                    suggestion["matched_devices"].extend([c["entity_id"] for c in categories[req_cat]])

        suggestion["matched_devices"] = sorted(set(suggestion["matched_devices"]))
        suggestion["optional_matches"] = sorted(set(suggestion["optional_matches"]))
        suggestions.append(suggestion)

    # Find existing automations for this area
    existing = []
    for auto in automations:
        auto_entities = common.extract_entities(auto)
        area_entity_ids = set(area_entities.keys())
        overlap = auto_entities & area_entity_ids
        if overlap:
            existing.append({
                "automation": auto.get("alias", auto.get("id", "?")),
                "file": os.path.basename(auto.get("_source_file", "")),
                "shared_entities": len(overlap),
            })

    return {
        "area": area_name,
        "area_id": area_id,
        "devices": classified,
        "categories": {k: len(v) for k, v in categories.items()},
        "suggestions": suggestions,
        "anti_patterns": sorted(all_anti_patterns),
        "existing_automations": existing,
    }


# ── Main ─────────────────────────────────────────────────────────────────────

def main():
    json_mode = "--json" in sys.argv
    scan_all = "--all" in sys.argv
    target_area = ""
    for i, a in enumerate(sys.argv):
        if a == "--area" and i + 1 < len(sys.argv):
            target_area = sys.argv[i + 1]

    if not scan_all and not target_area:
        print(__doc__)
        sys.exit(0)

    # Load registries
    entity_registry = common.load_entity_registry()
    device_registry = common.load_device_registry()
    area_registry = common.load_area_registry()
    cap_map = load_capability_map()
    automations = common.discover_all_automations()
    global_cat_set = _collect_global_categories(entity_registry, device_registry, cap_map)

    if not area_registry:
        if json_mode:
            common.output_json({"error": "Keine Areas definiert"})
        else:
            print(common.fmt_wrn("Keine Areas in HA definiert."))
        sys.exit(2)

    # Filter areas
    if target_area:
        matching = {aid: aname for aid, aname in area_registry.items()
                    if target_area.lower() in aname.lower() or target_area.lower() == aid.lower()}
        if not matching:
            if json_mode:
                common.output_json({"error": f"Area '{target_area}' nicht gefunden"})
            else:
                print(common.fmt_err(f"Area '{target_area}' nicht gefunden."))
                print(f"  Verfuegbare Areas: {', '.join(area_registry.values())}")
            sys.exit(2)
    else:
        matching = area_registry

    # Scan
    results = []
    for aid, aname in sorted(matching.items(), key=lambda x: x[1]):
        result = scan_area(aname, aid, entity_registry, device_registry,
                          cap_map, automations, global_cat_set)
        results.append(result)

    if json_mode:
        common.output_json({"areas": results})
        sys.exit(0)

    # Text output
    common.output_text_header("lia scan --area — Raum-Analyse")

    for r in results:
        print(f"  {common.C}Area:{common.NC} {common.BOLD}{r['area']}{common.NC}")
        print()

        if r.get("warning"):
            print(f"  {common.fmt_wrn(r['warning'])}")
            print()
            continue

        # Device inventory
        cats = r.get("categories", {})
        if cats:
            print(f"  Hardware-Inventar:")
            for cat, count in sorted(cats.items()):
                if cat == "unknown":
                    continue
                label = cat.replace("_", " ").title()
                print(f"    {label:<35} {common.G}{count}x{common.NC}")
            print()

        # Existing automations
        existing = r.get("existing_automations", [])
        if existing:
            print(f"  Bestehende Automationen ({len(existing)}):")
            for e in existing[:5]:
                print(f"    → {e['automation']}  ({e['file']})")
            if len(existing) > 5:
                print(f"    ... +{len(existing) - 5} weitere")
            print()

        # Suggestions
        suggestions = r.get("suggestions", [])
        if suggestions:
            print(f"  {common.G}Automations-Vorschlaege:{common.NC}")
            print()
            for s in suggestions:
                print(f"  {common.BOLD}{s['pattern'].replace('_', ' ').title()}{common.NC}")
                print(f"    {s['suggestion']}")
                if s.get("levels"):
                    print(f"    Komplexitaet:")
                    for lvl in s["levels"]:
                        if "L0" in lvl:
                            print(f"      {common.G}→ UI-editierbar:{common.NC} {lvl}")
                        else:
                            print(f"      {common.C}→ FSM:{common.NC} {lvl}")
                if s.get("template"):
                    print(f"    Template: {s['template']}")
                if s.get("warnings"):
                    for w in s["warnings"]:
                        print(f"    {common.Y}⚠ {w}{common.NC}")
                if s.get("matched_devices"):
                    devs = s["matched_devices"][:4]
                    extra = len(s["matched_devices"]) - 4
                    print(f"    Geraete: {', '.join(devs)}" +
                          (f" +{extra}" if extra > 0 else ""))
                if s.get("outside_requirements"):
                    missing = s.get("missing_outside_requirements", [])
                    if missing:
                        print(f"    Outside fehlt: {', '.join(missing)}")
                    else:
                        print(f"    Outside ok: {', '.join(s['outside_requirements'])}")
                print()
        else:
            print(f"  Keine Automations-Vorschlaege fuer diese Hardware-Kombination.")
            print()

        # Anti-patterns
        aps = r.get("anti_patterns", [])
        if aps:
            print(f"  {common.Y}Relevante Anti-Patterns:{common.NC} {', '.join(aps)}")
            print()

        print(common.fmt_hdr("-" * 60))
        print()

    # Summary
    total_suggestions = sum(len(r.get("suggestions", [])) for r in results)
    print(f"  {len(results)} Areas gescannt, {total_suggestions} Vorschlaege")
    print()

    sys.exit(0 if total_suggestions > 0 else 1)



# ── Dashboard-Empfehlungen ───────────────────────────────────────────────────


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
        # Activity Log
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
