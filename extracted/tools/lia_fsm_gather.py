#!/usr/bin/env python3
"""lia-fsm-gather.py — Fat FSM context collector for lily-agent

Collects EVERYTHING Claude needs for an FSM review in ONE call.
Eliminates 6-8 sequential reads → 1 call.

Usage:
  python3 lia-fsm-gather.py <raum>          # human summary + JSON
  python3 lia-fsm-gather.py <raum> --json   # full JSON for Claude
"""

import json, os, re, sys, glob
from pathlib import Path

TOKEN = os.environ.get("SUPERVISOR_TOKEN", "")
STATE_DIR = Path(os.environ.get("LIA_STATE_DIR", "/config/.lily-agent"))

# ── API helper ────────────────────────────────────────────────────────────────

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

def _read(path):
    try:
        return Path(path).read_text()
    except Exception:
        return None

# ── Package finder ────────────────────────────────────────────────────────────

def find_package(room):
    """Find the FSM package file for a room."""
    room = glob.escape(room.lower())  # HA lowercases entity object_ids; scaffold outputs lowercase filenames
    patterns = [
        f"/config/packages/*{room}*fsm*.yaml",
        f"/config/packages/*{room}*.yaml",
        f"/config/packages/{room}*.yaml",
    ]
    for pat in patterns:
        matches = glob.glob(pat)
        if matches:
            return matches[0]
    return None

# ── Automation extractor ──────────────────────────────────────────────────────

def find_automations(room):
    """Extract automations matching room from automations.yaml."""
    path = "/config/automations.yaml"
    content = _read(path)
    if not content:
        return []

    # Split by top-level list items (- id: or - alias:)
    blocks = []
    current = []
    for line in content.splitlines():
        if re.match(r'^- (id|alias):', line) and current:
            blocks.append("\n".join(current))
            current = []
        current.append(line)
    if current:
        blocks.append("\n".join(current))

    # Filter by room
    room_lower = room.lower().replace("_", "")
    results = []
    for block in blocks:
        # Match room in id: or alias:
        id_match = re.search(r'id:\s*["\']?(\S+)', block)
        alias_match = re.search(r'alias:\s*["\']?(.+?)(?:["\']?\s*$)', block, re.MULTILINE)
        block_id = id_match.group(1) if id_match else ""
        block_alias = alias_match.group(1) if alias_match else ""

        if room_lower in block_id.lower().replace("_", "") or \
           room_lower in block_alias.lower().replace("_", ""):
            results.append({
                "id": block_id,
                "alias": block_alias.strip(),
                "yaml": block,
            })

    return results

# ── Anti-Pattern quick scan ───────────────────────────────────────────────────

def ap_scan(yaml_text):
    """Quick grep-based anti-pattern scan on YAML text."""
    findings = {}

    # AP-TI: Timer trigger without from: active
    timer_triggers = re.findall(r'to:\s*["\']?idle', yaml_text)
    from_active = re.findall(r'from:\s*["\']?active', yaml_text)
    if timer_triggers and len(from_active) < len(timer_triggers):
        findings["AP-TI"] = f"FINDING: {len(timer_triggers)} Timer-Trigger, nur {len(from_active)} mit from: active"
    elif timer_triggers:
        findings["AP-TI"] = "OK"

    # AP-09: timer.start without timer.cancel
    starts = len(re.findall(r'timer\.start', yaml_text))
    cancels = len(re.findall(r'timer\.cancel', yaml_text))
    if starts > 0 and cancels < starts:
        findings["AP-09"] = f"FINDING: {starts} timer.start, nur {cancels} timer.cancel"
    elif starts > 0:
        findings["AP-09"] = "OK"

    # AP-03: State trigger without not_from
    state_triggers = len(re.findall(r'trigger:\s*\n\s*-\s*(?:trigger:\s*)?state', yaml_text))
    not_froms = len(re.findall(r'not_from:', yaml_text))
    if state_triggers > 0 and not_froms < state_triggers:
        findings["AP-03"] = f"FINDING: {state_triggers} State-Trigger, nur {not_froms} mit not_from"
    elif state_triggers > 0:
        findings["AP-03"] = "OK"

    # AP-10: initial: in input_select
    if re.search(r'initial:', yaml_text):
        findings["AP-10"] = "FINDING: initial: gefunden (blockiert State-Restore)"
    else:
        findings["AP-10"] = "OK"

    # AP-12: mode: queued without max:
    if re.search(r'mode:\s*queued', yaml_text) and not re.search(r'max:', yaml_text):
        findings["AP-12"] = "FINDING: mode: queued ohne max:"
    elif re.search(r'mode:\s*queued', yaml_text):
        findings["AP-12"] = "OK"

    # AP-05: homeassistant_started (wrong syntax)
    if re.search(r'trigger:\s*homeassistant_started', yaml_text):
        findings["AP-05"] = "FINDING: homeassistant_started ist ungueltige Syntax"

    # AP-01: delay > 2s + mode: restart
    if re.search(r'mode:\s*restart', yaml_text) and re.search(r'delay:', yaml_text):
        findings["AP-01"] = "FINDING: delay: + mode: restart = Race Condition"

    # AP-GR: Grace without sensor re-check (heuristic)
    has_grace = bool(re.search(r'grace', yaml_text, re.IGNORECASE))
    has_expired_handler = bool(re.search(r'grace_expired\|grace.*idle', yaml_text))
    if has_grace and not has_expired_handler:
        findings["AP-GR"] = "PRUEFEN: Grace-Handler vorhanden? mmWave braucht Sensor-Recheck"

    # AP-for: for: > 60s
    for_matches = re.findall(r'for:\s*(?:seconds:\s*)?(\d+)', yaml_text)
    long_fors = [int(m) for m in for_matches if int(m) > 60]
    if long_fors:
        findings["AP-for"] = f"FINDING: for: {max(long_fors)}s als Timeout (restart-unsafe)"

    return findings

# ── Entity state collector ────────────────────────────────────────────────────

def collect_entity_states(room, all_states):
    """Find all entities related to a room and return their states."""
    if not all_states:
        return {}

    room_lower = room.lower().replace("_", "")
    relevant = {}

    for s in all_states:
        eid = s.get("entity_id", "")
        eid_norm = eid.lower().replace("_", "")

        if room_lower in eid_norm:
            state_info = {
                "state": s.get("state", "?"),
                "last_changed": s.get("last_changed", "")[:19],
            }
            attrs = s.get("attributes", {})
            # Add useful attributes
            for key in ("remaining", "brightness", "friendly_name", "device_class",
                        "options", "duration"):
                if key in attrs:
                    state_info[key] = attrs[key]
            relevant[eid] = state_info

    return relevant

# ── Main ──────────────────────────────────────────────────────────────────────

def main():
    if len(sys.argv) < 2 or sys.argv[1] in ("-h", "--help"):
        print("Usage: python3 lia-fsm-gather.py <raum> [--json]")
        print("  Sammelt ALLES fuer ein FSM-Review in EINEM Aufruf.")
        sys.exit(0)

    room = sys.argv[1]
    json_mode = "--json" in sys.argv

    result = {"room": room}

    # 1. Package
    pkg_path = find_package(room)
    if pkg_path:
        result["package_path"] = pkg_path
        result["package"] = _read(pkg_path) or ""
    else:
        result["package_path"] = None
        result["package"] = ""

    # 2. Automations
    result["automations"] = find_automations(room)

    # 3. All states (for entity lookup + FSM state)
    all_states = _api("states") or []

    # 4. Room entity states
    result["states"] = collect_entity_states(room, all_states)

    # 5. AP quick scan on combined YAML
    combined_yaml = result["package"]
    for a in result["automations"]:
        combined_yaml += "\n" + a.get("yaml", "")
    result["ap_scan"] = ap_scan(combined_yaml)

    # 6. Summary
    fsm_state = "?"
    for eid, info in result["states"].items():
        if "fsm_" in eid and "_state" in eid and eid.startswith("input_select."):
            fsm_state = info["state"]
            break

    active_timers = []
    for eid, info in result["states"].items():
        if eid.startswith("timer.") and info["state"] == "active":
            remaining = info.get("remaining", "?")
            active_timers.append(f"{eid.split('.')[-1]}: {remaining}")

    ap_findings = [k for k, v in result["ap_scan"].items() if "FINDING" in str(v)]

    result["summary"] = {
        "fsm_state": fsm_state,
        "active_timers": active_timers,
        "automation_count": len(result["automations"]),
        "entity_count": len(result["states"]),
        "ap_findings": len(ap_findings),
        "ap_ok": len(result["ap_scan"]) - len(ap_findings),
    }

    if json_mode:
        print(json.dumps(result, indent=2, ensure_ascii=False, default=str))
    else:
        # Human summary
        s = result["summary"]
        print(f"\n  FSM Gather: {room}")
        print(f"  State: {s['fsm_state']} | Automationen: {s['automation_count']} | Entities: {s['entity_count']}")
        if active_timers:
            print(f"  Timer: {', '.join(active_timers)}")
        print(f"  Package: {result.get('package_path', 'nicht gefunden')}")
        print(f"\n  Anti-Pattern-Scan:")
        for code, status in sorted(result["ap_scan"].items()):
            icon = "✅" if status == "OK" else "⚠️" if "PRUEFEN" in str(status) else "❌"
            print(f"    {icon} {code:8s} {status}")
        if ap_findings:
            print(f"\n  → {len(ap_findings)} Findings, Claude prueft Semantik")
        else:
            print(f"\n  → Keine Pattern-Findings")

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
