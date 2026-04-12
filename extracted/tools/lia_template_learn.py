#!/usr/bin/env python3
"""lia_template_learn.py — Learn and export user templates for lily-agent.

Commands:
  learn <file.yaml> [--name <name>]   Analyze automation, generalize, store as template
  list                                 Show stored user templates
  show <name>                          Print a template
  export [--all | <name>]              Export template(s) for sharing

The tool analyzes an automation YAML, detects entity IDs, replaces them with
typed placeholders ({MOTION_SENSOR}, {LIGHT_ENTITY}, etc.), and stores the
generalized template in /config/.lily-agent/templates/user/.

These templates can be shared on forums and imported by other LIA users.
"""

from __future__ import annotations

import json
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

STATE_DIR = Path(os.environ.get("LIA_STATE_DIR", "/config/.lily-agent"))
USER_TEMPLATES = STATE_DIR / "templates" / "user"


def _read_lia_version() -> str:
    for p in (
        STATE_DIR / "VERSION",
        Path("/usr/local/bin/lily-agent.d/VERSION"),
        Path(__file__).resolve().parents[1] / "VERSION",
    ):
        if p.exists():
            return p.read_text(encoding="utf-8").strip()
    return "unknown"

# Entity domain → placeholder type
DOMAIN_PLACEHOLDER = {
    "light": "LIGHT",
    "switch": "SWITCH",
    "binary_sensor": "SENSOR",
    "sensor": "SENSOR",
    "input_boolean": "HELPER_BOOL",
    "input_select": "HELPER_SELECT",
    "input_number": "HELPER_NUMBER",
    "input_datetime": "HELPER_DATETIME",
    "timer": "TIMER",
    "climate": "CLIMATE",
    "cover": "COVER",
    "media_player": "MEDIA",
    "scene": "SCENE",
    "script": "SCRIPT",
    "automation": "AUTOMATION",
    "person": "PERSON",
    "zone": "ZONE",
    "notify": "NOTIFY",
    "camera": "CAMERA",
    "fan": "FAN",
    "vacuum": "VACUUM",
    "lock": "LOCK",
    "alarm_control_panel": "ALARM",
}

# Subtype detection from entity_id naming
SUBTYPE_PATTERNS = [
    (r"motion|bewegung|pir|mmwave|occupancy", "MOTION"),
    (r"presence|praesenz|anwesenheit", "PRESENCE"),
    (r"door|tuer|fenster|window", "OPENING"),
    (r"temperature|temperatur", "TEMPERATURE"),
    (r"humidity|feuchte|luftfeuchte", "HUMIDITY"),
    (r"illuminance|lux|helligkeit", "ILLUMINANCE"),
    (r"battery|batterie", "BATTERY"),
    (r"water_leak|wasserleck", "WATER_LEAK"),
    (r"smoke|rauch", "SMOKE"),
    (r"contact|kontakt", "CONTACT"),
]


def _detect_subtype(entity_id: str) -> str:
    """Detect specific subtype from entity naming."""
    name_part = entity_id.split(".", 1)[1] if "." in entity_id else entity_id
    for pattern, subtype in SUBTYPE_PATTERNS:
        if re.search(pattern, name_part, re.IGNORECASE):
            return subtype
    return ""


def _extract_room(entity_id: str) -> str:
    """Try to extract room prefix from entity naming (XX_Raum pattern)."""
    name = entity_id.split(".", 1)[1] if "." in entity_id else entity_id
    m = re.match(r"(\d{2}_\w+?)_", name)
    if m:
        return m.group(1)
    return ""


# Selector device_class → placeholder subtype
SELECTOR_SUBTYPE = {
    "motion": "MOTION", "occupancy": "MOTION", "presence": "PRESENCE",
    "door": "OPENING", "window": "OPENING", "opening": "OPENING",
    "temperature": "TEMPERATURE", "humidity": "HUMIDITY",
    "illuminance": "ILLUMINANCE", "battery": "BATTERY",
    "moisture": "WATER_LEAK", "smoke": "SMOKE", "gas": "GAS",
}

# Selector domain → placeholder base type
SELECTOR_DOMAIN = {
    "light": "LIGHT", "switch": "SWITCH", "binary_sensor": "SENSOR",
    "sensor": "SENSOR", "climate": "CLIMATE", "cover": "COVER",
    "fan": "FAN", "media_player": "MEDIA", "camera": "CAMERA",
    "input_boolean": "HELPER_BOOL", "input_select": "HELPER_SELECT",
    "input_number": "HELPER_NUMBER", "timer": "TIMER",
    "person": "PERSON", "scene": "SCENE", "script": "SCRIPT",
    "number": "NUMBER", "select": "SELECT",
}


def _is_blueprint(content: str) -> bool:
    """Check if content is a HA blueprint (has blueprint: header)."""
    return bool(re.match(r'\s*blueprint:', content))


def _generalize_blueprint(content: str) -> tuple[str, dict[str, str], str]:
    """Generalize a HA blueprint by parsing typed inputs.
    Converts !input references to typed placeholders based on selectors.
    """
    # Parse blueprint inputs section
    input_map: dict[str, str] = {}  # input_name → placeholder

    # Extract input blocks with their selectors
    # Pattern: input_name:\n  name: ...\n  selector:\n    entity:\n      domain: ...\n      device_class: ...
    input_blocks = re.finditer(
        r'^\s{4}(\w+):\s*\n((?:\s{6,}.*\n)*)',
        content, re.MULTILINE
    )

    for m in input_blocks:
        input_name = m.group(1)
        block = m.group(2)

        # Skip if this doesn't look like a blueprint input (no selector/name)
        if "selector:" not in block and "name:" not in block:
            continue

        # Detect type from selector
        domain_match = re.search(r'domain:\s*(\w+)', block)
        device_class_match = re.search(r'device_class:\s*(\w+)', block)
        number_match = re.search(r'selector:\s*\n\s+number:', block)
        boolean_match = re.search(r'selector:\s*\n\s+boolean:', block)
        text_match = re.search(r'selector:\s*\n\s+text:', block)
        time_match = re.search(r'selector:\s*\n\s+time:', block)
        target_match = re.search(r'selector:\s*\n\s+target:', block)

        placeholder = input_name.upper()

        if device_class_match:
            subtype = SELECTOR_SUBTYPE.get(device_class_match.group(1), "")
            if domain_match:
                base = SELECTOR_DOMAIN.get(domain_match.group(1), "ENTITY")
                placeholder = f"{base}_{subtype}" if subtype else base
            elif subtype:
                placeholder = f"SENSOR_{subtype}"
        elif domain_match:
            placeholder = SELECTOR_DOMAIN.get(domain_match.group(1), "ENTITY")
        elif target_match and domain_match:
            placeholder = SELECTOR_DOMAIN.get(domain_match.group(1), "TARGET")
        elif number_match:
            placeholder = input_name.upper()
        elif boolean_match:
            placeholder = input_name.upper()
        elif time_match:
            placeholder = input_name.upper()

        input_map[input_name] = f"{{{placeholder}}}"

    if not input_map:
        # Fallback: not a real blueprint or no typed inputs → use entity generalization
        return _generalize(content)

    # Replace !input references with placeholders
    result = content
    for input_name, placeholder in sorted(input_map.items(), key=lambda x: len(x[0]), reverse=True):
        result = re.sub(rf'!input\s+{re.escape(input_name)}\b', placeholder, result)

    # Remove the blueprint: header section (keep only the automation logic)
    # But preserve it as a comment for reference
    bp_section = re.match(r'(blueprint:.*?\n)(\s*\n|\w)', result, re.DOTALL)
    if bp_section:
        bp_header = bp_section.group(1)
        # Convert blueprint header to comments
        commented = "\n".join(f"# {line}" for line in bp_header.strip().splitlines())
        result = commented + "\n\n" + result[bp_section.end(1):]

    return result, {v: k for k, v in input_map.items()}, ""


def _generalize(content: str) -> tuple[str, dict[str, str], str]:
    """Replace concrete entity IDs with typed placeholders.
    Returns (generalized_content, placeholder_map, detected_room).
    """
    # Find all entity IDs in the YAML
    entity_re = re.compile(r'\b((?:' + '|'.join(DOMAIN_PLACEHOLDER.keys()) + r')\.\w+)')
    found_entities = sorted(set(entity_re.findall(content)))

    if not found_entities:
        return content, {}, ""

    # Detect room from entity naming
    rooms = [_extract_room(e) for e in found_entities]
    rooms = [r for r in rooms if r]
    detected_room = max(set(rooms), key=rooms.count) if rooms else ""

    # Build placeholder map
    placeholder_map: dict[str, str] = {}
    domain_counters: dict[str, int] = {}

    for entity in found_entities:
        domain = entity.split(".")[0]
        base_type = DOMAIN_PLACEHOLDER.get(domain, "ENTITY")
        subtype = _detect_subtype(entity)

        if subtype:
            placeholder_type = f"{base_type}_{subtype}"
        else:
            placeholder_type = base_type

        # Counter for multiple entities of same type
        count = domain_counters.get(placeholder_type, 0) + 1
        domain_counters[placeholder_type] = count

        if count == 1:
            placeholder = f"{{{placeholder_type}}}"
        else:
            placeholder = f"{{{placeholder_type}_{count}}}"

        placeholder_map[entity] = placeholder

    # Replace entities in content (longest first to avoid partial matches)
    result = content
    for entity in sorted(placeholder_map.keys(), key=len, reverse=True):
        result = result.replace(entity, placeholder_map[entity])

    # Replace room prefix if detected
    if detected_room:
        result = result.replace(detected_room, "{AREA}")

    return result, placeholder_map, detected_room


def _detect_level(content: str) -> str:
    """Detect FSM level from automation structure."""
    has_input_select = "input_select." in content
    has_timer = "timer." in content
    has_choose = "choose:" in content
    has_recovery = "homeassistant_started" in content or "homeassistant.start" in content

    if has_recovery and has_input_select:
        return "L3"
    if has_input_select and has_timer:
        return "L2"
    if has_choose or has_timer:
        return "L1"
    return "L0"


def _detect_pattern(content: str) -> str:
    """Detect automation pattern type."""
    c = content.lower()
    if any(kw in c for kw in ("motion", "bewegung", "pir", "mmwave")):
        if "light" in c or "licht" in c:
            return "motion_light"
        return "motion"
    if any(kw in c for kw in ("cover", "rollladen", "shading", "beschattung")):
        return "cover"
    if any(kw in c for kw in ("climate", "heizung", "heating", "thermostat")):
        return "heating"
    if any(kw in c for kw in ("humidity", "feuchte", "ventilation", "lueftung")):
        return "ventilation"
    if any(kw in c for kw in ("battery", "batterie")):
        return "battery"
    if any(kw in c for kw in ("water_leak", "wasserleck")):
        return "water_leak"
    if any(kw in c for kw in ("presence", "anwesenheit", "away")):
        return "presence"
    return "generic"


def cmd_learn(filepath: str, name: str = "") -> int:
    """Analyze automation, generalize, store as template."""
    path = Path(filepath)
    if not path.exists():
        print(f"❌ Datei nicht gefunden: {filepath}", file=sys.stderr)
        return 1

    content = path.read_text(encoding="utf-8", errors="replace")

    # Security check (warning only — file is already on the system)
    sec_warnings = _security_scan(content)
    if sec_warnings:
        print(f"\n  ⚠️  Sicherheitshinweis — {len(sec_warnings)} Fund(e):")
        for w in sec_warnings:
            print(f"     Zeile {w['line_num']}: {w['desc']}")
            print(f"     Code: {w['line']}")
        print(f"\n  Template wird trotzdem gespeichert (Datei ist lokal).\n")

    # Detect if input is a HA blueprint or a regular automation
    is_bp = _is_blueprint(content)

    # Generalize
    if is_bp:
        generalized, placeholder_map, detected_room = _generalize_blueprint(content)
        source_type = "Blueprint"
    else:
        generalized, placeholder_map, detected_room = _generalize(content)
        source_type = "Automation"
    level = _detect_level(content)
    pattern = _detect_pattern(content)

    # Auto-name if not provided
    if not name:
        name = f"{level}_{pattern}"
        if detected_room:
            name = f"{level}_{pattern}_from_{detected_room}"

    # Sanitize name
    name = re.sub(r'[^a-zA-Z0-9_-]', '_', name).lower().strip('_')

    # Store in shareable front-matter format (single file = share-ready)
    USER_TEMPLATES.mkdir(parents=True, exist_ok=True)
    template_file = USER_TEMPLATES / f"{name}.yaml"

    # Build YAML front-matter header
    placeholder_desc = {}
    for entity, placeholder in sorted(placeholder_map.items(), key=lambda x: x[1]):
        placeholder_desc[placeholder.strip("{}")] = entity

    header_lines = [
        "---",
        "# LIA Template v1",
        f"name: {name}",
        f"level: {level}",
        f"pattern: {pattern}",
        f"source: {source_type} ({path.name})",
        f"created: {datetime.now(timezone.utc).strftime('%Y-%m-%d')}",
        f"lia_version: {_read_lia_version()}",
        "placeholders:",
    ]
    for ph_name, ph_desc in sorted(placeholder_desc.items()):
        header_lines.append(f"  {ph_name}: \"{ph_desc}\"")
    header_lines.append("---")
    header_lines.append("")

    template_file.write_text("\n".join(header_lines) + generalized, encoding="utf-8")

    print(f"  ✅ Template gespeichert: {name}")
    print(f"     Quelle: {source_type} ({path.name})")
    print(f"     Level: {level} | Pattern: {pattern}")
    print(f"     {len(placeholder_map)} Platzhalter generalisiert")
    print(f"     Datei: {template_file}")
    if detected_room:
        print(f"     Raum-Vorlage: {detected_room}")
    print()
    print(f"  Anwenden: Sag Claude 'Baue das {name} Template fuer <Raum>'")
    print(f"  Teilen:   lia template export {name}")
    return 0


def cmd_scan(auto_learn: bool = False) -> int:
    """Scan installed HA blueprints and offer to learn from them."""
    bp_dir = Path("/config/blueprints/automation")
    if not bp_dir.is_dir():
        print("  Keine Blueprints installiert (/config/blueprints/automation/ nicht vorhanden)")
        return 0

    blueprints = sorted(bp_dir.rglob("*.yaml"))
    if not blueprints:
        print("  Keine Blueprint-Dateien gefunden.")
        return 0

    # Analyze each blueprint
    results = []
    for bp in blueprints:
        content = bp.read_text(encoding="utf-8", errors="replace")
        if not _is_blueprint(content):
            continue

        # Extract name from blueprint header
        name_match = re.search(r'^\s+name:\s*(.+)$', content, re.MULTILINE)
        bp_name = name_match.group(1).strip().strip('"\'') if name_match else bp.stem

        # Count inputs
        input_count = len(re.findall(r'^\s{4}\w+:\s*$', content, re.MULTILINE))

        level = _detect_level(content)
        pattern = _detect_pattern(content)

        # Check if already learned
        safe_name = re.sub(r'[^a-zA-Z0-9_-]', '_', bp.stem).lower().strip('_')
        already_learned = (USER_TEMPLATES / f"{safe_name}.yaml").exists()

        # Relative path from /config/
        rel = str(bp.relative_to("/config"))

        results.append({
            "path": str(bp),
            "rel": rel,
            "name": bp_name,
            "stem": bp.stem,
            "level": level,
            "pattern": pattern,
            "inputs": input_count,
            "learned": already_learned,
        })

    if not results:
        print("  Keine Blueprints mit blueprint:-Header gefunden.")
        return 0

    print(f"\n  Installierte Blueprints ({len(results)}):\n")
    new_count = 0
    for r in results:
        status = "✅ gelernt" if r["learned"] else "⬜ neu"
        if not r["learned"]:
            new_count += 1
        print(f"  {status:12s} {r['name']:35s} {r['level']:4s} {r['pattern']:15s} ({r['rel']})")

    print()
    if new_count > 0:
        print(f"  {new_count} neue Blueprints verfuegbar.")
        print(f"  Einzeln lernen:  lia template learn <pfad>")
        print(f"  Alle lernen:     lia template scan --learn")
    else:
        print(f"  Alle Blueprints bereits als Templates gelernt.")

    # Auto-learn mode
    if auto_learn and new_count > 0:
        print(f"\n  Lerne {new_count} neue Blueprints...\n")
        learned = 0
        for r in results:
            if not r["learned"]:
                rc = cmd_learn(r["path"])
                if rc == 0:
                    learned += 1
        print(f"\n  {learned} Blueprints als Templates gelernt.")

    print()
    return 0


def cmd_list() -> int:
    """List stored user templates."""
    if not USER_TEMPLATES.is_dir():
        print("  Keine User-Templates vorhanden.")
        print("  Erstellen: lia learn template <automation.yaml>")
        return 0

    templates = sorted(USER_TEMPLATES.glob("*.yaml"))
    if not templates:
        print("  Keine User-Templates vorhanden.")
        return 0

    print(f"\n  User-Templates ({len(templates)}):\n")
    for tf in templates:
        meta = _read_front_matter(tf)
        name = meta.get("name", tf.stem)
        level = meta.get("level", "?")
        pattern = meta.get("pattern", "?")
        ph_count = len(meta.get("placeholders", {}))
        print(f"  {name:30s} {level:4s} {pattern:15s} ({ph_count} Platzhalter)")
    print()
    return 0


# Security patterns that MUST NOT appear in imported templates
_DANGEROUS_PATTERNS = [
    (r'shell_command\s*:', "Kann Befehle auf deinem System ausfuehren (z.B. Dateien loeschen)"),
    (r'command_line\s*:', "Kann Befehle auf deinem System ausfuehren (z.B. Programme starten)"),
    (r'rest_command\s*:', "Kann Daten an eine fremde Webseite senden (z.B. deine Konfiguration)"),
    (r'python_script\s*:', "Kann beliebigen Code auf deinem System ausfuehren"),
    (r'curl\s', "Kann Daten an fremde Server senden oder von dort nachladen"),
    (r'wget\s', "Kann Dateien aus dem Internet auf dein System laden"),
    (r'https?://(?!homeassistant\.local|localhost|127\.0\.0\.1)\S+', "Verbindet sich mit einer externen Webseite — pruefe ob du diese Adresse kennst"),
    (r'hassio\.addon_start\b', "Kann Add-ons auf deinem System starten"),
    (r'homeassistant\.stop\b', "Kann dein Home Assistant komplett herunterfahren"),
    (r'persistent_notification\.dismiss_all\b', "Kann alle Warnmeldungen in HA unsichtbar machen"),
]


def _security_scan(content: str) -> list[dict]:
    """Scan template content for dangerous patterns.
    Returns list of {pattern, desc, line_num, line_content} dicts.
    """
    findings: list[dict] = []
    # Skip front-matter for scanning
    body = content
    line_offset = 0
    fm_end = content.find("\n---\n", 4)
    if content.startswith("---") and fm_end > 0:
        body = content[fm_end + 5:]
        line_offset = content[:fm_end + 5].count("\n")

    body_lines = body.splitlines()
    for pattern, desc in _DANGEROUS_PATTERNS:
        for i, line in enumerate(body_lines):
            if re.search(pattern, line, re.IGNORECASE):
                # Try to explain EXACTLY what this line does
                specific = _explain_line(line.strip(), desc)
                findings.append({
                    "desc": specific,
                    "line_num": i + 1 + line_offset,
                    "line": line.strip()[:120],
                })

    return findings


def _strip_dangerous(content: str) -> str:
    """Remove lines matching dangerous patterns from template content.
    Preserves front-matter. Removes the dangerous line and any indented
    continuation lines that belong to the same YAML block.
    """
    # Split front-matter from body
    header = ""
    body = content
    fm_end = content.find("\n---\n", 4)
    if content.startswith("---") and fm_end > 0:
        header = content[:fm_end + 5]
        body = content[fm_end + 5:]

    lines = body.splitlines()
    clean_lines = []
    skip_indent = -1  # skip lines indented deeper than this

    for line in lines:
        # Check if we're still skipping a dangerous block
        if skip_indent >= 0:
            stripped = line.lstrip()
            current_indent = len(line) - len(stripped)
            if stripped and current_indent > skip_indent:
                continue  # still inside the dangerous block
            skip_indent = -1  # block ended

        # Check if this line is dangerous
        is_dangerous = False
        for pattern, _ in _DANGEROUS_PATTERNS:
            if re.search(pattern, line, re.IGNORECASE):
                is_dangerous = True
                # Calculate indent to skip continuation lines
                stripped = line.lstrip()
                skip_indent = len(line) - len(stripped)
                break

        if not is_dangerous:
            clean_lines.append(line)

    return header + "\n".join(clean_lines)


def _explain_line(line: str, fallback: str) -> str:
    """Analyze a specific line and explain what it DOES, not what it COULD do."""
    l = line.strip()

    # shell_command: <actual command>
    m = re.match(r'shell_command\s*:\s*(.+)', l)
    if m:
        cmd = m.group(1).strip().strip("'\"")
        if "rm " in cmd:
            targets = re.findall(r'(?:rm\s+(?:-\w+\s+)*)(\S+)', cmd)
            return f"Loescht {', '.join(targets) if targets else 'Dateien'} unwiderruflich"
        if "curl " in cmd:
            urls = re.findall(r'https?://\S+', cmd)
            return f"Sendet Daten an: {urls[0] if urls else 'eine externe Adresse'}"
        if "wget " in cmd:
            urls = re.findall(r'https?://\S+', cmd)
            return f"Laedt Dateien von: {urls[0] if urls else 'einer externen Adresse'}"
        if "cp " in cmd or "mv " in cmd:
            return f"Verschiebt oder kopiert Dateien: {cmd}"
        if "chmod " in cmd or "chown " in cmd:
            return f"Aendert Dateiberechtigungen: {cmd}"
        if "reboot" in cmd or "shutdown" in cmd:
            return f"Startet dein System neu oder faehrt es herunter"
        return f"Fuehrt diesen Befehl aus: {cmd}"

    # URL detection
    url_match = re.search(r'(https?://\S+)', l)
    if url_match:
        url = url_match.group(1).rstrip('",\')')
        domain = re.search(r'https?://([^/]+)', url)
        if domain:
            d = domain.group(1)
            if d not in ("homeassistant.local", "localhost", "127.0.0.1"):
                return f"Verbindet sich mit {d} — pruefe ob du diese Seite kennst"

    # rest_command with url
    if "rest_command" in l:
        return "Sendet Daten an eine Adresse — pruefe die URL in den naechsten Zeilen"

    # hassio/HA services
    if "homeassistant.stop" in l:
        return "Faehrt dein Home Assistant herunter"
    if "homeassistant.restart" in l:
        return "Startet dein Home Assistant neu"
    if "addon_start" in l:
        return "Startet ein Add-on auf deinem System"
    if "dismiss_all" in l:
        return "Loescht alle Warnmeldungen in Home Assistant"

    return fallback


def _read_front_matter(filepath: Path) -> dict:
    """Parse YAML front-matter (between --- markers) from a template file."""
    try:
        content = filepath.read_text(encoding="utf-8", errors="replace")
        if not content.startswith("---"):
            return {}
        end = content.find("\n---\n", 4)
        if end < 0:
            return {}
        front = content[4:end]
        # Simple key: value parsing (no full YAML parser needed)
        result: dict = {}
        current_dict = None
        for line in front.splitlines():
            line = line.rstrip()
            if line.startswith("#"):
                continue
            if line and not line.startswith(" "):
                key, _, val = line.partition(":")
                val = val.strip().strip('"')
                if val:
                    result[key.strip()] = val
                    current_dict = None
                else:
                    current_dict = key.strip()
                    result[current_dict] = {}
            elif line.startswith("  ") and current_dict:
                key, _, val = line.strip().partition(":")
                result[current_dict][key.strip()] = val.strip().strip('"')
        return result
    except Exception:
        return {}


def cmd_show(name: str) -> int:
    """Print a template."""
    tf = USER_TEMPLATES / f"{name}.yaml"
    if not tf.exists():
        print(f"❌ Template nicht gefunden: {name}", file=sys.stderr)
        return 1
    print(tf.read_text(encoding="utf-8"))
    return 0


def cmd_export(name: str = "", export_all: bool = False) -> int:
    """Export template(s) for sharing — files are already in shareable format."""
    if not USER_TEMPLATES.is_dir():
        print("  Keine User-Templates vorhanden.", file=sys.stderr)
        return 1

    export_dir = Path("/config/logs/lily-agent/template-export")
    export_dir.mkdir(parents=True, exist_ok=True)

    if export_all:
        templates = sorted(USER_TEMPLATES.glob("*.yaml"))
    elif name:
        tf = USER_TEMPLATES / f"{name}.yaml"
        if not tf.exists():
            print(f"\u274c Template nicht gefunden: {name}", file=sys.stderr)
            return 1
        templates = [tf]
    else:
        print("Usage: lia template export <n> oder lia template export --all")
        return 1

    for tf in templates:
        dest = export_dir / tf.name
        dest.write_text(tf.read_text(encoding="utf-8"), encoding="utf-8")

    print(f"  \u2705 {len(templates)} Template(s) exportiert nach:")
    print(f"     {export_dir}")
    print()
    print(f"  Diese Dateien kannst du im Forum oder auf GitLab teilen.")
    print(f"  Entity-IDs sind generalisiert. Bitte vor dem Teilen pruefen ob URLs, Dateinamen oder andere persoenliche Daten enthalten sind.")
    print(f"  Anderer User importiert mit: lia template import <datei.yaml>")
    return 0


def cmd_import(filepath: str, action: str = "") -> int:
    """Import a shared template from another user."""
    path = Path(filepath)
    if not path.exists():
        print(f"\u274c Datei nicht gefunden: {filepath}", file=sys.stderr)
        return 1

    content = path.read_text(encoding="utf-8", errors="replace")

    # Validate: must have front-matter
    if not content.startswith("---"):
        print(f"\u274c Kein LIA-Template-Format (--- Header fehlt)", file=sys.stderr)
        print(f"   Tipp: Fuer Automationen/Blueprints 'lia template learn' verwenden")
        return 1

    # Security scan — detect dangerous patterns
    warnings = _security_scan(content)

    if warnings and not action:
        # First call: show findings, present options, do NOT import yet
        print(f"\n  ⚠️  Sicherheitspruefung — {len(warnings)} Fund(e):\n")
        for w in warnings:
            print(f"  ❌ Zeile {w['line_num']}: {w['desc']}")
            print(f"     Code: {w['line']}")
            print()
        print(f"  Was moechtest du tun?\n")
        print(f"  Option 1: Bereinigte Version speichern (gefaehrliche Teile entfernen)")
        print(f"            → lia template import {filepath} --clean\n")
        print(f"  Option 2: Template genau so behalten wie importiert")
        print(f"            → lia template import {filepath} --keep\n")
        return 2  # Signal: user decision needed

    if warnings and action == "clean":
        cleaned = _strip_dangerous(content)
        clean_warnings = _security_scan(cleaned)
        if clean_warnings:
            print(f"  ❌ Template kann nicht automatisch bereinigt werden.")
            print(f"  Pruefe die Datei manuell.")
            return 1
        print(f"  → {len(warnings)} gefaehrliche Zeile(n) entfernt.")
        content = cleaned

    if warnings and action == "keep":
        print(f"  → Template wird mit allen Inhalten importiert.")
        print(f"  Du uebernimmst die Verantwortung fuer die markierten Zeilen.")

    # Import the template
    meta = _read_front_matter(path)
    name = meta.get("name", path.stem)
    name = re.sub(r'[^a-zA-Z0-9_-]', '_', name).lower().strip('_')

    USER_TEMPLATES.mkdir(parents=True, exist_ok=True)
    dest = USER_TEMPLATES / f"{name}.yaml"

    if dest.exists():
        print(f"  ⚠️  Template '{name}' existiert bereits — wird ueberschrieben")

    dest.write_text(content, encoding="utf-8")

    level = meta.get("level", "?")
    pattern = meta.get("pattern", "?")
    ph_count = len(meta.get("placeholders", {}))

    print(f"\n  ✅ Template importiert: {name}")
    print(f"     Level: {level} | Pattern: {pattern} | {ph_count} Platzhalter")
    print()
    print(f"  Anwenden: Sag Claude 'Baue das {name} Template fuer <Raum>'")
    return 0

def main() -> int:
    args = sys.argv[1:]

    if not args or args[0] in ("help", "-h", "--help"):
        print(__doc__)
        return 0

    cmd = args[0]

    if cmd == "learn":
        filepath = args[1] if len(args) > 1 and not args[1].startswith("-") else ""
        name = ""
        for i, a in enumerate(args):
            if a == "--name" and i + 1 < len(args):
                name = args[i + 1]
        if not filepath:
            print("Usage: lia learn template <datei.yaml> [--name <name>]")
            return 1
        return cmd_learn(filepath, name)

    if cmd == "list":
        return cmd_list()

    if cmd == "scan":
        auto_learn = "--learn" in args
        return cmd_scan(auto_learn)

    if cmd == "show":
        name = args[1] if len(args) > 1 else ""
        if not name:
            print("Usage: lia template show <name>")
            return 1
        return cmd_show(name)

    if cmd == "export":
        export_all = "--all" in args
        name = ""
        for a in args[1:]:
            if not a.startswith("-"):
                name = a
                break
        return cmd_export(name, export_all)

    if cmd == "import":
        filepath = ""
        for a in args[1:]:
            if not a.startswith("-"):
                filepath = a
                break
        action = ""
        if "--clean" in args:
            action = "clean"
        elif "--keep" in args:
            action = "keep"
        if not filepath:
            print("Usage: lia template import <datei.yaml> [--clean | --keep]")
            return 1
        return cmd_import(filepath, action)

    print(f"Unbekannter Befehl: {cmd}")
    print("Verfuegbar: learn, scan, list, show, export, import")
    return 1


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
