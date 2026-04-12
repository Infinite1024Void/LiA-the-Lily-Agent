#!/usr/bin/env python3
"""lia_syntax_upgrade.py -- Bulk-Scanner fuer deprecated HA YAML Syntax.

Scannt automations.yaml, scripts.yaml, template.yaml + packages/
nach veralteter Syntax (AP-04). Optional auch blueprints/.
Generiert search/replace Patch-Bloecke zur Review durch den Nutzer.
Kein automatisches Schreiben -- Patches werden nur angezeigt.

Kontextbewusst: platform: wird nur in Trigger-Bloecken ersetzt,
service: nur in Action-Bloecken. Kein blindes Suchen/Ersetzen.

Usage:
  python3 lia_syntax_upgrade.py              (scannt /config)
  python3 lia_syntax_upgrade.py /config --json
  python3 lia_syntax_upgrade.py /config --patches
  python3 lia_syntax_upgrade.py /config --include-blueprints

Erkannte Patterns -- Auto-Patch (AP-04 + Plural + data_template):
  R1-R6:  platform: X     -> trigger: X     (nur in trigger-Bloecken)
  R7:     service: x.y    -> action: x.y    (nur in action-Bloecken)
  R8:     data_template:  -> data:          (ueberall)
  R9:     trigger:        -> triggers:      (Top-Level Block-Key)
  R10:    action:         -> actions:       (Top-Level Block-Key)

Advisory-only (kein Auto-Patch):
  A1: value_template: (kontextabhaengig, manuelle Pruefung noetig)
  A2: condition: -> conditions: (False-Positive-Risiko bei verschachteltem condition:)
  A3: service_data: -> data: (nur in Automations, nicht in Dashboard-Cards)
  A4: initial_state: (deprecated, state-restore ist der moderne Ansatz)

Exit 0 = keine Findings. Exit 2 = Findings vorhanden.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional


# ---------------------------------------------------------------------------
# Data model
# ---------------------------------------------------------------------------

@dataclass
class Finding:
    file: str
    line_num: int
    rule: str
    severity: str  # AP-04 severity
    old_text: str
    new_text: str
    context_before: str = ""
    context_after: str = ""
    automation_id: str = ""

@dataclass
class Advisory:
    file: str
    line_num: int
    code: str
    message: str
    line_text: str
    automation_id: str = ""

@dataclass
class ScanResult:
    findings: list[Finding] = field(default_factory=list)
    advisories: list[Advisory] = field(default_factory=list)
    files_scanned: int = 0
    automations_scanned: int = 0


# ---------------------------------------------------------------------------
# Context tracker -- knows if we're in trigger/action/condition block
# ---------------------------------------------------------------------------

class YAMLContext:
    """Track YAML block context via indentation."""

    def __init__(self):
        self.reset()

    def reset(self):
        self._in_trigger = False
        self._in_action = False
        self._in_condition = False
        self._block_indent: Optional[int] = None
        self._current_automation_id = ""

    def update(self, line: str, line_num: int):
        """Update context based on current line."""
        stripped = line.rstrip()
        if not stripped or stripped.startswith("#"):
            return

        indent = len(line) - len(line.lstrip())

        # Top-level automation keys (- id:, - alias:) reset context
        id_match = re.match(r'^(\s*)-\s+id:\s*["\']?([^"\']+)', line)
        if id_match:
            self._current_automation_id = id_match.group(2).strip()

        alias_match = re.match(r'^(\s*)-\s+alias:\s*["\']?([^"\']+)', line)
        if alias_match and not self._current_automation_id:
            self._current_automation_id = alias_match.group(2).strip()

        # Template sensor name tracking (for template.yaml)
        name_match = re.match(r'^(\s*)-?\s*name:\s*["\']?([^"\']+)', line)
        if name_match and not self._current_automation_id:
            self._current_automation_id = name_match.group(2).strip()

        # Detect block-level keys that set context
        # trigger/action/sequence/condition at automation/script-child level
        trigger_match = (re.match(r'^(\s+)triggers?:\s*$', line)
                         or re.match(r'^(\s*)-?\s*triggers?:\s*$', line))
        action_match = (re.match(r'^(\s+)actions?:\s*$', line)
                        or re.match(r'^(\s*)-?\s*actions?:\s*$', line)
                        or re.match(r'^(\s+)sequence:\s*$', line))
        condition_match = (re.match(r'^(\s+)conditions?:\s*$', line)
                           or re.match(r'^(\s*)-?\s*conditions?:\s*$', line))

        if trigger_match:
            self._in_trigger = True
            self._in_action = False
            self._in_condition = False
            self._block_indent = indent
            return

        if action_match:
            self._in_trigger = False
            self._in_action = True
            self._in_condition = False
            self._block_indent = indent
            return

        if condition_match:
            self._in_trigger = False
            self._in_action = False
            self._in_condition = True
            self._block_indent = indent
            return

        # If we hit another top-level key at same or lower indent, reset
        if self._block_indent is not None and indent <= self._block_indent:
            key_match = re.match(r'^(\s*)(\w+):\s*', line)
            if key_match and key_match.group(2) not in (
                "trigger", "triggers", "action", "actions",
                "condition", "conditions", "sequence",
            ):
                if not line.lstrip().startswith("-"):
                    self._in_trigger = False
                    self._in_action = False
                    self._in_condition = False
                    self._block_indent = None

    @property
    def in_trigger(self) -> bool:
        return self._in_trigger

    @property
    def in_action(self) -> bool:
        return self._in_action

    @property
    def automation_id(self) -> str:
        return self._current_automation_id


# ---------------------------------------------------------------------------
# Pattern matchers
# ---------------------------------------------------------------------------

# R1-R6: platform: X -> trigger: X (in trigger blocks)
PLATFORM_REPLACEMENTS = {
    "state": "R1",
    "time": "R2",
    "numeric_state": "R3",
    "homeassistant": "R4",
    "event": "R5",
    "template": "R6",
    "time_pattern": "R2b",
    "mqtt": "R5b",
    "webhook": "R5c",
    "device": "R5d",
    "zone": "R5e",
    "geo_location": "R5f",
    "sun": "R5g",
    "tag": "R5h",
    "persistent_notification": "R5i",
    "calendar": "R5j",
    "conversation": "R5k",
}

PLATFORM_RE = re.compile(r'^(\s*)-?\s*platform:\s+(\S+)\s*$')

# R7: service: domain.service -> action: domain.service (in action blocks)
SERVICE_RE = re.compile(r'^(\s*)-?\s*service:\s+(\S+)\s*$')

# R8: data_template: -> data: (anywhere)
DATA_TEMPLATE_RE = re.compile(r'^(\s*)-?\s*data_template:\s*$')

# R9/R10: singular block keys -> plural (top-level, no list prefix, empty value)
SINGULAR_TRIGGER_RE = re.compile(r'^(\s+)trigger:\s*$')
SINGULAR_ACTION_RE = re.compile(r'^(\s+)action:\s*$')
SINGULAR_CONDITION_RE = re.compile(r'^(\s+)condition:\s*$')

# Advisory patterns
VALUE_TEMPLATE_RE = re.compile(r'^(\s*)value_template:\s*')
SERVICE_DATA_RE = re.compile(r'^(\s*)-?\s*service_data:\s*$')
INITIAL_STATE_RE = re.compile(r'^(\s*)-?\s*initial_state:\s*')


def scan_lines(lines: list[str], filepath: str) -> tuple[list[Finding], list[Advisory]]:
    """Scan lines for deprecated patterns. Returns findings and advisories."""
    findings: list[Finding] = []
    advisories: list[Advisory] = []
    ctx = YAMLContext()

    for i, line in enumerate(lines):
        line_num = i + 1
        ctx.update(line, line_num)

        stripped = line.rstrip()
        if not stripped or stripped.lstrip().startswith("#"):
            continue

        # Context lines for search/replace uniqueness
        ctx_before = lines[i - 1].rstrip() if i > 0 else ""
        ctx_after = lines[i + 1].rstrip() if i < len(lines) - 1 else ""

        # --- R9: trigger: -> triggers: (top-level block key) ---
        m = SINGULAR_TRIGGER_RE.match(line)
        if m and not line.lstrip().startswith("-"):
            new_line = stripped.replace("trigger:", "triggers:", 1)
            findings.append(Finding(
                file=filepath, line_num=line_num, rule="R9",
                severity="MITTEL", old_text=stripped, new_text=new_line,
                context_before=ctx_before, context_after=ctx_after,
                automation_id=ctx.automation_id,
            ))
            continue

        # --- R10: action: -> actions: (top-level block key) ---
        m = SINGULAR_ACTION_RE.match(line)
        if m and not line.lstrip().startswith("-"):
            new_line = stripped.replace("action:", "actions:", 1)
            findings.append(Finding(
                file=filepath, line_num=line_num, rule="R10",
                severity="MITTEL", old_text=stripped, new_text=new_line,
                context_before=ctx_before, context_after=ctx_after,
                automation_id=ctx.automation_id,
            ))
            continue

        # --- A2: condition: -> conditions: (advisory only) ---
        m = SINGULAR_CONDITION_RE.match(line)
        if m and not line.lstrip().startswith("-"):
            advisories.append(Advisory(
                file=filepath, line_num=line_num, code="A2",
                message="condition: -> conditions: (pruefen: verschachteltes condition: condition: ?)",
                line_text=stripped, automation_id=ctx.automation_id,
            ))
            continue

        # --- R1-R6: platform: -> trigger: (only in trigger blocks) ---
        m = PLATFORM_RE.match(line)
        if m and ctx.in_trigger:
            platform_type = m.group(2)
            if platform_type in PLATFORM_REPLACEMENTS:
                rule = PLATFORM_REPLACEMENTS[platform_type]
                new_line = stripped.replace("platform:", "trigger:", 1)
                findings.append(Finding(
                    file=filepath, line_num=line_num, rule=rule,
                    severity="MITTEL", old_text=stripped, new_text=new_line,
                    context_before=ctx_before, context_after=ctx_after,
                    automation_id=ctx.automation_id,
                ))
            continue

        # --- R7: service: -> action: (only in action blocks) ---
        m = SERVICE_RE.match(line)
        if m and ctx.in_action:
            service_name = m.group(2)
            if "." in service_name:
                new_line = stripped.replace("service:", "action:", 1)
                findings.append(Finding(
                    file=filepath, line_num=line_num, rule="R7",
                    severity="MITTEL", old_text=stripped, new_text=new_line,
                    context_before=ctx_before, context_after=ctx_after,
                    automation_id=ctx.automation_id,
                ))
            continue

        # --- R8: data_template: -> data: (anywhere) ---
        m = DATA_TEMPLATE_RE.match(line)
        if m:
            new_line = stripped.replace("data_template:", "data:", 1)
            findings.append(Finding(
                file=filepath, line_num=line_num, rule="R8",
                severity="MITTEL", old_text=stripped, new_text=new_line,
                context_before=ctx_before, context_after=ctx_after,
                automation_id=ctx.automation_id,
            ))
            continue

        # --- Advisories (no auto-fix) ---

        m = VALUE_TEMPLATE_RE.match(line)
        if m:
            advisories.append(Advisory(
                file=filepath, line_num=line_num, code="A1",
                message="value_template: -- manual review needed (context-dependent)",
                line_text=stripped, automation_id=ctx.automation_id,
            ))
            continue

        m = SERVICE_DATA_RE.match(line)
        if m:
            advisories.append(Advisory(
                file=filepath, line_num=line_num, code="A3",
                message="service_data: -> data: (deprecated, aber auch in Lovelace gueltig)",
                line_text=stripped, automation_id=ctx.automation_id,
            ))
            continue

        m = INITIAL_STATE_RE.match(line)
        if m:
            advisories.append(Advisory(
                file=filepath, line_num=line_num, code="A4",
                message="initial_state: deprecated -- entfernen fuer State-Restore",
                line_text=stripped, automation_id=ctx.automation_id,
            ))

    return findings, advisories


# ---------------------------------------------------------------------------
# File discovery
# ---------------------------------------------------------------------------

def find_yaml_files(config_dir: Path, include_blueprints: bool = False) -> list[Path]:
    """Find automation, script, template and package YAML files."""
    files: list[Path] = []

    for name in ("automations.yaml", "scripts.yaml", "template.yaml"):
        f = config_dir / name
        if f.exists():
            files.append(f)

    pkg_dir = config_dir / "packages"
    if pkg_dir.is_dir():
        for f in sorted(pkg_dir.rglob("*.yaml")):
            files.append(f)

    if include_blueprints:
        bp_dir = config_dir / "blueprints"
        if bp_dir.is_dir():
            for f in sorted(bp_dir.rglob("*.yaml")):
                files.append(f)

    return files


# ---------------------------------------------------------------------------
# Main scanner
# ---------------------------------------------------------------------------

def scan(config_dir: Path, include_blueprints: bool = False) -> ScanResult:
    """Scan config directory for deprecated syntax."""
    result = ScanResult()
    files = find_yaml_files(config_dir, include_blueprints)

    for filepath in files:
        try:
            text = filepath.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as e:
            print(f"WARN:  Skip {filepath}: {e}", file=sys.stderr)
            continue

        lines = text.splitlines()
        result.files_scanned += 1
        result.automations_scanned += sum(
            1 for l in lines if re.match(r'^\s*-\s+id:', l)
        )

        findings, advisories = scan_lines(lines, str(filepath))
        result.findings.extend(findings)
        result.advisories.extend(advisories)

    return result


# ---------------------------------------------------------------------------
# Output formatters
# ---------------------------------------------------------------------------

RULE_DESCRIPTIONS = {
    "R1": "platform: state -> trigger: state",
    "R2": "platform: time -> trigger: time",
    "R2b": "platform: time_pattern -> trigger: time_pattern",
    "R3": "platform: numeric_state -> trigger: numeric_state",
    "R4": "platform: homeassistant -> trigger: homeassistant",
    "R5": "platform: event -> trigger: event",
    "R5b": "platform: mqtt -> trigger: mqtt",
    "R5c": "platform: webhook -> trigger: webhook",
    "R5d": "platform: device -> trigger: device",
    "R5e": "platform: zone -> trigger: zone",
    "R5f": "platform: geo_location -> trigger: geo_location",
    "R5g": "platform: sun -> trigger: sun",
    "R5h": "platform: tag -> trigger: tag",
    "R5i": "platform: persistent_notification -> trigger: persistent_notification",
    "R5j": "platform: calendar -> trigger: calendar",
    "R5k": "platform: conversation -> trigger: conversation",
    "R6": "platform: template -> trigger: template",
    "R7": "service: -> action:",
    "R8": "data_template: -> data:",
    "R9": "trigger: -> triggers: (block key)",
    "R10": "action: -> actions: (block key)",
}


def format_text(result: ScanResult) -> str:
    """Format findings as readable patch blocks."""
    out: list[str] = []
    out.append("=" * 70)
    out.append("LIA SYNTAX UPGRADE -- Scan Report")
    out.append("=" * 70)
    out.append(f"Files scanned:       {result.files_scanned}")
    out.append(f"Automations found:   {result.automations_scanned}")
    out.append(f"Findings (auto-fix): {len(result.findings)}")
    out.append(f"Advisories (manual): {len(result.advisories)}")
    out.append("")

    if not result.findings and not result.advisories:
        out.append("OK: No deprecated syntax found.")
        return "\n".join(out)

    rule_counts: dict[str, int] = {}
    for f in result.findings:
        rule_counts[f.rule] = rule_counts.get(f.rule, 0) + 1

    out.append("--- Summary by Rule ---")
    for rule, count in sorted(rule_counts.items()):
        desc = RULE_DESCRIPTIONS.get(rule, rule)
        out.append(f"  {rule}: {count}x -- {desc}")
    out.append("")

    files: dict[str, list[Finding]] = {}
    for f in result.findings:
        files.setdefault(f.file, []).append(f)

    for filepath, ffindings in files.items():
        out.append(f"--- {filepath} ({len(ffindings)} findings) ---")
        out.append("")
        for f in ffindings:
            auto_label = f" [{f.automation_id}]" if f.automation_id else ""
            out.append(f"# L{f.line_num} | {f.rule} | {RULE_DESCRIPTIONS.get(f.rule, '')}{auto_label}")
            out.append(f"# search:")
            if f.context_before:
                out.append(f"#   (context) {f.context_before}")
            out.append(f"  {f.old_text}")
            out.append(f"# replace:")
            out.append(f"  {f.new_text}")
            out.append("")

    if result.advisories:
        out.append("--- Advisories (manual review) ---")
        for a in result.advisories:
            auto_label = f" [{a.automation_id}]" if a.automation_id else ""
            out.append(f"  {a.file}:{a.line_num} | {a.code} | {a.message}{auto_label}")
            out.append(f"    {a.line_text}")
        out.append("")

    return "\n".join(out)


def format_json(result: ScanResult) -> str:
    """Format as JSON for machine consumption."""
    data = {
        "summary": {
            "files_scanned": result.files_scanned,
            "automations_scanned": result.automations_scanned,
            "findings_count": len(result.findings),
            "advisories_count": len(result.advisories),
        },
        "findings": [
            {
                "file": f.file,
                "line": f.line_num,
                "rule": f.rule,
                "description": RULE_DESCRIPTIONS.get(f.rule, ""),
                "severity": f.severity,
                "old": f.old_text,
                "new": f.new_text,
                "automation_id": f.automation_id,
            }
            for f in result.findings
        ],
        "advisories": [
            {
                "file": a.file,
                "line": a.line_num,
                "code": a.code,
                "message": a.message,
                "text": a.line_text,
                "automation_id": a.automation_id,
            }
            for a in result.advisories
        ],
    }
    return json.dumps(data, indent=2, ensure_ascii=False)


def format_patches(result: ScanResult) -> str:
    """Format as Python patch script (safe string replacement, no sed)."""
    out: list[str] = []
    out.append("#!/usr/bin/env python3")
    out.append("# LIA Syntax Upgrade -- Patch Script")
    out.append("# Review each replacement before execution!")
    out.append("# Patches sind zeilennummern-basiert -- sicher in beliebiger Reihenfolge.")
    out.append("import pathlib, sys")
    out.append("")

    files: dict[str, list[Finding]] = {}
    for f in result.findings:
        files.setdefault(f.file, []).append(f)

    out.append("patches = [")
    for filepath, ffindings in files.items():
        out.append(f"    # --- {filepath} ---")
        for f in ffindings:
            out.append(f"    # L{f.line_num} | {f.rule} | {RULE_DESCRIPTIONS.get(f.rule, '')}")
            out.append(f"    ({f.line_num!r}, {filepath!r}, {f.old_text.strip()!r}, {f.new_text.strip()!r}),")
    out.append("]")
    out.append("")
    out.append("by_file: dict[str, list] = {}")
    out.append("for line_num, fp, old, new in patches:")
    out.append("    by_file.setdefault(fp, []).append((line_num, old, new))")
    out.append("")
    out.append("for fp, replacements in by_file.items():")
    out.append("    p = pathlib.Path(fp)")
    out.append("    lines = p.read_text(encoding='utf-8').splitlines(keepends=True)")
    out.append("    for line_num, old, new in replacements:")
    out.append("        idx = line_num - 1")
    out.append("        if 0 <= idx < len(lines) and old in lines[idx]:")
    out.append("            lines[idx] = lines[idx].replace(old, new, 1)")
    out.append("            print(f'  L{line_num} {fp}: OK')")
    out.append("        else:")
    out.append("            print(f'  L{line_num} {fp}: SKIP (not found)', file=sys.stderr)")
    out.append("    p.write_text(''.join(lines), encoding='utf-8')")
    out.append("")
    out.append('print("OK: Patches applied. Run: ha core check")')
    return "\n".join(out)


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(
        description="LIA Syntax Upgrade Scanner -- find deprecated HA YAML syntax"
    )
    parser.add_argument(
        "config_dir", nargs="?", type=Path, default=Path("/config"),
        help="Path to HA config directory (default: /config)",
    )
    parser.add_argument(
        "--json", action="store_true", dest="json_output",
        help="Output as JSON",
    )
    parser.add_argument(
        "--patches", "--fix", action="store_true",
        help="Output as sed patch script",
    )
    parser.add_argument(
        "--include-blueprints", action="store_true", dest="include_blueprints",
        help="Also scan blueprints/ (advisory-only recommended)",
    )
    args = parser.parse_args()

    config_dir = args.config_dir.resolve()
    if not config_dir.is_dir():
        print(f"ERR: Not a directory: {config_dir}", file=sys.stderr)
        sys.exit(1)

    result = scan(config_dir, args.include_blueprints)

    if args.json_output:
        print(format_json(result))
    elif args.patches:
        print(format_patches(result))
    else:
        print(format_text(result))

    sys.exit(0 if not result.findings else 2)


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
