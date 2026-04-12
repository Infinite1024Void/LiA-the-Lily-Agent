#!/usr/bin/env python3
"""lia_doc_check.py — Doc/Code alignment validator for lily-agent.

Validates that documentation and wiki match the actual code — both directions:
  1. Every command in code has a wiki entry
  2. Every command in wiki exists in code
  3. Subcommands and flags are cross-referenced

Usage:
  python3 lia_doc_check.py [--base <deploy-dir>] [--json]

Exit 0 = aligned. Exit 1 = discrepancies found.
"""

from __future__ import annotations

import json
import os
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


# ── Data Structures ──────────────────────────────────────────────────────────

@dataclass
class Command:
    name: str
    de_aliases: list[str] = field(default_factory=list)
    subcommands: list[str] = field(default_factory=list)
    flags: list[str] = field(default_factory=list)
    source_file: str = ""


@dataclass
class Finding:
    severity: str  # P1, P2, P3
    category: str  # CODE_NOT_DOCUMENTED, DOC_NOT_IN_CODE, FLAG_MISMATCH
    message: str
    command: str = ""
    file: str = ""


# ── Code Parser ──────────────────────────────────────────────────────────────

def parse_dispatcher(base: Path) -> dict[str, Command]:
    """Parse lily-agent dispatcher to extract all commands."""
    dispatcher = base / "lily-agent"
    if not dispatcher.exists():
        return {}

    text = dispatcher.read_text(encoding="utf-8", errors="replace")
    commands: dict[str, Command] = {}

    # 1. Authoritative command list: Claude Code Guard regex
    guard_match = re.search(r'\^\(([^)]+)\)\$', text)
    if guard_match:
        for cmd in guard_match.group(1).split("|"):
            cmd = cmd.strip()
            if cmd:
                commands[cmd] = Command(name=cmd, source_file="lily-agent")

    # 2. Extract DE→EN alias map from first case block
    alias_block = re.search(
        r'case "\$\{1:-\}" in\s*\n(.*?)esac',
        text, re.DOTALL
    )
    if alias_block:
        for m in re.finditer(r'(\w[-\w]*)\)\s+set -- "(\w[-\w]*)"', alias_block.group(1)):
            de_name, en_name = m.group(1), m.group(2)
            if en_name in commands:
                commands[en_name].de_aliases.append(de_name)

    # 3. Parse subcommands for namespace commands
    _parse_subcommands(base, commands)

    # 4. Parse flags from help text and command files
    _parse_flags(base, commands)

    return commands


def _parse_subcommands(base: Path, commands: dict[str, Command]) -> None:
    """Parse subcommands from namespace command files."""
    # hmip subcommands from dispatcher — parse inner case block
    dispatcher_text = (base / "lily-agent").read_text(encoding="utf-8", errors="replace")
    hmip_block = re.search(r'hmip\)\s*\n.*?case.*?in\s*\n(.*?)esac', dispatcher_text, re.DOTALL)
    if hmip_block and "hmip" in commands:
        for m in re.finditer(r'(\w[-\w]*)\)\s+_load', hmip_block.group(1)):
            commands["hmip"].subcommands.append(m.group(1))

    # fsm subcommands from lib/fsm.sh dispatch case
    fsm_lib = base / "lib" / "fsm.sh"
    if fsm_lib.exists() and "fsm" in commands:
        text = fsm_lib.read_text(encoding="utf-8", errors="replace")
        # Parse dispatch case entries (e.g. "    scan)" or "    area-model)")
        for m in re.finditer(r'^\s+([\w][-\w]*)\)\s*$', text, re.MULTILINE):
            sub = m.group(1)
            if sub not in ("*", "help", "hilfe") and sub not in commands["fsm"].subcommands:
                commands["fsm"].subcommands.append(sub)
        # Parse DE→EN aliases (e.g. 'FSM_CMD="smoke-test"')
        for m in re.finditer(r'FSM_CMD="([\w][-\w]*)"', text):
            sub = m.group(1)
            if sub not in commands["fsm"].subcommands:
                commands["fsm"].subcommands.append(sub)

    # cleanup subcommands from commands/cleanup.sh
    cleanup_sh = base / "commands" / "cleanup.sh"
    if cleanup_sh.exists() and "cleanup" in commands:
        text = cleanup_sh.read_text(encoding="utf-8", errors="replace")
        for m in re.finditer(r'(\w[-\w]*)\)\s*\n\s+_cleanup_load', text):
            sub = m.group(1)
            if sub not in commands["cleanup"].subcommands:
                commands["cleanup"].subcommands.append(sub)
        # Also gather (inline, no _cleanup_load)
        if "gather" not in commands["cleanup"].subcommands and "gather)" in text:
            commands["cleanup"].subcommands.append("gather")

    # memory subcommands from commands/memory/*.sh
    mem_dir = base / "commands" / "memory"
    if mem_dir.is_dir() and "memory" in commands:
        for f in sorted(mem_dir.glob("*.sh")):
            sub = f.stem
            if sub not in commands["memory"].subcommands:
                commands["memory"].subcommands.append(sub)

    # kennen subcommands from commands/kennen.sh
    kennen_sh = base / "commands" / "kennen.sh"
    if kennen_sh.exists() and "kennen" in commands:
        text = kennen_sh.read_text(encoding="utf-8", errors="replace")
        for m in re.finditer(r'--(\w+)\|(\w+)\)', text):
            sub = m.group(2)
            if sub not in commands["kennen"].subcommands:
                commands["kennen"].subcommands.append(sub)

    # battery subcommands from commands/battery.sh
    battery_sh = base / "commands" / "battery.sh"
    if battery_sh.exists() and "battery" in commands:
        text = battery_sh.read_text(encoding="utf-8", errors="replace")
        for m in re.finditer(r'(\w+)\)\s*\n\s+local _tool', text):
            sub = m.group(1)
            if sub not in commands["battery"].subcommands:
                commands["battery"].subcommands.append(sub)


def _parse_flags(base: Path, commands: dict[str, Command]) -> None:
    """Extract --flags from command files and Python tools."""
    cmd_dir = base / "commands"
    tool_dir = base / "tools"

    for cmd_name, cmd in commands.items():
        # Check shell command file
        candidates = [
            cmd_dir / f"{cmd_name}.sh",
            cmd_dir / cmd_name / "*.sh",
        ]
        for cand in candidates:
            for fpath in (base.glob(str(cand.relative_to(base)))
                          if "*" in str(cand) else ([cand] if cand.exists() else [])):
                text = fpath.read_text(encoding="utf-8", errors="replace")
                for m in re.finditer(r'--(\w[-\w]*)', text):
                    flag = f"--{m.group(1)}"
                    if flag not in cmd.flags and flag not in ("--force", "--help", "--"):
                        cmd.flags.append(flag)

        # Check associated Python tool(s)
        tool_patterns = [
            f"lia-{cmd_name}.py",
            f"lia_{cmd_name}.py",
            f"lia_{cmd_name.replace('-', '_')}.py",
        ]
        for pattern in tool_patterns:
            tool_path = tool_dir / pattern
            if tool_path.exists():
                text = tool_path.read_text(encoding="utf-8", errors="replace")
                # Only extract flags from argparse or sys.argv parsing
                for m in re.finditer(r'"(--\w[-\w]*)"', text):
                    flag = m.group(1)
                    if flag not in cmd.flags and flag not in ("--help",):
                        cmd.flags.append(flag)


# ── Wiki Parser ──────────────────────────────────────────────────────────────

def parse_wiki(base: Path) -> dict[str, dict[str, Any]]:
    """Parse wiki pages to extract documented commands."""
    wiki_dir = base / "wiki"
    if not wiki_dir.is_dir():
        return {}

    documented: dict[str, dict[str, Any]] = {}

    for fpath in sorted(wiki_dir.glob("*.md")):
        fname = fpath.name
        # Skip EN duplicates for coverage check (EN should mirror DE)
        if fname.endswith("-EN.md"):
            continue
        # Skip non-command pages
        if fname in ("home.md", "home_EN.md", "FAQ-Troubleshooting.md",
                      "FAQ-Troubleshooting-EN.md", "CCU-Tools.md", "CCU-Tools-EN.md"):
            continue

        text = fpath.read_text(encoding="utf-8", errors="replace")

        # Extract command name from H1 or filename
        h1 = re.search(r'^# (.+)', text, re.MULTILINE)
        title = h1.group(1).strip() if h1 else fname

        # Extract lia commands mentioned
        lia_cmds = set()
        for m in re.finditer(r'lia (\w[-\w]*)', text):
            lia_cmds.add(m.group(1))

        # Extract subcommands: "lia <cmd> <sub>" — only in code blocks or command lines
        subcmds = set()
        # Common words that appear after "lia <cmd>" but are NOT subcommands
        _stop_words = {
            # DE prose words
            "ist", "oder", "ein", "eine", "für", "alle", "nach", "bei", "mit",
            "vor", "nur", "wird", "kann", "nicht", "auch", "aber", "wenn",
            "dann", "hier", "dort", "auf", "aus", "von", "zum", "zur",
            "des", "dem", "den", "das", "die", "der", "sich", "ohne",
            "gebraucht", "verfügbar", "verwendet", "intern", "automatisch",
            "prüft", "zeigt", "nutzt", "macht", "gibt", "hat", "sein",
            "Identisch", "Persistentes", "Kompakte", "Maschinenlesbare",
            # EN prose words
            "the", "and", "to", "in", "for", "not", "can", "will", "is",
            "are", "was", "has", "had", "use", "run", "all", "via", "any",
            "needed", "available", "used", "internally", "automatically",
            "shows", "checks", "runs", "uses", "from", "with", "your",
            # Nouns that appear after "lia <cmd>" in prose
            "commands", "befehle", "werkzeuge", "tools", "version",
            "Battery", "Schedule", "Custom", "Automation", "System",
            "Entity", "Entities", "Integration", "Integrationen",
            "Config", "Dashboard", "Template", "Trigger", "Action",
        }
        for m in re.finditer(r'lia (\w[-\w]*)\s+(\w[-\w]*)', text):
            parent, sub = m.group(1), m.group(2)
            if not sub.startswith("--") and sub.lower() not in {w.lower() for w in _stop_words}:
                subcmds.add(f"{parent}.{sub}")

        # Extract flags
        flags = set()
        for m in re.finditer(r'(--\w[-\w]*)', text):
            flags.add(m.group(1))

        documented[fname] = {
            "title": title,
            "commands": lia_cmds,
            "subcommands": subcmds,
            "flags": flags,
            "file": str(fpath),
        }

    return documented


# ── Cross-Reference ──────────────────────────────────────────────────────────

def cross_reference(code_cmds: dict[str, Command],
                    wiki_docs: dict[str, dict],
                    base: Path) -> list[Finding]:
    """Cross-reference code commands against wiki documentation."""
    findings: list[Finding] = []

    # Wiki nicht im Deploy-Paket → Cross-Reference überspringen
    wiki_dir = base / "wiki"
    if not wiki_dir.is_dir() or not wiki_docs:
        return findings

    # Build set of all documented commands across all wiki pages
    all_documented_cmds: set[str] = set()
    for doc in wiki_docs.values():
        all_documented_cmds.update(doc["commands"])

    # Also check Befehle.md / Commands.md (the main reference)
    befehle = base / "wiki" / "Befehle.md"
    befehle_cmds: set[str] = set()
    if befehle.exists():
        text = befehle.read_text(encoding="utf-8", errors="replace")
        for m in re.finditer(r'lia (\w[-\w]*)', text):
            befehle_cmds.add(m.group(1))

    # Internal/meta commands that don't need wiki pages
    meta_cmds = {"help", "context", "collect", "setup", "migrate"}
    # Build complete set of DE aliases
    de_aliases: set[str] = set()
    for cmd in code_cmds.values():
        de_aliases.update(cmd.de_aliases)
    # All valid names (EN commands + DE aliases + meta)
    all_valid_names = set(code_cmds.keys()) | de_aliases | meta_cmds

    # ── Direction 1: Code → Wiki (every command should be documented) ──
    for cmd_name, cmd in sorted(code_cmds.items()):
        if cmd_name in meta_cmds or cmd_name in de_aliases:
            continue

        # Check if command is in any wiki page
        in_wiki = cmd_name in all_documented_cmds or cmd_name in befehle_cmds

        # Check if command has a dedicated wiki page (lia-<cmd>.md)
        has_page = any(
            f"lia-{cmd_name}" in fname
            for fname in wiki_docs
        )

        if not in_wiki and not has_page:
            findings.append(Finding(
                severity="P1",
                category="CODE_NOT_DOCUMENTED",
                message=f"Command '{cmd_name}' exists in code but not documented in any wiki page",
                command=cmd_name,
                file="lily-agent",
            ))
        elif not has_page and cmd_name not in ("learn", "collect", "context",
                                                 "setup", "migrate", "scan",
                                                 "syntax-upgrade", "token",
                                                 "sensor-lookup", "energy-check",
                                                 "impact", "inventory", "query",
                                                 "validate", "can-edit", "refcheck"):
            # Major commands should have dedicated pages
            findings.append(Finding(
                severity="P3",
                category="NO_DEDICATED_PAGE",
                message=f"Command '{cmd_name}' documented in Befehle.md but has no dedicated wiki/lia-{cmd_name}.md page",
                command=cmd_name,
                file="wiki/Befehle.md",
            ))

    # ── Direction 2: Wiki → Code (every documented command should exist) ──
    for fname, doc in wiki_docs.items():
        for cmd in doc["commands"]:
            if cmd in all_valid_names:
                continue
            findings.append(Finding(
                severity="P1",
                category="DOC_NOT_IN_CODE",
                message=f"Wiki documents 'lia {cmd}' but command does not exist in dispatcher",
                command=cmd,
                file=fname,
            ))

    # ── Direction 3: Subcommand alignment ──
    for fname, doc in wiki_docs.items():
        for sub_ref in doc["subcommands"]:
            parts = sub_ref.split(".", 1)
            if len(parts) != 2:
                continue
            parent, sub = parts
            if parent not in code_cmds:
                continue
            cmd = code_cmds[parent]
            if cmd.subcommands and sub not in cmd.subcommands:
                # Skip known non-subcommand words that regex might catch
                if sub in ("check", "list", "help", "status", "scan", "audit",
                           "review", "validate", "scaffold", "smoke", "gather",
                           "export", "import", "search", "learn", "delete",
                           "card", "doctor", "buttons", "heating", "rf"):
                    # These might be valid subcommands parsed differently
                    continue
                findings.append(Finding(
                    severity="P2",
                    category="SUBCOMMAND_NOT_IN_CODE",
                    message=f"Wiki documents 'lia {parent} {sub}' but subcommand not found in code",
                    command=f"{parent} {sub}",
                    file=fname,
                ))

    # ── Direction 4: Version consistency check ──
    _check_versions(base, findings)

    return findings


def _check_versions(base: Path, findings: list[Finding]) -> None:
    """Check version consistency across artifacts."""
    version_file = base / "VERSION"
    if not version_file.exists():
        findings.append(Finding(
            severity="P1", category="VERSION_MISSING",
            message="VERSION file not found", file="VERSION"))
        return

    version = version_file.read_text().strip()

    # Check functional version strings
    checks = [
        ("lily-agent", r'VERSION="([^"]+)"'),
        ("settings.json.default", r'"_version":\s*"([^"]+)"'),
    ]

    for fname, pattern in checks:
        fpath = base / fname
        if not fpath.exists():
            continue
        text = fpath.read_text(encoding="utf-8", errors="replace")
        m = re.search(pattern, text)
        if m and m.group(1) != version:
            findings.append(Finding(
                severity="P1", category="VERSION_DRIFT",
                message=f"Version mismatch: VERSION={version} but {fname} has {m.group(1)}",
                command="", file=fname))

    # Count stale version headers
    stale_count = 0
    for fpath in sorted(base.rglob("*.sh")) + sorted(base.rglob("*.py")):
        if "CHANGELOG" in str(fpath) or "__pycache__" in str(fpath):
            continue
        text = fpath.read_text(encoding="utf-8", errors="replace")
        # Check header comment (first 5 lines)
        header = "\n".join(text.splitlines()[:5])
        if re.search(r'v\d+\.\d+\.\d+\.\d+', header):
            found = re.search(r'v(\d+\.\d+\.\d+\.\d+)', header)
            if found and found.group(1) != version:
                stale_count += 1

    if stale_count > 0:
        findings.append(Finding(
            severity="P3", category="STALE_HEADERS",
            message=f"{stale_count} files have stale version strings in headers (not {version})",
            command="", file="(multiple)"))


# ── Wiki Disclaimer Check ────────────────────────────────────────────────────

def check_wiki_disclaimers(base: Path, findings: list[Finding]) -> None:
    """Check that all wiki command pages have UX disclaimer."""
    wiki_dir = base / "wiki"
    if not wiki_dir.is_dir():
        return

    de_marker = "nicht selbst ein"
    en_marker = "don't type these"

    for fpath in sorted(wiki_dir.glob("lia-*.md")):
        text = fpath.read_text(encoding="utf-8", errors="replace")
        is_en = fpath.name.endswith("-EN.md")
        marker = en_marker if is_en else de_marker

        if marker not in text and "don\u2019t type" not in text:
            findings.append(Finding(
                severity="P2",
                category="MISSING_DISCLAIMER",
                message=f"Wiki page missing UX disclaimer (user might think they need to type lia commands)",
                command="",
                file=fpath.name,
            ))


# ── GETTING_STARTED UX Check ─────────────────────────────────────────────────

def check_getting_started_ux(base: Path, findings: list[Finding]) -> None:
    """Check that GETTING_STARTED doesn't show lia commands as user input."""
    for fname in ("GETTING_STARTED.md", "GETTING_STARTED_EN.md"):
        fpath = base / fname
        if not fpath.exists():
            continue
        text = fpath.read_text(encoding="utf-8", errors="replace")

        # Inside code blocks, check for bare "lia <cmd>" that looks like user input
        in_code = False
        for i, line in enumerate(text.splitlines(), 1):
            if line.strip().startswith("```"):
                in_code = not in_code
                continue
            if in_code and re.match(r'^lia\s+(kennen|audit|review|impact|scan|memory|cleanup|fsm|ccu|battery|diagnose|dashboard|energy)', line.strip()):
                # Exceptions: SSH commands that ARE typed by user
                if any(kw in line for kw in ("setup", "update")):
                    continue
                findings.append(Finding(
                    severity="P2",
                    category="UX_LIA_AS_INPUT",
                    message=f"Line {i}: Shows 'lia' command as user input in code block — user doesn't type 'lia' prefix",
                    command=line.strip()[:50],
                    file=fname,
                ))


# ── Main ─────────────────────────────────────────────────────────────────────

def main():
    json_mode = "--json" in sys.argv
    base = Path(".")

    for i, a in enumerate(sys.argv):
        if a == "--base" and i + 1 < len(sys.argv):
            base = Path(sys.argv[i + 1])

    if not (base / "lily-agent").exists():
        print(f"❌ lily-agent nicht gefunden in {base.resolve()}", file=sys.stderr)
        print("   Usage: python3 lia_doc_check.py [--base <deploy-dir>]", file=sys.stderr)
        sys.exit(1)

    # Parse
    code_cmds = parse_dispatcher(base)
    wiki_docs = parse_wiki(base)

    # Cross-reference
    findings = cross_reference(code_cmds, wiki_docs, base)

    # Additional checks
    check_wiki_disclaimers(base, findings)
    check_getting_started_ux(base, findings)

    # Sort by severity
    severity_order = {"P1": 0, "P2": 1, "P3": 2}
    findings.sort(key=lambda f: (severity_order.get(f.severity, 9), f.category, f.command))

    p1 = [f for f in findings if f.severity == "P1"]
    p2 = [f for f in findings if f.severity == "P2"]
    p3 = [f for f in findings if f.severity == "P3"]

    if json_mode:
        print(json.dumps({
            "findings": [
                {"severity": f.severity, "category": f.category,
                 "message": f.message, "command": f.command, "file": f.file}
                for f in findings
            ],
            "summary": {
                "total": len(findings), "p1": len(p1), "p2": len(p2), "p3": len(p3),
                "code_commands": len(code_cmds),
                "wiki_pages": len(wiki_docs),
            },
            "code_commands": {
                name: {
                    "de_aliases": cmd.de_aliases,
                    "subcommands": cmd.subcommands,
                }
                for name, cmd in sorted(code_cmds.items())
            },
        }, indent=2, ensure_ascii=False))
    else:
        print()
        print("  ══════════════════════════════════════════════════════")
        print("  lia doc-check — Doku/Code-Abgleich")
        print("  ══════════════════════════════════════════════════════")
        print(f"  Code: {len(code_cmds)} Commands | Wiki: {len(wiki_docs)} Seiten")
        print()

        if not findings:
            print("  ✅ Doku und Code sind aligned — keine Diskrepanzen.")
        else:
            for sev, label, color, items in [
                ("P1", "CRITICAL", "\033[31m", p1),
                ("P2", "WICHTIG", "\033[33m", p2),
                ("P3", "HINWEIS", "\033[0m", p3),
            ]:
                if not items:
                    continue
                print(f"  {color}[{sev}] {label} ({len(items)})\033[0m")
                print()
                for f in items:
                    cmd_str = f"  [{f.command}]" if f.command else ""
                    file_str = f"  ({f.file})" if f.file else ""
                    print(f"    {f.category}: {f.message}{cmd_str}{file_str}")
                print()

        print("  ══════════════════════════════════════════════════════")
        print(f"  {len(p1)} P1 | {len(p2)} P2 | {len(p3)} P3")
        print("  ══════════════════════════════════════════════════════")
        print()

    sys.exit(1 if p1 else (2 if p2 else 0))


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
