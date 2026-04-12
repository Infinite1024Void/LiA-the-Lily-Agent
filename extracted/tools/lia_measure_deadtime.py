#!/usr/bin/env python3
"""lia_measure_deadtime.py — Automatische Totzeit-Bestimmung

Quellen (Priorität): system-info.md → HA State History → sensor_kb.json → Unknown
"""
from __future__ import annotations
import json, os, sys, urllib.request
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

STATE_DIR = Path(os.environ.get("LIA_STATE_DIR", "/config/.lily-agent"))
TOKEN = os.environ.get("SUPERVISOR_TOKEN", "")
API = "http://supervisor/core/api"
SYSTEM_INFO_MD = Path("/config/system-info.md")

_kb_candidates = [
    Path("/usr/local/bin/lily-agent.d/tools/data/sensor_kb.json"),
    STATE_DIR / "tools" / "data" / "sensor_kb.json",
]
SENSOR_KB_PATH = next((p for p in _kb_candidates if p.exists()), _kb_candidates[0])

def _api_get(path: str) -> Optional[dict | list]:
    if not TOKEN: return None
    req = urllib.request.Request(f"{API}{path}", headers={"Authorization": f"Bearer {TOKEN}"})
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            return json.loads(r.read().decode())
    except Exception:
        return None

@dataclass
class DeadTimeResult:
    value_s: int
    source: str        # system_info|history|datasheet|unknown
    confidence: float
    samples: int
    model: str = ""
    recommended_grace_s: int = 0
    def __post_init__(self):
        if not self.recommended_grace_s and self.value_s:
            self.recommended_grace_s = self.value_s + 60

def from_system_info(entity_id: str) -> Optional[DeadTimeResult]:
    """Scan system-info.md for documented dead times.

    Supports real format written by lia learn:
      - RR_Raum: HmIP-SMI PIR, Totzeit 240s, Decke
    Also supports legacy [[...]] block format for backwards compatibility.
    """
    if not SYSTEM_INFO_MD.exists(): return None
    content = SYSTEM_INFO_MD.read_text()
    eid_lower = entity_id.lower()

    # Format 1: real format — "- XX_Raum: Model, Totzeit Xs, ..."
    import re
    for line in content.splitlines():
        line_lower = line.lower()
        if "totzeit" not in line_lower: continue
        # F-008: extract room prefix from entity_id AFTER the domain dot
        # binary_sensor.01_flur_motion → local_name = "01_flur_motion" → prefix = "01_flur"
        room_match = False
        if "." in entity_id:
            local_name = entity_id.split(".", 1)[1]  # strip domain
        else:
            local_name = entity_id
        local_parts = local_name.split("_")
        if len(local_parts) >= 2:
            prefix = f"{local_parts[0]}_{local_parts[1]}".lower()
            if prefix in line_lower:
                room_match = True
        if entity_id.lower() in line_lower:
            room_match = True
        if not room_match: continue
        m = re.search(r"totzeit\s+(\d+)\s*s", line_lower)
        if m:
            return DeadTimeResult(value_s=int(m.group(1)), source="system_info",
                                  confidence=0.99, samples=1)

    # Format 2: legacy [[...]] block format
    for section in content.split("[["):
        if "entity_id" not in section: continue
        for line in section.splitlines():
            if "entity_id" in line and entity_id in line:
                for l2 in section.splitlines():
                    if "dead_time_s" in l2 and "=" in l2:
                        try:
                            val = int(l2.split("=")[1].strip().split("#")[0].strip())
                            return DeadTimeResult(value_s=val, source="system_info",
                                                  confidence=0.99, samples=1)
                        except (ValueError, IndexError):
                            pass
    return None

def from_history(entity_id: str, samples: int = 20) -> Optional[DeadTimeResult]:
    from urllib.parse import quote
    data = _api_get(f"/history/period?filter_entity_id={quote(entity_id, safe='')}&significant_changes_only=false")
    if not data or not isinstance(data, list) or not data[0]: return None
    intervals = []
    prev_off: Optional[float] = None
    for entry in data[0]:
        state = entry.get("state", "")
        ts_str = entry.get("last_changed", "")
        if not ts_str: continue
        try:
            ts = datetime.fromisoformat(ts_str.replace("Z", "+00:00")).timestamp()
        except Exception:
            continue
        if state in ("off", "False", "0"): prev_off = ts
        elif state in ("on", "True", "1") and prev_off is not None:
            interval = ts - prev_off
            if 10 < interval < 600: intervals.append(interval)
            prev_off = None
        if len(intervals) >= samples: break
    if not intervals: return None
    median = sorted(intervals)[len(intervals) // 2]
    return DeadTimeResult(value_s=int(median), source="history",
        confidence=0.85 if len(intervals) >= 5 else 0.6, samples=len(intervals))

def from_sensor_kb(entity_id: str) -> Optional[DeadTimeResult]:
    if not SENSOR_KB_PATH.exists(): return None
    try: kb = json.loads(SENSOR_KB_PATH.read_text())
    except json.JSONDecodeError: return None
    eid_lower = entity_id.lower()
    for sensor in kb.get("sensors", []):
        model = sensor.get("model", "").lower()
        aliases = [a.lower() for a in sensor.get("aliases", [])]
        if any(ident and ident in eid_lower for ident in [model] + aliases):
            dt = sensor.get("dead_time_s") or sensor.get("dead_time_seconds")
            if dt:
                return DeadTimeResult(value_s=int(dt), source="datasheet",
                    confidence=0.75, samples=1, model=sensor.get("model", ""))
    return None

def determine_dead_time(entity_id: str) -> DeadTimeResult:
    r = from_system_info(entity_id)
    if r: return r
    history = from_history(entity_id)
    kb = from_sensor_kb(entity_id)
    if history and history.confidence >= 0.8: return history
    if history and kb:
        diff = abs(history.value_s - kb.value_s)
        if diff <= 30: history.confidence = min(0.95, history.confidence + 0.1); return history
        return history if history.samples >= 5 else kb
    if kb: return kb
    if history: return history
    return DeadTimeResult(value_s=0, source="unknown", confidence=0.0, samples=0)

def main():
    import argparse
    p = argparse.ArgumentParser()
    p.add_argument("--entity", required=True)
    p.add_argument("--json", action="store_true")
    args = p.parse_args()
    result = determine_dead_time(args.entity)
    if args.json:
        import dataclasses
        print(json.dumps(dataclasses.asdict(result), indent=2)); return
    print(f"\nSensor: {args.entity}")
    if result.model: print(f"Modell:  {result.model}")
    if result.source == "unknown":
        print("Totzeit: Keine Daten — Live-Messung empfohlen")
    else:
        print(f"Totzeit: {result.value_s}s (Quelle: {result.source}, Konfidenz: {result.confidence:.0%}, {result.samples}x)")
        print(f"Grace:   {result.recommended_grace_s}s ({result.value_s}s + {result.recommended_grace_s - result.value_s}s Puffer)")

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
