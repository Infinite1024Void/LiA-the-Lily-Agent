#!/usr/bin/env python3
"""
lia_ccu_execute.py v2
Phase 3: Execute — YAML generieren aus Migrationsplan.

Erzeugt:
  - Helpers (input_boolean, input_number, input_text, input_select)
  - Automationen (DEAKTIVIERT — Deployment disabled via entity_registry)
  - utility_meter Konfiguration

Output: YAML-Dateien. Schreibt NICHTS direkt in HA-Config.
Nicht sicher migrierbare Fälle → Warning + Skip (kein kaputtes YAML).

DEPLOYMENT CONTRACT (Phase 4 muss das tun):
  1. Backup automations.yaml / configuration.yaml
  2. YAML einfügen (append automations, merge helpers/utility_meter)
  3. ha core check
  4. ha automation reload / ha core restart (utility_meter)
  5. automation.turn_off für JEDE neue Automation → deaktiviert
  6. Erst nach User-Bestätigung: automation.turn_on einzeln
"""
from __future__ import annotations

import json
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

_script_dir = Path(__file__).parent
sys.path.insert(0, str(_script_dir))

from lia_ccu_classify import CCU_DP_TO_HA
from lia_ccu_plan import PlanItem, MigrationPlan

# ── Unified DP Getter ────────────────────────────────────────────────────────

def _get_dp(info: dict) -> str:
    """Datenpunkt-Name einheitlich extrahieren (Regadom + JSON-RPC)."""
    return (info.get("datapoint_name") or info.get("datapoint") or "").upper()


# ── DP Disambiguierung ───────────────────────────────────────────────────────

DP_DISAMBIGUATE: dict[tuple[str, str], str] = {
    ("SWITCH_VIRTUAL_RECEIVER", "STATE"): "switch",
    ("SWITCH_TRANSMITTER", "STATE"): "switch",
    ("DIMMER_VIRTUAL_RECEIVER", "STATE"): "light",
    ("DIMMER_TRANSMITTER", "STATE"): "light",
    ("DIMMER_VIRTUAL_RECEIVER", "LEVEL"): "light",
    ("DIMMER_TRANSMITTER", "LEVEL"): "light",
    ("BLIND_VIRTUAL_RECEIVER", "LEVEL"): "cover",
    ("BLIND_TRANSMITTER", "LEVEL"): "cover",
    ("SHUTTER_VIRTUAL_RECEIVER", "LEVEL"): "cover",
    ("SHUTTER_TRANSMITTER", "LEVEL"): "cover",
}

# Domains die keine turn_on/off Actions haben
READ_ONLY_DOMAINS = {"sensor", "binary_sensor", "unknown"}


def resolve_ha_domain(device_type: str, datapoint: str) -> tuple[str, bool]:
    """Eindeutige HA-Domain für device_type + datapoint.

    Returns: (domain, is_ambiguous)
    """
    dp_upper = datapoint.upper()
    dt_upper = device_type.upper()

    # Exakter Match
    key = (dt_upper, dp_upper)
    if key in DP_DISAMBIGUATE:
        return DP_DISAMBIGUATE[key], False

    # Partial Match
    for (dt_pattern, dp_pattern), domain in DP_DISAMBIGUATE.items():
        if dp_pattern == dp_upper and dt_pattern in dt_upper:
            return domain, False

    # Fallback: CCU_DP_TO_HA
    mapping = CCU_DP_TO_HA.get(dp_upper)
    if mapping:
        domain_str = mapping[0]
        if "/" not in domain_str:
            return domain_str, False
        # Ambig — erste Option, aber markieren
        return domain_str.split("/")[0], True

    return "unknown", True


# ── CCU Trigger → HA Trigger ─────────────────────────────────────────────────

def _ccu_trigger_to_ha(trigger_info: dict, entity_id: str) -> dict | None:
    """CCU-Trigger → HA-Trigger. Returns None wenn nicht migrierbar."""
    dp = _get_dp(trigger_info)
    value = trigger_info.get("value", "")
    operator = trigger_info.get("operator", "")

    # Zeitmodul
    time_module = trigger_info.get("time_module")
    if time_module:
        if time_module.get("astro"):
            return {
                "trigger": "sun",
                "event": time_module["astro"].lower(),
                "offset": time_module.get("offset", "0"),
            }
        if time_module.get("time"):
            return {
                "trigger": "time",
                "at": time_module["time"],
            }

    # State-Trigger
    if dp in ("STATE", "OPEN", "MOTION", "PRESENCE_DETECTION_STATE",
              "LOWBAT", "LOW_BAT", "UNREACH", "RAINING", "SABOTAGE"):
        ha_trigger: dict = {
            "trigger": "state",
            "entity_id": entity_id,
            "not_from": ["unavailable", "unknown"],
        }
        if value:
            ha_trigger["to"] = _convert_value(value, dp)
        return ha_trigger

    # Numeric State — NUR wenn above oder below bestimmbar
    if dp in ("ACTUAL_TEMPERATURE", "HUMIDITY", "ILLUMINATION", "POWER",
              "ENERGY_COUNTER", "CURRENT", "VOLTAGE", "FREQUENCY",
              "WIND_SPEED", "TEMPERATURE"):
        num_val = _try_float(value)
        if num_val is not None and operator:
            ha_trigger = {
                "trigger": "numeric_state",
                "entity_id": entity_id,
            }
            op_upper = operator.upper()
            if ">" in operator or "GREATER" in op_upper or "GE" == op_upper:
                ha_trigger["above"] = num_val
            elif "<" in operator or "LESS" in op_upper or "LE" == op_upper:
                ha_trigger["below"] = num_val
            else:
                return None  # Operator nicht auflösbar → skip
            return ha_trigger
        return None  # Ohne Schwellwert kein numeric_state

    # Button Press — nicht automatisch migrierbar
    if dp in ("PRESS_SHORT", "PRESS_LONG", "PRESS_CONT", "PRESS_LONG_RELEASE"):
        return None  # Taster-Events brauchen homematicip_local Event-Schema

    # Unbekannt → None statt Fallback
    return None


# ── CCU Action → HA Action ───────────────────────────────────────────────────

def _ccu_action_to_ha(action_info: dict, entity_id: str, domain: str) -> list[dict]:
    """CCU-Action → HA-Actions. Leere Liste wenn nicht migrierbar."""
    dp = _get_dp(action_info)
    value = action_info.get("value", "")
    delay = action_info.get("delay", "")

    # Read-only Domains können nicht geschaltet werden
    if domain in READ_ONLY_DOMAINS:
        return []

    ha_actions: list[dict] = []

    # Delay
    if delay and delay != "0":
        seconds = _try_float(delay)
        if seconds and seconds > 0:
            ha_actions.append({"delay": {"seconds": int(seconds)}})

    if domain == "switch":
        service = "switch.turn_on" if _is_truthy(value) else "switch.turn_off"
        ha_actions.append({"action": service, "target": {"entity_id": entity_id}})

    elif domain == "light":
        if dp == "LEVEL":
            brightness = _try_float(value)
            if brightness is not None:
                pct = int(brightness * 100) if brightness <= 1 else int(brightness)
                ha_actions.append({
                    "action": "light.turn_on",
                    "target": {"entity_id": entity_id},
                    "data": {"brightness_pct": pct},
                })
            else:
                ha_actions.append({"action": "light.turn_on", "target": {"entity_id": entity_id}})
        elif _is_truthy(value):
            ha_actions.append({"action": "light.turn_on", "target": {"entity_id": entity_id}})
        else:
            ha_actions.append({"action": "light.turn_off", "target": {"entity_id": entity_id}})

    elif domain == "cover":
        if dp in ("LEVEL", "SHUTTER_LEVEL", "BLIND_LEVEL", "LEVEL_2"):
            position = _try_float(value)
            if position is not None:
                pos = int(position * 100) if position <= 1 else int(position)
                ha_actions.append({
                    "action": "cover.set_cover_position",
                    "target": {"entity_id": entity_id},
                    "data": {"position": pos},
                })
            else:
                ha_actions.append({"action": "cover.open_cover", "target": {"entity_id": entity_id}})
        elif dp == "STOP":
            ha_actions.append({"action": "cover.stop_cover", "target": {"entity_id": entity_id}})

    elif domain == "climate":
        if dp in ("SET_POINT_TEMPERATURE", "SET_TEMPERATURE"):
            temp = _try_float(value)
            if temp is not None:
                ha_actions.append({
                    "action": "climate.set_temperature",
                    "target": {"entity_id": entity_id},
                    "data": {"temperature": temp},
                })

    # Kein generischer Fallback — unbekannte Domains → leere Liste

    return ha_actions


# ── Hilfs-Funktionen ─────────────────────────────────────────────────────────

def _convert_value(value: str, dp: str) -> str:
    v = str(value).strip().lower()
    if v in ("true", "1", "1.0"):
        return "on"
    if v in ("false", "0", "0.0"):
        return "off"
    return str(value)


def _is_truthy(value: str) -> bool:
    return str(value).strip().lower() in ("true", "1", "1.0", "on", "yes")


def _try_float(value: str) -> float | None:
    try:
        return float(value)
    except (ValueError, TypeError):
        return None


def _slugify(name: str) -> str:
    s = name.lower()
    s = s.replace("ä", "ae").replace("ö", "oe").replace("ü", "ue").replace("ß", "ss")
    s = re.sub(r'[^a-z0-9]+', '_', s)
    return s.strip('_')[:64]


# ══════════════════════════════════════════════════════════════════════════════
# EXECUTOR
# ══════════════════════════════════════════════════════════════════════════════

@dataclass
class ExecuteResult:
    automations: list[dict] = field(default_factory=list)
    helpers: dict = field(default_factory=dict)
    utility_meters: dict = field(default_factory=dict)
    skipped: list[dict] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)


class PlanExecutor:
    def __init__(self, plan: MigrationPlan, matcher=None):
        self.plan = plan
        self.matcher = matcher
        self.result = ExecuteResult()

    def execute(self, batch_filter: str | None = None) -> ExecuteResult:
        self.result = ExecuteResult()
        for item in self.plan.items:
            if batch_filter and not item.batch.startswith(batch_filter):
                continue
            try:
                if item.action == "create_helper":
                    self._create_helper(item)
                elif item.action == "create_automation":
                    self._create_automation(item)
                elif item.action == "create_utility_meter":
                    self._create_utility_meter(item)
                elif item.action == "deactivate":
                    self.result.skipped.append({
                        "id": item.id, "name": item.source_name,
                        "reason": "Deaktivierung erfolgt manuell in CCU WebUI",
                    })
            except Exception as e:
                self.result.errors.append(f"{item.id} ({item.source_name}): {e}")
        return self.result

    # ── Helpers ──────────────────────────────────────────────────────────────

    def _create_helper(self, item: PlanItem) -> None:
        ha_type = item.ha_type
        slug = f"ccu_{_slugify(item.source_name)}"
        sv_data = self._find_sysvar(item.source_id)
        helper: dict = {"name": f"CCU: {item.source_name}"}

        if ha_type == "input_boolean":
            helper["icon"] = "mdi:toggle-switch"
        elif ha_type == "input_number":
            helper["min"] = float(sv_data.get("minValue", 0)) if sv_data else 0
            helper["max"] = float(sv_data.get("maxValue", 100)) if sv_data else 100
            helper["step"] = 1
            unit = sv_data.get("unit", "") if sv_data else ""
            if unit:
                helper["unit_of_measurement"] = unit
        elif ha_type == "input_text":
            helper["max"] = 255
        elif ha_type == "input_select":
            value_list = sv_data.get("value_list", "") if sv_data else ""
            options = [v.strip() for v in value_list.split(";") if v.strip()]
            helper["options"] = options if options else ["Option1"]

        if ha_type not in self.result.helpers:
            self.result.helpers[ha_type] = {}
        self.result.helpers[ha_type][slug] = helper

    # ── Automations ──────────────────────────────────────────────────────────

    def _create_automation(self, item: PlanItem) -> None:
        prog = self._find_program(item.source_id)
        if not prog:
            self.result.warnings.append(f"{item.id}: Programm {item.source_id} nicht im Scan")
            return

        name = prog.get("name", "CCU Migration")

        automation: dict = {
            "id": f"ccu_migration_{_slugify(name)}",
            "alias": f"CCU: {name}",
            "description": f"Migriert von CCU-Programm {item.source_id}. Original: {name}",
            "mode": "single",
            # Deaktivierung: LIA disabled die Automation nach Deploy via
            # automation.turn_off Service-Call. Kein YAML-Feld dafür nötig.
            "triggers": [],
            "conditions": [],
            "actions": [],
        }

        rules = prog.get("rules", [])
        if rules:
            self._automation_from_rules(automation, rules, item)
        else:
            self._automation_from_script(automation, prog, item)

        # Schema-Validierung: leere triggers/actions → nicht deployen
        if not automation["triggers"] or not automation["actions"]:
            self.result.skipped.append({
                "id": item.id, "name": item.source_name,
                "reason": f"Keine validen Triggers/Actions generierbar "
                          f"(T:{len(automation['triggers'])}, A:{len(automation['actions'])})",
            })
            self.result.warnings.append(
                f"{item.id}: {name} — übersprungen, manuelles Portieren nötig. "
                f"CCU-Script im Scan-Report."
            )
            return

        self.result.automations.append(automation)

    def _automation_from_rules(self, automation: dict, rules: list, item: PlanItem) -> None:
        for rule in rules:
            # Trigger + Conditions
            for cond in rule.get("conditions", []):
                entity_id = self._resolve_entity(cond, item)
                dp = _get_dp(cond)

                if (cond.get("type") or "").upper() == "TRIGGER":
                    if entity_id:
                        trigger = _ccu_trigger_to_ha(cond, entity_id)
                        if trigger:
                            automation["triggers"].append(trigger)
                        else:
                            self.result.warnings.append(
                                f"{item.id}: Trigger '{dp}' nicht automatisch migrierbar"
                            )
                    else:
                        self.result.warnings.append(
                            f"{item.id}: Trigger-Entity nicht auflösbar: "
                            f"{cond.get('device_address', '?')}:{dp}"
                        )
                else:
                    # Bedingung
                    if entity_id:
                        dp = _get_dp(cond)
                        value = cond.get("value", "")
                        operator = cond.get("operator", "")

                        # Numeric conditions für Sensoren
                        if dp in ("ACTUAL_TEMPERATURE", "HUMIDITY", "ILLUMINATION",
                                  "POWER", "TEMPERATURE") and _try_float(value) is not None:
                            num_cond: dict = {
                                "condition": "numeric_state",
                                "entity_id": entity_id,
                            }
                            num_val = _try_float(value)
                            op_upper = operator.upper()
                            if ">" in operator or "GREATER" in op_upper:
                                num_cond["above"] = num_val
                            elif "<" in operator or "LESS" in op_upper:
                                num_cond["below"] = num_val
                            else:
                                num_cond["above"] = num_val  # Default: above
                            automation["conditions"].append(num_cond)
                        else:
                            automation["conditions"].append({
                                "condition": "state",
                                "entity_id": entity_id,
                                "state": _convert_value(value, dp),
                            })

            # Actions THEN
            for dest in rule.get("destinations_then", []):
                self._add_action(automation["actions"], dest, item)

            # Actions ELSE → choose Block
            else_dests = rule.get("destinations_else", [])
            if else_dests and automation["actions"]:
                # Wrap existing actions + else in choose
                then_actions = automation["actions"][:]
                automation["actions"].clear()

                else_actions: list[dict] = []
                for dest in else_dests:
                    self._add_action(else_actions, dest, item)

                if else_actions:
                    automation["actions"].append({
                        "choose": [{
                            "conditions": automation.get("conditions", [])[:],
                            "sequence": then_actions,
                        }],
                        "default": else_actions,
                    })
                    # Conditions aus Root entfernen (jetzt im choose)
                    automation["conditions"] = []
                else:
                    automation["actions"] = then_actions

    def _add_action(self, actions_list: list, dest: dict, item: PlanItem) -> None:
        """Einzelne Action auflösen und zur Liste hinzufügen."""
        entity_id = self._resolve_entity(dest, item)
        if not entity_id:
            self.result.warnings.append(
                f"{item.id}: Action-Entity nicht auflösbar: "
                f"{dest.get('device_address', '?')}:{_get_dp(dest)}"
            )
            return

        device_type = dest.get("device_type") or ""
        dp = _get_dp(dest)
        domain, is_ambiguous = resolve_ha_domain(device_type, dp)

        if is_ambiguous:
            self.result.warnings.append(
                f"{item.id}: Ambige Domain für {device_type}/{dp} → '{domain}' (prüfen)"
            )

        if domain in READ_ONLY_DOMAINS:
            self.result.warnings.append(
                f"{item.id}: {dp} auf {device_type} → Domain '{domain}' ist read-only, skip"
            )
            return

        ha_actions = _ccu_action_to_ha(dest, entity_id, domain)
        actions_list.extend(ha_actions)

    def _automation_from_script(self, automation: dict, prog: dict, item: PlanItem) -> None:
        """Script-only Programme: nur L0 mit echten Entities versuchen."""
        script = prog.get("script_src", "") or ""
        level = item.level

        if level == "L0" and item.entity_ids:
            automation["triggers"].append({
                "trigger": "state",
                "entity_id": item.entity_ids[0],
                "not_from": ["unavailable", "unknown"],
            })
            automation["actions"].append({
                "action": "homeassistant.turn_on",
                "target": {"entity_id": item.entity_ids[0]},
            })
            automation["description"] += f"\n\nOriginal CCU-Script:\n{script[:500]}"
            self.result.warnings.append(
                f"{item.id}: L0 Best-Effort — Trigger/Action verifizieren"
            )
        else:
            # Komplex oder keine Entities → nicht generieren, nur Warning
            # Leere triggers/actions → wird von Schema-Check in _create_automation abgefangen
            automation["description"] += f"\n\nOriginal CCU-Script:\n{script[:1000]}"

    # ── utility_meter ────────────────────────────────────────────────────────

    def _create_utility_meter(self, item: PlanItem) -> None:
        slug = _slugify(item.source_name)
        source_entity = self._find_counter_source(item)

        if not source_entity:
            self.result.skipped.append({
                "id": item.id, "name": item.source_name,
                "reason": "Source-Entity nicht auflösbar (braucht state_class: total_increasing)",
            })
            self.result.warnings.append(f"{item.id}: utility_meter ohne Source → übersprungen")
            return

        self.result.utility_meters[f"{slug}_daily"] = {
            "source": source_entity, "cycle": "daily",
            "name": f"{item.source_name} täglich",
        }
        self.result.utility_meters[f"{slug}_monthly"] = {
            "source": source_entity, "cycle": "monthly",
            "name": f"{item.source_name} monatlich",
        }

    # ── Entity Resolution ────────────────────────────────────────────────────

    def _resolve_entity(self, cond_or_dest: dict, item: PlanItem) -> str | None:
        if not self.matcher:
            return None

        serial = cond_or_dest.get("device_address", "")
        if not serial:
            return None

        ch_addr = cond_or_dest.get("channel_address", "")
        channel = None
        if ":" in ch_addr:
            try:
                channel = int(ch_addr.split(":")[1])
            except (ValueError, IndexError):
                pass

        dp = _get_dp(cond_or_dest)

        # Exakt: Serial + Kanal + Datenpunkt
        if channel is not None and dp:
            entity = self.matcher.match_dp(serial, channel, dp)
            if entity:
                return entity["entity_id"]

        # Fallback: Serial + Kanal
        if channel is not None:
            entities = self.matcher.match_channel(serial, channel)
            if entities:
                self.result.warnings.append(
                    f"{item.id}: Entity-Fallback auf Kanal-Match für {serial}:{channel}"
                )
                return entities[0]["entity_id"]

        # Letzter Fallback: Serial
        result = self.matcher.match(serial)
        if result and result["entities"]:
            self.result.warnings.append(
                f"{item.id}: Entity-Fallback auf Geräte-Match für {serial} (ungenau!)"
            )
            return result["entities"][0]["entity_id"]

        return None

    # ── Lookup ───────────────────────────────────────────────────────────────

    def _find_program(self, prog_id: str) -> dict | None:
        for p in self.plan.scan.get("programs", []):
            if str(p.get("id")) == str(prog_id):
                return p
        return None

    def _find_sysvar(self, sv_id: str) -> dict | None:
        for sv in self.plan.scan.get("sysvars", []):
            if str(sv.get("id")) == str(sv_id):
                return sv
        return None

    # ── Counter Source Resolution ────────────────────────────────────────────

    def _find_counter_source(self, item: PlanItem) -> str | None:
        """Source-Entity für utility_meter finden.

        Priorisierung:
        1. Entity mit device_class energy/rain/sunshine aus HA States
        2. Entity mit state_class total_increasing
        3. Namens-Pattern als Fallback
        """
        if not item.entity_ids:
            # Phase-2 PlanItems haben oft keine entity_ids — über Matcher auflösen
            if self.matcher and item.source_serial:
                match = self.matcher.match(item.source_serial)
                if match:
                    item.entity_ids = [e["entity_id"] for e in match.get("entities", [])]
            if not item.entity_ids:
                return None

        # Wenn Matcher vorhanden: HA-Inventory nutzen für device_class Check
        if self.matcher:
            for eid in item.entity_ids:
                # Entities aus dem Matcher haben datapoint-Info
                # ENERGY_COUNTER, RAIN_COUNTER, SUNSHINE_DURATION sind die richtigen DPs
                for serial, dev in self.matcher.all_devices().items():
                    match = self.matcher.match(serial)
                    if not match:
                        continue
                    for ent in match["entities"]:
                        if ent["entity_id"] == eid:
                            dp = (ent.get("datapoint") or "").upper()
                            if dp in ("ENERGY_COUNTER", "RAIN_COUNTER", "SUNSHINE_DURATION"):
                                return eid

        # Fallback: Namens-Pattern
        name_lower = item.source_name.lower()
        for eid in item.entity_ids:
            eid_lower = eid.lower()
            if "energy" in eid_lower and "energy" in name_lower:
                return eid
            if "rain" in eid_lower and "rain" in name_lower:
                return eid
            if "sunshine" in eid_lower and ("sunshine" in name_lower or "sun" in name_lower):
                return eid

        # Letzter Fallback: erstes Sensor-Entity
        for eid in item.entity_ids:
            if eid.startswith("sensor."):
                self.result.warnings.append(
                    f"{item.id}: utility_meter Source '{eid}' per Fallback gewählt — "
                    f"state_class: total_increasing verifizieren!"
                )
                return eid

        return None

    # ── YAML Output ──────────────────────────────────────────────────────────

    def to_yaml_files(self, output_dir: Path) -> dict[str, Path]:
        import yaml
        output_dir.mkdir(parents=True, exist_ok=True)
        files = {}

        if self.result.automations:
            path = output_dir / "migration_automations.yaml"
            with open(path, "w", encoding="utf-8") as f:
                yaml.dump(self.result.automations, f,
                          default_flow_style=False, allow_unicode=True, sort_keys=False)
            files["automations"] = path

        if self.result.helpers:
            path = output_dir / "migration_helpers.yaml"
            with open(path, "w", encoding="utf-8") as f:
                yaml.dump(self.result.helpers, f,
                          default_flow_style=False, allow_unicode=True, sort_keys=False)
            files["helpers"] = path

        if self.result.utility_meters:
            path = output_dir / "migration_utility_meters.yaml"
            with open(path, "w", encoding="utf-8") as f:
                yaml.dump({"utility_meter": self.result.utility_meters}, f,
                          default_flow_style=False, allow_unicode=True, sort_keys=False)
            files["utility_meters"] = path

        if self.result.warnings or self.result.errors or self.result.skipped:
            path = output_dir / "migration_notes.md"
            lines = ["# Migration Notes\n"]
            if self.result.errors:
                lines.append("## Fehler\n")
                for e in self.result.errors:
                    lines.append(f"- {e}\n")
            if self.result.skipped:
                lines.append("\n## Übersprungen (manuell portieren)\n")
                for s in self.result.skipped:
                    lines.append(f"- **{s['name']}**: {s['reason']}\n")
            if self.result.warnings:
                lines.append("\n## Hinweise\n")
                for w in self.result.warnings:
                    lines.append(f"- {w}\n")
            path.write_text("".join(lines), encoding="utf-8")
            files["notes"] = path

        return files

    def to_summary(self) -> str:
        r = self.result
        parts = []
        if r.automations:
            parts.append(f"{len(r.automations)} Automationen")
        if r.helpers:
            parts.append(f"{sum(len(v) for v in r.helpers.values())} Helpers")
        if r.utility_meters:
            parts.append(f"{len(r.utility_meters)} utility_meter")
        if r.skipped:
            parts.append(f"{len(r.skipped)} übersprungen")
        if r.errors:
            parts.append(f"{len(r.errors)} Fehler")
        if r.warnings:
            parts.append(f"{len(r.warnings)} Hinweise")
        return "Ergebnis: " + ", ".join(parts) if parts else "Nichts zu tun."


# ── Standalone ───────────────────────────────────────────────────────────────

def main() -> None:
    if len(sys.argv) < 2:
        print("Usage: python3 lia_ccu_execute.py <plan.json> [--output-dir DIR]")
        sys.exit(1)

    plan_path = Path(sys.argv[1])
    output_dir = (Path(sys.argv[sys.argv.index("--output-dir") + 1])
                  if "--output-dir" in sys.argv
                  else plan_path.parent / "migration_output")

    plan_data = json.loads(plan_path.read_text(encoding="utf-8"))
    scan_result = plan_data.get("scan", {})
    plan = MigrationPlan(scan_result)
    plan.generate()

    executor = PlanExecutor(plan)
    executor.execute()

    files = executor.to_yaml_files(output_dir)
    print(executor.to_summary())
    for ftype, fpath in files.items():
        print(f"  {ftype}: {fpath}")


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        print(f"Fehler: {e}", file=sys.stderr)
        import traceback
        traceback.print_exc(file=sys.stderr)
        sys.exit(1)
