#!/usr/bin/env python3
"""lia_common.py — Shared infrastructure for lily-agent tools.

Provides:
- YAML loading with HA tag neutralization
- Automation discovery (automations.yaml + packages)
- Entity reference extraction with role classification
- Output formatting (JSON for Claude, text for terminal)
- Config path constants

Import: import importlib.util
        _spec = importlib.util.spec_from_file_location("common", COMMON_PATH)
        common = importlib.util.module_from_spec(_spec)
        _spec.loader.exec_module(common)
"""

import glob
import json
import os
import re
import sys
from collections import defaultdict
from pathlib import Path

# ── Paths ────────────────────────────────────────────────────────────────────
CONFIG_DIR = "/config"
STORAGE_DIR = f"{CONFIG_DIR}/.storage"
STATE_DIR = os.environ.get("LIA_STATE_DIR", f"{CONFIG_DIR}/.lily-agent")
TOOLS_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(TOOLS_DIR, "data")

# ── HA YAML Tag Neutralization ───────────────────────────────────────────────
HA_TAGS_RE = re.compile(r"!(?:secret|include(?:_dir_(?:named|list|merge))?|input|env_var)")


def safe_yaml_load(text: str):
    """Load YAML with HA custom tags neutralized. Returns parsed doc or None."""
    try:
        import yaml
    except ImportError:
        return None
    sanitized = HA_TAGS_RE.sub("__HA_TAG__", text)
    try:
        return yaml.safe_load(sanitized)
    except Exception:
        return None





# ── Automation Discovery ─────────────────────────────────────────────────────

def discover_yaml_files() -> list[str]:
    """Find all automation/package YAML files in /config."""
    files = []
    # Main automations file
    main = f"{CONFIG_DIR}/automations.yaml"
    if os.path.isfile(main):
        files.append(main)
    # Packages
    for pattern in [
        f"{CONFIG_DIR}/packages/**/*.yaml",
        f"{CONFIG_DIR}/packages/**/*.yml",
    ]:
        files.extend(glob.glob(pattern, recursive=True))
    # Separate automation dirs
    for pattern in [
        f"{CONFIG_DIR}/automations/**/*.yaml",
        f"{CONFIG_DIR}/automations/**/*.yml",
    ]:
        files.extend(glob.glob(pattern, recursive=True))
    return sorted(set(files))


def load_automations_from_file(filepath: str) -> list[dict]:
    """Load automations from a YAML file. Returns list of automation dicts."""
    try:
        with open(filepath, "r", errors="replace") as f:
            text = f.read()
    except Exception:
        return []

    doc = safe_yaml_load(text)
    if doc is None:
        return []

    automations = []
    if isinstance(doc, list):
        # automations.yaml format: top-level list
        for item in doc:
            if isinstance(item, dict):
                item["_source_file"] = filepath
                automations.append(item)
    elif isinstance(doc, dict):
        # Package format: automation: key
        autos = doc.get("automation", [])
        if isinstance(autos, dict):
            autos = [autos]
        if isinstance(autos, list):
            for item in autos:
                if isinstance(item, dict):
                    item["_source_file"] = filepath
                    automations.append(item)
    return automations


def discover_all_automations() -> list[dict]:
    """Discover and parse all automations across all YAML files."""
    all_autos = []
    for f in discover_yaml_files():
        all_autos.extend(load_automations_from_file(f))
    return all_autos


# ── Entity Reference Extraction with Roles ───────────────────────────────────

_PY_MODULES = "yaml|os|sys|json|re|pathlib|datetime|subprocess|logging|typing"
ENTITY_RE = re.compile(rf"\b(?!(?:{_PY_MODULES})\.)([a-z_]+\.[a-z0-9][a-z0-9_]*)\b")

# Domains that are real entities (not service namespaces)
ENTITY_DOMAINS = {
    "light", "switch", "cover", "climate", "fan", "media_player",
    "sensor", "binary_sensor", "input_select", "input_boolean",
    "input_number", "input_text", "input_datetime", "input_button",
    "timer", "counter", "scene", "script", "automation", "person",
    "device_tracker", "sun", "weather", "calendar", "number",
    "button", "select", "text", "event", "group", "lock", "vacuum",
    "water_heater", "humidifier", "remote", "notify", "siren",
    "update", "camera", "image",
}

# Service namespace domains (not entities)
SERVICE_DOMAINS = {
    "action", "trigger", "condition", "service", "homeassistant",
    "homematicip_local", "mqtt", "rest_command", "shell_command",
    "tts", "persistent_notification", "logbook", "logger",
    "system_log", "recorder", "frontend", "hassio", "backup",
    "conversation",
}

# Jinja2 functions that look like entity references
JINJA_FUNCS = {"states", "is_state", "state_attr", "expand", "area_entities"}

# Known service action suffixes (domain.action patterns that are NOT entity_ids)
SERVICE_ACTIONS = {
    "turn_on", "turn_off", "toggle", "reload", "start", "cancel",
    "finish", "pause", "set_value", "set_temperature", "set_hvac_mode",
    "set_preset_mode", "set_fan_mode", "set_swing_mode",
    "open_cover", "close_cover", "stop_cover", "set_cover_position",
    "set_cover_tilt_position", "trigger", "stop", "restart",
    "set_datetime", "set_options", "increment", "decrement", "reset",
    "call", "platform", "state", "write",
    "select_option", "set_native_value", "press", "lock", "unlock",
    "open", "close", "clean", "locate", "return_to_base", "set_speed",
    "send_command", "learn_command", "play_media", "media_play",
    "media_pause", "media_stop", "media_next_track", "volume_set",
    "volume_up", "volume_down", "volume_mute", "join", "unjoin",
    "select_source", "select_sound_mode", "browse_media",
}


def _extract_entities_from_obj(obj, out: set):
    """Recursively extract entity_ids from a parsed YAML object."""
    if isinstance(obj, str):
        for m in ENTITY_RE.finditer(obj):
            eid = m.group(1)
            parts = eid.split(".", 1)
            domain = parts[0]
            suffix = parts[1] if len(parts) > 1 else ""
            if domain in ENTITY_DOMAINS and suffix not in SERVICE_ACTIONS:
                out.add(eid)
    elif isinstance(obj, dict):
        for v in obj.values():
            _extract_entities_from_obj(v, out)
    elif isinstance(obj, list):
        for item in obj:
            _extract_entities_from_obj(item, out)


def extract_entities(automation: dict) -> set[str]:
    """Extract all entity_ids referenced in an automation dict."""
    entities = set()
    _extract_entities_from_obj(automation, entities)
    return entities


def classify_entity_role(entity_id: str, automation: dict) -> list[str]:
    """Classify how an entity is used: trigger, condition, action, template, variable."""
    roles = []
    eid = entity_id

    # Check triggers
    triggers = automation.get("trigger", automation.get("triggers", []))
    if not isinstance(triggers, list):
        triggers = [triggers]
    for t in triggers:
        if isinstance(t, dict):
            t_entities = set()
            _extract_entities_from_obj(t, t_entities)
            if eid in t_entities:
                roles.append("trigger")
                break

    # Check conditions
    conditions = automation.get("condition", automation.get("conditions", []))
    if not isinstance(conditions, list):
        conditions = [conditions]
    for c in conditions:
        if isinstance(c, dict):
            c_entities = set()
            _extract_entities_from_obj(c, c_entities)
            if eid in c_entities:
                roles.append("condition")
                break

    # Check actions
    actions = automation.get("action", automation.get("actions", automation.get("sequence", [])))
    if not isinstance(actions, list):
        actions = [actions]
    for a in actions:
        if isinstance(a, dict):
            a_entities = set()
            _extract_entities_from_obj(a, a_entities)
            if eid in a_entities:
                roles.append("action")
                break

    # Check variables
    variables = automation.get("variables", {})
    if isinstance(variables, dict):
        v_entities = set()
        _extract_entities_from_obj(variables, v_entities)
        if eid in v_entities:
            roles.append("variable")

    return roles if roles else ["reference"]


# ── Template Sensor Discovery ────────────────────────────────────────────────

def discover_template_sensors() -> list[dict]:
    """Find template sensors in configuration.yaml and packages."""
    sensors = []
    config_files = [f"{CONFIG_DIR}/configuration.yaml"]
    config_files.extend(glob.glob(f"{CONFIG_DIR}/packages/**/*.yaml", recursive=True))

    for fpath in config_files:
        try:
            with open(fpath, "r", errors="replace") as f:
                text = f.read()
        except Exception:
            continue
        doc = safe_yaml_load(text)
        if not isinstance(doc, dict):
            continue

        # Modern template sensors
        templates = doc.get("template", [])
        if isinstance(templates, list):
            for t in templates:
                if isinstance(t, dict):
                    for s in t.get("sensor", []):
                        if isinstance(s, dict):
                            entities = set()
                            _extract_entities_from_obj(s.get("state", ""), entities)
                            sensors.append({
                                "name": s.get("name", "?"),
                                "source_file": fpath,
                                "source_entities": entities,
                            })
    return sensors


# ── Scene/Script/Group Discovery ─────────────────────────────────────────────

def discover_scenes() -> list[dict]:
    """Load scenes from scenes.yaml."""
    scenes = []
    spath = f"{CONFIG_DIR}/scenes.yaml"
    if not os.path.isfile(spath):
        return scenes
    try:
        with open(spath, "r", errors="replace") as f:
            text = f.read()
    except Exception:
        return scenes
    doc = safe_yaml_load(text)
    if isinstance(doc, list):
        for s in doc:
            if isinstance(s, dict):
                s["_source_file"] = spath
                scenes.append(s)
    return scenes


# ── Known Entities from Registry ─────────────────────────────────────────────

def load_entity_registry() -> dict[str, dict]:
    """Load entity registry. Returns {entity_id: {disabled_by, platform, ...}}."""
    registry = {}
    try:
        with open(f"{STORAGE_DIR}/core.entity_registry") as f:
            data = json.load(f).get("data", {})
        for e in data.get("entities", []):
            eid = e.get("entity_id", "")
            if eid:
                registry[eid] = {
                    "disabled_by": e.get("disabled_by"),
                    "platform": e.get("platform", ""),
                    "device_id": e.get("device_id", ""),
                    "original_name": e.get("original_name", ""),
                    "area_id": e.get("area_id", ""),
                }
    except Exception:
        pass
    return registry


def load_device_registry() -> dict[str, dict]:
    """Load device registry. Returns {device_id: {name, manufacturer, model, area_id}}."""
    devices = {}
    try:
        with open(f"{STORAGE_DIR}/core.device_registry") as f:
            data = json.load(f).get("data", {})
        for d in data.get("devices", []):
            did = d.get("id", "")
            if did:
                devices[did] = {
                    "name": d.get("name_by_user") or d.get("name", ""),
                    "manufacturer": d.get("manufacturer", ""),
                    "model": d.get("model", ""),
                    "area_id": d.get("area_id", ""),
                    "identifiers": d.get("identifiers", []),
                }
    except Exception:
        pass
    return devices


def load_area_registry() -> dict[str, str]:
    """Load area registry. Returns {area_id: area_name}."""
    areas = {}
    try:
        with open(f"{STORAGE_DIR}/core.area_registry") as f:
            data = json.load(f).get("data", {})
        for a in data.get("areas", []):
            aid = a.get("id", "")
            if aid:
                areas[aid] = a.get("name", aid)
    except Exception:
        pass
    return areas


# ── Output Formatting ────────────────────────────────────────────────────────

# ANSI colors
G = "\033[0;32m"
R = "\033[0;31m"
Y = "\033[1;33m"
C = "\033[0;36m"
NC = "\033[0m"
BOLD = "\033[1m"


def fmt_err(s: str) -> str:
    return f"{R}[FAIL]{NC} {s}"


def fmt_wrn(s: str) -> str:
    return f"{Y}[WARN]{NC} {s}"


def fmt_hdr(s: str) -> str:
    return f"{BOLD}{s}{NC}"




def output_json(data: dict):
    """Print JSON output for Claude consumption."""
    print(json.dumps(data, indent=2, ensure_ascii=False))


def output_text_header(title: str, version: str = ""):
    """Print formatted text header."""
    if not version:
        for p in (
            Path("/config/.lily-agent/VERSION"),
            Path("/usr/local/bin/lily-agent.d/VERSION"),
            Path(__file__).resolve().parents[1] / "VERSION",
        ):
            if p.exists():
                version = p.read_text(encoding="utf-8").strip()
                break
    suffix = f" (v{version})" if version else ""
    print()
    print(fmt_hdr("=" * 60))
    print(fmt_hdr(f"  {title}{suffix}"))
    print(fmt_hdr("=" * 60))
    print()


def run_main(main_func):
    """Standard entry point wrapper — ersetzt den identischen try/except Block in 29 Tools."""
    try:
        main_func()
    except KeyboardInterrupt:
        sys.exit(130)
    except SystemExit:
        raise
    except Exception as _e:
        print(f"\u274c Interner Fehler: {_e}", file=sys.stderr)
        print(f"   Bitte melden: gitlab.com/smarthomelily/lily-agent/-/issues", file=sys.stderr)
        sys.exit(1)


# ── Live State Access (Supervisor API) ───────────────────────────────────────

def load_live_states() -> dict[str, dict]:
    """Fetch current entity states from Supervisor API.

    Returns {entity_id: {state, last_changed, last_updated, attributes}}.
    Returns empty dict if Supervisor API is not available (e.g. outside HAOS).
    """
    import urllib.request
    token = os.environ.get("SUPERVISOR_TOKEN", "")
    if not token:
        return {}
    url = "http://supervisor/core/api/states"
    req = urllib.request.Request(url, headers={
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
    })
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            data = json.loads(resp.read().decode())
        states = {}
        for s in data:
            eid = s.get("entity_id", "")
            if eid:
                states[eid] = {
                    "state": s.get("state", ""),
                    "last_changed": s.get("last_changed", ""),
                    "last_updated": s.get("last_updated", ""),
                    "attributes": s.get("attributes", {}),
                }
        return states
    except Exception:
        return {}


# ── Structured Activity Log (JSONL) ──────────────────────────────────────────
# Shared with lib/core.sh log_activity(). Same file, same format.
# No entity values, no secrets — only command metadata for product learning.

_ACTIVITY_LOG = os.path.join(
    os.environ.get("LIA_LOG_DIR", "/config/logs/lily-agent"),
    "lia-activity.jsonl"
)

def log_activity(cmd: str, rc: int, **detail) -> None:
    """Write structured activity entry. Safe to call from any tool."""
    import datetime
    entry = {
        "ts": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "cmd": cmd,
        "rc": rc,
        "detail": detail,
    }
    try:
        os.makedirs(os.path.dirname(_ACTIVITY_LOG), exist_ok=True)
        with open(_ACTIVITY_LOG, "a") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")
    except OSError:
        pass
