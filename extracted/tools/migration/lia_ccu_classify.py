#!/usr/bin/env python3
"""
lia_ccu_classify.py
Shared Klassifizierungslogik für CCU-Migration.

Wird von Scanner (online) UND Parser (offline) importiert.
Eine Stelle, eine Wahrheit — kein Auseinanderdriften.

Klassifiziert:
  - Programme: L0 / L1 / REVIEW / MANUAL / SKIP / ALREADY_IN_HA / STAYS_CCU / OBSOLET
  - Systemvariablen: HA-Typ-Mapping + HAHM-Status
  - Direktverknüpfungen: Typ-Erkennung
"""
from __future__ import annotations


# ══════════════════════════════════════════════════════════════════════════════
# PROGRAMM-KLASSIFIZIERUNG
# ══════════════════════════════════════════════════════════════════════════════

REGA_PATTERNS = [
    "dom.GetObject", "HM_EXEC", "system.Exec", "WriteLine", "stderr",
    "object.ID(", ".setValue(", "var ", "string ", "foreach",
    "integer ", "boolean ", "real ", "list()", "CUxD",
]

# Programme die IMMER auf der CCU bleiben (Direkt-Links, System)
STAYS_CCU_PATTERNS = [
    "Servicemeldung", "DutyCycle", "Duty Cycle", "AlarmDP",
    "UNREACH", "STICKY_UNREACH", "CONFIG_PENDING", "UPDATE_PENDING",
    "Zentrale", "Sicherheit", "Sabotage",
]

# Programme die wahrscheinlich obsolet sind
OBSOLETE_INDICATORS = [
    "test", "Test_", "alt_", "old_", "backup_", "kopie", "Kopie",
    "_disabled", "_off", "_old",
]

# Zähler-Programme (Phase 2 Kandidaten)
COUNTER_PATTERNS = [
    "EnergyCounter", "RainCounter", "SunshineCounter",
    "Midnight", "Tageswert", "Zaehler", "Zähler",
    "energycounter", "raincounter", "sunshinecounter",
]


def classify_program(
    prog: dict,
    ha_referenced_serials: set[str] | None = None,
) -> dict:
    """
    Klassifiziert ein CCU-Programm für die Migration.

    Args:
        prog: CCU-Programm-Dict (name, active, scriptSrc, ...)
        ha_referenced_serials: Serials die bereits in HA-Automations vorkommen
        direct_link_serials: Serials die Direktverknüpfungen haben

    Returns:
        {level, category, reason, action, priority, phase}
    """
    name = prog.get("name") or ""
    _active_raw = prog.get("active", prog.get("isActive", False))
    active = bool(_active_raw) if not isinstance(_active_raw, str) else _active_raw.lower() in ("true", "1", "yes")
    script_src = prog.get("scriptSrc", prog.get("script", "")) or ""
    info = prog.get("info", "") or ""
    last_exec = prog.get("lastExecutionTime", prog.get("lastExecTime", ""))

    name_lower = name.lower()
    script_lower = script_src.lower()

    # ── 1. Deaktiviert → SKIP ────────────────────────────────────────────────
    if not active:
        return {
            "level": "SKIP",
            "category": "SKIP",
            "reason": "Deaktiviert",
            "action": "Ignorieren",
            "priority": 0,
            "phase": None,
        }

    # ── 2. System/Monitoring → STAYS_CCU ─────────────────────────────────────
    if any(p.lower() in name_lower or p.lower() in script_lower for p in STAYS_CCU_PATTERNS):
        return {
            "level": "SYSTEM",
            "category": "STAYS_CCU",
            "reason": "System/Monitoring-Programm",
            "action": "Bleibt auf CCU",
            "priority": 0,
            "phase": None,
        }

    # ── 3. Zähler-Programme → MIGRATE Phase 2 (utility_meter für User-Komfort)
    # Sensoren existieren bereits in HA (state_class: total_increasing).
    # utility_meter erstellt sichtbare Tages-/Monats-Entities für Dashboards
    # und Automationen — damit sich CCU-User sofort heimisch fühlen.
    if any(p.lower() in name_lower or p.lower() in script_lower for p in COUNTER_PATTERNS):
        return {
            "level": "L1",
            "category": "MIGRATE",
            "reason": "Zähler-Aggregation → utility_meter für Tages-/Monats-Entities (Sensor existiert bereits)",
            "action": "utility_meter erstellen + CCU-Programm deaktivieren",
            "priority": 4,
            "phase": 2,
        }

    # ── 4. Obsolet-Kandidaten ────────────────────────────────────────────────
    is_obsolete = any(p.lower() in name_lower for p in OBSOLETE_INDICATORS)
    if is_obsolete and not last_exec:
        return {
            "level": "OBSOLET",
            "category": "OBSOLET",
            "reason": f"Name deutet auf Altlast, nie ausgeführt",
            "action": "Direkt deaktivieren",
            "priority": 1,
            "phase": None,
        }

    # ── 5. Bereits in HA? ────────────────────────────────────────────────────
    if ha_referenced_serials:
        prog_serials = _extract_serials_from_program(prog)
        if prog_serials and prog_serials.issubset(ha_referenced_serials):
            return {
                "level": "ALREADY",
                "category": "ALREADY_IN_HA",
                "reason": "Alle Geräte bereits in HA-Automations referenziert",
                "action": "Nur CCU-Programm deaktivieren",
                "priority": 5,
                "phase": 1,
            }

    # ── 6. Komplexität prüfen ────────────────────────────────────────────────
    has_rega = any(p in script_src for p in REGA_PATTERNS)
    script_lines = [l.strip() for l in script_src.split("\n") if l.strip() and not l.strip().startswith("!")]
    line_count = len(script_lines)

    if has_rega and line_count > 5:
        return {
            "level": "MANUAL",
            "category": "REVIEW",
            "reason": f"ReGa-Script ({line_count} Zeilen) — komplexe Logik",
            "action": "Manuell prüfen + portieren",
            "priority": 2,
            "phase": 1,
        }

    if has_rega:
        return {
            "level": "REVIEW",
            "category": "REVIEW",
            "reason": f"Einfaches ReGa-Script ({line_count} Zeilen)",
            "action": "LIA prüft und schlägt HA-Equivalent vor",
            "priority": 3,
            "phase": 1,
        }

    if line_count <= 3:
        return {
            "level": "L0",
            "category": "MIGRATE",
            "reason": "Einfach: Trigger → Aktion",
            "action": "Auto-Migration möglich",
            "priority": 5,
            "phase": 1,
        }

    return {
        "level": "L1",
        "category": "MIGRATE",
        "reason": f"Mehrere Aktionen ({line_count} Zeilen)",
        "action": "LIA-gestützte Migration",
        "priority": 4,
        "phase": 1,
    }


def _extract_serials_from_program(prog: dict) -> set[str]:
    """Extrahiere alle Geräte-Serials aus einem Programm.

    Funktioniert mit beiden Formaten:
      - Regadom (rules/conditions mit device_address)
      - JSON-RPC (nur scriptSrc)

    Normalisiert immer auf bare Serial (ohne :Kanal).
    """
    import re
    serials = set()

    # 1. Aus Regadom-Struktur (wenn vorhanden)
    for rule in prog.get("rules", []):
        for cond in rule.get("conditions", []):
            addr = cond.get("device_address", "")
            if addr:
                # Strip Kanal-Suffix falls vorhanden
                bare = addr.split(":")[0].upper()
                if bare:
                    serials.add(bare)
        for dest in rule.get("destinations_then", []) + rule.get("destinations_else", []):
            addr = dest.get("device_address", "")
            if addr:
                bare = addr.split(":")[0].upper()
                if bare:
                    serials.add(bare)

    # 2. Aus scriptSrc per Regex (JSON-RPC Format, kein rules-Feld)
    script_src = prog.get("scriptSrc", prog.get("script", "")) or ""
    if script_src:
        for m in re.finditer(r'\b([0-9A-Fa-f]{10,14})\b', script_src):
            serials.add(m.group(1).upper())

    return serials


# ══════════════════════════════════════════════════════════════════════════════
# SYSTEMVARIABLEN-KLASSIFIZIERUNG
# ══════════════════════════════════════════════════════════════════════════════

def classify_sysvar(sv: dict) -> dict:
    """
    Klassifiziert eine CCU-Systemvariable für HA-Mapping.

    Returns:
        {ha_type, writable, hahm_status, has_hahm, action}
    """
    name = sv.get("name", "")
    sv_type = str(sv.get("type", ""))
    value_list = sv.get("valueList", "")
    operations = sv.get("operations", 0)
    if isinstance(operations, str):
        try:
            operations = int(operations)
        except ValueError:
            operations = 3

    writable = bool(operations & 2)

    description = sv.get("description") or ""
    has_hahm = "HAHM" in description.upper()

    # Typ-Mapping
    type_map = {
        "2": ("input_number", "sensor"),         # Float
        "0": ("input_boolean", "binary_sensor"),  # Boolean
        "20": ("input_text", "sensor"),           # String
        "29": ("input_select", "sensor"),         # Enum
        "4": ("binary_sensor", "binary_sensor"),  # Alarm (immer read)
    }

    if sv_type in type_map:
        ha_write, ha_read = type_map[sv_type]
        ha_type = ha_write if writable else ha_read
    else:
        ha_type = f"sensor (type={sv_type})"

    if sv_type == "29" and value_list:
        ha_type += f" [{value_list}]"

    # Status
    if not writable:
        hahm_status = "read-only (kein HAHM nötig)"
        action = "Automatisch als Sensor in HA"
    elif has_hahm:
        hahm_status = "HAHM gesetzt"
        action = "Bereit für HA-Write"
    else:
        hahm_status = "HAHM fehlt"
        action = "HAHM in CCU setzen → clear_cache → restart"

    # Zähler-Sysvars erkennen
    name_lower = name.lower()
    is_counter = any(p in name_lower for p in [
        "energycounter", "raincounter", "sunshinecounter",
        "oldval", "tageswert",
    ])

    return {
        "ha_type": ha_type,
        "writable": writable,
        "hahm_status": hahm_status,
        "has_hahm": has_hahm,
        "action": action,
        "is_counter_sysvar": is_counter,
    }


# ══════════════════════════════════════════════════════════════════════════════
# DIREKTVERKNÜPFUNGS-KLASSIFIZIERUNG
# ══════════════════════════════════════════════════════════════════════════════

# Bekannte DV-Kanaltypen und was sie tun
DV_TYPES = {
    "KEY_TRANSCEIVER": "Taster",
    "BLIND_VIRTUAL_RECEIVER": "Rolllade/Jalousie",
    "SHUTTER_CONTACT": "Fensterkontakt",
    "HEATING_CLIMATECONTROL": "Wandthermostat",
    "HEATING_SHUTTER_CONTACT": "Heizung-Fenster",
    "CLIMATECONTROL_FLOOR_TRANSCEIVER": "Fußbodenheizung",
    "SWITCH_VIRTUAL_RECEIVER": "Schaltaktor",
    "DIMMER_VIRTUAL_RECEIVER": "Dimmer",
}


def classify_direct_link(sender_type: str, receiver_type: str) -> dict:
    """Klassifiziert eine Direktverknüpfung.

    Returns:
        {link_type, description, decision, reason}
    """
    s = sender_type.upper() if sender_type else ""
    r = receiver_type.upper() if receiver_type else ""

    s_desc = _match_dv_type(s)
    r_desc = _match_dv_type(r)

    # Alle DVs bleiben auf CCU — das ist Prinzip P-M3
    return {
        "link_type": f"{s_desc} → {r_desc}",
        "description": f"{sender_type} → {receiver_type}",
        "decision": "BLEIBT_CCU",
        "reason": "Direktverknüpfung läuft ohne CCU-Prozessor",
    }


def _match_dv_type(channel_type: str) -> str:
    """Match Kanaltyp zu lesbarer Beschreibung."""
    for pattern, desc in DV_TYPES.items():
        if pattern.upper() in channel_type.upper():
            return desc
    return channel_type or "Unbekannt"


# ══════════════════════════════════════════════════════════════════════════════
# CCU DATENPUNKT → HA DOMAIN MAPPING
# ══════════════════════════════════════════════════════════════════════════════

# Slash-Werte ("switch/light") = ambig, Auflösung über device_type des Kanals:
#   SWITCH_VIRTUAL_RECEIVER + STATE  → switch
#   DIMMER_VIRTUAL_RECEIVER + STATE  → light
#   DIMMER_VIRTUAL_RECEIVER + LEVEL  → light (brightness)
#   BLIND_VIRTUAL_RECEIVER  + LEVEL  → cover (position)
# In P0 (Report) reicht der Slash-String als Info.
# In Phase 3 (YAML-Generierung) MUSS der device_type als Disambiguator genutzt werden.
CCU_DP_TO_HA: dict[str, tuple[str, str]] = {
    # Schalten (ambig — device_type entscheidet)
    "STATE": ("switch/light", "turn_on/turn_off"),
    "LEVEL": ("light/cover", "brightness/position"),
    "LEVEL_2": ("cover", "tilt_position"),
    "STOP": ("cover", "stop"),

    # Heizung
    "SET_POINT_TEMPERATURE": ("climate", "set_temperature"),
    "SET_TEMPERATURE": ("climate", "set_temperature"),
    "ACTUAL_TEMPERATURE": ("sensor", "temperature"),
    "HUMIDITY": ("sensor", "humidity"),
    "VALVE_STATE": ("sensor", "valve_position"),

    # Sensoren
    "MOTION": ("binary_sensor", "motion"),
    "PRESENCE_DETECTION_STATE": ("binary_sensor", "presence"),
    "ILLUMINATION": ("sensor", "illuminance"),
    "OPEN": ("binary_sensor", "door/window"),
    "POWER": ("sensor", "power"),
    "ENERGY_COUNTER": ("sensor", "energy → utility_meter"),
    "CURRENT": ("sensor", "current"),
    "VOLTAGE": ("sensor", "voltage"),
    "FREQUENCY": ("sensor", "frequency"),
    "WIND_SPEED": ("sensor", "wind_speed"),
    "WIND_DIR": ("sensor", "wind_direction"),
    "WIND_DIR_RANGE": ("sensor", "wind_direction_range"),
    "RAIN_COUNTER": ("sensor", "rain → utility_meter"),
    "RAINING": ("binary_sensor", "rain"),
    "SUNSHINE_DURATION": ("sensor", "sunshine → utility_meter"),
    "TEMPERATURE": ("sensor", "temperature"),

    # Tasten
    "PRESS_SHORT": ("event", "press_short"),
    "PRESS_LONG": ("event", "press_long"),
    "PRESS_CONT": ("event", "press_continuous"),
    "PRESS_LONG_RELEASE": ("event", "press_long_release"),

    # Sicherheit
    "LOWBAT": ("binary_sensor", "battery_low"),
    "LOW_BAT": ("binary_sensor", "battery_low"),
    "UNREACH": ("binary_sensor", "connectivity"),
    "SABOTAGE": ("binary_sensor", "tamper"),
    "ERROR_CODE": ("sensor", "error"),

    # Cover
    "SHUTTER_LEVEL": ("cover", "position"),
    "BLIND_LEVEL": ("cover", "position"),
}


def map_datapoint_to_ha(dp_name: str) -> tuple[str, str] | None:
    """Map CCU-Datenpunkt zu HA-Domain + Verwendung."""
    return CCU_DP_TO_HA.get(dp_name)
