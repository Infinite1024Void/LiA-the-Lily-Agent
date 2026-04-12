#!/usr/bin/env python3
"""lia_token.py — Token usage tracker for lily-agent

Reads /config/.lily-agent/token-usage.jsonl written by lia-statusline.sh.
Each line: cumulative session snapshot per Turn.

Usage:
  python3 lia_token.py              # letzte 7 Tage + Monatsprojektion
  python3 lia_token.py --today      # nur heute
  python3 lia_token.py --month      # aktueller Monat
  python3 lia_token.py --all        # gesamte Historie
  python3 lia_token.py --sessions   # pro Session
  python3 lia_token.py --json       # maschinenlesbar
"""

import json
import os
import sys
from collections import defaultdict
from datetime import datetime, timezone, timedelta
from pathlib import Path

TOKEN_LOG = Path(os.environ.get("LIA_STATE_DIR", "/config/.lily-agent")) / "token-usage.jsonl"

G = "\033[0;32m"; Y = "\033[1;33m"; C = "\033[0;36m"
BOLD = "\033[1m"; NC = "\033[0m"; R = "\033[0;31m"


def fmt_cost(usd: float) -> str:
    return f"${usd:.4f}" if usd < 0.01 else f"${usd:.3f}"


def load_log(since: datetime | None = None) -> list[dict]:
    """Load token-usage.jsonl, optionally filtered by date."""
    if not TOKEN_LOG.exists():
        return []
    entries = []
    try:
        with open(TOKEN_LOG, errors="replace") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    obj = json.loads(line)
                except json.JSONDecodeError:
                    continue
                ts_str = obj.get("ts", "")
                try:
                    ts = datetime.fromisoformat(ts_str)
                except Exception:
                    ts = None
                obj["_ts"] = ts
                if ts and since and ts < since:
                    continue
                entries.append(obj)
    except Exception:
        pass
    return sorted(entries, key=lambda x: x["_ts"] or datetime.min.replace(tzinfo=timezone.utc))


def per_session_cost(entries: list[dict]) -> dict[str, dict]:
    """Last entry per session = cumulative session cost."""
    sessions: dict[str, list] = defaultdict(list)
    for e in entries:
        sessions[e.get("session_id", "?")].append(e)
    result = {}
    for sid, ses in sessions.items():
        last = ses[-1]
        result[sid] = {
            "cost":    last.get("cost_usd", 0.0),
            "ts":      last.get("_ts"),
            "model":   last.get("model", ""),
            "turns":   len(ses),
            "ctx_pct": last.get("ctx_pct", 0),
        }
    return result


def total_cost(entries: list[dict]) -> dict:
    sc = per_session_cost(entries)
    return {
        "cost":     sum(s["cost"] for s in sc.values()),
        "sessions": len(sc),
        "turns":    sum(s["turns"] for s in sc.values()),
        "models":   sorted({s["model"].split("-20")[0] for s in sc.values() if s["model"]}),
    }


def group_by_day(entries: list[dict]) -> dict[str, list]:
    by_day: dict[str, list] = defaultdict(list)
    for e in entries:
        if e.get("_ts"):
            by_day[str(e["_ts"].date())].append(e)
    return dict(sorted(by_day.items()))


def main():
    args = sys.argv[1:]
    json_mode     = "--json"     in args
    show_today    = "--today"    in args
    show_month    = "--month"    in args
    show_all      = "--all"      in args
    show_sessions = "--sessions" in args

    now         = datetime.now(tz=timezone.utc)
    today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    week_start  = today_start - timedelta(days=7)

    since = week_start
    if show_today:   since = today_start
    elif show_month: since = month_start
    elif show_all:   since = None

    if not TOKEN_LOG.exists():
        msg = {"error": "token-usage.jsonl not found", "path": str(TOKEN_LOG),
               "hint": "statuslineCommand in settings.json setzen, dann eine Session starten"}
        if json_mode:
            print(json.dumps(msg))
        else:
            print(f"\n  Keine Token-Daten: {TOKEN_LOG}")
            print(f"  Voraussetzung: statuslineCommand in settings.json")
            print(f"  Dann eine LIA-Session starten — Tracking laeuft automatisch.")
        sys.exit(1)

    entries = load_log(since=since)
    if not entries:
        if json_mode:
            print(json.dumps({"entries": 0, "cost": 0.0}))
        else:
            print(f"\n  Keine Daten fuer gewaehlten Zeitraum.")
        sys.exit(0)

    if json_mode:
        sc = per_session_cost(entries)
        print(json.dumps({
            "since":    since.isoformat() if since else "all",
            "total":    total_cost(entries),
            "by_day":   {d: total_cost(de) for d, de in group_by_day(entries).items()},
            "sessions": {
                sid: {**data, "ts": data["ts"].isoformat() if data["ts"] else None}
                for sid, data in sc.items()
            },
        }, indent=2, default=str))
        return

    # ── Text Output ──────────────────────────────────────────────────────────
    print(f"\n  {BOLD}{C}lia token — Token & Cost Tracker{NC}")
    print(f"  Log: {TOKEN_LOG}")

    by_day = group_by_day(entries)
    if len(by_day) > 1 and not show_today:
        print(f"\n  {BOLD}Nach Tag:{NC}")
        print(f"  {'Datum':<12} {'Sessions':>9} {'Turns':>6} {'Kosten':>9}")
        print(f"  {'-'*40}")
        for date, day_entries in by_day.items():
            agg = total_cost(day_entries)
            print(f"  {date:<12} {agg['sessions']:>9} {agg['turns']:>6} "
                  f"{G}{fmt_cost(agg['cost']):>9}{NC}")

    if show_sessions:
        sc = per_session_cost(entries)
        print(f"\n  {BOLD}Nach Session ({len(sc)}):{NC}")
        for sid, data in sorted(sc.items(),
                                key=lambda x: x[1]["ts"] or datetime.min.replace(tzinfo=timezone.utc),
                                reverse=True)[:15]:
            ts_str = data["ts"].strftime("%Y-%m-%d %H:%M") if data["ts"] else "?"
            model  = (data["model"].split("-20")[0])[:20]
            cc = R if data["ctx_pct"] >= 80 else Y if data["ctx_pct"] >= 60 else G
            print(f"    {sid[:12]}  {ts_str}  {model:<20}  "
                  f"turns:{data['turns']:>3}  {cc}{data['ctx_pct']:>3}%{NC}  "
                  f"{G}{fmt_cost(data['cost'])}{NC}")

    agg = total_cost(entries)
    label = ("Heute" if show_today else "Dieser Monat" if show_month
             else "Letzte 7 Tage" if not show_all else "Gesamt")
    print(f"\n  {BOLD}Gesamt ({label}):{NC}")
    print(f"    Sessions:  {agg['sessions']}")
    print(f"    Turns:     {agg['turns']}")
    if agg["models"]:
        print(f"    Models:    {', '.join(agg['models'])}")
    print(f"    {G}Kosten:    {fmt_cost(agg['cost'])}{NC}")

    if not show_today and not show_all:
        m_agg = total_cost(load_log(since=month_start))
        if m_agg["cost"] > 0:
            proj = (m_agg["cost"] / now.day) * 30
            print(f"\n  {Y}Hochrechnung 30 Tage: {fmt_cost(proj)}/Monat{NC}")
            print(f"  (Basis: {fmt_cost(m_agg['cost'])} ueber {now.day} Tage)")

    if agg["sessions"] > 0 and agg["cost"] > 0:
        cps = agg["cost"] / agg["sessions"]
        print(f"\n  {BOLD}lily-agency API-Kostenprognose:{NC}")
        print(f"  Kosten/Session (real):   {fmt_cost(cps)}")
        for n, lbl in [(20, "Light  (20 Sessions)"),
                       (60, "Normal (60 Sessions)"),
                       (150, "Heavy  (150 Sessions)")]:
            print(f"  {lbl:<24} {G}{fmt_cost(cps * n)}/Monat{NC}")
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
