#!/usr/bin/env python3
"""lia_memory.py — LIA Memory System"""
from __future__ import annotations
import argparse, json, os, sys, uuid
from dataclasses import asdict, dataclass, field
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Optional

STATE_DIR = Path(os.environ.get("LIA_STATE_DIR", "/config/.lily-agent"))

def _read_version() -> str:
    """Read VERSION from install location or fallback."""
    for p in [
        Path("/usr/local/bin/lily-agent.d/VERSION"),
        STATE_DIR / "VERSION",
        Path(__file__).parent.parent / "VERSION",
    ]:
        if p.exists():
            v = p.read_text().strip()
            if v:
                # Bucket: version series → 0.x.y
                parts = v.rsplit(".", 1)
                return parts[0] + ".x" if len(parts) == 2 else v
    return "unknown"

_VERSION_BUCKET = _read_version()
MEMORY_DIR = STATE_DIR / "memory"
LEARNINGS_FILE = MEMORY_DIR / "learnings.jsonl"
CONFIDENCE_FILE = MEMORY_DIR / "confidence.json"
SYNC_DIR = MEMORY_DIR / "sync"
EXPORT_DIR = MEMORY_DIR / "export"

LEARNING_TYPES = frozenset(["hardware", "fsm", "automation", "decision", "anti_pattern", "platform"])

@dataclass
class Learning:
    id: str = field(default_factory=lambda: str(uuid.uuid4())[:8])
    date: str = field(default_factory=lambda: str(date.today()))
    version_bucket: str = field(default_factory=lambda: _VERSION_BUCKET)
    type: str = "hardware"
    domain: str = ""
    pattern_id: str = ""
    trigger: str = "explicit_teach"
    context: dict = field(default_factory=dict)
    learning: str = ""
    fix: str = ""
    confidence: float = 0.7
    confirmed_count: int = 1

def _ensure_dirs() -> None:
    for d in [MEMORY_DIR, SYNC_DIR, EXPORT_DIR]:
        d.mkdir(parents=True, exist_ok=True)
    if not CONFIDENCE_FILE.exists():
        CONFIDENCE_FILE.write_text("{}\n")
    if not LEARNINGS_FILE.exists():
        LEARNINGS_FILE.write_text("")

def _load_confidence() -> dict:
    try:
        return json.loads(CONFIDENCE_FILE.read_text()) if CONFIDENCE_FILE.exists() else {}
    except json.JSONDecodeError:
        return {}

def _save_confidence(conf: dict) -> None:
    CONFIDENCE_FILE.write_text(json.dumps(conf, indent=2, ensure_ascii=False))

def append_learning(learning: Learning) -> int:
    _ensure_dirs()
    line_num = 0
    if LEARNINGS_FILE.exists():
        content = LEARNINGS_FILE.read_text().strip()
        line_num = len(content.splitlines()) if content else 0
    with LEARNINGS_FILE.open("a", encoding="utf-8") as f:
        f.write(json.dumps(asdict(learning), ensure_ascii=False) + "\n")
    conf = _load_confidence()
    conf[learning.pattern_id] = {
        "confidence": learning.confidence,
        "confirmed_count": learning.confirmed_count,
        "last_seen": learning.date,
    }
    _save_confidence(conf)
    return line_num

def search_learnings(query: str) -> list[dict]:
    _ensure_dirs()
    if not LEARNINGS_FILE.exists():
        return []
    results = []
    q = query.lower()
    for line in LEARNINGS_FILE.read_text().splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            rec = json.loads(line)
        except json.JSONDecodeError:
            continue
        if any(q in str(v).lower() for v in [
            rec.get("pattern_id", ""), rec.get("learning", ""),
            rec.get("fix", ""), rec.get("domain", ""),
            str(rec.get("context", {}))
        ]):
            results.append(rec)
    return results

def update_confidence(pattern_id: str, confirmed: bool = True,
                      imported_count: Optional[int] = None) -> None:
    conf = _load_confidence()
    entry = conf.get(pattern_id, {"confidence": 0.5, "confirmed_count": 0})
    if imported_count is not None:
        local_count = entry.get("confirmed_count", 0)
        if imported_count > local_count:
            entry["confirmed_count"] = imported_count
            entry["confidence"] = min(0.99,
                entry.get("confidence", 0.5) + (imported_count - local_count) * 0.02)
    elif confirmed:
        entry["confirmed_count"] = entry.get("confirmed_count", 0) + 1
        entry["confidence"] = min(0.99, entry.get("confidence", 0.5) + 0.05)
    else:
        entry["confidence"] = max(0.1, entry.get("confidence", 0.5) - 0.1)
    entry["last_seen"] = str(date.today())
    conf[pattern_id] = entry
    _save_confidence(conf)

def export_sync(system_name: str, anonymize: bool = False) -> Path:
    _ensure_dirs()
    ts = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    suffix = "community" if anonymize else system_name.replace(" ", "-").replace("/", "-")
    out_file = EXPORT_DIR / f"lia-sync-{suffix}-{ts}.jsonl"
    if not LEARNINGS_FILE.exists():
        out_file.write_text("")
        return out_file
    lines_out = []
    for line in LEARNINGS_FILE.read_text().splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            rec = json.loads(line)
        except json.JSONDecodeError:
            continue
        if anonymize:
            rec.pop("id", None)
            d = rec.get("date", "")
            if len(d) >= 7:
                year, month = d[:4], int(d[5:7])
                rec["date"] = f"{year}-Q{(month-1)//3+1}"
            if rec.get("type") == "decision":
                continue
        lines_out.append(json.dumps(rec, ensure_ascii=False))
    out_file.write_text("\n".join(lines_out) + "\n" if lines_out else "")
    (SYNC_DIR / "last_push.txt").write_text(datetime.now(timezone.utc).isoformat())
    return out_file

def import_learnings(path: Path) -> int:
    _ensure_dirs()
    if not path.exists():
        return 0
    # Path safety: only allow reads from /config, /tmp, MEMORY_DIR (F-105: proper containment)
    try:
        resolved = path.resolve()
        allowed = [Path("/config"), MEMORY_DIR]
        if not any(resolved == a or resolved.is_relative_to(a) for a in allowed):
            print(f"Import verweigert: Pfad ausserhalb erlaubter Verzeichnisse: {resolved}")
            return 0
    except Exception:
        print(f"Import verweigert: Pfad nicht auflösbar: {path}")
        return 0
    existing: dict[str, dict] = {}
    if LEARNINGS_FILE.exists():
        for line in LEARNINGS_FILE.read_text().splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                rec = json.loads(line)
                pid = rec.get("pattern_id", "")
                rid = rec.get("id", "")
                if pid: existing[pid] = rec
                if rid: existing[rid] = rec
            except json.JSONDecodeError:
                continue
    new_count = 0
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            rec = json.loads(line)
        except json.JSONDecodeError:
            continue
        # M-22: validate field lengths
        _MAX_FIELD = 500
        _type = rec.get("type", "")
        _learning = rec.get("learning", "")
        _fix = rec.get("fix", "")
        if len(_type) > _MAX_FIELD or len(_learning) > _MAX_FIELD or len(_fix) > _MAX_FIELD:
            print(f"[WARN] Import: Eintrag uebersprungen (Feld > {_MAX_FIELD} Zeichen): "
                  f"type={len(_type)} learning={len(_learning)} fix={len(_fix)}", file=sys.stderr)
            continue
        pid = rec.get("pattern_id", "")
        rid = rec.get("id", "")
        if pid in existing or (rid and rid in existing):
            if pid in existing:
                update_confidence(pid, imported_count=rec.get("confirmed_count", 0))
            continue
        # Use append_learning() so index.json + confidence.json stay in sync (F-004)
        learning = Learning(
            id=rec.get("id", str(uuid.uuid4())[:8]),
            date=rec.get("date", str(date.today())),
            version_bucket=rec.get("version_bucket", _VERSION_BUCKET),
            type=rec.get("type", "hardware"),
            domain=rec.get("domain", ""),
            pattern_id=pid,
            trigger="imported",
            context=rec.get("context", {}),
            learning=rec.get("learning", ""),
            fix=rec.get("fix", ""),
            confidence=min(float(rec.get("confidence", 0.7)) * 0.8, 0.8),
            confirmed_count=rec.get("confirmed_count", 1),
        )
        append_learning(learning)
        existing[pid] = rec
        new_count += 1
    (SYNC_DIR / "last_pull.txt").write_text(datetime.now(timezone.utc).isoformat())
    return new_count

def get_status() -> dict:
    _ensure_dirs()
    count = 0
    if LEARNINGS_FILE.exists():
        count = sum(1 for ln in LEARNINGS_FILE.read_text().splitlines() if ln.strip())
    last_push = (SYNC_DIR / "last_push.txt").read_text().strip() \
        if (SYNC_DIR / "last_push.txt").exists() else ""
    last_pull = (SYNC_DIR / "last_pull.txt").read_text().strip() \
        if (SYNC_DIR / "last_pull.txt").exists() else ""
    return {"learnings_count": count, "last_push": last_push,
            "last_pull": last_pull, "memory_dir": str(MEMORY_DIR)}

def _cmd_learn(args):
    if args.type not in LEARNING_TYPES:
        print(f"Unbekannter Typ: {args.type}. Erlaubt: {', '.join(sorted(LEARNING_TYPES))}"); sys.exit(1)
    ctx = {}
    if args.sensor_type: ctx["sensor_type"] = args.sensor_type
    if args.ha_version: ctx["ha_version_bucket"] = args.ha_version
    l = Learning(type=args.type, domain=args.domain or "",
        pattern_id=args.pattern or args.learning[:40].replace(" ", "_").lower(),
        trigger="explicit_teach", context=ctx, learning=args.learning, fix=args.fix or "")
    line = append_learning(l)
    print(f"✅ Learning gespeichert (Zeile {line}): {l.pattern_id}")

def _cmd_search(args):
    results = search_learnings(args.query)
    if not results:
        print(f"Keine Learnings für '{args.query}' gefunden."); return
    conf_all = _load_confidence()
    print(f"{len(results)} Ergebnis(se):\n")
    for r in results:
        pid = r.get("pattern_id", "?")
        entry = conf_all.get(pid, {})
        try: c = float(entry.get("confidence", r.get("confidence", 0.0)))
        except (ValueError, TypeError): c = 0.0
        n = entry.get("confirmed_count", r.get("confirmed_count", 1))
        print(f"  [{r.get('type','?')}] {pid} (confidence: {c:.0%}, {n}x)")
        print(f"    → {r.get('learning','')}")
        if r.get("fix"): print(f"    Fix: {r.get('fix','')}")
        print()

def _cmd_export(args):
    sname = os.environ.get("SYSTEM_NAME", "unknown-system")
    out = export_sync(sname, anonymize=args.community)
    lines = sum(1 for ln in out.read_text().splitlines() if ln.strip()) if out.exists() else 0
    print(f"✅ Export: {out}\n   {lines} Learnings")
    if args.community: print("   🌐 Community-Format: anonymisiert")

def _cmd_import(args):
    n = import_learnings(Path(args.file))
    print(f"✅ {n} neue Learnings importiert")

def _cmd_status(_args):
    s = get_status()
    print(f"Memory: {s['memory_dir']}\nLearnings: {s['learnings_count']}\nLetzter Push: {s['last_push'] or 'nie'}\nLetzter Pull: {s['last_pull'] or 'nie'}")

def _cmd_delete(_args):
    print("⚠️  Alle Learnings löschen? Nicht rückgängig machbar.")
    if input("Bestätigen mit 'ja löschen': ").strip() != "ja löschen":
        print("Abgebrochen."); sys.exit(0)
    for f in [LEARNINGS_FILE, CONFIDENCE_FILE]:
        if f.exists(): f.unlink()
    print("✅ Alle Learnings gelöscht.")

def main():
    p = argparse.ArgumentParser()
    sub = p.add_subparsers(dest="cmd", required=True)
    pl = sub.add_parser("learn"); pl.add_argument("--type", required=True)
    pl.add_argument("--domain", default=""); pl.add_argument("--pattern", default="")
    pl.add_argument("--learning", required=True); pl.add_argument("--fix", default="")
    pl.add_argument("--sensor-type", default=""); pl.add_argument("--ha-version", default="")
    ps = sub.add_parser("search"); ps.add_argument("query")
    pe = sub.add_parser("export")
    pe.add_argument("--community", action="store_true")
    pi = sub.add_parser("import"); pi.add_argument("file")
    sub.add_parser("status"); sub.add_parser("delete")
    args = p.parse_args()
    {"learn": _cmd_learn, "search": _cmd_search, "export": _cmd_export,
     "import": _cmd_import, "status": _cmd_status, "delete": _cmd_delete}[args.cmd](args)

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
