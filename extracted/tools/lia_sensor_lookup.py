#!/usr/bin/env python3
"""lia_sensor_lookup.py — Sensor Knowledge Base lookup for lily-agent.

Searches sensor_kb.json for sensor models and returns FSM-relevant parameters:
dead time, grace logic, mounting, lux strategy, anti-patterns.

Usage:
  python3 lia_sensor_lookup.py <search>           # human output
  python3 lia_sensor_lookup.py <search> --json     # JSON for Claude
  python3 lia_sensor_lookup.py --list              # all known sensors
  python3 lia_sensor_lookup.py --list --json       # all sensors as JSON
  python3 lia_sensor_lookup.py --type pir          # filter by type
  python3 lia_sensor_lookup.py --type mmwave       # filter by type

Search matches: model, model_aliases, vendor (case-insensitive, substring).

Exit 0 = found. Exit 1 = not found. Exit 2 = KB missing.
"""

import json
import os
import sys
import importlib.util

# ── Load shared infrastructure ───────────────────────────────────────────────
_SELF_DIR = os.path.dirname(os.path.abspath(__file__))
try:
    _spec = importlib.util.spec_from_file_location("common", os.path.join(_SELF_DIR, "lia_common.py"))
    common = importlib.util.module_from_spec(_spec)
    _spec.loader.exec_module(common)
    G = common.G
    Y = common.Y
    C = common.C
    R = common.R
    BOLD = common.BOLD
    NC = common.NC
except ImportError as e:
    print(f"[WARN] Import failed: {e}", file=sys.stderr)
    G = Y = C = R = BOLD = NC = ""
except Exception:
    G = Y = C = R = BOLD = NC = ""


# ── Constants ────────────────────────────────────────────────────────────────

DATA_DIR = os.path.join(_SELF_DIR, "data")
KB_PATH = os.path.join(DATA_DIR, "sensor_kb.json")


def load_kb() -> list[dict]:
    """Load sensor_kb.json."""
    if not os.path.isfile(KB_PATH):
        return []
    try:
        with open(KB_PATH) as f:
            data = json.load(f)
        return data.get("sensors", [])
    except Exception:
        return []


def search_sensors(sensors: list[dict], query: str) -> list[dict]:
    """Search by model, aliases, or vendor (case-insensitive substring)."""
    q = query.lower().strip()
    results = []
    for s in sensors:
        searchable = [
            s.get("model", "").lower(),
            s.get("vendor", "").lower(),
            s.get("protocol", "").lower(),
        ]
        searchable.extend(a.lower() for a in s.get("model_aliases", []))
        if any(q in field for field in searchable):
            results.append(s)
    return results


def filter_by_type(sensors: list[dict], sensor_type: str) -> list[dict]:
    """Filter sensors by type (PIR, mmWave, etc.)."""
    t = sensor_type.lower().strip()
    return [s for s in sensors if t in s.get("type", "").lower()]


def fmt_sensor_text(s: dict) -> str:
    """Format a single sensor for human output."""
    lines = []
    model = s.get("model", "?")
    vendor = s.get("vendor", "?")
    stype = s.get("type", "?")
    aliases = s.get("model_aliases", [])

    lines.append(f"  {BOLD}{model}{NC}  ({vendor})")
    if aliases:
        lines.append(f"    Aliases:     {', '.join(aliases)}")
    lines.append(f"    Type:        {stype}")
    lines.append(f"    Protocol:    {s.get('protocol', '?')}")
    lines.append(f"    Mounting:    {s.get('mounting', '?')}")

    # FSM-relevant parameters
    dead = s.get("dead_time_s", 0)
    grace = s.get("recommended_grace_s", 0)
    cont = s.get("continuous_presence", False)

    if dead > 0:
        lines.append(f"    Dead Time:   {Y}{dead}s{NC}")
    lines.append(f"    Grace:       {G}{grace}s{NC}")
    lines.append(f"    Grace Logic: {s.get('grace_logic', '?')}")
    lines.append(f"    Continuous:  {'Yes — stays ON during presence' if cont else 'No — discrete events'}")
    lines.append(f"    FSM Template:{C} {s.get('fsm_template', '?')}{NC}")

    # Capabilities
    caps = []
    if s.get("lux_sensor"):
        caps.append(f"Lux ({s.get('lux_strategy', '?')})")
    if s.get("battery"):
        caps.append("Battery")
    if s.get("poe"):
        caps.append("PoE")
    if s.get("esphome"):
        caps.append("ESPHome")
    zones = s.get("zones", 0)
    if zones > 0:
        caps.append(f"{zones} zones")
    targets = s.get("max_targets", 1)
    if targets > 1:
        caps.append(f"{targets} targets")
    if caps:
        lines.append(f"    Caps:        {', '.join(caps)}")

    lines.append(f"    Range:       {s.get('range_m', '?')}m, {s.get('fov_deg', '?')}°")

    notes = s.get("notes", "")
    if notes:
        lines.append(f"    {Y}Notes:{NC}      {notes}")

    return "\n".join(lines)


def fmt_list_row(s: dict) -> str:
    """One-line summary for --list output."""
    model = s.get("model", "?")
    stype = s.get("type", "?")
    vendor = s.get("vendor", "?")
    grace = s.get("recommended_grace_s", 0)
    cont = "cont" if s.get("continuous_presence") else "disc"
    tmpl = s.get("fsm_template", "?")
    return f"  {model:<28} {stype:<12} {vendor:<20} grace={grace:>4}s  {cont}  {tmpl}"


def main():
    args = sys.argv[1:]
    json_mode = "--json" in args
    list_mode = "--list" in args
    type_filter = ""

    # Parse --type
    for i, a in enumerate(args):
        if a == "--type" and i + 1 < len(args):
            type_filter = args[i + 1]

    # Search query: first positional arg that is not a flag
    query = ""
    for a in args:
        if not a.startswith("-") and a != type_filter:
            query = a
            break

    if not query and not list_mode and not type_filter:
        print(__doc__)
        sys.exit(0)

    sensors = load_kb()
    if not sensors:
        if json_mode:
            print(json.dumps({"error": "sensor_kb.json not found", "path": KB_PATH}))
        else:
            print(f"  {R}sensor_kb.json nicht gefunden: {KB_PATH}{NC}")
        sys.exit(2)

    # Filter
    if type_filter:
        results = filter_by_type(sensors, type_filter)
    elif list_mode:
        results = sensors
    else:
        results = search_sensors(sensors, query)

    if json_mode:
        print(json.dumps({
            "query": query or type_filter or "all",
            "results": len(results),
            "sensors": results,
        }, indent=2, ensure_ascii=False))
        sys.exit(0 if results else 1)

    # Text output
    if list_mode or type_filter:
        label = f"type={type_filter}" if type_filter else "all"
        print(f"\n  {BOLD}{C}lia sensor-lookup — Sensor Knowledge Base ({label}){NC}")
        print(f"  KB: {KB_PATH} ({len(sensors)} sensors)\n")
        print(f"  {'Model':<28} {'Type':<12} {'Vendor':<20} {'Grace':>10}  Mode  Template")
        print(f"  {'-'*95}")
        for s in results:
            print(fmt_list_row(s))
        print(f"\n  {len(results)} Treffer\n")
    elif results:
        print(f"\n  {BOLD}{C}lia sensor-lookup{NC}  query=\"{query}\"\n")
        for s in results:
            print(fmt_sensor_text(s))
            print()
    else:
        print(f"\n  {Y}Kein Treffer fuer \"{query}\"{NC}")
        print(f"  KB enthaelt {len(sensors)} Sensoren. Versuche:")
        print(f"    lia sensor-lookup --list")
        print(f"    lia sensor-lookup --type pir")
        print(f"    lia sensor-lookup --type mmwave\n")

    sys.exit(0 if results else 1)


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
