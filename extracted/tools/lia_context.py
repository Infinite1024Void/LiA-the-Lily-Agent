#!/usr/bin/env python3
"""lia_context.py — Single-call session context for lily-agent

Collects all session-start data in ONE call to minimize Y/N prompts.
Output: JSON with system info, entities, FSMs, automations, areas.

Usage:
  python3 lia_context.py          # human-readable summary
  python3 lia_context.py --json   # full JSON for Claude
"""

import json, os, sys
from pathlib import Path

STATE_DIR = Path(os.environ.get("LIA_STATE_DIR", "/config/.lily-agent"))
TOKEN = os.environ.get("SUPERVISOR_TOKEN", "")

def _api(endpoint):
    """Query Supervisor API, return parsed JSON or None."""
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

def _read_file(path):
    """Read file content or return None."""
    try:
        return Path(path).read_text()
    except Exception:
        return None

def collect():
    ctx = {}

    # API availability check (F-006: degraded statt leerer Bestand)
    if not TOKEN:
        ctx["_api_degraded"] = True

    # 1. System snapshot
    snap_raw = _read_file(STATE_DIR / "system-snapshot.json")
    if snap_raw:
        try:
            ctx["snapshot"] = json.loads(snap_raw)
        except json.JSONDecodeError:
            ctx["snapshot"] = None

    # 2. system-info.md (gekürzt — volle Datei per Read /config/system-info.md verfügbar)
    info = _read_file("/config/system-info.md")
    if info:
        lines_all = info.strip().split("\n")
        if len(lines_all) > 40:
            ctx["system_info"] = "\n".join(lines_all[:10] + ["", f"... ({len(lines_all) - 20} Zeilen gekuerzt, volle Datei: /config/system-info.md)", ""] + lines_all[-10:])
        else:
            ctx["system_info"] = info.strip()
    else:
        ctx["system_info"] = None

    # 2b. Last session activity (letzte Befehle vor dieser Session)
    activity_log = Path("/config/logs/lily-agent/lia-activity.jsonl")
    last_session: list[dict] = []
    if activity_log.exists():
        try:
            lines = activity_log.read_text(encoding="utf-8", errors="replace").strip().splitlines()
            # Letzten session_start finden, alles danach = letzte Session
            last_start_idx = -1
            for i in range(len(lines) - 1, -1, -1):
                try:
                    entry = json.loads(lines[i])
                    if entry.get("cmd") == "session_start":
                        last_start_idx = i
                        break
                except (json.JSONDecodeError, KeyError):
                    continue

            # Wenn kein session_start → letzte 10 Eintraege
            start = max(0, last_start_idx if last_start_idx >= 0 else len(lines) - 10)
            for line in lines[start:]:
                try:
                    entry = json.loads(line)
                    # Nur relevante Felder, keine internen Details
                    last_session.append({
                        "ts": entry.get("ts", ""),
                        "cmd": entry.get("cmd", ""),
                        "rc": entry.get("rc", 0),
                        "args": entry.get("detail", {}).get("args", ""),
                    })
                except (json.JSONDecodeError, KeyError):
                    continue
        except OSError:
            pass
    ctx["last_session"] = last_session if last_session else None

    # 3. Entity counts per domain
    states = _api("states")
    if states:
        domains = {}
        for s in states:
            d = s.get("entity_id", "").split(".")[0]
            domains[d] = domains.get(d, 0) + 1
        ctx["entity_counts"] = domains
        ctx["entity_total"] = len(states)
    else:
        ctx["entity_counts"] = {}
        ctx["entity_total"] = None

    # 4. Areas
    area_reg = _read_file("/config/.storage/core.area_registry")
    if area_reg:
        try:
            data = json.loads(area_reg)
            items = data.get("data", {}).get("areas", [])
            ctx["areas"] = [a.get("name", "?") for a in items]
        except Exception:
            ctx["areas"] = []

    # 5. FSM states + timers
    fsm_states = []
    if states:
        for s in states:
            eid = s.get("entity_id", "")
            if eid.startswith("input_select.fsm_") and "_state" in eid:
                room = eid.replace("input_select.fsm_", "").replace("_state", "").replace("_motion", "")
                fsm_states.append({
                    "room": room,
                    "state": s.get("state", "?"),
                    "last_changed": s.get("last_changed", "")[:19],
                })
        # Find matching timers
        timer_map = {}
        for s in states:
            eid = s.get("entity_id", "")
            if eid.startswith("timer.") and "fsm" in eid:
                timer_map[eid] = {
                    "state": s.get("state", "idle"),
                    "remaining": s.get("attributes", {}).get("remaining", ""),
                }
        for fsm in fsm_states:
            prefix = f"timer.fsm_{fsm['room']}"
            # F-011: boundary-aware match (01_Flur must not match 101_Flur)
            _room_b = f"_{fsm['room'].lower()}_"
            fsm["timers"] = {k: v for k, v in timer_map.items()
                             if k.startswith(prefix) or _room_b in f"_{k.lower().replace('.', '_')}_"}
    ctx["fsms"] = fsm_states

    # 5b. Pattern recommendations (match entities against PATTERN_INDEX.json)
    pattern_recs = []
    _idx_paths = [
        os.path.join(STATE_DIR, "tools", "data", "PATTERN_INDEX.json"),
        os.path.join(os.path.dirname(__file__), "..", "tools", "data", "PATTERN_INDEX.json"),
        os.path.join(os.path.dirname(__file__), "data", "PATTERN_INDEX.json"),
    ]
    _idx_data = None
    for _ip in _idx_paths:
        if os.path.isfile(_ip):
            try:
                with open(_ip, encoding="utf-8") as _fh:
                    _idx_data = json.load(_fh)
                break
            except Exception:
                pass
    if _idx_data and states:
        # Build set of available entity prefixes (domain + device_class)
        _available = set()
        for s in states:
            eid = s.get("entity_id", "")
            domain = eid.split(".")[0]
            _available.add(domain)
            dc = s.get("attributes", {}).get("device_class", "")
            if dc:
                _available.add(f"{domain}.{dc}")
        # Match against index
        for m in _idx_data.get("matches", []):
            reqs = m.get("requires", [])
            if reqs and all(r in _available for r in reqs):
                pattern_recs.append({
                    "pattern": m.get("pattern", ""),
                    "level": m.get("level", ""),
                    "provides": m.get("provides", ""),
                    "priority": m.get("priority", 9),
                })
        # Sort: priority 0 first (safety), then by specificity (more requires = better match)
        pattern_recs.sort(key=lambda x: (x["priority"], -len(x.get("pattern", ""))))
    ctx["pattern_recommendations"] = pattern_recs[:15]  # Top 15, nicht alle

    # 6. Automations list
    automations = []
    if states:
        for s in states:
            eid = s.get("entity_id", "")
            if eid.startswith("automation."):
                automations.append({
                    "entity_id": eid,
                    "alias": s.get("attributes", {}).get("friendly_name", ""),
                    "state": s.get("state", "?"),
                })
    ctx["automations"] = automations
    ctx["automation_count"] = len(automations)

    # 7. LIA version + System name
    ver = _read_file(STATE_DIR / "installed_version")
    ctx["lia_version"] = ver.strip() if ver else "?"

    # SYSTEM_NAME from lily-notify.conf (setup sets this)
    notify_conf = _read_file(STATE_DIR / "lily-notify.conf")
    if notify_conf:
        for line in notify_conf.splitlines():
            if line.startswith("SYSTEM_NAME="):
                ctx["system_name"] = line.split("=", 1)[1].strip()
                break
    if "system_name" not in ctx:
        ctx["system_name"] = ""

    # 8. HA version from snapshot (chronicler writes system.ha_core)
    if ctx.get("snapshot") and isinstance(ctx["snapshot"], dict):
        snap = ctx["snapshot"]
        sys_block = snap.get("system", {})
        ctx["ha_version"] = (
            sys_block.get("ha_core")
            or snap.get("ha_version")
            or snap.get("core_version")
            or "?"
        )
        ctx["supervisor_version"] = sys_block.get("supervisor", "?")
        ctx["hostname"] = sys_block.get("hostname", "?")
    else:
        ctx["ha_version"] = "?"

    # 9. Previous session state (active-session.json)
    session_raw = _read_file(STATE_DIR / "active-session.json")
    if session_raw:
        try:
            ctx["previous_session"] = json.loads(session_raw)
        except json.JSONDecodeError:
            ctx["previous_session"] = None
    else:
        ctx["previous_session"] = None

    return ctx

def format_human(ctx):
    lines = []
    sname = ctx.get("system_name", "")
    hostname = ctx.get("hostname", "")
    label = sname or hostname or ""
    prefix = f"{label} — " if label else ""
    lines.append(f"System: {prefix}lily-agent v{ctx.get('lia_version', '?')} · HA {ctx.get('ha_version', '?')}")
    if ctx.get("_api_degraded"):
        lines.append("⚠️  SUPERVISOR_TOKEN fehlt — API-Daten nicht verfuegbar (Entity-/FSM-Zahlen unvollstaendig)")
    _et = ctx.get('entity_total')
    _et_label = 'unknown' if _et is None else _et
    lines.append(f"Entities: {_et_label} · Automationen: {ctx.get('automation_count', 0)} · FSMs: {len(ctx.get('fsms', []))}")

    areas = ctx.get("areas", [])
    if areas:
        lines.append(f"Areas: {', '.join(areas[:10])}")

    # Top domains
    counts = ctx.get("entity_counts", {})
    if counts:
        top = sorted(counts.items(), key=lambda x: -x[1])[:8]
        lines.append("Domains: " + ", ".join(f"{d}:{n}" for d, n in top))

    # FSM status
    fsms = ctx.get("fsms", [])
    if fsms:
        lines.append("")
        lines.append("FSM Status:")
        for f in fsms:
            timers = ""
            for tid, tv in f.get("timers", {}).items():
                if tv["state"] == "active":
                    tname = tid.split(".")[-1]
                    timers = f" | {tname}: {tv['remaining']}"
            lines.append(f"  {f['room']:20s} {f['state']:12s}{timers}")

    # Pattern recommendations
    patterns = ctx.get("pattern_recommendations", [])
    if patterns:
        lines.append("")
        lines.append("Empfohlene Muster (Pattern-First!):")
        prio_labels = {0: "PFLICHT", 1: "", 2: "alternativ", 3: "spezial", 4: "ergaenzend"}
        for p_item in patterns:
            p = p_item.get("priority", 9)
            tag = f" [{prio_labels.get(p, '')}]" if prio_labels.get(p) else ""
            lines.append(f"  {p_item['level']:3s} {p_item['provides']}{tag}")
            lines.append(f"      -> {p_item['pattern']}")

    # system-info
    info = ctx.get("system_info")
    if info:
        lines.append("")
        lines.append("system-info.md: vorhanden")
    else:
        lines.append("")
        lines.append("system-info.md: nicht vorhanden")

    # Letzte Session — Activity Log Zusammenfassung
    last_sess = ctx.get("last_session")
    if last_sess and len(last_sess) > 1:
        lines.append("")
        lines.append("Letzte Session:")
        for entry in last_sess[-10:]:
            cmd = entry.get("cmd", "?")
            args = entry.get("args", "")
            rc = entry.get("rc", 0)
            ts = entry.get("ts", "")[:16].replace("T", " ")
            rc_icon = "✅" if rc == 0 else "⚠️" if rc == 2 else "❌"
            label = args if args else cmd
            lines.append(f"  {ts} {rc_icon} {label}")

    # Previous session
    prev = ctx.get("previous_session")
    if prev and prev.get("status") == "open":
        lines.append("")
        lines.append("⚡ Offene Session gefunden:")
        if prev.get("last_learn"):
            lines.append(f"  Letztes Wissen: {prev['last_learn']}")
        if prev.get("updated"):
            lines.append(f"  Zuletzt aktiv: {prev['updated']}")
        lines.append("  → Fortsetzen oder neue Aufgabe?")

    # Next step
    lines.append("")
    fsms = ctx.get("fsms", [])
    if fsms:
        lines.append("→ Naechster Schritt: lia fsm gather <raum> (FSM-Review) oder Aufgabe nennen")
    else:
        lines.append("→ Naechster Schritt: Aufgabe nennen")

    return "\n".join(lines)

def _write_session(ctx):
    """Update active-session.json — only when explicitly requested (--session)."""
    from datetime import datetime
    session_path = STATE_DIR / "active-session.json"
    try:
        if session_path.exists():
            session = json.loads(session_path.read_text())
        else:
            session = {}
        session["last_action"] = "context"
        from datetime import timezone
        session["updated"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
        # F-010: Check closed BEFORE overwriting status
        was_closed = session.get("status") == "closed"
        session["status"] = "open"
        if "started" not in session or was_closed:
            session["started"] = session["updated"]
        tmp = str(session_path) + ".tmp"
        with open(tmp, "w") as f:
            json.dump(session, f, indent=2)
        os.replace(tmp, str(session_path))
    except Exception as e:
        print(f"WARN: Session-Write fehlgeschlagen: {e}", file=sys.stderr)

def main():
    json_mode = "--json" in sys.argv
    session_mode = "--session" in sys.argv
    ctx = collect()

    # Session bookkeeping only when explicitly requested
    if session_mode:
        _write_session(ctx)

    if json_mode:
        # Remove large snapshot from JSON to keep it manageable
        out = dict(ctx)
        if "snapshot" in out and out["snapshot"]:
            out["snapshot"] = "(vorhanden, Details via cat system-snapshot.json)"
        print(json.dumps(out, indent=2, ensure_ascii=False, default=str))
    else:
        print(format_human(ctx))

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
