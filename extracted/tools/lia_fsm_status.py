#!/usr/bin/env python3
"""lia-fsm-status.py — Quick FSM status overview for lily-agent

Finds all fsm_*_state input_selects, queries their state + timers.
Usage:
  python3 lia-fsm-status.py              # human table
  python3 lia-fsm-status.py --json       # machine-readable
  python3 lia-fsm-status.py --room XX    # filter by room
"""

import json, os, sys
from datetime import datetime, timezone

TOKEN = os.environ.get("SUPERVISOR_TOKEN", "")

def _api(endpoint):
    if not TOKEN:
        return None
    try:
        import urllib.request
        req = urllib.request.Request(
            f"http://supervisor/core/api/{endpoint}",
            headers={"Authorization": f"Bearer {TOKEN}"}
        )
        with urllib.request.urlopen(req, timeout=10) as resp:
            return json.loads(resp.read())
    except Exception:
        return None

def collect(room_filter=None):
    states = _api("states")
    if not states:
        return []

    # Find FSM input_selects
    fsms = []
    state_map = {s["entity_id"]: s for s in states}

    for s in states:
        eid = s.get("entity_id", "")
        if not (eid.startswith("input_select.fsm_") and "_state" in eid):
            continue

        room = eid.replace("input_select.fsm_", "").replace("_state", "").replace("_motion", "")
        if room_filter and room_filter.lower() not in room.lower():
            continue

        # Calculate "since"
        since = ""
        lc = s.get("last_changed", "")
        if lc:
            try:
                changed = datetime.fromisoformat(lc.replace("Z", "+00:00"))
                delta = datetime.now(timezone.utc) - changed
                mins = int(delta.total_seconds() / 60)
                if mins < 60:
                    since = f"{mins}m"
                elif mins < 1440:
                    since = f"{mins // 60}h {mins % 60}m"
                else:
                    since = f"{mins // 1440}d {(mins % 1440) // 60}h"
            except Exception:
                since = "?"

        # Find matching timers
        timers = {}
        for tid, ts in state_map.items():
            # F-011: boundary-aware match (01_Flur must not match 101_Flur)
            _tid = f"_{tid.lower().replace('.', '_')}_"
            _room = f"_{room.lower()}_"
            if tid.startswith("timer.") and _room in _tid:
                tstate = ts.get("state", "idle")
                remaining = ts.get("attributes", {}).get("remaining", "")
                if tstate == "active" and remaining:
                    tname = tid.split(".")[-1]
                    timers[tname] = remaining

        fsms.append({
            "room": room,
            "entity_id": eid,
            "state": s.get("state", "?"),
            "since": since,
            "timers": timers,
        })

    return sorted(fsms, key=lambda f: f["room"])

def format_human(fsms):
    if not fsms:
        return "  Keine FSMs gefunden."

    lines = []
    # Header
    lines.append(f"  {'Raum':<20s} {'State':<12s} {'Timer':<24s} {'Seit':<10s}")
    lines.append(f"  {'─'*20} {'─'*12} {'─'*24} {'─'*10}")

    for f in fsms:
        timer_str = "—"
        if f["timers"]:
            parts = [f"{k}: {v}" for k, v in f["timers"].items()]
            timer_str = ", ".join(parts)
        lines.append(f"  {f['room']:<20s} {f['state']:<12s} {timer_str:<24s} {f['since']:<10s}")

    lines.append("")
    lines.append("→ Details: lia fsm gather <raum> --json")

    return "\n".join(lines)

def main():
    json_mode = "--json" in sys.argv
    room = None
    for i, arg in enumerate(sys.argv[1:], 1):
        if arg == "--room" and i < len(sys.argv) - 1:
            room = sys.argv[i + 1]

    fsms = collect(room)

    if json_mode:
        print(json.dumps(fsms, indent=2, ensure_ascii=False))
    else:
        print(format_human(fsms))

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
