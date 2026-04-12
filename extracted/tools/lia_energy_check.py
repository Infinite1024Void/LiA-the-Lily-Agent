#!/usr/bin/env python3
"""lia_energy_check.py — Energy Dashboard Validator for lily-agent

Checks all energy-relevant sensors for correct attributes required by
the HA Energy Dashboard, cross-references .storage/core.energy config,
and reports findings by severity with platform-specific guidance.

Checks:
  E-01  state_class missing or wrong for device_class
  E-02  device_class missing but unit hints at energy sensor
  E-03  unit_of_measurement missing or incompatible
  E-04  Sensor currently unavailable/unknown (dashboard gaps)
  E-05  Dashboard references non-existent entity
  E-06  Energy-capable sensor exists but not in dashboard
  E-07  Template sensor wraps cumulative value to 0 on unavailable
  E-08  Utility meter source sensor has wrong state_class
  E-09  [reserved — total_increasing availability guard, Gate 2]
  E-10  Power sensor without corresponding energy sensor
  E-11  customize.yaml overrides conflict with energy requirements
  E-12  Energy-capable template sensor missing unique_id

Exit 0 = no critical findings. Exit 1 = critical findings.
"""

import json
import os
import re
import sys
import urllib.request

TOKEN = os.environ.get("SUPERVISOR_TOKEN", "")
API = "http://supervisor/core/api"
HEADERS = {"Authorization": f"Bearer {TOKEN}", "Content-Type": "application/json"}
STORAGE = "/config/.storage"

# ── Valid attribute combinations for Energy Dashboard ─────────────────────────
ENERGY_RULES = {
    "energy": {
        "device_class": ["energy"],
        "state_class": ["total", "total_increasing"],
        "units": ["Wh", "kWh", "MWh", "GWh"],
    },
    "power": {
        "device_class": ["power"],
        "state_class": ["measurement"],
        "units": ["W", "kW"],
    },
    "gas": {
        "device_class": ["gas"],
        "state_class": ["total", "total_increasing"],
        "units": ["m\u00b3", "ft\u00b3", "CCF"],
    },
    "water": {
        "device_class": ["water"],
        "state_class": ["total", "total_increasing"],
        "units": ["m\u00b3", "ft\u00b3", "CCF", "L", "gal"],
    },
}

ALL_ENERGY_DC = {"energy", "power", "gas", "water"}
ENERGY_HINT_UNITS = {"Wh", "kWh", "MWh", "GWh", "W", "kW"}

# ── KNOWN_PATTERNS — Platform-specific guidance ──────────────────────────────
# Each entry: regex on entity_id or friendly_name → (platform_label, {check_code: hint})
# Hints are appended to the generic finding message when the pattern matches.
KNOWN_PATTERNS = [
    {
        "match": r"tasmota",
        "label": "Tasmota",
        "hints": {
            "E-01": "Tasmota setzt state_class nicht automatisch. "
                    "Fix: customize.yaml oder Template-Sensor mit "
                    "state_class: total_increasing, device_class: energy",
            "E-02": "Tasmota-Sensoren brauchen device_class manuell. "
                    "Fix: customize.yaml: sensor.ENTITY: device_class: energy",
            "E-10": "Tasmota liefert oft nur Power (W). "
                    "Fix: Einstellungen → Geraete → Helfer → Riemann-Summenintegral "
                    "mit diesem Sensor als Quelle erstellen",
        },
    },
    {
        "match": r"shelly",
        "label": "Shelly",
        "hints": {
            "E-04": "Shelly-Sensoren werden bei WiFi-Reconnect kurz unavailable. "
                    "Bei total_increasing fuehrt das zu Verdopplung im Dashboard. "
                    "Fix: Template-Sensor mit availability-Guard wrappen",
            "E-07": "Shelly-Energy-Sensor auf 0 gewrappt → Dashboard verdoppelt. "
                    "Fix: Template-Sensor mit availability: "
                    "'{{ not is_state(\"sensor.QUELLE\", \"unavailable\") }}'",
        },
    },
    {
        "match": r"fronius|solaredge|sma_|growatt|hoymiles|deye|enphase|saj_|solarnet|opendtu|ahoy",
        "label": "Solar-Wechselrichter",
        "hints": {
            "E-04": "Solar-WR werden nachts unavailable — normal, aber Dashboard zeigt Luecken. "
                    "Fix fuer Measurement-Sensoren (Power/Current/Voltage): "
                    "Template-Sensor wrappen → 0 statt unavailable. "
                    "ACHTUNG: yieldtotal (kumulativ) NICHT auf 0 wrappen — "
                    "wuerde Statistiken korrumpieren",
            "E-02": "Manche Solar-Integrationen setzen device_class nicht. "
                    "Fix: customize.yaml mit device_class: energy + "
                    "state_class: total_increasing",
        },
    },
    {
        "match": r"esphome|pulse_counter",
        "label": "ESPHome",
        "hints": {
            "E-01": "ESPHome-Sensor: state_class muss im ESPHome YAML gesetzt werden. "
                    "sensor: state_class: total_increasing (fuer kWh-Zaehler) "
                    "oder state_class: measurement (fuer W-Leistung)",
            "E-03": "ESPHome: unit_of_measurement im YAML pruefen. "
                    "Haeufiger Fehler: Wh statt kWh bei Pulse-Counter "
                    "(filters: multiply anpassen)",
        },
    },
    {
        "match": r"homematic|hmip|raspberrymatic|ccu",
        "label": "HomeMatic IP",
        "hints": {
            "E-03": "HmIP ENERGY_COUNTER liefert Wh als unit aber kWh als Wert. "
                    "Fix: customize.yaml: unit_of_measurement: kWh "
                    "ODER Template-Sensor mit korrekter Umrechnung",
            "E-01": "HmIP-Sensoren: state_class muss per customize.yaml "
                    "auf total_increasing gesetzt werden",
        },
    },
    {
        "match": r"keba|goe|go_e|zappi|myenergi|wallbox|evcc|cfos",
        "label": "Wallbox/EV-Charger",
        "hints": {
            "E-01": "Wallbox Session-Energy-Sensor: braucht state_class. "
                    "ACHTUNG: Session-Energy resettet am Session-Ende — "
                    "total_increasing nur fuer Lifetime-Zaehler verwenden, "
                    "NICHT fuer Session-Werte",
            "E-04": "Wallbox-Sensor unavailable wenn kein Fahrzeug angeschlossen. "
                    "Fix: Template-Sensor mit availability-Guard oder "
                    "Lifetime-Zaehler statt Session-Zaehler verwenden",
        },
    },
    {
        "match": r"senec",
        "label": "SENEC",
        "hints": {
            "E-02": "SENEC-Integration setzt device_class nicht automatisch. "
                    "Fix: customize.yaml mit device_class: energy",
        },
    },
    {
        "match": r"modbus|rest_sensor|ksem",
        "label": "Modbus/REST",
        "hints": {
            "E-01": "Modbus/REST-Sensoren: state_class und device_class "
                    "muessen in configuration.yaml explizit gesetzt werden",
            "E-02": "Modbus/REST: device_class fehlt — in der Sensor-Definition "
                    "device_class: energy/power ergaenzen",
        },
    },
    {
        "match": r"tuya|localtuya|smartlife",
        "label": "Tuya",
        "hints": {
            "E-10": "Tuya-Plugs melden oft nur Power (W) mit seltenen Updates. "
                    "Fix: Riemann-Sum-Helper + LocalTuya statt Cloud fuer "
                    "haeufigere Updates (genauere Integration)",
        },
    },
    {
        "match": r"ikea|inspelning|tradfri",
        "label": "IKEA",
        "hints": {
            "E-04": "IKEA-Sensoren werden bei Zigbee-Ausfall unavailable. "
                    "Bei total_increasing fuehrt Reconnect-0 zu Verdopplung. "
                    "Fix: Template-Sensor mit availability-Guard",
        },
    },
    {
        "match": r"tibber|nordpool|awattar|epex",
        "label": "Energiepreis",
        "hints": {
            "E-04": "Preis-Sensor unavailable — Energy Dashboard Kostenberechnung "
                    "faellt aus. Pruefen ob API-Limit erreicht oder Token abgelaufen",
        },
    },
    {
        "match": r"mtec|energybutler",
        "label": "MTEC EnergyButler",
        "hints": {
            "E-04": "MTEC EnergyButler wird bei Netzwerk-Timeout unavailable. "
                    "Measurement-Sensoren (Power) auf 0 wrappen, "
                    "kumulative Sensoren (Energy total) NICHT wrappen",
        },
    },
]

# Pre-compile patterns
for p in KNOWN_PATTERNS:
    p["_rx"] = re.compile(p["match"], re.IGNORECASE)


def get_platform_hint(eid: str, friendly_name: str, check_code: str) -> str:
    """Return platform-specific hint for a finding, or empty string."""
    search_text = f"{eid} {friendly_name}"
    for p in KNOWN_PATTERNS:
        if p["_rx"].search(search_text):
            hint = p["hints"].get(check_code, "")
            if hint:
                return f" [{p['label']}] {hint}"
    return ""


def get_platform_label(eid: str, friendly_name: str) -> str:
    """Return platform label if recognized, or empty string."""
    search_text = f"{eid} {friendly_name}"
    for p in KNOWN_PATTERNS:
        if p["_rx"].search(search_text):
            return p["label"]
    return ""


# ── API + File access ─────────────────────────────────────────────────────────

def api_get(path: str):
    """GET from Supervisor API."""
    req = urllib.request.Request(f"{API}{path}", headers=HEADERS)
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            return json.loads(resp.read())
    except Exception as e:
        print(f"API-Fehler {path}: {e}")
        return None


def load_energy_config() -> dict | None:
    """Read .storage/core.energy for dashboard configuration."""
    try:
        with open("/config/.storage/core.energy") as f:
            return json.load(f).get("data", {})
    except (FileNotFoundError, json.JSONDecodeError, KeyError):
        return None


def load_entity_registry() -> dict:
    """Read entity registry — returns {entity_id: {unique_id, platform, ...}}."""
    result = {}
    try:
        with open(f"{STORAGE}/core.entity_registry") as f:
            data = json.load(f)
        for ent in data.get("data", {}).get("entities", []):
            eid = ent.get("entity_id", "")
            if eid:
                result[eid] = ent
    except (FileNotFoundError, json.JSONDecodeError, KeyError):
        pass
    return result


def load_customize() -> dict:
    """Read customize.yaml — returns {entity_id: {attr: val, ...}}."""
    result = {}
    try:
        with open("/config/customize.yaml") as f:
            content = f.read()
        current_entity = None
        for line in content.split("\n"):
            stripped = line.strip()
            if not stripped or stripped.startswith("#"):
                continue
            if not line.startswith((" ", "\t")) and ":" in stripped:
                key = stripped.rstrip(":").strip()
                if "." in key and not key.startswith("-"):
                    current_entity = key
                    result[current_entity] = {}
                else:
                    current_entity = None
            elif current_entity and ":" in stripped:
                parts = stripped.split(":", 1)
                attr = parts[0].strip()
                val = parts[1].strip().strip("'\"")
                result[current_entity][attr] = val
    except FileNotFoundError:
        pass
    return result


def extract_dashboard_entities(config: dict) -> set:
    """Extract all entity_ids referenced in energy dashboard config."""
    entities = set()
    if not config:
        return entities
    for source_list_key in ("energy_sources", "device_consumption"):
        for item in config.get(source_list_key, []):
            if not isinstance(item, dict):
                continue
            for key in ("stat_energy_from", "stat_energy_to",
                        "entity_energy_from", "entity_energy_to",
                        "entity_energy_price", "stat_cost",
                        "stat_compensation"):
                val = item.get(key)
                if val:
                    entities.add(val)
            for flow_key in ("flow_from", "flow_to"):
                for flow in item.get(flow_key, []):
                    if isinstance(flow, dict):
                        for fk in ("stat_energy_from", "stat_energy_to",
                                    "stat_cost", "stat_compensation",
                                    "entity_energy_price"):
                            fv = flow.get(fk)
                            if fv:
                                entities.add(fv)
    return entities


# ── Individual checks ─────────────────────────────────────────────────────────

def check_attributes(eid: str, attrs: dict, findings: list):
    """E-01/E-02/E-03: Check state_class, device_class, unit_of_measurement."""
    dc = attrs.get("device_class", "")
    sc = attrs.get("state_class", "")
    unit = attrs.get("unit_of_measurement", "")
    fn = attrs.get("friendly_name", "")

    if dc not in ALL_ENERGY_DC:
        if unit in ENERGY_HINT_UNITS:
            msg = (f"unit={unit} aber device_class='{dc}' — fehlt oder falsch")
            msg += get_platform_hint(eid, fn, "E-02")
            findings.append(("E-02", "KRITISCH", eid, msg))
        return

    for role, rules in ENERGY_RULES.items():
        if dc not in rules["device_class"]:
            continue
        if not sc:
            msg = (f"device_class={dc} aber state_class fehlt "
                   f"— braucht {rules['state_class']}")
            msg += get_platform_hint(eid, fn, "E-01")
            findings.append(("E-01", "KRITISCH", eid, msg))
        elif sc not in rules["state_class"]:
            msg = (f"device_class={dc}, state_class={sc} "
                   f"— sollte {rules['state_class']} sein")
            msg += get_platform_hint(eid, fn, "E-01")
            findings.append(("E-01", "KRITISCH", eid, msg))
        if not unit:
            msg = (f"device_class={dc} aber unit_of_measurement fehlt "
                   f"— braucht {rules['units']}")
            msg += get_platform_hint(eid, fn, "E-03")
            findings.append(("E-03", "HOCH", eid, msg))
        elif unit not in rules["units"]:
            msg = (f"device_class={dc}, unit={unit} "
                   f"— erwartet {rules['units']}")
            msg += get_platform_hint(eid, fn, "E-03")
            findings.append(("E-03", "HOCH", eid, msg))
        break


def check_availability(eid: str, state: str, attrs: dict, findings: list):
    """E-04: Flag sensors currently unavailable/unknown."""
    if state not in ("unavailable", "unknown"):
        return
    fn = attrs.get("friendly_name", "")
    msg = f"state={state} — Dashboard zeigt Luecken"
    msg += get_platform_hint(eid, fn, "E-04")
    findings.append(("E-04", "HOCH", eid, msg))


def check_template_wrap(eid: str, attrs: dict, state: str, findings: list):
    """E-07: Detect template sensors wrapping cumulative values to 0."""
    dc = attrs.get("device_class", "")
    sc = attrs.get("state_class", "")
    if dc != "energy" or sc not in ("total", "total_increasing"):
        return
    eid_lower = eid.lower()
    if not any(hint in eid_lower for hint in ("tpl_", "template", "_wrap")):
        return
    try:
        if float(state) == 0.0:
            fn = attrs.get("friendly_name", "")
            msg = ("Template-Sensor mit state_class=total/total_increasing "
                   "zeigt 0 — wenn unavailable-Quelle auf 0 gewrappt, "
                   "korrumpiert das kumulative Statistiken")
            msg += get_platform_hint(eid, fn, "E-07")
            findings.append(("E-07", "WARNUNG", eid, msg))
    except (ValueError, TypeError):
        pass


def check_utility_meters(all_entities: dict, findings: list):
    """E-08: Validate utility_meter source sensors."""
    for eid, data in all_entities.items():
        attrs = data.get("attributes", {})
        source = attrs.get("source")
        if not source or not eid.startswith("sensor."):
            continue
        if "last_period" not in attrs and "status" not in attrs:
            continue
        source_data = all_entities.get(source)
        if not source_data:
            findings.append(("E-08", "MITTEL", eid,
                             f"utility_meter source '{source}' nicht gefunden"))
            continue
        src_sc = source_data.get("attributes", {}).get("state_class", "")
        if src_sc not in ("total", "total_increasing", "measurement"):
            findings.append(("E-08", "MITTEL", eid,
                             f"source '{source}' hat state_class='{src_sc}' "
                             f"— braucht total/total_increasing/measurement"))


def check_power_without_energy(energy_sensors: dict, all_entities: dict, findings: list):
    """E-10: Power sensor (W/kW) without a corresponding energy sensor (kWh)."""
    power_sensors = []
    energy_eids = set()

    for eid, data in energy_sensors.items():
        dc = data["attributes"].get("device_class", "")
        if dc == "power":
            power_sensors.append(eid)
        elif dc == "energy":
            energy_eids.add(eid)

    for p_eid in power_sensors:
        base = p_eid.replace("sensor.", "")
        candidates = set()
        for sfx_from, sfx_to in [
            ("_power", "_energy"), ("_watt", "_kwh"), ("_watt", "_energy"),
            ("_power", "_kwh"), ("_leistung", "_energie"), ("_leistung", "_energy"),
            ("_power", "_total_energy"), ("_power", "_energy_total"),
        ]:
            if base.endswith(sfx_from):
                candidates.add(f"sensor.{base[:-len(sfx_from)]}{sfx_to}")
        candidates.add(f"sensor.{base}_energy")
        candidates.add(f"sensor.{base}_kwh")

        found = False
        for c in candidates:
            if c in energy_eids or c in all_entities:
                found = True
                break

        if not found:
            p_base_words = set(base.replace("_", " ").split())
            for e_eid in energy_eids:
                e_base = e_eid.replace("sensor.", "")
                e_words = set(e_base.replace("_", " ").split())
                overlap = len(p_base_words & e_words)
                if overlap >= 2 or (overlap >= 1 and len(p_base_words) <= 2):
                    found = True
                    break

        if not found:
            fn = energy_sensors[p_eid]["attributes"].get("friendly_name", "")
            msg = ("Power-Sensor (W/kW) ohne zugehoerigen Energy-Sensor (kWh) "
                   "— fuer Energy Dashboard: Einstellungen → Geraete → Helfer "
                   "→ Riemann-Summenintegral erstellen")
            msg += get_platform_hint(p_eid, fn, "E-10")
            findings.append(("E-10", "MITTEL", p_eid, msg))


def check_customize_conflicts(customize: dict, energy_sensors: dict, findings: list):
    """E-11: customize.yaml overrides that conflict with energy requirements."""
    for eid, overrides in customize.items():
        if eid not in energy_sensors:
            if "*" not in eid:
                continue
            pattern = eid.replace(".", r"\.").replace("*", ".*")
            try:
                rx = re.compile(f"^{pattern}$")
            except re.error:
                continue
            matched = [e for e in energy_sensors if rx.match(e)]
            if not matched:
                continue
            eid_display = f"{eid} (glob → {len(matched)} Sensoren)"
        else:
            eid_display = eid

        ov_sc = overrides.get("state_class", "")
        ov_dc = overrides.get("device_class", "")
        if not ov_sc and not ov_dc:
            continue

        if ov_dc == "energy" and ov_sc == "measurement":
            findings.append(("E-11", "KRITISCH", eid_display,
                             "customize.yaml setzt device_class=energy + "
                             "state_class=measurement — Energy Dashboard braucht "
                             "total oder total_increasing"))
        elif ov_dc == "power" and ov_sc in ("total", "total_increasing"):
            findings.append(("E-11", "HOCH", eid_display,
                             f"customize.yaml setzt device_class=power + "
                             f"state_class={ov_sc} — Power-Sensoren brauchen "
                             f"state_class=measurement"))
        elif ov_sc and ov_dc:
            for role, rules in ENERGY_RULES.items():
                if ov_dc in rules["device_class"] and ov_sc not in rules["state_class"]:
                    findings.append(("E-11", "HOCH", eid_display,
                                     f"customize.yaml: device_class={ov_dc} + "
                                     f"state_class={ov_sc} — sollte "
                                     f"{rules['state_class']} sein"))
                    break


def check_missing_unique_id(energy_sensors: dict, registry: dict, findings: list):
    """E-12: Energy-capable template sensors without unique_id."""
    for eid, data in energy_sensors.items():
        dc = data["attributes"].get("device_class", "")
        sc = data["attributes"].get("state_class", "")
        if dc not in ALL_ENERGY_DC or not sc:
            continue
        reg_entry = registry.get(eid, {})
        unique_id = reg_entry.get("unique_id", "")
        if not unique_id:
            findings.append(("E-12", "HOCH", eid,
                             f"device_class={dc}, state_class={sc} aber keine "
                             f"unique_id — Sensor erscheint nicht im "
                             f"Dashboard-Picker. Fix: unique_id im "
                             f"Template-Sensor setzen"))


# ── Main ──────────────────────────────────────────────────────────────────────

def main():
    if not TOKEN:
        print("ERROR: SUPERVISOR_TOKEN not set — run inside Claude Code Terminal")
        sys.exit(1)
    print("=" * 62)
    print("  lia energy-check scan — Energy Dashboard Validator")
    print("=" * 62)
    print()

    # ── 1. Load all states ────────────────────────────────────────────────────
    states_raw = api_get("/states")
    if not states_raw:
        print("ERROR: States-API nicht erreichbar")
        sys.exit(1)

    all_entities = {}
    energy_sensors = {}

    for entity in states_raw:
        eid = entity.get("entity_id", "")
        state = entity.get("state", "")
        attrs = entity.get("attributes", {})
        all_entities[eid] = {"state": state, "attributes": attrs}

        if not eid.startswith("sensor."):
            continue
        dc = attrs.get("device_class", "")
        unit = attrs.get("unit_of_measurement", "")
        if dc in ALL_ENERGY_DC or unit in ENERGY_HINT_UNITS:
            energy_sensors[eid] = {"state": state, "attributes": attrs}

    print(f"  Entities gesamt:          {len(all_entities)}")
    print(f"  Energy-relevant Sensoren: {len(energy_sensors)}")

    # ── 2. Dashboard config ───────────────────────────────────────────────────
    config = load_energy_config()
    dashboard_entities = extract_dashboard_entities(config) if config else set()
    if config is None:
        print("  Energy Dashboard:         nicht konfiguriert")
    else:
        print(f"  Dashboard-Referenzen:     {len(dashboard_entities)}")

    # ── 3. Supplementary data ─────────────────────────────────────────────────
    registry = load_entity_registry()
    customize = load_customize()
    if registry:
        print(f"  Entity Registry:          {len(registry)} Eintraege")
    if customize:
        print(f"  customize.yaml:           {len(customize)} Overrides")

    # Platform recognition stats
    platforms_found = {}
    for eid, data in energy_sensors.items():
        fn = data["attributes"].get("friendly_name", "")
        lbl = get_platform_label(eid, fn)
        if lbl:
            platforms_found[lbl] = platforms_found.get(lbl, 0) + 1
    if platforms_found:
        plat_str = ", ".join(f"{k}({v})" for k, v in sorted(platforms_found.items()))
        print(f"  Erkannte Plattformen:     {plat_str}")
    print()

    # ── 4. Run checks ─────────────────────────────────────────────────────────
    findings = []

    for eid, data in energy_sensors.items():
        check_attributes(eid, data["attributes"], findings)
        check_availability(eid, data["state"], data["attributes"], findings)
        check_template_wrap(eid, data["attributes"], data["state"], findings)

    for deid in dashboard_entities:
        if deid not in all_entities:
            findings.append(("E-05", "MITTEL", deid,
                             "Im Energy Dashboard referenziert aber Entity existiert nicht"))

    if dashboard_entities:
        for eid, data in energy_sensors.items():
            dc = data["attributes"].get("device_class", "")
            sc = data["attributes"].get("state_class", "")
            if dc in ALL_ENERGY_DC and sc and eid not in dashboard_entities:
                findings.append(("E-06", "MITTEL", eid,
                                 f"device_class={dc}, state_class={sc} "
                                 f"— energy-faehig aber nicht im Dashboard"))

    check_utility_meters(all_entities, findings)
    check_power_without_energy(energy_sensors, all_entities, findings)
    if customize:
        check_customize_conflicts(customize, energy_sensors, findings)
    check_missing_unique_id(energy_sensors, registry, findings)

    # ── 5. Report ─────────────────────────────────────────────────────────────
    if not findings:
        print("=" * 62)
        print("  OK — keine Findings")
        print("=" * 62)
        sys.exit(0)

    sev_order = {"KRITISCH": 0, "HOCH": 1, "MITTEL": 2, "WARNUNG": 3}
    findings.sort(key=lambda f: (sev_order.get(f[1], 99), f[0], f[2]))

    counts = {}
    for f in findings:
        counts[f[1]] = counts.get(f[1], 0) + 1

    print("── Summary")
    for sev in ("KRITISCH", "HOCH", "MITTEL", "WARNUNG"):
        if sev in counts:
            print(f"  {sev}: {counts[sev]}")
    print(f"  Gesamt: {sum(counts.values())}")
    print()

    print("── Findings")
    print()
    cur_sev = None
    for code, sev, eid, desc in findings:
        if sev != cur_sev:
            cur_sev = sev
            print(f"  [{sev}]")
        print(f"    {code} {eid}")
        # Wrap long descriptions at 72 chars with indent
        words = desc.split()
        line = "         "
        for w in words:
            if len(line) + len(w) + 1 > 90:
                print(line)
                line = "         " + w
            else:
                line += (" " if line.strip() else "") + w
        if line.strip():
            print(line)
        print()

    # ── 6. Sensor inventory ───────────────────────────────────────────────────
    print("── Energy Sensor Inventar")
    print()
    hdr = f"  {'Entity':<45} {'Plattform':<12} {'DC':<7} {'SC':<16} {'Unit':<5} {'Dash'}"
    print(hdr)
    print(f"  {'-'*45} {'-'*12} {'-'*7} {'-'*16} {'-'*5} {'-'*4}")

    for eid in sorted(energy_sensors):
        data = energy_sensors[eid]
        attrs = data["attributes"]
        dc = attrs.get("device_class", "-")
        sc = attrs.get("state_class", "-")
        unit = attrs.get("unit_of_measurement", "-")
        fn = attrs.get("friendly_name", "")
        in_dash = "YES" if eid in dashboard_entities else "-"
        plat = get_platform_label(eid, fn) or "-"

        eid_short = eid if len(eid) <= 45 else eid[:42] + "..."
        print(f"  {eid_short:<45} {plat:<12} {dc:<7} {sc:<16} {unit:<5} {in_dash}")

    print()
    print("=" * 62)
    sys.exit(1 if "KRITISCH" in counts else 0)



# ── KNOWN_PATTERNS Layer ─────────────────────────────────────────────────────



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
