#!/usr/bin/env python3
"""lia_onboarding.py — LIA Onboarding"""
from __future__ import annotations
import json, os, sys, urllib.request
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Optional

STATE_DIR = Path(os.environ.get("LIA_STATE_DIR", "/config/.lily-agent"))
TOKEN = os.environ.get("SUPERVISOR_TOKEN", "")
API = "http://supervisor/core/api"
ONBOARDING_MARKER = STATE_DIR / ".onboarding_done"
FIRST_RUN_PENDING = STATE_DIR / "first_run.pending"

def _api_get(path: str) -> Optional[dict | list]:
    if not TOKEN: return None
    req = urllib.request.Request(f"{API}{path}", headers={"Authorization": f"Bearer {TOKEN}"})
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            return json.loads(r.read().decode())
    except Exception:
        return None

@dataclass
class SystemProfile:
    integrations: list[str] = field(default_factory=list)
    device_count: int = 0
    entity_count: int = 0
    areas: list[str] = field(default_factory=list)
    has_pv: bool = False; has_wallbox: bool = False; has_ccu: bool = False
    has_hue: bool = False; has_zwave: bool = False; has_zigbee: bool = False
    has_esphome: bool = False; has_shelly: bool = False; has_mqtt: bool = False
    unassigned_devices: int = 0

@dataclass
class RoomGap:
    room: str = ""
    has_light: bool = False; has_presence: bool = False
    has_climate: bool = False; has_cover: bool = False; has_energy: bool = False
    missing: list[str] = field(default_factory=list)
    suggestions: list[str] = field(default_factory=list)
    automation_ready: bool = False

PV = frozenset(["opendtu","fronius","sma","solaredge","deye","hoymiles","growatt","enphase_envoy"])
WALLBOX = frozenset(["evcc","keba","go_e_charger","openevse","ocpp"])
CCU = frozenset(["homematicip_local","homematic"])
HUE = frozenset(["hue"]); ZWAVE = frozenset(["zwave_js"])
ZIGBEE = frozenset(["zha","zigbee2mqtt"]); ESPHOME = frozenset(["esphome"])
SHELLY = frozenset(["shelly"]); MQTT = frozenset(["mqtt"])

SENSOR_RECS = {"presence": ["Aqara FP2 (mmWave, keine Totzeit)", "HmIP-SMI55 (PIR, ~180s)", "Apollo MSR-2 (ESPHome)"]}

def detect_integrations(cached_states: list | None = None) -> SystemProfile:
    p = SystemProfile()
    entries = _api_get("/config/config_entries/entry") or []
    domains = {e.get("domain","") for e in entries if isinstance(e, dict)}
    p.integrations = sorted(d for d in domains if d)
    p.has_pv = bool(domains & PV); p.has_wallbox = bool(domains & WALLBOX)
    p.has_ccu = bool(domains & CCU); p.has_hue = bool(domains & HUE)
    p.has_zwave = bool(domains & ZWAVE); p.has_zigbee = bool(domains & ZIGBEE)
    p.has_esphome = bool(domains & ESPHOME); p.has_shelly = bool(domains & SHELLY)
    p.has_mqtt = bool(domains & MQTT)
    states = cached_states if cached_states is not None else (_api_get("/states") or [])
    if isinstance(states, list): p.entity_count = len(states)
    try:
        import json as _j
        with open("/config/.storage/core.area_registry", encoding="utf-8") as _f:
            _areg = _j.load(_f)
        p.areas = [a.get("name", "") for a in _areg.get("data", {}).get("areas", []) if a.get("name")]
    except Exception:
        areas = [] if cached_states is not None else (_api_get("/config/area_registry/list") or [])
        p.areas = [a.get("name", "") for a in areas if isinstance(a, dict) and a.get("name")]
    return p

def _load_area_id_map() -> dict[str, str]:
    """Load area_id → area_name mapping from .storage registry. Returns {} on error."""
    try:
        import json as _j
        with open("/config/.storage/core.area_registry", encoding="utf-8") as _f:
            data = _j.load(_f)
        return {(a.get("area_id") or a.get("id", "")): a["name"]
                for a in data.get("data", {}).get("areas", [])
                if (a.get("area_id") or a.get("id")) and a.get("name")}
    except Exception:
        return {}


def _load_entity_area_map() -> dict[str, str]:
    """Load entity_id → area_id mapping from entity registry. Returns {} on error."""
    try:
        import json as _j
        with open("/config/.storage/core.entity_registry", encoding="utf-8") as _f:
            data = _j.load(_f)
        result = {}
        for e in data.get("data", {}).get("entities", []):
            eid = e.get("entity_id", "")
            aid = e.get("area_id") or ""
            if eid and aid:
                result[eid] = aid
        return result
    except Exception:
        return {}


def analyze_room_gaps(area_name: str, cached_states: list | None = None) -> RoomGap:
    gap = RoomGap(room=area_name)
    states = cached_states if cached_states is not None else (_api_get("/states") or [])
    if not isinstance(states, list): return gap

    # F-009: Load area_id→name + entity_id→area_id maps for accurate matching
    area_id_map = _load_area_id_map()           # area_id → name
    entity_area_map = _load_entity_area_map()   # entity_id → area_id

    # Find area_id(s) matching this area_name
    target_area_ids = {aid for aid, name in area_id_map.items()
                       if name.lower() == area_name.lower()}

    area_lower = area_name.lower().replace(" ", "_")
    area_lower_space = area_name.lower().replace("_", " ")

    for s in states:
        eid = s.get("entity_id", "")
        attrs = s.get("attributes", {})

        # Primary: entity registry area assignment (exact, no false positives)
        entity_area_id = entity_area_map.get(eid, "")
        registry_match = entity_area_id in target_area_ids if target_area_ids else False

        # Secondary: area_id attribute from state (some integrations set this)
        attr_area_id = str(attrs.get("area_id") or "").lower()
        attr_match = any(attr_area_id == aid.lower() for aid in target_area_ids) if target_area_ids else False
        if not attr_match:
            attr_match = area_lower in attr_area_id or area_lower_space in attr_area_id

        # Fallback: entity_id prefix (only if no registry data available)
        eid_domain_name = eid.split(".", 1)[-1] if "." in eid else ""
        prefix_match = (not target_area_ids and
                        (eid_domain_name.startswith(area_lower + "_") or
                         eid_domain_name == area_lower))

        if not (registry_match or attr_match or prefix_match):
            continue

        if eid.startswith("light."): gap.has_light = True
        elif eid.startswith(("binary_sensor.", "sensor.")):
            if attrs.get("device_class", "") in ("motion", "occupancy", "presence"):
                gap.has_presence = True
        elif eid.startswith("climate."): gap.has_climate = True
        elif eid.startswith("cover."): gap.has_cover = True
        elif eid.startswith("sensor.") and attrs.get("device_class", "") in ("power", "energy"):
            gap.has_energy = True

    if gap.has_light and not gap.has_presence:
        gap.missing.append("presence_sensor")
        gap.suggestions.extend(SENSOR_RECS["presence"])
    gap.automation_ready = gap.has_light
    return gap

def is_first_run() -> bool:
    # Primary sentinel: first_run.pending — set by install.sh, cleared after onboarding
    # Fallback: legacy .onboarding_done check (systems without first_run.pending)
    if FIRST_RUN_PENDING.exists():
        return True
    return not ONBOARDING_MARKER.exists()

# ── Gap Output — Was ist noch möglich? ───────────────────────────────────────


_MISSING_SENSOR_NEXT: dict[str, list[str]] = {
    "presence_sensor": [
        "Sensor kaufen/installieren, dann: 'Baue Bewegungslicht fuer <Raum>'",
        "Empfehlung: Aqara FP2 (mmWave, keine Totzeit) oder HmIP-SMI55 (PIR)",
        "Vorläufig ohne Sensor: L0 Zeitschalter bauen (lia scan --area <raum>)",
    ],
    "climate": [
        "Thermostat/TRV installieren, dann: CLAUDE_HEATING.md laden",
    ],
    "cover": [
        "Rollaktor installieren, dann: CLAUDE_SHADING.md laden",
    ],
}


def print_room_gaps(gap: RoomGap) -> None:
    """Rich output: what exists, what's missing, what's possible, next command."""
    print()
    print(f"  Raum: {gap.room}")
    print()

    # Current state
    print("  Installiert:")
    for label, val in [
        ("💡 Licht",     gap.has_light),
        ("👁  Präsenz",  gap.has_presence),
        ("🌡 Heizung",   gap.has_climate),
        ("🪟 Rollladen", gap.has_cover),
        ("⚡ Energie",   gap.has_energy),
    ]:
        print(f"    {'✅' if val else '❌'} {label}")

    # What's possible right now
    possible = []
    if gap.has_light and gap.has_presence:
        possible.append(("Bewegungslicht (L2+)", f"'Baue Bewegungslicht fuer {gap.room}'"))
    if gap.has_light and not gap.has_presence:
        possible.append(("Licht-Zeitschalter (L0)", f"'Baue Zeitschalter fuer {gap.room}'"))
    if gap.has_climate:
        possible.append(("Heizungs-Automation", f"CLAUDE_HEATING.md + 'Baue Heizung für {gap.room}'"))
    if gap.has_cover:
        possible.append(("Rollladen-Automation", f"CLAUDE_SHADING.md + 'Baue Rollladen für {gap.room}'"))
    if gap.has_energy:
        possible.append(("Energie-Monitoring", "CLAUDE_ENERGY.md + 'Zeig Energie-Status'"))

    if possible:
        print()
        print("  Jetzt möglich:")
        for label, cmd in possible:
            print(f"    → {label}")
            print(f"      {cmd}")

    # What's missing + next step
    if gap.missing:
        print()
        print("  Noch nicht möglich (fehlt):")
        for m in gap.missing:
            print(f"    ⬜ {m.replace('_', ' ').title()}")
            for hint in _MISSING_SENSOR_NEXT.get(m, []):
                print(f"       {hint}")

    # Sensor recommendations
    if gap.suggestions:
        print()
        print("  Sensor-Empfehlungen:")
        for s in gap.suggestions:
            print(f"    → {s}")

    print()
    if possible:
        label, cmd = possible[0]
        print(f"  Nächster Schritt: {cmd}")
    elif gap.missing:
        print(f"  Nächster Schritt: {gap.missing[0].replace('_', ' ')} installieren")
    print()



def main():
    import argparse
    p = argparse.ArgumentParser()
    p.add_argument("--scan", action="store_true")
    p.add_argument("--gaps", metavar="AREA"); p.add_argument("--first-run", action="store_true")
    p.add_argument("--json", action="store_true")
    args = p.parse_args()
    if args.first_run:
        r = is_first_run()
        print(json.dumps({"first_run": r}) if args.json else ("FIRST_RUN" if r else "KNOWN_SYSTEM"))
        return
    if args.gaps:
        gap = analyze_room_gaps(args.gaps)
        if args.json:
            print(json.dumps(asdict(gap), ensure_ascii=False, indent=2))
        else:
            print_room_gaps(gap)
        return
    if args.scan:
        result = guided_scan()
        if args.json:
            print(json.dumps(asdict(result), ensure_ascii=False, indent=2))
        else:
            print_guided_scan(result)
        return
    profile = detect_integrations()
    if args.json: print(json.dumps(asdict(profile), ensure_ascii=False, indent=2))
    else:
        print("\n── Erkannte Integrationen:")
        for flag, label in [(profile.has_ccu,"HomeMatic IP"),(profile.has_hue,"Philips Hue"),(profile.has_shelly,"Shelly"),(profile.has_esphome,"ESPHome"),(profile.has_zigbee,"Zigbee"),(profile.has_zwave,"Z-Wave"),(profile.has_mqtt,"MQTT"),(profile.has_pv,"PV-Anlage"),(profile.has_wallbox,"Wallbox")]:
            if flag: print(f"  ✅ {label}")
        print(f"\n  Entities: {profile.entity_count} | Areas: {len(profile.areas)}")


# ── Guided Scan ──────────────────────────────────────────────────────────────

@dataclass
class GuidedScanResult:
    profile: SystemProfile = field(default_factory=SystemProfile)
    room_gaps: list[RoomGap] = field(default_factory=list)
    automation_plan: list[dict] = field(default_factory=list)
    priority_rooms: list[str] = field(default_factory=list)


AUTOMATION_PRIORITY = [
    ("light+presence", "Licht-Automation (Bewegungsmelder)", lambda g: g.has_light and g.has_presence),
    ("light_only",     "Licht-Automation (Zeitschalter)",    lambda g: g.has_light and not g.has_presence),
    ("heating",        "Heizungs-Automation",                lambda g: g.has_climate),
    ("cover",          "Rollladen-Automation",               lambda g: g.has_cover),
    ("energy",         "Energie-Monitoring",                 lambda g: g.has_energy),
]


def guided_scan(max_rooms: int = 20) -> GuidedScanResult:
    """Full system scan for guided onboarding."""
    result = GuidedScanResult()
    # Fetch states once — passed to detect_integrations AND all room scans
    _cached = _api_get("/states") or []
    result.profile = detect_integrations(cached_states=_cached)
    for area in result.profile.areas[:max_rooms]:
        result.room_gaps.append(analyze_room_gaps(area, cached_states=_cached))
    for prio_key, label, condition in AUTOMATION_PRIORITY:
        rooms = [g.room for g in result.room_gaps if condition(g)]
        if rooms:
            result.automation_plan.append({"priority": prio_key, "label": label, "rooms": rooms, "count": len(rooms)})
    def _score(g: RoomGap) -> int:
        return sum([g.has_light, g.has_presence, g.has_climate, g.has_cover, g.has_energy]) * 10 - len(g.missing)
    result.priority_rooms = [g.room for g in sorted(result.room_gaps, key=_score, reverse=True)[:5]]
    return result


def print_guided_scan(result: GuidedScanResult) -> None:
    p = result.profile
    print("\n" + "=" * 60)
    print("  LIA — System-Inventar")
    print("=" * 60)
    print("\n-- Erkannte Integrationen:")
    flags = []
    if p.has_ccu:     flags.append("HomeMatic IP (CCU)")
    if p.has_hue:     flags.append("Philips Hue")
    if p.has_shelly:  flags.append("Shelly")
    if p.has_esphome: flags.append("ESPHome")
    if p.has_zigbee:  flags.append("Zigbee (ZHA/Z2M)")
    if p.has_zwave:   flags.append("Z-Wave")
    if p.has_mqtt:    flags.append("MQTT")
    if p.has_pv:      flags.append("PV-Anlage")
    if p.has_wallbox: flags.append("Wallbox (EVCC)")
    for f in flags: print(f"  OK {f}")
    if not flags: print("  -- Keine bekannten Integrationen erkannt")
    print(f"\n  Entities: {p.entity_count} | Raeume: {len(p.areas)}")
    if result.room_gaps:
        print("\n-- Raum-Capabilities:")
        for g in result.room_gaps:
            caps = ("L" if g.has_light else ".") + ("P" if g.has_presence else ".") + ("H" if g.has_climate else ".") + ("C" if g.has_cover else ".") + ("E" if g.has_energy else ".")
            miss = f"  fehlt: {', '.join(g.missing)}" if g.missing else ""
            print(f"  {g.room:<20} {caps}{miss}")
    if result.automation_plan:
        print("\n-- Empfohlene Reihenfolge:")
        for i, item in enumerate(result.automation_plan, 1):
            rs = ", ".join(item["rooms"][:3]) + (f" (+{len(item['rooms'])-3})" if len(item["rooms"]) > 3 else "")
            print(f"  {i}. {item['label']}: {rs}")
    print("\n" + "=" * 60)
    if result.priority_rooms: print(f"  Empfehlung: Mit '{result.priority_rooms[0]}' anfangen")
    print("  -> 'Baue Bewegungslicht fuer <Raum>' oder 'Baue Zeitschalter fuer <Raum>'")
    print("  -> lia kennen --gaps <Raum>  (Details je Raum)")
    print("=" * 60 + "\n")
    # Clear first-run sentinels after successful guided scan
    try:
        if FIRST_RUN_PENDING.exists():
            FIRST_RUN_PENDING.unlink()
        ONBOARDING_MARKER.touch()
    except OSError:
        pass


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
