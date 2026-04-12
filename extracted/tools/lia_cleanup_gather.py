#!/usr/bin/env python3
"""lia-cleanup-gather.py — Fat cleanup context collector for lily-agent

Collects scan + registry + db + yaml in ONE call.
Eliminates 3 sequential cleanup calls → 1 call.

Usage:
  python3 lia-cleanup-gather.py          # human summary
  python3 lia-cleanup-gather.py --json   # full JSON
"""

import json, os, sys, glob
from pathlib import Path

TOKEN = os.environ.get("SUPERVISOR_TOKEN", "")
STATE_DIR = Path(os.environ.get("LIA_STATE_DIR", "/config/.lily-agent"))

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

def collect():
    result = {}

    # 1. Entity Registry — orphan candidates
    reg_raw = _read("/config/.storage/core.entity_registry")
    if reg_raw:
        try:
            data = json.loads(reg_raw)
            entities = data.get("data", {}).get("entities", [])
            disabled = [e for e in entities if e.get("disabled_by")]
            orphan_candidates = [e for e in entities
                                 if e.get("disabled_by") == "integration"
                                 or (e.get("platform", "") == "" and not e.get("config_entry_id"))]
            result["registry"] = {
                "total": len(entities),
                "disabled": len(disabled),
                "orphan_candidates": len(orphan_candidates),
            }
        except Exception:
            result["registry"] = {"error": "parse failed"}
    else:
        result["registry"] = {"error": "not readable"}

    # 2. YAML files — existence + age
    yaml_files = {}
    for pattern in ["/config/*.yaml",
                    "/config/packages/**/*.yaml",
                    "/config/automations/**/*.yaml"]:
        for f in sorted(glob.glob(pattern, recursive=True)):
            p = Path(f)
            try:
                stat = p.stat()
                yaml_files[str(f)] = {
                    "size": stat.st_size,
                    "modified": int(stat.st_mtime),
                }
            except Exception:
                yaml_files[str(f)] = {"error": "stat failed"}
    result["yaml_files"] = yaml_files
    result["yaml_count"] = len(yaml_files)

    # 3. Recorder DB
    db_path = Path("/config/home-assistant_v2.db")
    if db_path.exists():
        try:
            stat = db_path.stat()
            result["recorder_db"] = {
                "size_mb": round(stat.st_size / (1024 * 1024), 1),
                "modified": int(stat.st_mtime),
            }
        except Exception:
            result["recorder_db"] = {"error": "stat failed"}
    else:
        result["recorder_db"] = {"exists": False}

    # 4. Automations count + disabled
    states = _api("states") or []
    automations = [s for s in states if s.get("entity_id", "").startswith("automation.")]
    disabled_auto = [a for a in automations if a.get("state") == "off"]
    result["automations"] = {
        "total": len(automations),
        "disabled": len(disabled_auto),
        "disabled_list": [a["entity_id"] for a in disabled_auto],
    }

    # 5. Custom components
    cc_path = Path("/config/custom_components")
    if cc_path.exists():
        components = [d.name for d in cc_path.iterdir() if d.is_dir()]
        result["custom_components"] = components
    else:
        result["custom_components"] = []

    # 6. Trash sessions
    trash_path = STATE_DIR / "cleanup-trash"
    if trash_path.exists():
        sessions = [d.name for d in trash_path.iterdir() if d.is_dir()]
        result["trash_sessions"] = len(sessions)
    else:
        result["trash_sessions"] = 0

    # 7. Pre-change backups
    backup_path = Path("/config/.lily-agent/pre-change")
    if backup_path.exists():
        backups = list(backup_path.glob("*"))
        result["pre_change_backups"] = len(backups)
    else:
        result["pre_change_backups"] = 0

    return result

def format_human(ctx):
    lines = []
    lines.append("  Cleanup Gather")
    lines.append("")

    # Registry
    reg = ctx.get("registry", {})
    if "error" not in reg:
        lines.append(f"  Entity-Registry: {reg.get('total', '?')} Entities, {reg.get('disabled', 0)} disabled, {reg.get('orphan_candidates', 0)} Orphan-Kandidaten")
    else:
        lines.append(f"  Entity-Registry: {reg.get('error')}")

    # YAML
    lines.append(f"  YAML-Dateien: {ctx.get('yaml_count', 0)}")

    # DB
    db = ctx.get("recorder_db", {})
    if "size_mb" in db:
        lines.append(f"  Recorder-DB: {db['size_mb']} MB")
    elif db.get("exists") is False:
        lines.append("  Recorder-DB: nicht gefunden")

    # Automations
    auto = ctx.get("automations", {})
    lines.append(f"  Automationen: {auto.get('total', '?')} ({auto.get('disabled', 0)} deaktiviert)")
    if auto.get("disabled_list"):
        for a in auto["disabled_list"][:5]:
            lines.append(f"    ⚠️  {a}")
        if len(auto.get("disabled_list", [])) > 5:
            lines.append(f"    ... und {len(auto['disabled_list']) - 5} weitere")

    # Custom components
    cc = ctx.get("custom_components", [])
    if cc:
        lines.append(f"  Custom Components: {', '.join(cc)}")

    # Trash + Backups
    lines.append(f"  Trash-Sessions: {ctx.get('trash_sessions', 0)} | Pre-Change-Backups: {ctx.get('pre_change_backups', 0)}")

    # Next step (F-007: apply nur empfehlen wenn Kandidaten vorhanden)
    lines.append("")
    if reg.get("orphan_candidates", 0) > 0 or auto.get("disabled", 0) > 0:
        log_dir = Path("/config/logs/lily-agent")
        candidates_exist = any(
            log_dir.glob("cleanup_candidates*.jsonl")
        ) if log_dir.is_dir() else False
        if candidates_exist:
            lines.append("  → Naechster Schritt: lia cleanup apply (Kandidaten vorhanden)")
        else:
            lines.append("  → Naechster Schritt: lia cleanup all oder lia cleanup scan (noch keine Kandidaten)")
    else:
        lines.append("  → System sieht sauber aus.")

    return "\n".join(lines)

def main():
    json_mode = "--json" in sys.argv
    ctx = collect()

    if json_mode:
        print(json.dumps(ctx, indent=2, ensure_ascii=False, default=str))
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
