#!/usr/bin/env python3
"""lia_impact.py — Entity / device / area impact analysis for lily-agent.

Usage:
  python3 lia_impact.py <entity_id>
  python3 lia_impact.py <entity_id> --json
  python3 lia_impact.py device <device_id|device_name> [--json]
  python3 lia_impact.py area <area_name> [--json]
  python3 lia_impact.py --orphan-check <entity_id>
"""
from __future__ import annotations
import json
import os
import sys
from pathlib import Path
import importlib.util

_SELF_DIR = os.path.dirname(os.path.abspath(__file__))
_spec = importlib.util.spec_from_file_location("common", os.path.join(_SELF_DIR, "lia_common.py"))
common = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(common)


def _scan_dashboard_files(entity_id: str) -> list[dict]:
    hits = []
    storage = Path(common.STORAGE_DIR)
    if storage.is_dir():
        for fname in os.listdir(storage):
            if not fname.startswith("lovelace"):
                continue
            fpath = storage / fname
            try:
                raw = fpath.read_text(encoding="utf-8", errors="replace")
            except Exception:
                continue
            if entity_id in raw:
                hits.append({
                    "dashboard": fname.replace("lovelace.", "").replace("lovelace", "default"),
                    "file": fname,
                    "references": raw.count(entity_id),
                })
    cfg = Path(common.CONFIG_DIR)
    for path in sorted(cfg.glob("ui-lovelace*.yaml")):
        try:
            raw = path.read_text(encoding="utf-8", errors="replace")
        except Exception:
            continue
        if entity_id in raw:
            hits.append({
                "dashboard": path.stem,
                "file": path.name,
                "references": raw.count(entity_id),
            })
    return hits


def find_impact(entity_id: str) -> dict:
    result = {
        "entity_id": entity_id,
        "trigger_in": [],
        "condition_in": [],
        "action_target_in": [],
        "template_source_in": [],
        "scene_member_in": [],
        "variable_in": [],
        "dashboard_in": [],
        "total_references": 0,
    }

    automations = common.discover_all_automations()
    for auto in automations:
        entities = common.extract_entities(auto)
        if entity_id not in entities:
            continue
        roles = common.classify_entity_role(entity_id, auto)
        alias = auto.get("alias", auto.get("id", "?"))
        source = os.path.basename(auto.get("_source_file", ""))
        ref = {"automation": alias, "file": source}
        for role in roles:
            if role == "trigger":
                result["trigger_in"].append(ref)
            elif role == "condition":
                result["condition_in"].append(ref)
            elif role == "variable":
                result["variable_in"].append(ref)
            else:
                result["action_target_in"].append(ref)

    templates = common.discover_template_sensors()
    for t in templates:
        if entity_id in t.get("source_entities", set()):
            result["template_source_in"].append({
                "sensor": t.get("name", "?"),
                "file": os.path.basename(t.get("source_file", "")),
            })

    scenes = common.discover_scenes()
    for s in scenes:
        scene_entities = set()
        common._extract_entities_from_obj(s.get("entities", {}), scene_entities)
        if entity_id in scene_entities:
            result["scene_member_in"].append({
                "scene": s.get("name", s.get("id", "?")),
                "file": os.path.basename(s.get("_source_file", "")),
            })

    scripts_path = Path(common.CONFIG_DIR) / "scripts.yaml"
    if scripts_path.is_file():
        try:
            doc = common.safe_yaml_load(scripts_path.read_text(encoding="utf-8", errors="replace"))
            if isinstance(doc, dict):
                for script_name, script_def in doc.items():
                    if not isinstance(script_def, dict):
                        continue
                    ents = set()
                    common._extract_entities_from_obj(script_def, ents)
                    if entity_id in ents:
                        result["action_target_in"].append({
                            "automation": f"script.{script_name}",
                            "file": "scripts.yaml",
                        })
        except Exception:
            pass

    result["dashboard_in"] = _scan_dashboard_files(entity_id)
    result["total_references"] = sum(
        len(result[k])
        for k in (
            "trigger_in",
            "condition_in",
            "action_target_in",
            "template_source_in",
            "scene_member_in",
            "variable_in",
            "dashboard_in",
        )
    )
    return result


def _resolve_device(query: str) -> tuple[str, list[str]]:
    entity_registry = common.load_entity_registry()
    device_registry = common.load_device_registry()
    matched_id = None
    q = query.lower()
    if query in device_registry:
        matched_id = query
    else:
        for did, info in device_registry.items():
            name = (info.get("name") or "").lower()
            model = (info.get("model") or "").lower()
            if q == name or q in name or q == model:
                matched_id = did
                break
    if not matched_id:
        sys.exit(f"ERR: Device '{query}' nicht gefunden")
    entities = [eid for eid, info in entity_registry.items() if info.get("device_id") == matched_id]
    return matched_id, sorted(entities)


def _resolve_area(query: str) -> tuple[str, list[str]]:
    entity_registry = common.load_entity_registry()
    device_registry = common.load_device_registry()
    area_registry = common.load_area_registry()
    q = query.lower()
    area_id = None
    for aid, name in area_registry.items():
        if q == aid.lower() or q == name.lower() or q in name.lower():
            area_id = aid
            break
    if not area_id:
        sys.exit(f"ERR: Area '{query}' nicht gefunden")
    entities = []
    for eid, info in entity_registry.items():
        if info.get("area_id") == area_id:
            entities.append(eid)
            continue
        did = info.get("device_id")
        if did and device_registry.get(did, {}).get("area_id") == area_id:
            entities.append(eid)
    return area_registry[area_id], sorted(set(entities))


def _aggregate(kind: str, label: str, entities: list[str]) -> dict:
    aggregate = {
        "kind": kind,
        "label": label,
        "entities": entities,
        "entity_impacts": [],
        "total_entities": len(entities),
        "total_references": 0,
    }
    for eid in entities:
        impact = find_impact(eid)
        aggregate["entity_impacts"].append(impact)
        aggregate["total_references"] += impact["total_references"]
    return aggregate


def _print_entity_impact(impact: dict, header: bool = True) -> None:
    if header:
        print(f"  Entity: {common.BOLD}{impact['entity_id']}{common.NC}")
        print()
    if impact["total_references"] == 0:
        print(f"  {common.G}Keine Referenzen gefunden — sicher fuer Delete/Rename.{common.NC}")
        print()
        return
    print(f"  {common.Y}{impact['total_references']} Referenzen gefunden:{common.NC}")
    print()
    sections = [
        ("trigger_in", "Trigger", "Automation wird NICHT MEHR ausgeloest"),
        ("condition_in", "Condition", "Automation-Bedingung wird UNGUELTIG"),
        ("action_target_in", "Action/Script", "Aktion schlaegt fehl"),
        ("template_source_in", "Template-Quelle", "Template-Sensor liefert FALSCHE Werte"),
        ("scene_member_in", "Szenen-Mitglied", "Szene unvollstaendig"),
        ("variable_in", "Variable", "Variable-Berechnung FEHLERHAFT"),
        ("dashboard_in", "Dashboard", "Dashboard-Card zeigt Entity NICHT MEHR an"),
    ]
    for key, label, consequence in sections:
        refs = impact[key]
        if not refs:
            continue
        print(f"  {common.C}{label} ({len(refs)}){common.NC} — {consequence}")
        for r in refs:
            name = r.get("automation", r.get("sensor", r.get("scene", r.get("dashboard", "?"))))
            file = r.get("file", "")
            print(f"    → {name}" + (f"  ({file})" if file else ""))
        print()


def _print_aggregate(data: dict) -> None:
    common.output_text_header(f"lia impact — {data['kind'].title()}-Auswirkungsanalyse")
    print(f"  {data['kind'].title()}: {common.BOLD}{data['label']}{common.NC}")
    print(f"  Entities: {len(data['entities'])} | Referenzen gesamt: {data['total_references']}")
    print()
    for impact in data["entity_impacts"]:
        if impact["total_references"] == 0:
            continue
        print(f"  {common.BOLD}{impact['entity_id']}{common.NC} — {impact['total_references']} Referenzen")
        print()
        _print_entity_impact(impact, header=False)
        print(common.fmt_hdr("-" * 60))
        print()


def main():
    args = sys.argv[1:]
    if not args or args[0] in ("-h", "--help"):
        print(__doc__)
        sys.exit(0)

    json_mode = "--json" in args
    orphan_check = "--orphan-check" in args

    if orphan_check:
        entity_id = args[-1]
        impact = find_impact(entity_id)
        sys.exit(1 if impact["total_references"] > 0 else 0)

    if args[0] == "device" and len(args) >= 2:
        label, entities = _resolve_device(args[1])
        data = _aggregate("device", label, entities)
        if json_mode:
            common.output_json(data)
        else:
            _print_aggregate(data)
        sys.exit(1 if data["total_references"] > 0 else 0)

    if args[0] == "area" and len(args) >= 2:
        label, entities = _resolve_area(args[1])
        data = _aggregate("area", label, entities)
        if json_mode:
            common.output_json(data)
        else:
            _print_aggregate(data)
        sys.exit(1 if data["total_references"] > 0 else 0)

    entity_id = next((a for a in args if not a.startswith("-") and "." in a), None)
    if not entity_id:
        print("ERR: Entity-ID angeben (z.B. light.flur_decke)", file=sys.stderr)
        sys.exit(2)
    impact = find_impact(entity_id)
    if json_mode:
        common.output_json(impact)
    else:
        common.output_text_header("lia impact — Entity-Auswirkungsanalyse")
        _print_entity_impact(impact)
    sys.exit(1 if impact["total_references"] > 0 else 0)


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
