#!/usr/bin/env python3
"""lia-entity-check.py — Entity reference validator for lily-agent

Extracts entity_ids from YAML fields and validates against HA registries.
Used by `lia validate` and safe_write() pre-check.

Usage:
  python3 lia-entity-check.py <file.yaml>          # human output
  python3 lia-entity-check.py <file.yaml> --json    # machine output

Exit 0 = all OK. Exit 1 = blockers found. Exit 2 = warnings only.
"""
import json, os, re, sys
from pathlib import Path

STORAGE = "/config/.storage"

# Fields that carry entity_ids (extract only from these, not from comments/names)
ENTITY_FIELDS = {
    "entity_id", "entity", "entities", "target", "service_data",
    "data", "below", "above", "state", "attribute",
}

# Domains that always exist via config (not registry)
CONFIG_DOMAINS = {"input_boolean", "input_select", "input_number", "input_text",
                  "input_datetime", "input_button", "timer", "counter", "group",
                  "script", "scene", "automation", "shell_command"}

BUILTINS = {"sun.sun", "zone.home", "persistent_notification.persistent_notification"}

# entity_id pattern: domain.object_id
ENTITY_PATTERN = re.compile(r'\b([a-z_]+\.[a-z0-9][a-z0-9_]*)\b')

# Skip patterns (not real entity_ids)
SKIP_PATTERNS = {
    "action.call", "trigger.platform", "condition.state", "service.call",
    "input_select.set", "input_boolean.turn", "input_number.set",
    "timer.start", "timer.cancel", "timer.finish", "timer.pause",
    "light.turn", "switch.turn", "scene.turn", "script.turn",
    "automation.trigger", "automation.reload", "homeassistant.restart",
    "homeassistant.reload", "homeassistant.stop", "homeassistant.turn",
    "notify.persistent", "system_log.write",
}


def load_known_entities():
    """Load all known entity_ids and disabled entity_ids from registry + config.
    Returns (known: set, disabled: set) — single registry read.
    """
    known = set(BUILTINS)
    disabled: set = set()

    # Entity registry — single read, builds both sets
    try:
        with open(f"{STORAGE}/core.entity_registry") as f:
            data = json.load(f).get("data", {})
        for e in data.get("entities", []):
            eid = e.get("entity_id", "")
            if eid:
                known.add(eid)
                if e.get("disabled_by") is not None:
                    disabled.add(eid)
    except Exception as e:
        print(f"ERR: Entity-Registry nicht lesbar: {e}", file=sys.stderr)
        sys.exit(1)

    # Config-defined entities (scan YAML for input_*, timer, etc)
    import glob
    yaml_files = (
        glob.glob("/config/configuration.yaml") +
        glob.glob("/config/packages/*.yaml") +
        glob.glob("/config/packages/**/*.yaml", recursive=True) +
        glob.glob("/config/scripts.yaml") +
        glob.glob("/config/scenes.yaml") +
        glob.glob("/config/automations.yaml")
    )
    domain_re = re.compile(r'^(' + '|'.join(CONFIG_DOMAINS) + r'):\s*$')
    entity_re = re.compile(r'^  (\w+):\s*')
    for yf in yaml_files:
        try:
            current_domain = None
            with open(yf, encoding="utf-8") as fh:
              for line in fh:
                dm = domain_re.match(line)
                if dm:
                    current_domain = dm.group(1)
                    continue
                if current_domain and line and not line[0].isspace():
                    current_domain = None
                if current_domain:
                    em = entity_re.match(line)
                    if em:
                        known.add(f"{current_domain}.{em.group(1)}")
        except Exception as e:
            print(f"WARN: Config-Datei nicht lesbar: {yf} — {e}", file=sys.stderr)

    return known, disabled


def extract_entity_ids(filepath):
    """Extract entity_id references from a YAML file."""
    found = {}  # entity_id → list of line numbers
    try:
        with open(filepath) as f:
            lines = f.readlines()
    except Exception as e:
        print(f"ERR: Datei nicht lesbar: {filepath} ({e})", file=sys.stderr)
        sys.exit(1)

    for i, line in enumerate(lines, 1):
        stripped = line.strip()
        # Skip pure comments
        if stripped.startswith("#"):
            continue
        # Skip description/name fields (they mention entities as text, not references)
        if re.match(r'\s*(description|name|friendly_name|icon|alias)\s*:', line):
            continue
        # Skip MQTT topic / URL / payload / message fields (contain domain.object patterns)
        if re.match(r'\s*(topic|command_topic|state_topic|availability_topic|'
                    r'url|payload|message|event_type|unique_id|object_id)\s*:', line):
            continue
        # Skip action:/service: call lines (domain.action, not entity_ids)
        if re.match(r'\s*-?\s*(?:action|service):\s*[a-z_]+\.[a-z_]+', line):
            continue

        # Find all entity_id patterns
        for match in ENTITY_PATTERN.finditer(line):
            eid = match.group(1)
            domain = eid.split(".")[0]

            # Skip if preceded by / (MQTT topic fragment like zigbee2mqtt/light.kitchen)
            start = match.start()
            if start > 0 and line[start - 1] == '/':
                continue

            # Skip service calls and known non-entity patterns
            if eid in SKIP_PATTERNS:
                continue
            if any(eid.startswith(p) for p in SKIP_PATTERNS):
                continue
            # Skip if domain looks like a service namespace
            if domain in ("action", "trigger", "condition", "service", "homeassistant"):
                continue
            # Skip Jinja2 template functions
            if domain in ("states", "is_state", "state_attr", "expand"):
                continue
            # Skip integration service domains (domain.service_name pattern in action: context)
            # Note: media_player + update are real entity domains — validated, not skipped
            if domain in ("homematicip_local", "mqtt", "rest_command", "shell_command",
                          "notify", "tts", "persistent_notification",
                          "logbook", "logger", "system_log", "recorder", "frontend",
                          "hassio", "backup", "conversation"):
                continue

            if eid not in found:
                found[eid] = []
            found[eid].append(i)

    return found


def validate(filepath, json_output=False):
    """Validate entity references in a YAML file."""
    known, disabled = load_known_entities()
    found = extract_entity_ids(filepath)

    blockers = []  # unknown entities
    warnings = []  # disabled entities, template entities

    for eid, lines in sorted(found.items()):
        if eid in known:
            if eid in disabled:
                warnings.append({"entity_id": eid, "lines": lines, "reason": "disabled"})
        else:
            domain = eid.split(".")[0]
            # Template sensors and platform entities may not be in registry
            if domain in ("sensor", "binary_sensor", "number", "select", "button", "event"):
                # Could be integration-provided — warn, don't block
                warnings.append({"entity_id": eid, "lines": lines, "reason": "nicht in Registry (Integration-Entity?)"})
            else:
                blockers.append({"entity_id": eid, "lines": lines, "reason": "unbekannt"})

    if json_output:
        print(json.dumps({
            "file": filepath,
            "checked": len(found),
            "blockers": blockers,
            "warnings": warnings,
            "status": "BLOCK" if blockers else ("WARN" if warnings else "OK"),
        }, indent=2, ensure_ascii=False))
    else:
        total = len(found)
        print(f"lia validate: {filepath}")
        print(f"  {total} Entity-Referenzen gefunden\n")

        if blockers:
            print(f"  BLOCKER ({len(blockers)}):")
            for b in blockers:
                print(f"    {b['entity_id']}  (Zeile {', '.join(map(str, b['lines']))}) — {b['reason']}")
            print()

        if warnings:
            print(f"  WARNUNGEN ({len(warnings)}):")
            for w in warnings:
                print(f"    {w['entity_id']}  (Zeile {', '.join(map(str, w['lines']))}) — {w['reason']}")
            print()

        if not blockers and not warnings:
            print("  OK — alle Referenzen gefunden")
        elif blockers:
            print(f"  STATUS: BLOCK — {len(blockers)} unbekannte Entities")
            print("  NAECHSTER SCHRITT: Entity-IDs pruefen, ggf. lia inventory --search <term>")
        else:
            print(f"  STATUS: WARN — {len(warnings)} Hinweise, kein Blocker")

    # Exit codes
    if blockers:
        sys.exit(1)
    elif warnings:
        sys.exit(2)
    else:
        sys.exit(0)


def main():
    if len(sys.argv) < 2 or sys.argv[1] in ("-h", "--help"):
        print(__doc__)
        sys.exit(0)

    filepath = sys.argv[1]
    json_output = "--json" in sys.argv
    validate(filepath, json_output)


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
