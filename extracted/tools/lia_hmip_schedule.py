#!/usr/bin/env python3
"""lia-hmip-schedule.py — HmIP Schedule/Profile Editor for lily-agent

Read, export, diff, copy and apply HmIP heating schedules via homematicip_local.
Source of Truth: CCU / homematicip_local — LiA reads and orchestrates, never bypasses.

Usage:
  python3 lia_hmip_schedule.py show <entity_id>
  python3 lia_hmip_schedule.py export <entity_id> [--profile P1] [--file out.yaml]
  python3 lia_hmip_schedule.py set-profile <entity_id> <P1|P2|P3|P4|P5|P6>
  python3 lia_hmip_schedule.py apply <entity_id> --file schedule.yaml [--profile P1] [--dry-run]
  python3 lia_hmip_schedule.py copy <source_entity> <target_entity> [--profile P1] [--dry-run]
  python3 lia_hmip_schedule.py diff <entity1> <entity2>
  python3 lia_hmip_schedule.py audit [--json]

Exit 0 = OK. Exit 1 = Error. Exit 2 = Usage.
"""

import json
import os
import sys
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

# ── API ───────────────────────────────────────────────────────────────────────

TOKEN = os.environ.get("SUPERVISOR_TOKEN", "")
API_BASE = "http://supervisor/core/api"
DAYS_ORDER = ("MONDAY", "TUESDAY", "WEDNESDAY", "THURSDAY", "FRIDAY", "SATURDAY", "SUNDAY")
DAYS_DE = {"MONDAY": "Montag", "TUESDAY": "Dienstag", "WEDNESDAY": "Mittwoch",
           "THURSDAY": "Donnerstag", "FRIDAY": "Freitag", "SATURDAY": "Samstag", "SUNDAY": "Sonntag"}

HMIP_MARKERS = (
    "schedule_data", "available_profiles", "schedule_api_version",
    "config_entry_id", "address", "interface_id",
)


def _api_get(endpoint: str) -> Any:
    """GET from HA API. Returns parsed JSON or None."""
    if not TOKEN:
        print("❌ SUPERVISOR_TOKEN nicht gesetzt", file=sys.stderr)
        sys.exit(1)
    req = urllib.request.Request(
        f"{API_BASE}/{endpoint}",
        headers={"Authorization": f"Bearer {TOKEN}", "Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            return json.load(resp)
    except Exception as e:
        print(f"❌ API GET {endpoint}: {e}", file=sys.stderr)
        return None


def _api_post_service(domain: str, service: str, data: dict) -> dict | None:
    """POST to HA services API. Returns response or None."""
    if not TOKEN:
        print("❌ SUPERVISOR_TOKEN nicht gesetzt", file=sys.stderr)
        sys.exit(1)
    url = f"{API_BASE}/services/{domain}/{service}"
    payload = json.dumps(data).encode("utf-8")
    req = urllib.request.Request(
        url, data=payload, method="POST",
        headers={"Authorization": f"Bearer {TOKEN}", "Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return json.load(resp) if resp.status == 200 else {}
    except Exception as e:
        print(f"❌ API POST {domain}.{service}: {e}", file=sys.stderr)
        return None


# ── HmIP Detection ───────────────────────────────────────────────────────────

def _is_hmip_climate(state: dict) -> bool:
    """Check if entity is an HmIP climate device."""
    eid = state.get("entity_id", "")
    if not eid.startswith("climate."):
        return False
    attrs = state.get("attributes", {}) or {}
    integration = str(attrs.get("integration", "")).lower()
    manufacturer = str(attrs.get("manufacturer", "")).lower()
    model = str(attrs.get("model", "")).lower()
    eid_l = eid.lower()
    return (
        "hmip" in eid_l
        or "homematic" in eid_l
        or any(m in attrs for m in HMIP_MARKERS)
        or any(t in integration for t in ("homematicip_local", "homematicip", "homematic"))
        or any(t in manufacturer for t in ("eq-3", "homematic"))
        or any(t in model for t in ("hmip", "homematic"))
    )


def _get_hmip_climates() -> list[dict]:
    """Get all HmIP climate entities with state + attributes."""
    states = _api_get("states")
    if not states:
        return []
    return [s for s in states if _is_hmip_climate(s)]


def _get_entity(entity_id: str) -> dict | None:
    """Get single entity state."""
    state = _api_get(f"states/{entity_id}")
    if not state or not _is_hmip_climate(state):
        return None
    return state



# ── Schedule Helpers ──────────────────────────────────────────────────────────

def _extract_schedule(attrs: dict) -> dict | None:
    """Extract schedule_data from entity attributes."""
    return attrs.get("schedule_data")


def _format_schedule(schedule: dict, indent: int = 4) -> str:
    """Format schedule for human-readable display."""
    lines = []
    for day in DAYS_ORDER:
        daydata = schedule.get(day)
        if not isinstance(daydata, dict):
            continue
        base = daydata.get("base_temperature", "?")
        day_de = DAYS_DE.get(day, day)
        lines.append(f"{' ' * indent}{day_de:<12} Basis {base}°C")
        for period in daydata.get("periods", [])[:13]:
            start = period.get("starttime", "??:??")
            end = period.get("endtime", "??:??")
            temp = period.get("temperature", "?")
            lines.append(f"{' ' * indent}  {start}–{end}  {temp}°C")
    return "\n".join(lines)


def _schedule_to_simple(schedule: dict) -> dict:
    """Convert schedule_data to simple export format.

    Simple format: per-day list of {starttime, endtime, temperature} periods
    that differ from base_temperature. Gaps = base_temperature (implicit).
    """
    simple = {}
    for day in DAYS_ORDER:
        daydata = schedule.get(day)
        if not isinstance(daydata, dict):
            continue
        base = daydata.get("base_temperature", 17.0)
        day_entry = {"base_temperature": base, "periods": []}
        for p in daydata.get("periods", []):
            temp = p.get("temperature")
            if temp is not None and temp != base:
                day_entry["periods"].append({
                    "starttime": p.get("starttime", "00:00"),
                    "endtime": p.get("endtime", "00:00"),
                    "temperature": temp,
                })
        simple[day] = day_entry
    return simple


def _schedule_diff(sched_a: dict, sched_b: dict) -> list[dict]:
    """Compare two schedules. Returns list of differences."""
    diffs = []
    for day in DAYS_ORDER:
        da = sched_a.get(day, {})
        db = sched_b.get(day, {})
        base_a = da.get("base_temperature")
        base_b = db.get("base_temperature")
        if base_a != base_b:
            diffs.append({"day": day, "field": "base_temperature", "a": base_a, "b": base_b})
        periods_a = da.get("periods", [])
        periods_b = db.get("periods", [])
        max_p = max(len(periods_a), len(periods_b))
        for i in range(max_p):
            pa = periods_a[i] if i < len(periods_a) else {}
            pb = periods_b[i] if i < len(periods_b) else {}
            if pa != pb:
                diffs.append({"day": day, "field": f"period[{i}]", "a": pa, "b": pb})
    return diffs


# ── Commands ──────────────────────────────────────────────────────────────────

def cmd_show(entity_id: str) -> int:
    """Show detailed schedule for a single entity."""
    state = _get_entity(entity_id)
    if not state:
        print(f"❌ Entity nicht gefunden oder kein HmIP-Climate: {entity_id}")
        return 1
    attrs = state.get("attributes", {})
    fn = attrs.get("friendly_name", entity_id)
    print(f"\n  🌡️  {fn}")
    print(f"  Entity:   {entity_id}")
    print(f"  Modus:    {state.get('state', '?')}")
    print(f"  Ist:      {attrs.get('current_temperature', '?')}°C")
    print(f"  Soll:     {attrs.get('temperature', '?')}°C")
    print(f"  Preset:   {attrs.get('preset_mode', '-')}")
    print(f"  Profil:   {attrs.get('current_schedule_profile', attrs.get('preset_mode', '?'))}")
    profiles = attrs.get("available_profiles")
    if profiles:
        print(f"  Profile:  {', '.join(str(p) for p in profiles) if isinstance(profiles, list) else profiles}")
    print(f"  Adresse:  {attrs.get('address', '-')}")
    print(f"  API-V:    {attrs.get('schedule_api_version', '-')}")

    schedule = _extract_schedule(attrs)
    if not schedule:
        print("\n  ⚠️  Kein Wochenprogramm exponiert")
        return 0

    print(f"\n  Wochenprogramm:")
    print(_format_schedule(schedule))
    print()
    return 0


def cmd_export(entity_id: str, profile: str = "", outfile: str = "") -> int:
    """Export schedule to YAML file."""
    state = _get_entity(entity_id)
    if not state:
        print(f"❌ Entity nicht gefunden: {entity_id}")
        return 1
    attrs = state.get("attributes", {})
    schedule = _extract_schedule(attrs)
    if not schedule:
        print(f"❌ Kein Wochenprogramm fuer {entity_id}")
        return 1

    simple = _schedule_to_simple(schedule)
    export_data = {
        "entity_id": entity_id,
        "friendly_name": attrs.get("friendly_name", entity_id),
        "profile": attrs.get("current_schedule_profile", "?"),
        "exported_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "schedule": simple,
    }

    # YAML-style output (plain enough to read/edit without ruamel)
    lines = [
        f"# HmIP Schedule Export — {export_data['friendly_name']}",
        f"# Entity: {entity_id}",
        f"# Profil: {export_data['profile']}",
        f"# Exportiert: {export_data['exported_at']}",
        f"# Format: homematicip_local simple schedule",
        f"# Nur Perioden mit abweichender Temperatur — Luecken = base_temperature",
        "",
    ]
    for day in DAYS_ORDER:
        d = simple.get(day, {})
        base = d.get("base_temperature", 17.0)
        lines.append(f"{day}:")
        lines.append(f"  base_temperature: {base}")
        periods = d.get("periods", [])
        if periods:
            lines.append("  periods:")
            for p in periods:
                lines.append(f"    - starttime: \"{p['starttime']}\"")
                lines.append(f"      endtime: \"{p['endtime']}\"")
                lines.append(f"      temperature: {p['temperature']}")
        else:
            lines.append("  periods: []")
        lines.append("")

    content = "\n".join(lines)

    if outfile:
        Path(outfile).write_text(content, encoding="utf-8")
        print(f"✅ Schedule exportiert: {outfile}")
    else:
        print(content)
    return 0


def cmd_set_profile(entity_id: str, profile: str) -> int:
    """Switch active schedule profile (P1–P6)."""
    state = _get_entity(entity_id)
    if not state:
        print(f"❌ Entity nicht gefunden: {entity_id}")
        return 1

    attrs = state.get("attributes", {})
    current = attrs.get("current_schedule_profile", "?")
    fn = attrs.get("friendly_name", entity_id)

    # Validate profile
    profile_upper = profile.upper()
    if profile_upper not in ("P1", "P2", "P3", "P4", "P5", "P6"):
        print(f"❌ Ungueltiges Profil: {profile} (erwartet: P1–P6)")
        return 1

    # Map P1→1, P2→2, etc.
    profile_idx = int(profile_upper[1])

    print(f"\n  ⚠️  PROFIL-WECHSEL — Physische Aenderung am Geraet!")
    print(f"  Entity:  {fn} ({entity_id})")
    print(f"  Aktuell: {current}")
    print(f"  Neu:     {profile_upper}")
    print(f"\n  Fortfahren? (wird via homematicip_local.put_paramset gesendet)")

    # P-04: Human-in-the-loop — Aufruf erfolgt immer über Claude Code mit Bestätigung
    # Der Agent muss dem Operator die Aktion zeigen und Bestätigung einholen

    device_id = attrs.get("device_id")
    if not device_id:
        # Try to get from entity attributes directly
        device_id = attrs.get("config_entry_id")

    # Use put_paramset to set WEEK_PROGRAM_POINTER
    result = _api_post_service("homematicip_local", "put_paramset", {
        "device_id": device_id or entity_id,
        "paramset_key": "MASTER",
        "paramset": {"WEEK_PROGRAM_POINTER": profile_idx - 1},  # 0-based in some impls
    })

    if result is not None:
        print(f"  ✅ Profil {profile_upper} aktiviert fuer {fn}")
        print(f"     Hinweis: Aenderung benoetigt ggf. einige Minuten bis zum TRV")
        return 0
    else:
        # Fallback: try climate.set_preset_mode if put_paramset failed
        result2 = _api_post_service("climate", "set_preset_mode", {
            "entity_id": entity_id,
            "preset_mode": profile_upper,
        })
        if result2 is not None:
            print(f"  ✅ Profil {profile_upper} via preset_mode gesetzt fuer {fn}")
            return 0
        print(f"  ❌ Profil-Wechsel fehlgeschlagen")
        return 1


def cmd_apply(entity_id: str, filepath: str, profile: str = "", dry_run: bool = False) -> int:
    """Apply schedule from file to entity."""
    state = _get_entity(entity_id)
    if not state:
        print(f"❌ Entity nicht gefunden: {entity_id}")
        return 1

    if not Path(filepath).is_file():
        print(f"❌ Datei nicht gefunden: {filepath}")
        return 1

    attrs = state.get("attributes", {})
    fn = attrs.get("friendly_name", entity_id)

    # Parse schedule file (simple YAML-like format)
    schedule = _parse_schedule_file(filepath)
    if not schedule:
        print(f"❌ Schedule-Datei nicht parsebar: {filepath}")
        return 1

    print(f"\n  ⚠️  SCHEDULE-WRITE — Physische Aenderung am Geraet!")
    print(f"  ⚠️  Exzessives Schreiben auf MASTER-Paramset kann den Geraetespeicher beschaedigen.")
    print(f"  Entity:  {fn} ({entity_id})")
    print(f"  Quelle:  {filepath}")
    if profile:
        print(f"  Profil:  {profile}")
    print(f"\n  Schedule wird geschrieben:")
    for day in DAYS_ORDER:
        d = schedule.get(day, {})
        base = d.get("base_temperature", 17.0)
        periods = d.get("periods", [])
        if periods:
            parts = [f"{p.get('starttime','?')}–{p.get('endtime','?')} {p.get('temperature','?')}°C" for p in periods]
            print(f"    {day:<10} Basis {base}°C | {' | '.join(parts)}")
        else:
            print(f"    {day:<10} Basis {base}°C (ganztaegig)")

    if dry_run:
        print(f"\n  --dry-run: Keine Aenderung durchgefuehrt")
        return 0

    # Build service call data per day
    device_id = attrs.get("device_id") or attrs.get("config_entry_id")

    for day in DAYS_ORDER:
        d = schedule.get(day)
        if not d:
            continue
        service_data = {
            "device_id": device_id or entity_id,
            "schedule_entry": {
                "day": day,
                "base_temperature": d.get("base_temperature", 17.0),
                "periods": d.get("periods", []),
            },
        }
        if profile:
            service_data["profile"] = profile

        result = _api_post_service("homematicip_local", "set_schedule_profile", service_data)
        if result is None:
            print(f"  ❌ Fehler bei {day}")
            return 1

    print(f"\n  ✅ Schedule geschrieben fuer {fn}")
    print(f"     Hinweis: TRV-Uebernahme kann einige Minuten dauern")
    return 0


def cmd_copy(source_id: str, target_id: str, profile: str = "", dry_run: bool = False) -> int:
    """Copy schedule from one entity to another."""
    src = _get_entity(source_id)
    tgt = _get_entity(target_id)
    if not src:
        print(f"❌ Quelle nicht gefunden: {source_id}")
        return 1
    if not tgt:
        print(f"❌ Ziel nicht gefunden: {target_id}")
        return 1

    src_attrs = src.get("attributes", {})
    tgt_attrs = tgt.get("attributes", {})
    src_fn = src_attrs.get("friendly_name", source_id)
    tgt_fn = tgt_attrs.get("friendly_name", target_id)

    src_sched = _extract_schedule(src_attrs)
    if not src_sched:
        print(f"❌ Quelle hat kein Wochenprogramm: {source_id}")
        return 1

    print(f"\n  ⚠️  SCHEDULE-KOPIE — Physische Aenderung am Zielgeraet!")
    print(f"  ⚠️  Exzessives Schreiben auf MASTER-Paramset kann den Geraetespeicher beschaedigen.")
    print(f"  Quelle:  {src_fn} ({source_id})")
    print(f"  Ziel:    {tgt_fn} ({target_id})")
    if profile:
        print(f"  Profil:  {profile}")
    else:
        print(f"  Profil:  alle (P1–P6)")

    if dry_run:
        # Show diff
        tgt_sched = _extract_schedule(tgt_attrs)
        if tgt_sched:
            diffs = _schedule_diff(src_sched, tgt_sched)
            if diffs:
                print(f"\n  Unterschiede ({len(diffs)}):")
                for d in diffs[:20]:
                    print(f"    {d['day']} {d['field']}: {d['a']} → {d['b']}")
            else:
                print(f"\n  Keine Unterschiede — Schedules sind identisch")
        print(f"\n  --dry-run: Keine Aenderung durchgefuehrt")
        return 0

    # Use homematicip_local.copy_schedule or copy_schedule_profile
    src_device_id = src_attrs.get("device_id") or src_attrs.get("config_entry_id")
    tgt_device_id = tgt_attrs.get("device_id") or tgt_attrs.get("config_entry_id")

    if profile:
        service_name = "copy_schedule_profile"
        service_data = {
            "source_device_id": src_device_id or source_id,
            "target_device_id": tgt_device_id or target_id,
            "source_profile": profile,
            "target_profile": profile,
        }
    else:
        service_name = "copy_schedule"
        service_data = {
            "source_device_id": src_device_id or source_id,
            "target_device_id": tgt_device_id or target_id,
        }

    result = _api_post_service("homematicip_local", service_name, service_data)
    if result is not None:
        print(f"\n  ✅ Schedule kopiert: {src_fn} → {tgt_fn}")
        print(f"     Hinweis: TRV-Uebernahme kann einige Minuten dauern")
        return 0
    else:
        print(f"  ❌ Kopie fehlgeschlagen")
        return 1


def cmd_diff(entity1: str, entity2: str) -> int:
    """Compare schedules of two entities."""
    s1 = _get_entity(entity1)
    s2 = _get_entity(entity2)
    if not s1:
        print(f"❌ Entity nicht gefunden: {entity1}")
        return 1
    if not s2:
        print(f"❌ Entity nicht gefunden: {entity2}")
        return 1

    a1 = s1.get("attributes", {})
    a2 = s2.get("attributes", {})
    fn1 = a1.get("friendly_name", entity1)
    fn2 = a2.get("friendly_name", entity2)
    sched1 = _extract_schedule(a1)
    sched2 = _extract_schedule(a2)

    if not sched1:
        print(f"⚠️  {entity1} hat kein Wochenprogramm")
        return 1
    if not sched2:
        print(f"⚠️  {entity2} hat kein Wochenprogramm")
        return 1

    diffs = _schedule_diff(sched1, sched2)
    print(f"\n  Schedule-Vergleich")
    print(f"  A: {fn1} ({entity1})")
    print(f"  B: {fn2} ({entity2})")
    print()

    if not diffs:
        print(f"  ✅ Schedules sind identisch")
        return 0

    print(f"  {len(diffs)} Unterschiede:")
    for d in diffs:
        day_de = DAYS_DE.get(d["day"], d["day"])
        print(f"    {day_de:<12} {d['field']}")
        print(f"      A: {d['a']}")
        print(f"      B: {d['b']}")
    print()
    return 0


def cmd_audit(json_mode: bool = False) -> int:
    """Audit all HmIP climate entities for schedule issues."""
    climates = _get_hmip_climates()
    if not climates:
        print("  ℹ️  Keine HmIP-Climate-Entities gefunden")
        return 0

    findings = []

    for c in climates:
        eid = c["entity_id"]
        attrs = c.get("attributes", {})
        fn = attrs.get("friendly_name", eid)
        state = c.get("state", "?")
        schedule = _extract_schedule(attrs)
        valve = attrs.get("valve_position") or attrs.get("valve_opening")
        temp_current = attrs.get("current_temperature")
        temp_target = attrs.get("temperature")

        # Check 1: No schedule
        if not schedule:
            findings.append({
                "severity": "WARN", "entity": eid, "name": fn,
                "rule": "SCHED-01", "message": "Kein Wochenprogramm exponiert"
            })

        # Check 2: All days same (possibly factory default)
        if schedule:
            unique_days = set()
            for day in DAYS_ORDER:
                d = schedule.get(day, {})
                unique_days.add(json.dumps(d, sort_keys=True))
            if len(unique_days) == 1:
                findings.append({
                    "severity": "INFO", "entity": eid, "name": fn,
                    "rule": "SCHED-02", "message": "Alle 7 Tage identisch — Werkseinstellung?"
                })

        # Check 3: Weekend = Weekday (no differentiation)
        if schedule:
            wd = json.dumps(schedule.get("MONDAY", {}), sort_keys=True)
            we = json.dumps(schedule.get("SATURDAY", {}), sort_keys=True)
            if wd == we:
                findings.append({
                    "severity": "INFO", "entity": eid, "name": fn,
                    "rule": "SCHED-03", "message": "Wochentag = Wochenende — bewusst?"
                })

        # Check 4: State off/unavailable
        if state in ("off", "unavailable", "unknown"):
            findings.append({
                "severity": "WARN", "entity": eid, "name": fn,
                "rule": "SCHED-04", "message": f"Climate-State: {state}"
            })

        # Check 5: Valve stuck at 0% or 100%
        if valve is not None:
            try:
                v = float(valve)
                if v >= 100:
                    findings.append({
                        "severity": "WARN", "entity": eid, "name": fn,
                        "rule": "SCHED-05", "message": f"Ventil 100% — TRV erzwingt Heizen?"
                    })
                elif v == 0 and state == "heat" and temp_target and temp_current:
                    try:
                        if float(temp_current) < float(temp_target) - 2:
                            findings.append({
                                "severity": "WARN", "entity": eid, "name": fn,
                                "rule": "SCHED-06",
                                "message": f"Ventil 0% aber Ist ({temp_current}) << Soll ({temp_target}) — TRV-Problem?"
                            })
                    except (TypeError, ValueError):
                        pass
            except (TypeError, ValueError):
                pass

    # Output
    if json_mode:
        print(json.dumps({
            "total_entities": len(climates),
            "findings_count": len(findings),
            "findings": findings,
        }, indent=2, ensure_ascii=False))
    else:
        print(f"\n  🌡️  HmIP Heating Audit — {len(climates)} Entities, {len(findings)} Findings")
        print()
        if not findings:
            print("  ✅ Keine Auffaelligkeiten")
        else:
            for f in findings:
                icon = "⚠️" if f["severity"] == "WARN" else "ℹ️"
                print(f"  {icon}  [{f['rule']}] {f['name']}")
                print(f"      {f['message']}")
                print()
    return 0


def cmd_scaffold_panel(entity_id: str, dry_run: bool = False) -> int:
    """Scaffold a complete heating schedule panel (Package + Card) for a Heizgruppe."""
    state = _get_entity(entity_id)
    if not state:
        print(f"❌ Entity nicht gefunden oder kein HmIP-Climate: {entity_id}")
        return 1

    attrs = state.get("attributes", {})
    fn = attrs.get("friendly_name", entity_id)
    schedule = _extract_schedule(attrs)

    # Derive RAUM placeholder from entity_id (climate.heizgruppe_wohnzimmer → wohnzimmer)
    eid_parts = entity_id.split(".")[-1]
    raum = eid_parts.replace("heizgruppe_", "").replace("heizung_", "").replace("climate_", "")
    friendly = fn.replace("Heizgruppe ", "").replace("Heizung ", "").strip()

    # Extract current schedule as default values
    base_temp = 17.0
    p1_start, p1_end, p1_temp = "06:00", "09:00", 21.0
    p2_start, p2_end, p2_temp = "17:00", "22:00", 21.0

    if schedule:
        # Use Monday as reference
        monday = schedule.get("MONDAY", {})
        base_temp = monday.get("base_temperature", 17.0)
        periods = monday.get("periods", [])
        # Find non-base periods
        active = [p for p in periods if p.get("temperature", base_temp) != base_temp]
        if len(active) >= 1:
            p1_start = active[0].get("starttime", "06:00")
            p1_end = active[0].get("endtime", "09:00")
            p1_temp = active[0].get("temperature", 21.0)
        if len(active) >= 2:
            p2_start = active[1].get("starttime", "17:00")
            p2_end = active[1].get("endtime", "22:00")
            p2_temp = active[1].get("temperature", 21.0)

    # Profile info
    current_profile = attrs.get("current_schedule_profile", "P1")
    profiles = attrs.get("available_profiles", ["P1", "P2", "P3"])
    device_id = attrs.get("device_id", "DEVICE_ID  # ← anpassen")

    # Find template
    tpl_candidates = [
        Path("/usr/local/bin/lily-agent.d/templates/heating/schedule/schedule_panel_hmip.yaml"),
        Path("/config/.lily-agent/templates/heating/schedule/schedule_panel_hmip.yaml"),
    ]
    tpl_path = None
    for c in tpl_candidates:
        if c.is_file():
            tpl_path = c
            break

    outfile = f"/config/packages/heating_schedule_{raum}.yaml"

    print(f"\n  🌡️  HmIP Schedule Panel — Scaffold")
    print(f"  Entity:      {entity_id}")
    print(f"  Friendly:    {friendly}")
    print(f"  Raum-Key:    {raum}")
    print(f"  Profil:      {current_profile}")
    print(f"  Basis:       {base_temp}°C")
    print(f"  Phase 1:     {p1_start}–{p1_end}  {p1_temp}°C")
    print(f"  Phase 2:     {p2_start}–{p2_end}  {p2_temp}°C")
    print(f"  Output:      {outfile}")
    print(f"  Device-ID:   {device_id}")

    if tpl_path:
        print(f"  Template:    {tpl_path}")
    else:
        print(f"  ⚠️  Template nicht gefunden — generiere inline")

    if dry_run:
        print(f"\n  --dry-run: Keine Dateien geschrieben")
        return 0

    # Build package content
    if tpl_path:
        content = tpl_path.read_text(encoding="utf-8")
    else:
        # Minimal inline fallback
        content = _inline_panel_template()

    # Replace placeholders
    content = content.replace("ENTITY", entity_id)
    content = content.replace("RAUM", raum)
    content = content.replace("FRIENDLY", friendly)
    content = content.replace("DEVICE_ID", str(device_id))

    # Write package file
    out = Path(outfile)
    if out.exists():
        print(f"\n  ⚠️  {outfile} existiert bereits")
        print(f"  → --force zum Überschreiben (nicht implementiert)")
        print(f"  → Oder manuell löschen und erneut ausführen")
        return 1

    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(content, encoding="utf-8")
    print(f"\n  ✅ Package geschrieben: {outfile}")
    print(f"\n  Nächste Schritte:")
    print(f"  1. {outfile} öffnen — Startwerte der input_number/input_datetime prüfen")
    print(f"  2. DEVICE_ID in Automation-Block prüfen/anpassen")
    print(f"  3. Automation-Block aus Package in automations.yaml übertragen")
    print(f"  4. Card-Config aus Package in Dashboard einfügen")
    print(f"  5. ha core restart (neue Entities brauchen Restart)")
    print(f"  6. Input-Helper auf aktuelle Werte setzen")
    return 0


def _inline_panel_template() -> str:
    """Minimal inline template when shipped template file not found."""
    return """# heating_schedule_RAUM.yaml — scaffolded by lily-agent
# ⚠️ Shipped Template nicht gefunden — Minimalversion

input_number:
  heating_RAUM_basis_temp:
    name: "FRIENDLY Basis-Temperatur"
    min: 5
    max: 24
    step: 0.5
    unit_of_measurement: "°C"
  heating_RAUM_phase1_temp:
    name: "FRIENDLY Morgens °C"
    min: 5
    max: 28
    step: 0.5
    unit_of_measurement: "°C"
  heating_RAUM_phase2_temp:
    name: "FRIENDLY Abends °C"
    min: 5
    max: 28
    step: 0.5
    unit_of_measurement: "°C"

input_datetime:
  heating_RAUM_phase1_start:
    name: "FRIENDLY Morgens Start"
    has_time: true
    has_date: false
  heating_RAUM_phase1_end:
    name: "FRIENDLY Morgens Ende"
    has_time: true
    has_date: false
  heating_RAUM_phase2_start:
    name: "FRIENDLY Abends Start"
    has_time: true
    has_date: false
  heating_RAUM_phase2_end:
    name: "FRIENDLY Abends Ende"
    has_time: true
    has_date: false

input_select:
  heating_RAUM_profil:
    name: "FRIENDLY Heizprofil"
    options: ["P1", "P2", "P3"]
"""


# ── Schedule File Parser ─────────────────────────────────────────────────────

def _parse_schedule_file(filepath: str) -> dict | None:
    """Parse a simple schedule YAML file (export format).

    We parse manually to avoid ruamel dependency for this tool.
    Format:
      MONDAY:
        base_temperature: 17.0
        periods:
          - starttime: "06:00"
            endtime: "08:00"
            temperature: 21.0
    """
    try:
        # Try yaml first if available
        try:
            import yaml
            with open(filepath) as f:
                data = yaml.safe_load(f)
            if isinstance(data, dict) and any(d in data for d in DAYS_ORDER):
                return data
        except ImportError:
            pass

        # Fallback: json
        try:
            with open(filepath) as f:
                data = json.load(f)
            if isinstance(data, dict):
                # Might be full export with "schedule" key
                if "schedule" in data:
                    return data["schedule"]
                if any(d in data for d in DAYS_ORDER):
                    return data
        except json.JSONDecodeError:
            pass

        print(f"⚠️  Benoetige pyyaml zum Parsen von YAML-Dateien (pip install pyyaml)")
        return None
    except Exception as e:
        print(f"❌ Parse-Fehler: {e}", file=sys.stderr)
        return None


# ── Main ──────────────────────────────────────────────────────────────────────

def main() -> int:
    if len(sys.argv) < 2 or sys.argv[1] in ("-h", "--help", "help"):
        print(__doc__)
        return 2

    cmd = sys.argv[1]
    args = sys.argv[2:]

    if cmd == "show":
        if not args:
            print("Usage: lia hmip heating show <entity_id>")
            return 2
        return cmd_show(args[0])

    elif cmd == "export":
        if not args:
            print("Usage: lia hmip heating export <entity_id> [--file out.yaml]")
            return 2
        entity = args[0]
        outfile = ""
        profile = ""
        for i, a in enumerate(args[1:], 1):
            if a == "--file" and i < len(args):
                outfile = args[i + 1] if i + 1 <= len(args) else ""
            elif a == "--profile" and i < len(args):
                profile = args[i + 1] if i + 1 <= len(args) else ""
        return cmd_export(entity, profile=profile, outfile=outfile)

    elif cmd == "set-profile":
        if len(args) < 2:
            print("Usage: lia hmip heating set-profile <entity_id> <P1|P2|P3|P4|P5|P6>")
            return 2
        return cmd_set_profile(args[0], args[1])

    elif cmd == "apply":
        if not args:
            print("Usage: lia hmip heating apply <entity_id> --file schedule.yaml [--profile P1] [--dry-run]")
            return 2
        entity = args[0]
        filepath = ""
        profile = ""
        dry_run = "--dry-run" in args
        for i, a in enumerate(args[1:], 1):
            if a == "--file" and i + 1 <= len(args):
                filepath = args[i + 1] if i + 1 < len(args) else ""
            elif a == "--profile" and i + 1 <= len(args):
                profile = args[i + 1] if i + 1 < len(args) else ""
        if not filepath:
            print("❌ --file ist Pflicht")
            return 2
        return cmd_apply(entity, filepath, profile=profile, dry_run=dry_run)

    elif cmd == "copy":
        if len(args) < 2:
            print("Usage: lia hmip heating copy <source> <target> [--profile P1] [--dry-run]")
            return 2
        source = args[0]
        target = args[1]
        profile = ""
        dry_run = "--dry-run" in args
        for i, a in enumerate(args[2:], 2):
            if a == "--profile" and i + 1 < len(args):
                profile = args[i + 1]
        return cmd_copy(source, target, profile=profile, dry_run=dry_run)

    elif cmd == "diff":
        if len(args) < 2:
            print("Usage: lia hmip heating diff <entity1> <entity2>")
            return 2
        return cmd_diff(args[0], args[1])

    elif cmd == "audit":
        json_mode = "--json" in args
        return cmd_audit(json_mode=json_mode)

    elif cmd == "scaffold-panel":
        if not args:
            print("Usage: lia hmip heating scaffold-panel <entity_id> [--dry-run]")
            return 2
        dry_run = "--dry-run" in args
        return cmd_scaffold_panel(args[0], dry_run=dry_run)

    else:
        print(f"Unbekannter Befehl: {cmd}")
        print("Verfuegbar: show, export, set-profile, apply, copy, diff, audit, scaffold-panel")
        return 2


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(130)
    except SystemExit:
        raise
    except Exception as _e:
        print(f"\u274c Interner Fehler: {_e}", file=sys.stderr)
        print(f"   Bitte melden: gitlab.com/smarthomelily/lily-agent/-/issues", file=sys.stderr)
        sys.exit(1)
