#!/usr/bin/env python3
"""lia_diagnose.py — Automation-Diagnose für lily-agent.

Sammelt Fakten zu einer Automation:
- Letzte Trace (Trigger, Ergebnis, Dauer)
- Alle referenzierten Entities: aktueller State, last_changed
- unavailable/unknown Entities
- Timer-Status
- Automation-Attribute (mode, last_triggered, state)

Kein Interpret — nur strukturierte Fakten für Claude.

Usage:
  python3 lia_diagnose.py <automation_entity_id> [--json]
"""

import json
import os
import sys
import urllib.request
from datetime import datetime, timezone

TOKEN = os.environ.get("SUPERVISOR_TOKEN", "")
BASE = "http://supervisor/core/api"


def _api(path: str):
    """GET from Supervisor API."""
    if not TOKEN:
        return None
    try:
        req = urllib.request.Request(
            f"{BASE}/{path}",
            headers={"Authorization": f"Bearer {TOKEN}",
                     "Content-Type": "application/json"}
        )
        with urllib.request.urlopen(req, timeout=15) as resp:
            return json.load(resp)
    except Exception:
        return None


def _get_state(entity_id: str) -> dict | None:
    """Get single entity state."""
    data = _api(f"states/{entity_id}")
    return data if isinstance(data, dict) else None


def _get_all_states() -> dict:
    """Get all states as {entity_id: state_obj}."""
    data = _api("states")
    if not isinstance(data, list):
        return {}
    return {s["entity_id"]: s for s in data}


def _extract_entities(obj, found: set):
    """Recursively extract entity_ids from automation dict."""
    if isinstance(obj, str):
        # Match entity_id pattern
        parts = obj.split(".")
        if len(parts) == 2 and parts[0] in (
            "light", "switch", "sensor", "binary_sensor", "climate",
            "cover", "fan", "media_player", "input_boolean", "input_select",
            "input_number", "input_text", "timer", "counter", "person",
            "device_tracker", "alarm_control_panel", "lock", "vacuum",
            "scene", "script", "automation", "notify", "valve",
        ):
            found.add(obj)
    elif isinstance(obj, dict):
        for v in obj.values():
            _extract_entities(v, found)
    elif isinstance(obj, list):
        for item in obj:
            _extract_entities(item, found)


def diagnose(auto_id: str) -> dict:
    """Diagnose an automation. Returns structured facts."""
    result = {
        "automation_id": auto_id,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "automation_state": None,
        "attributes": {},
        "last_trace": None,
        "referenced_entities": [],
        "problematic_entities": [],
        "timers": [],
        "errors": [],
    }

    # Normalize entity_id
    if not auto_id.startswith("automation."):
        auto_id = f"automation.{auto_id}"
        result["automation_id"] = auto_id

    # 1. Automation state + attributes
    state = _get_state(auto_id)
    if not state:
        result["errors"].append(f"Automation {auto_id} nicht gefunden")
        return result

    result["automation_state"] = state.get("state", "?")
    attrs = state.get("attributes", {})
    result["attributes"] = {
        "friendly_name": attrs.get("friendly_name", "?"),
        "last_triggered": attrs.get("last_triggered", "nie"),
        "mode": attrs.get("mode", "?"),
        "current_runs": attrs.get("current", 0),
        "id": attrs.get("id", "?"),
    }

    # 2. Last trace
    traces = _api(f"trace/automation/{auto_id}")
    if isinstance(traces, list) and traces:
        last = traces[-1]
        trace_detail = {
            "run_id": last.get("run_id", "?"),
            "state": last.get("state", "?"),
            "timestamp": last.get("timestamp", {}).get("start", "?"),
            "domain": last.get("domain", "automation"),
        }
        # Get trace details
        run_id = last.get("run_id", "")
        if run_id:
            detail = _api(f"trace/automation/{auto_id}/{run_id}")
            if isinstance(detail, dict):
                trace_ctx = detail.get("trace", {})
                # Extract trigger info
                trigger_step = trace_ctx.get("trigger/0", [{}])
                if isinstance(trigger_step, list) and trigger_step:
                    trigger_vars = trigger_step[0].get("variables", {}).get("trigger", {})
                    trace_detail["trigger_platform"] = trigger_vars.get("platform", "?")
                    trace_detail["trigger_entity"] = trigger_vars.get("entity_id", "?")
                    trace_detail["trigger_to_state"] = trigger_vars.get("to_state", {}).get("state", "?") if isinstance(trigger_vars.get("to_state"), dict) else "?"
                # Script execution result
                trace_detail["script_execution"] = detail.get("script_execution", "?")
        result["last_trace"] = trace_detail

    # 3. Referenced entities — parse automation config
    all_states = _get_all_states()
    auto_config = attrs  # attributes contain the automation config
    referenced = set()
    _extract_entities(auto_config, referenced)
    # Also check raw state data for entity references
    raw_str = json.dumps(attrs)
    for eid in all_states:
        if eid in raw_str and eid != auto_id:
            referenced.add(eid)

    # 4. Check each referenced entity
    for eid in sorted(referenced):
        if eid == auto_id:
            continue
        estate = all_states.get(eid)
        if not estate:
            result["problematic_entities"].append({
                "entity_id": eid,
                "state": "NOT_FOUND",
                "problem": "Entity existiert nicht (gelöscht/umbenannt?)",
            })
            continue

        entry = {
            "entity_id": eid,
            "state": estate.get("state", "?"),
            "last_changed": estate.get("last_changed", "?"),
            "friendly_name": estate.get("attributes", {}).get("friendly_name", eid),
        }
        result["referenced_entities"].append(entry)

        # Flag problems
        if estate.get("state") in ("unavailable", "unknown"):
            result["problematic_entities"].append({
                "entity_id": eid,
                "state": estate.get("state"),
                "problem": f"Entity ist {estate['state']} — Automation kann nicht korrekt auslösen/reagieren",
                "last_changed": estate.get("last_changed", "?"),
            })

    # 5. Timer check — find timer entities in references
    for eid in referenced:
        if eid.startswith("timer."):
            tstate = all_states.get(eid, {})
            result["timers"].append({
                "entity_id": eid,
                "state": tstate.get("state", "?"),
                "remaining": tstate.get("attributes", {}).get("remaining", "?"),
                "duration": tstate.get("attributes", {}).get("duration", "?"),
            })

    return result


def main():
    if len(sys.argv) < 2:
        print("Usage: lia diagnose <automation_id> [--json]")
        sys.exit(1)

    auto_id = sys.argv[1]
    fmt = "json" if "--json" in sys.argv else "human"

    if not TOKEN:
        print("❌ SUPERVISOR_TOKEN nicht gesetzt")
        print("   → Im Claude Terminal Add-on ausführen")
        sys.exit(1)

    result = diagnose(auto_id)

    if fmt == "json":
        print(json.dumps(result, indent=2, ensure_ascii=False))
        return

    # Human-readable output
    print()
    print(f"  ══════════════════════════════════════════════")
    print(f"  🔍 Diagnose: {result['attributes'].get('friendly_name', auto_id)}")
    print(f"  ══════════════════════════════════════════════")
    print()

    if result["errors"]:
        for e in result["errors"]:
            print(f"  ❌ {e}")
        return

    # State
    astate = result["automation_state"]
    icon = "✅" if astate == "on" else "⚠️"
    print(f"  {icon} Status: {astate}")
    print(f"     Mode: {result['attributes'].get('mode', '?')}")
    print(f"     Zuletzt ausgelöst: {result['attributes'].get('last_triggered', 'nie')}")
    print()

    # Last trace
    trace = result.get("last_trace")
    if trace:
        print(f"  ── Letzte Trace ──")
        t_icon = "✅" if trace.get("state") == "stopped" else "⚠️"
        print(f"  {t_icon} Ergebnis: {trace.get('script_execution', trace.get('state', '?'))}")
        print(f"     Trigger: {trace.get('trigger_platform', '?')} → {trace.get('trigger_entity', '?')}")
        print(f"     Zeitpunkt: {trace.get('timestamp', '?')}")
        print()
    else:
        print(f"  ℹ️  Keine Trace vorhanden (Automation nie ausgelöst)")
        print()

    # Referenced entities
    print(f"  ── Referenzierte Entities ({len(result['referenced_entities'])}) ──")
    for e in result["referenced_entities"][:15]:
        icon = "✅" if e["state"] not in ("unavailable", "unknown") else "❌"
        print(f"  {icon} {e['friendly_name']}: {e['state']}")
    if len(result["referenced_entities"]) > 15:
        print(f"     ... und {len(result['referenced_entities'])-15} weitere")
    print()

    # Problems
    if result["problematic_entities"]:
        print(f"  ── ⚠️  Probleme ({len(result['problematic_entities'])}) ──")
        for p in result["problematic_entities"]:
            print(f"  ❌ {p['entity_id']}: {p['problem']}")
        print()

    # Timers
    if result["timers"]:
        print(f"  ── Timer ──")
        for t in result["timers"]:
            print(f"  ⏱  {t['entity_id']}: {t['state']} (verbleibend: {t['remaining']})")
        print()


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
