#!/usr/bin/env python3
"""lia_registry.py — HA Registry loader for lily-agent

Loads Entity/Device/Area registries from .storage/ and config-defined
entities from packages/configuration. Provides filtered, summarized output.

Usage:
  python3 lia_registry.py                     # full human summary
  python3 lia_registry.py --short             # one-line summary
  python3 lia_registry.py --area bad          # filter by area name
  python3 lia_registry.py --domain light      # filter by domain
  python3 lia_registry.py --search motion     # freetext search
  python3 lia_registry.py --json              # machine-readable
  python3 lia_registry.py --entities-only     # just entity list (for validate)

Exit 0 = OK. Exit 1 = registry not readable.
"""
import json, os, sys, glob, re
from pathlib import Path

STORAGE = "/config/.storage"
CONFIG = "/config"

# Registries that are safe to read (never read auth*, cloud, credentials, keys)
SAFE_REGISTRIES = {
    "entity": f"{STORAGE}/core.entity_registry",
    "device": f"{STORAGE}/core.device_registry",
    "area":   f"{STORAGE}/core.area_registry",
}

# Built-in entities (always valid, not in registry)
BUILTINS = {"sun.sun", "zone.home", "persistent_notification.persistent_notification"}

# Domains that define entities via config YAML (not in entity registry)
CONFIG_DOMAINS = {"input_boolean", "input_select", "input_number", "input_text",
                  "input_datetime", "input_button", "timer", "counter", "group",
                  "script", "scene", "shell_command", "var"}


def load_json_storage(path):
    """Load a .storage JSON file, handling both old and new formats."""
    try:
        with open(path) as f:
            raw = json.load(f)
        # New format has data.entities / data.devices / data.areas
        data = raw.get("data", raw)
        return data
    except FileNotFoundError:
        print(f"WARN: Registry nicht gefunden: {path} (Daten degradiert)", file=sys.stderr)
        return {"_degraded": True}
    except (json.JSONDecodeError, OSError) as e:
        print(f"ERR: Registry nicht lesbar: {path} — {e}", file=sys.stderr)
        sys.exit(1)


def load_entities():
    """Load entity registry → list of dicts with entity_id, platform, area_id, disabled."""
    data = load_json_storage(SAFE_REGISTRIES["entity"])
    entities = data.get("entities", [])
    result = []
    for e in entities:
        result.append({
            "entity_id": e.get("entity_id", ""),
            "platform":  e.get("platform", ""),
            "area_id":   e.get("area_id", ""),
            "device_id": e.get("device_id", ""),
            "disabled":  e.get("disabled_by") is not None,
            "name":      e.get("name") or e.get("original_name") or "",
        })
    return result


def load_devices():
    """Load device registry → list of dicts."""
    data = load_json_storage(SAFE_REGISTRIES["device"])
    devices = data.get("devices", [])
    result = []
    for d in devices:
        mfr = ""
        if d.get("identifiers"):
            for ident in d["identifiers"]:
                if isinstance(ident, (list, tuple)) and len(ident) >= 2:
                    mfr = str(ident[0])
                    break
        result.append({
            "id":           d.get("id", ""),
            "name":         d.get("name_by_user") or d.get("name") or "",
            "manufacturer": d.get("manufacturer") or mfr or "",
            "model":        d.get("model") or "",
            "area_id":      d.get("area_id", ""),
            "disabled":     d.get("disabled_by") is not None,
        })
    return result


def load_areas():
    """Load area registry → dict area_id → name."""
    data = load_json_storage(SAFE_REGISTRIES["area"])
    areas = data.get("areas", [])
    return {a.get("id", ""): a.get("name", "") for a in areas}


def load_config_entities():
    """Scan config YAML for config-defined entities (input_boolean, timer, etc)."""
    entities = set()
    yaml_files = (
        glob.glob(f"{CONFIG}/configuration.yaml") +
        glob.glob(f"{CONFIG}/packages/*.yaml") +
        glob.glob(f"{CONFIG}/packages/**/*.yaml", recursive=True) +
        glob.glob(f"{CONFIG}/scripts.yaml") +
        glob.glob(f"{CONFIG}/scenes.yaml") +
        glob.glob(f"{CONFIG}/automations.yaml")
    )
    # Simple regex: indented key under a config domain block
    domain_re = re.compile(r'^(' + '|'.join(CONFIG_DOMAINS) + r'):\s*$')
    entity_re = re.compile(r'^  (\w+):\s*')

    for yf in yaml_files:
        try:
            current_domain = None
            with open(yf, encoding="utf-8") as fh:
              for line in fh:
                dm = domain_re.match(line)
                if dm:
                    current_domain = dm.group(1)
                    continue
                if current_domain and line and not line[0].isspace():
                    current_domain = None
                    continue
                if current_domain:
                    em = entity_re.match(line)
                    if em:
                        entity_key = em.group(1)
                        # timer → timer.entity_key, input_boolean → input_boolean.entity_key
                        entities.add(f"{current_domain}.{entity_key}")
        except Exception as e:
            print(f"WARN: Config-Datei nicht lesbar: {yf} — {e}", file=sys.stderr)
    return entities


def apply_filters(entities, devices, areas, args):
    """Apply --area, --domain, --search filters."""
    area_filter = args.get("area", "").lower()
    domain_filter = args.get("domain", "").lower()
    search_filter = args.get("search", "").lower()

    if area_filter:
        # Find area_id by name (partial match)
        matching_area_ids = {aid for aid, name in areas.items()
                           if area_filter in name.lower()}
        # Also match device area → entity
        device_area_ids = {d["id"] for d in devices
                          if d["area_id"] in matching_area_ids}
        entities = [e for e in entities
                   if e["area_id"] in matching_area_ids
                   or e["device_id"] in device_area_ids]

    if domain_filter:
        entities = [e for e in entities
                   if e["entity_id"].startswith(f"{domain_filter}.")]

    if search_filter:
        entities = [e for e in entities
                   if search_filter in e["entity_id"].lower()
                   or search_filter in e["name"].lower()
                   or search_filter in e["platform"].lower()]

    return entities


def format_short(entities, devices, areas, config_entities):
    """One-line summary."""
    enabled = sum(1 for e in entities if not e["disabled"])
    disabled = sum(1 for e in entities if e["disabled"])
    domains = set(e["entity_id"].split(".")[0] for e in entities if e["entity_id"])
    dev_count = sum(1 for d in devices if not d["disabled"])
    print(f"{enabled} entities ({disabled} disabled) | {dev_count} devices | "
          f"{len(areas)} areas | {len(config_entities)} config-defined | "
          f"{len(domains)} domains")


def format_human(entities, devices, areas, config_entities, filtered=False):
    """Human-readable summary."""
    print("## LIA Inventory\n")

    # Areas
    print(f"### Areas ({len(areas)})\n")
    for aid, name in sorted(areas.items(), key=lambda x: x[1]):
        area_ents = sum(1 for e in entities if e["area_id"] == aid)
        area_devs = sum(1 for d in devices if d["area_id"] == aid)
        print(f"  {name}: {area_ents} entities, {area_devs} devices")
    unassigned = sum(1 for e in entities if not e["area_id"])
    if unassigned:
        print(f"  (ohne Area): {unassigned} entities")
    print()

    # Domains
    domain_counts = {}
    for e in entities:
        dom = e["entity_id"].split(".")[0] if e["entity_id"] else "?"
        domain_counts[dom] = domain_counts.get(dom, 0) + 1
    print(f"### Domains ({len(domain_counts)})\n")
    for dom, count in sorted(domain_counts.items(), key=lambda x: -x[1])[:15]:
        print(f"  {dom}: {count}")
    if len(domain_counts) > 15:
        print(f"  ... +{len(domain_counts) - 15} weitere")
    print()

    # Devices top manufacturers
    mfr_counts = {}
    for d in devices:
        m = d["manufacturer"] or "(unbekannt)"
        mfr_counts[m] = mfr_counts.get(m, 0) + 1
    if mfr_counts:
        print(f"### Devices ({len(devices)})\n")
        for m, c in sorted(mfr_counts.items(), key=lambda x: -x[1])[:10]:
            print(f"  {m}: {c}")
        print()

    # Config-defined
    if config_entities:
        cd_domains = {}
        for ce in config_entities:
            dom = ce.split(".")[0]
            cd_domains[dom] = cd_domains.get(dom, 0) + 1
        print(f"### Config-defined ({len(config_entities)})\n")
        for dom, c in sorted(cd_domains.items(), key=lambda x: -x[1]):
            print(f"  {dom}: {c}")
        print()

    # Summary
    enabled = sum(1 for e in entities if not e["disabled"])
    disabled = sum(1 for e in entities if e["disabled"])
    print(f"### Gesamt\n")
    print(f"  Entities: {enabled} aktiv, {disabled} disabled")
    print(f"  Devices:  {sum(1 for d in devices if not d['disabled'])}")
    print(f"  Areas:    {len(areas)}")
    print(f"  Config:   {len(config_entities)}")


def format_json(entities, devices, areas, config_entities, full=False):
    """Machine-readable JSON output. Default: summary. --full: complete listing."""
    # Domain-Zusammenfassung statt voller Entity-Liste (Token-effizient)
    domain_counts = {}
    for e in entities:
        d = e.get("entity_id", "").split(".")[0]
        domain_counts[d] = domain_counts.get(d, 0) + 1

    result = {
        "total_entities": len(entities),
        "total_devices": len(devices),
        "total_areas": len(areas),
        "total_config_entities": len(config_entities),
        "domains": domain_counts,
        "areas": [a.get("name", "") for a in areas] if isinstance(areas, list) else areas,
    }

    if full:
        # Nur mit --full: komplette Listen (Warnung: kann sehr groß werden)
        result["entities"] = entities
        result["devices"] = devices
        result["config_entities"] = sorted(config_entities)

    print(json.dumps(result, indent=2, ensure_ascii=False))


def format_entities_only(entities, config_entities):
    """Just entity IDs — one per line. For validate piping."""
    all_ids = set(e["entity_id"] for e in entities if e["entity_id"])
    all_ids |= config_entities
    all_ids |= BUILTINS
    for eid in sorted(all_ids):
        print(eid)


def parse_args():
    args = {}
    i = 1
    while i < len(sys.argv):
        a = sys.argv[i]
        if a == "--short":
            args["format"] = "short"
        elif a == "--json":
            args["format"] = "json"
        elif a == "--full":
            args["full"] = True
        elif a == "--entities-only":
            args["format"] = "entities-only"
        elif a == "--area" and i + 1 < len(sys.argv):
            i += 1; args["area"] = sys.argv[i]
        elif a == "--domain" and i + 1 < len(sys.argv):
            i += 1; args["domain"] = sys.argv[i]
        elif a == "--search" and i + 1 < len(sys.argv):
            i += 1; args["search"] = sys.argv[i]
        i += 1
    return args


def main():
    # Check registry access
    if not os.path.isfile(SAFE_REGISTRIES["entity"]):
        print("ERR: Entity Registry nicht lesbar: " + SAFE_REGISTRIES["entity"], file=sys.stderr)
        sys.exit(1)

    args = parse_args()
    entities = load_entities()
    devices = load_devices()
    areas = load_areas()
    config_entities = load_config_entities()

    # Apply filters
    filtered = any(k in args for k in ("area", "domain", "search"))
    if filtered:
        entities = apply_filters(entities, devices, areas, args)

    fmt = args.get("format", "human")
    if fmt == "short":
        format_short(entities, devices, areas, config_entities)
    elif fmt == "json":
        format_json(entities, devices, areas, config_entities, full=args.get("full", False))
    elif fmt == "entities-only":
        format_entities_only(entities, config_entities)
    else:
        format_human(entities, devices, areas, config_entities, filtered)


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
