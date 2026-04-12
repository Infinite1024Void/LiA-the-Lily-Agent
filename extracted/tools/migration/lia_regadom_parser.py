#!/usr/bin/env python3
"""
lia_regadom_parser.py
Parses CCU .sbk backup files offline (no network, no CCU access).
Extracts: Programs, System Variables, Devices/Channels.

Usage:
  python3 lia_regadom_parser.py /path/to/backup.sbk
  python3 lia_regadom_parser.py /path/to/homematic.regadom

Output: JSON to stdout (consumed by lia-ccu-migration-scan.py --backup)

CCU .sbk structure:
  .sbk = tar archive
  ├── firmware_version
  └── usr_local.tar.gz
      └── usr/local/etc/config/homematic.regadom  (XML)
"""
from __future__ import annotations

import json
import os
import sys
import tarfile
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path


# ── SBK Extraction ───────────────────────────────────────────────────────────

def extract_regadom_from_sbk(sbk_path: str) -> str:
    """Extract homematic.regadom XML content from .sbk backup file."""
    sbk = Path(sbk_path)
    if not sbk.exists():
        print(f"ERROR: {sbk_path} not found", file=sys.stderr)
        sys.exit(1)

    # Check if it's already a regadom XML file
    if sbk.suffix in (".xml", ".regadom") or sbk.name == "homematic.regadom":
        return sbk.read_text(encoding="utf-8", errors="replace")

    # Extract from .sbk (tar)
    with tempfile.TemporaryDirectory() as tmpdir:
        try:
            with tarfile.open(sbk_path, "r:*") as tar:
                tar.extractall(tmpdir, filter="data")
        except tarfile.ReadError:
            print(f"ERROR: {sbk_path} is not a valid tar/sbk archive", file=sys.stderr)
            sys.exit(1)

        # Find and extract usr_local.tar.gz
        usr_local_gz = Path(tmpdir) / "usr_local.tar.gz"
        if not usr_local_gz.exists():
            # Try nested paths
            for candidate in Path(tmpdir).rglob("usr_local.tar.gz"):
                usr_local_gz = candidate
                break

        if not usr_local_gz.exists():
            # Maybe regadom is directly in the tar
            for candidate in Path(tmpdir).rglob("homematic.regadom"):
                return candidate.read_text(encoding="utf-8", errors="replace")
            print("ERROR: usr_local.tar.gz not found in .sbk", file=sys.stderr)
            sys.exit(1)

        # Extract regadom from usr_local.tar.gz
        with tarfile.open(usr_local_gz, "r:gz") as tar2:
            regadom_path = "usr/local/etc/config/homematic.regadom"
            alt_paths = [
                "usr/local/etc/config/homematic.regadom",
                "./usr/local/etc/config/homematic.regadom",
            ]
            for rp in alt_paths:
                try:
                    member = tar2.getmember(rp)
                    f = tar2.extractfile(member)
                    if f:
                        return f.read().decode("utf-8", errors="replace")
                except KeyError:
                    continue

            # Fallback: search
            for member in tar2.getmembers():
                if member.name.endswith("homematic.regadom"):
                    f = tar2.extractfile(member)
                    if f:
                        return f.read().decode("utf-8", errors="replace")

        print("ERROR: homematic.regadom not found in archive", file=sys.stderr)
        sys.exit(1)


# ── XML Parsing Helpers ──────────────────────────────────────────────────────

def _text(el: ET.Element | None, tag: str, default: str = "") -> str:
    """Get text content of a child element."""
    if el is None:
        return default
    child = el.find(tag)
    if child is not None and child.text:
        return child.text.strip()
    return default


def _bool(el: ET.Element | None, tag: str, default: bool = False) -> bool:
    """Get boolean from child element text."""
    val = _text(el, tag, "").lower()
    if val in ("true", "1", "yes"):
        return True
    if val in ("false", "0", "no", ""):
        return default
    return default


def _int(el: ET.Element | None, tag: str, default: int = 0) -> int:
    """Get integer from child element text."""
    val = _text(el, tag, "")
    try:
        return int(val)
    except (ValueError, TypeError):
        return default


# ── Regadom Parser ───────────────────────────────────────────────────────────

def parse_regadom(xml_content: str) -> dict:
    """
    Parse homematic.regadom XML into structured data.

    Returns dict with keys:
      devices: [{id, address, type, name, channels: [{id, address, name}]}]
      programs: [{id, name, active, visible, operate, scriptSrc, ...}]
      sysvars: [{id, name, type, value, valueList, operations, description, ...}]
      rooms: [{id, name, channel_ids: []}]
      functions: [{id, name, channel_ids: []}]
    """
    # regadom can be very large — use iterparse for memory efficiency
    # but first try full parse since most backups are <50MB
    try:
        root = ET.fromstring(xml_content)
    except ET.ParseError as e:
        # regadom sometimes has encoding issues — try cleaning
        cleaned = xml_content
        for bad_char in ["\x00", "\x01", "\x02", "\x03", "\x04", "\x05"]:
            cleaned = cleaned.replace(bad_char, "")
        try:
            root = ET.fromstring(cleaned)
        except ET.ParseError:
            print(f"ERROR: Cannot parse regadom XML: {e}", file=sys.stderr)
            sys.exit(1)

    result = {
        "devices": [],
        "channels": {},   # id → {address, name, device_address, device_type}
        "programs": [],
        "sysvars": [],
        "rooms": [],
        "functions": [],
        "datapoints": {},  # id → {name, channel_id, type}
    }

    # ── Phase 1: Build channel + datapoint index ─────────────────────────────
    # Channels are referenced by internal ID in program conditions/destinations
    _parse_devices(root, result)

    # ── Phase 2: Parse programs ──────────────────────────────────────────────
    _parse_programs(root, result)

    # ── Phase 3: Parse system variables ──────────────────────────────────────
    _parse_sysvars(root, result)

    # ── Phase 4: Parse rooms + functions (Gewerke) ───────────────────────────
    _parse_rooms_functions(root, result)

    return result


def _parse_devices(root: ET.Element, result: dict) -> None:
    """Extract devices, channels, and datapoints from regadom."""
    for dev_el in root.iter("device"):
        dev_id = _text(dev_el, "id")
        dev_addr = _text(dev_el, "address")
        dev_type = _text(dev_el, "type")
        dev_name = _text(dev_el, "name", _text(dev_el, "n"))

        if not dev_addr:
            continue

        device = {
            "id": dev_id,
            "address": dev_addr,
            "type": dev_type,
            "name": dev_name,
            "channels": [],
        }

        for ch_el in dev_el.iter("channel"):
            ch_id = _text(ch_el, "id")
            ch_addr = _text(ch_el, "address")
            ch_name = _text(ch_el, "name", _text(ch_el, "n"))

            if not ch_id:
                continue

            channel = {
                "id": ch_id,
                "address": ch_addr,
                "name": ch_name,
                "device_address": dev_addr,
                "device_type": dev_type,
            }
            device["channels"].append(channel)
            result["channels"][ch_id] = channel

            # Datapoints within channel
            for dp_el in ch_el.iter("dp"):
                dp_id = _text(dp_el, "id")
                dp_name = _text(dp_el, "name", _text(dp_el, "n"))
                if dp_id:
                    result["datapoints"][dp_id] = {
                        "name": dp_name,
                        "channel_id": ch_id,
                        "channel_address": ch_addr,
                    }

        result["devices"].append(device)


def _parse_programs(root: ET.Element, result: dict) -> None:
    """Extract programs with conditions and destinations from regadom."""
    for prog_el in root.iter("program"):
        prog_id = _text(prog_el, "id")
        prog_name = _text(prog_el, "name", _text(prog_el, "n"))
        prog_active = _bool(prog_el, "active", True)
        prog_visible = _bool(prog_el, "visible", True)
        prog_operate = _bool(prog_el, "operate", True)

        if not prog_id:
            continue

        # Extract script source (inline ReGa script)
        script_src = _text(prog_el, "scriptSrc", _text(prog_el, "script"))

        program = {
            "id": prog_id,
            "name": prog_name,
            "active": prog_active,
            "visible": prog_visible,
            "operate": prog_operate,
            "scriptSrc": script_src,
            "rules": [],
            "lastExecutionTime": _text(prog_el, "lastExecTime"),
        }

        # Parse rules (IF-block, OR-connected)
        for rule_el in prog_el.iter("rule"):
            rule = {
                "conditions": [],
                "destinations_then": [],
                "destinations_else": [],
            }

            # SingleConditions (AND-connected within a rule)
            for sc_el in rule_el.iter("singleCondition"):
                condition = _parse_single_condition(sc_el, result)
                rule["conditions"].append(condition)

            # Destinations (THEN)
            for dest_el in rule_el.iter("singleDestination"):
                dest = _parse_single_destination(dest_el, result)
                # Determine if THEN or ELSE based on parent
                parent = _find_parent_tag(rule_el, dest_el)
                if parent == "destinationsElse":
                    rule["destinations_else"].append(dest)
                else:
                    rule["destinations_then"].append(dest)

            if rule["conditions"] or rule["destinations_then"]:
                program["rules"].append(rule)

        result["programs"].append(program)


def _find_parent_tag(search_root: ET.Element, target: ET.Element) -> str:
    """Find the parent tag name of target element within search_root."""
    for parent in search_root.iter():
        for child in parent:
            if child is target:
                return parent.tag
            # Check deeper
            for grandchild in child.iter():
                if grandchild is target:
                    return child.tag
    return "destinations"


def _parse_single_condition(sc_el: ET.Element, result: dict) -> dict:
    """Parse a singleCondition element."""
    cond_type = _text(sc_el, "cType", _text(sc_el, "conditionType", "TRIGGER"))
    dp_id = _text(sc_el, "leftVal", _text(sc_el, "dp"))
    operator = _text(sc_el, "operand", _text(sc_el, "operator"))
    right_val = _text(sc_el, "rightVal", _text(sc_el, "value"))

    # Resolve datapoint → channel → device
    dp_info = result["datapoints"].get(dp_id, {})
    ch_id = dp_info.get("channel_id", "")
    ch_info = result["channels"].get(ch_id, {})

    condition = {
        "type": cond_type.upper() if cond_type else "TRIGGER",
        "datapoint_id": dp_id,
        "datapoint_name": dp_info.get("name", ""),
        "channel_address": ch_info.get("address", ""),
        "device_address": ch_info.get("device_address", ""),
        "device_type": ch_info.get("device_type", ""),
        "operator": operator,
        "value": right_val,
    }

    # Time module
    for tm_el in sc_el.iter("timeModule"):
        condition["time_module"] = {
            "type": _text(tm_el, "type", _text(tm_el, "callingType")),
            "time": _text(tm_el, "time"),
            "weekday": _text(tm_el, "weekday"),
            "astro": _text(tm_el, "astro"),
            "offset": _text(tm_el, "offset"),
        }

    return condition


def _parse_single_destination(dest_el: ET.Element, result: dict) -> dict:
    """Parse a singleDestination element."""
    dp_id = _text(dest_el, "destination", _text(dest_el, "dp"))
    value = _text(dest_el, "value", _text(dest_el, "valueParam"))
    delay = _text(dest_el, "delay")
    duration = _text(dest_el, "duration")

    dp_info = result["datapoints"].get(dp_id, {})
    ch_id = dp_info.get("channel_id", "")
    ch_info = result["channels"].get(ch_id, {})

    return {
        "datapoint_id": dp_id,
        "datapoint_name": dp_info.get("name", ""),
        "channel_address": ch_info.get("address", ""),
        "device_address": ch_info.get("device_address", ""),
        "device_type": ch_info.get("device_type", ""),
        "value": value,
        "delay": delay,
        "duration": duration,
    }


def _parse_sysvars(root: ET.Element, result: dict) -> None:
    """Extract system variables from regadom."""
    for sv_el in root.iter("systemVariable"):
        sv_id = _text(sv_el, "id")
        if not sv_id:
            continue

        result["sysvars"].append({
            "id": sv_id,
            "name": _text(sv_el, "name", _text(sv_el, "n")),
            "type": _text(sv_el, "type", _text(sv_el, "subType")),
            "value": _text(sv_el, "value"),
            "valueList": _text(sv_el, "valueList"),
            "minValue": _text(sv_el, "minValue"),
            "maxValue": _text(sv_el, "maxValue"),
            "unit": _text(sv_el, "unit"),
            "operations": _int(sv_el, "operations", 3),
            "description": _text(sv_el, "description", _text(sv_el, "info")),
        })


def _parse_rooms_functions(root: ET.Element, result: dict) -> None:
    """Extract rooms and functions (Gewerke) from regadom."""
    for room_el in root.iter("room"):
        room_id = _text(room_el, "id")
        if not room_id:
            continue
        ch_ids = []
        for ch_ref in room_el.iter("channelRef"):
            ch_id = _text(ch_ref, "id", ch_ref.text or "")
            if ch_id:
                ch_ids.append(ch_id)
        result["rooms"].append({
            "id": room_id,
            "name": _text(room_el, "name", _text(room_el, "n")),
            "channel_ids": ch_ids,
        })

    for fn_el in root.iter("function"):
        fn_id = _text(fn_el, "id")
        if not fn_id:
            continue
        ch_ids = []
        for ch_ref in fn_el.iter("channelRef"):
            ch_id = _text(ch_ref, "id", ch_ref.text or "")
            if ch_id:
                ch_ids.append(ch_id)
        result["functions"].append({
            "id": fn_id,
            "name": _text(fn_el, "name", _text(fn_el, "n")),
            "channel_ids": ch_ids,
        })


# ── Program Decomposition ────────────────────────────────────────────────────

CCU_DP_TO_HA = {
    "STATE": ("switch/light", "turn_on/turn_off"),
    "LEVEL": ("light", "turn_on with brightness"),
    "MOTION": ("binary_sensor", "state trigger"),
    "PRESENCE_DETECTION_STATE": ("binary_sensor", "state trigger"),
    "SET_TEMPERATURE": ("climate", "set_temperature"),
    "ACTUAL_TEMPERATURE": ("sensor", "state condition"),
    "HUMIDITY": ("sensor", "state condition"),
    "ILLUMINATION": ("sensor", "numeric_state condition"),
    "PRESS_SHORT": ("event", "device trigger press_short"),
    "PRESS_LONG": ("event", "device trigger press_long"),
    "OPEN": ("binary_sensor", "state trigger (door/window)"),
    "SHUTTER_LEVEL": ("cover", "set_position"),
    "VALVE_STATE": ("sensor", "valve position"),
    "POWER": ("sensor", "numeric_state (energy)"),
    "ENERGY_COUNTER": ("sensor", "utility_meter candidate"),
}


def decompose_program(program: dict) -> dict:
    """
    Decompose a CCU program into HA-mappable components.
    Returns structured JSON suitable as Claude prompt input.
    """
    triggers = []
    conditions = []
    actions_then = []
    actions_else = []
    sysvars_referenced = []
    unmappable = []
    warnings = []

    for rule in program.get("rules", []):
        for cond in rule.get("conditions", []):
            dp_name = cond.get("datapoint_name", "")
            dev_type = cond.get("device_type", "")
            ch_addr = cond.get("channel_address", "")

            ha_mapping = CCU_DP_TO_HA.get(dp_name, None)

            entry = {
                "ccu": f"{dev_type}:{ch_addr}.{dp_name} {cond['operator']} {cond['value']}",
                "device_type": dev_type,
                "channel_address": ch_addr,
                "datapoint": dp_name,
                "operator": cond["operator"],
                "value": cond["value"],
            }

            if ha_mapping:
                entry["ha_domain"] = ha_mapping[0]
                entry["ha_usage"] = ha_mapping[1]

            if cond.get("time_module"):
                tm = cond["time_module"]
                entry["time_module"] = tm
                if tm.get("astro"):
                    entry["ha_usage"] = "sun trigger"
                elif tm.get("time"):
                    entry["ha_usage"] = "time trigger"

            if cond["type"] == "TRIGGER":
                triggers.append(entry)
            else:
                conditions.append(entry)

            if not ha_mapping and not cond.get("time_module"):
                if dp_name:
                    unmappable.append(f"Condition: {dp_name} on {dev_type}")

        for dest in rule.get("destinations_then", []):
            action = _map_destination(dest)
            actions_then.append(action)
            if not action.get("ha_domain"):
                unmappable.append(f"Action: {dest.get('datapoint_name', '?')} on {dest.get('device_type', '?')}")

        for dest in rule.get("destinations_else", []):
            action = _map_destination(dest)
            actions_else.append(action)

    # Check for battery devices
    for t in triggers + [a for a in actions_then]:
        dev_type = t.get("device_type", "")
        if any(batt in dev_type for batt in ["SMI", "SPI", "eTRV", "WTH", "SWDO", "KRC"]):
            warnings.append(f"AP-HmIP-POLL: {dev_type} is battery-powered, delay between commands")

    # Suggest level
    level = _suggest_level(triggers, conditions, actions_then, program)

    return {
        "program_name": program.get("name", ""),
        "program_id": program.get("id", ""),
        "active": program.get("active", False),
        "triggers": triggers,
        "conditions": conditions,
        "actions_then": actions_then,
        "actions_else": actions_else,
        "sysvars_referenced": sysvars_referenced,
        "unmappable": unmappable,
        "warnings": warnings,
        "suggested_level": level,
        "script_src": program.get("scriptSrc", ""),
    }


def _map_destination(dest: dict) -> dict:
    """Map a CCU destination to HA action suggestion."""
    dp_name = dest.get("datapoint_name", "")
    ha_mapping = CCU_DP_TO_HA.get(dp_name, None)

    action = {
        "ccu": f"{dest['device_type']}:{dest['channel_address']}.{dp_name} = {dest['value']}",
        "device_type": dest.get("device_type", ""),
        "channel_address": dest.get("channel_address", ""),
        "datapoint": dp_name,
        "value": dest.get("value", ""),
        "delay": dest.get("delay", ""),
        "duration": dest.get("duration", ""),
    }

    if ha_mapping:
        action["ha_domain"] = ha_mapping[0]
        action["ha_action"] = ha_mapping[1]

    return action


def _suggest_level(triggers: list, conditions: list, actions: list, program: dict) -> str:
    """Suggest HA automation complexity level."""
    script = program.get("scriptSrc", "") or ""
    has_rega = any(p in script for p in ["dom.GetObject", "foreach", "system.Exec", "HM_EXEC"])

    if has_rega and len(script.split("\n")) > 10:
        return "MANUAL"
    if has_rega:
        return "REVIEW"

    rule_count = len(program.get("rules", []))
    total_conditions = len(triggers) + len(conditions)
    total_actions = len(actions)

    if total_conditions <= 1 and total_actions <= 2 and rule_count <= 1:
        return "L0"
    if total_conditions <= 3 and total_actions <= 5:
        return "L1"
    return "L2"


# ── Orphan Detection ─────────────────────────────────────────────────────────

def find_orphan_programs(programs: list, ha_automations_path: str = "/config/automations.yaml") -> dict:
    """
    Compare CCU programs against HA automations.
    Returns categorized results: MIGRIERT / TEILWEISE / OFFEN / SYSTEM
    """
    import re

    # Read HA automations
    ha_path = Path(ha_automations_path)
    ha_content = ""
    if ha_path.exists():
        ha_content = ha_path.read_text(encoding="utf-8", errors="replace")

    # Build set of all entity references in HA automations
    # Extract device addresses and entity patterns
    ha_addresses = set()
    for match in re.finditer(r'[A-Z0-9]{10,14}', ha_content):
        ha_addresses.add(match.group().upper())
    # Also extract shorter addresses like 003A8 patterns
    for match in re.finditer(r'[0-9a-fA-F]{4,6}', ha_content):
        ha_addresses.add(match.group().upper())

    results = {
        "migrated": [],
        "partial": [],
        "open": [],
        "system": [],
    }

    SYSTEM_PATTERNS = [
        "Servicemeldung", "DutyCycle", "Duty Cycle", "AlarmDP",
        "UNREACH", "STICKY_UNREACH", "CONFIG_PENDING", "UPDATE_PENDING",
        "Zentrale", "Sicherheit", "Alarm", "Sabotage",
    ]

    for prog in programs:
        if not prog.get("active", False):
            continue

        name = prog.get("name", "")
        script = prog.get("scriptSrc", "") or ""

        # System programs (not migratable)
        if any(sp.lower() in name.lower() or sp.lower() in script.lower() for sp in SYSTEM_PATTERNS):
            results["system"].append({
                "name": name,
                "id": prog.get("id"),
                "reason": "System/Monitoring-Programm",
            })
            continue

        # Check if program's channels are referenced in HA automations
        prog_addresses = set()
        for rule in prog.get("rules", []):
            for cond in rule.get("conditions", []):
                addr = cond.get("device_address", "")
                if addr:
                    prog_addresses.add(addr.upper())
                    # Also add short form
                    if len(addr) >= 4:
                        prog_addresses.add(addr[-4:].upper())
            for dest in rule.get("destinations_then", []) + rule.get("destinations_else", []):
                addr = dest.get("device_address", "")
                if addr:
                    prog_addresses.add(addr.upper())
                    if len(addr) >= 4:
                        prog_addresses.add(addr[-4:].upper())

        if not prog_addresses:
            # No device references — probably pure script
            results["open"].append({
                "name": name,
                "id": prog.get("id"),
                "reason": "Keine Geräte-Referenzen (Script-only)",
            })
            continue

        matches = prog_addresses & ha_addresses
        coverage = len(matches) / len(prog_addresses) if prog_addresses else 0

        if coverage >= 0.8:
            results["migrated"].append({
                "name": name,
                "id": prog.get("id"),
                "coverage": f"{coverage:.0%}",
                "reason": "Trigger+Action-Geräte in HA-Automations referenziert",
            })
        elif coverage >= 0.3:
            results["partial"].append({
                "name": name,
                "id": prog.get("id"),
                "coverage": f"{coverage:.0%}",
                "matched": list(matches)[:5],
                "missing": list(prog_addresses - ha_addresses)[:5],
                "reason": "Teilweise migriert",
            })
        else:
            results["open"].append({
                "name": name,
                "id": prog.get("id"),
                "reason": "Noch nicht nach HA migriert",
            })

    return results


# ── Main ─────────────────────────────────────────────────────────────────────

def main() -> None:
    if len(sys.argv) < 2:
        print("Usage: python3 lia_regadom_parser.py <backup.sbk|homematic.regadom> [--program NAME] [--orphans] [--json]")
        sys.exit(1)

    input_path = sys.argv[1]
    mode = "full"
    program_name = None
    output_json = "--json" in sys.argv

    if "--program" in sys.argv:
        mode = "program"
        idx = sys.argv.index("--program")
        if idx + 1 < len(sys.argv):
            program_name = sys.argv[idx + 1]
    elif "--orphans" in sys.argv:
        mode = "orphans"

    print(f"Parsing {input_path}...", file=sys.stderr)
    xml_content = extract_regadom_from_sbk(input_path)
    print(f"  regadom: {len(xml_content)} bytes", file=sys.stderr)

    data = parse_regadom(xml_content)
    print(f"  {len(data['devices'])} devices, {len(data['programs'])} programs, {len(data['sysvars'])} sysvars", file=sys.stderr)

    if mode == "program":
        # Find and decompose specific program
        found = None
        for p in data["programs"]:
            if p["name"] == program_name or p["id"] == program_name:
                found = p
                break
        if not found:
            # Fuzzy match
            for p in data["programs"]:
                if program_name and program_name.lower() in p["name"].lower():
                    found = p
                    break
        if not found:
            print(f"ERROR: Program '{program_name}' not found", file=sys.stderr)
            print("Available programs:", file=sys.stderr)
            for p in data["programs"]:
                status = "✅" if p["active"] else "⬜"
                print(f"  {status} [{p['id']}] {p['name']}", file=sys.stderr)
            sys.exit(1)

        result = decompose_program(found)
        print(json.dumps(result, indent=2, ensure_ascii=False))

    elif mode == "orphans":
        orphans = find_orphan_programs(data["programs"])
        if output_json:
            print(json.dumps(orphans, indent=2, ensure_ascii=False))
        else:
            print(f"\n{'='*60}")
            print(f"  CCU Orphan Detection")
            print(f"{'='*60}\n")
            print(f"MIGRIERT ({len(orphans['migrated'])}):")
            for p in orphans["migrated"]:
                print(f"  ✅ [{p['id']}] {p['name']} ({p['coverage']})")
            print(f"\nTEILWEISE ({len(orphans['partial'])}):")
            for p in orphans["partial"]:
                print(f"  🟡 [{p['id']}] {p['name']} ({p['coverage']}) — fehlt: {', '.join(p.get('missing', []))}")
            print(f"\nOFFEN ({len(orphans['open'])}):")
            for p in orphans["open"]:
                print(f"  ❌ [{p['id']}] {p['name']} — {p['reason']}")
            print(f"\nSYSTEM ({len(orphans['system'])}):")
            for p in orphans["system"]:
                print(f"  ⚙️  [{p['id']}] {p['name']} — {p['reason']}")

    else:
        # Full output — compatible with scan format
        output = {
            "source": "sbk_backup",
            "file": input_path,
            "devices": len(data["devices"]),
            "programs": [],
            "sysvars": data["sysvars"],
            "rooms": data["rooms"],
            "functions": data["functions"],
        }
        for p in data["programs"]:
            decomp = decompose_program(p)
            output["programs"].append(decomp)

        print(json.dumps(output, indent=2, ensure_ascii=False))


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
        sys.exit(1)
