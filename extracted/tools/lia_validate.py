#!/usr/bin/env python3
"""lia_validate.py — Kombinierter YAML-Validator fuer Home Assistant.

4 Stufen:
1. YAML-Blocker (Tabs, PyYAML-Parsefehler)
2. Entity-Referenzen (delegiert an lia-entity-check.py)
3. Best-Practice-Hinweise (kontextsensitiv, LL-02)
4. FSM Anti-Patterns (AP-TI, AP-09, AP-05, AP-01 — BLOCKER bei FSM-YAML)

Exit 0 = OK. Exit 1 = Blocker. Exit 2 = nur Warnungen/Hinweise.

Usage:
  python3 lia_validate.py <datei.yaml>
  python3 lia_validate.py <datei.yaml> --json
"""

import json
import os
import re
import subprocess
import sys

# ── Best-Practice Rules (simple regex, severity INFO/WARNING) ────────────────
# BP-01 ENTFERNT: restart allein ist kein Anti-Pattern (LL-02).
# AP-01 (delay+restart in selber Automation) wird blocklokal in check_ap01() geprueft.

RULES = [
    {
        "id": "BP-02",
        "pattern": r"(?m)^\s*-?\s*delay:\s*",
        "message": "delay: gefunden — bei >2s timer.* bevorzugen (testbar, restart-sicher)",
        "severity": "INFO",
    },
    {
        "id": "BP-03",
        "pattern": r"(?m)^\s*-?\s*service:\s+\w+\.\w+",
        "message": "service: moeglicherweise deprecated — in Automation-Actions action: bevorzugen (lia syntax-upgrade)",
        "severity": "INFO",
    },
    {
        "id": "BP-04",
        "pattern": r"(?m)^\s*-?\s*platform:\s+\w+",
        "message": "platform: moeglicherweise deprecated — in Trigger-Bloecken trigger: bevorzugen (lia syntax-upgrade)",
        "severity": "INFO",
    },
    {
        "id": "BP-05",
        "pattern": r"(?m)^\s*-?\s*initial:\s+",
        "message": "initial: gefunden — blockiert State-Restore nach Neustart pruefen",
        "severity": "INFO",
    },
]


# ── Kontextsensitive Pruefungen (LL-02: nur mit Kontext-Gate) ────────────────


def split_automation_blocks(text):
    """Split YAML text into per-automation blocks.

    Heuristic: each '- id:' or '- alias:' at indent level 0-2
    starts a new automation block. Falls back to full text as
    single block if no markers found.
    """
    blocks = []
    current_lines = []
    current_start = 1
    for i, line in enumerate(text.splitlines(), 1):
        if re.match(r"^\s{0,2}-\s+(id|alias):", line) and current_lines:
            blocks.append((current_start, "\n".join(current_lines)))
            current_lines = []
            current_start = i
        current_lines.append(line)
    if current_lines:
        blocks.append((current_start, "\n".join(current_lines)))
    return blocks if len(blocks) > 1 else [(1, text)]


def check_ap01(text):
    """AP-01: delay + mode: restart in selber Automation = Race Condition.
    Exception: delay ≤ 2s for hardware/bus sequencing is allowed (Playbook).
    Returns BLOCKER (single AP-01 source — F-005 dedup).
    """
    findings = []
    for block_start, block_text in split_automation_blocks(text):
        has_restart = bool(re.search(r"(?m)^\s*mode:\s*restart\s*$", block_text))
        delay_lines = []
        all_short = True  # assume short until proven otherwise
        for j, line in enumerate(block_text.splitlines(), block_start):
            m = re.match(r"\s*-?\s*delay:\s*['\"]?(\S+?)['\"]?\s*$", line)
            if m:
                delay_lines.append(j)
                val = m.group(1)
                # Parse common formats: '00:00:02', '2', seconds
                try:
                    if ":" in val:
                        parts = val.split(":")
                        secs = int(parts[-1]) + int(parts[-2]) * 60
                        if len(parts) > 2:
                            secs += int(parts[-3]) * 3600
                        if secs > 2:
                            all_short = False
                    elif val.isdigit() and int(val) > 2:
                        all_short = False
                    else:
                        all_short = False  # can't parse → conservative
                except (ValueError, IndexError):
                    all_short = False  # can't parse → conservative
            elif re.match(r"\s*-?\s*delay:\s*$", line):
                delay_lines.append(j)
                all_short = False  # block-style delay, assume long
        if has_restart and delay_lines and not all_short:
            findings.append({
                "check": "fsm_ap",
                "rule": "AP-01",
                "lines": delay_lines,
                "severity": "BLOCKER",
                "reason": "delay: >2s + mode: restart = Race Condition — timer.* verwenden (≤2s Hardware-Sequenzierung erlaubt)",
            })
    return findings


def check_unquoted_booleans(text):
    """BP-06: Unquoted Booleans in options/choices-Listen.

    Prueft nur options:/choices:-Listen (LL-02).
    State-Conditions und trigger-to/from sind nicht im Scope.
    """
    findings = []
    in_options = False
    for i, line in enumerate(text.splitlines(), 1):
        stripped = line.strip()
        if re.match(r"(options|choices)\s*:", stripped):
            in_options = True
            continue
        if in_options and stripped.startswith("- "):
            val = stripped[2:].strip()
            if val in ("OFF", "ON", "YES", "NO", "TRUE", "FALSE"):
                findings.append({
                    "check": "best_practice",
                    "rule": "BP-06",
                    "lines": [i],
                    "severity": "INFO",
                    "reason": f"Unquoted '{val}' in options-Liste — quoten: '\"{val}\"' (YAML parst {val} als Boolean)",
                })
        elif in_options and not stripped.startswith("- ") and not stripped.startswith("#") and stripped:
            in_options = False
    return findings


# ── Stufe 1: YAML-Blocker ───────────────────────────────────────────────────


def check_yaml_blockers(text, filepath):
    """Check for YAML blockers: tabs, parse errors.

    Known HA tags (!secret, !include*, !input, !env_var) are neutralized
    before parsing — we only check syntax, not semantics.
    """
    blockers = []

    # Tab check
    for i, line in enumerate(text.splitlines(), 1):
        if "\t" in line:
            blockers.append({
                "check": "yaml_blocker",
                "rule": "TAB",
                "lines": [i],
                "severity": "BLOCKER",
                "reason": "Tab-Zeichen in YAML — nur Spaces erlaubt",
            })

    # PyYAML parse check — neutralize known HA tags first
    HA_TAGS = r"!(?:secret|include(?:_dir_(?:named|list|merge))?|input|env_var)"
    sanitized = re.sub(HA_TAGS, "__HA_TAG__", text)

    try:
        import yaml

        yaml.safe_load(sanitized)
    except yaml.YAMLError as e:
        line_num = getattr(e, "problem_mark", None)
        lines = [line_num.line + 1] if line_num else []
        # Check if error is caused by an unknown (non-HA) custom tag
        err_str = str(e)
        if "could not determine a constructor for the tag" in err_str:
            blockers.append({
                "check": "yaml_blocker",
                "rule": "UNKNOWN_TAG",
                "lines": lines,
                "severity": "WARNING",
                "reason": f"Unbekannter YAML-Tag (kein Standard-HA-Tag): {err_str}",
            })
        else:
            blockers.append({
                "check": "yaml_blocker",
                "rule": "PARSE",
                "lines": lines,
                "severity": "BLOCKER",
                "reason": f"YAML-Parsefehler: {e}",
            })
    except ImportError:
        # PyYAML not available — YAML parse check cannot run (P-01)
        blockers.append({
            "check": "yaml_blocker",
            "rule": "TOOL_MISSING",
            "lines": [],
            "severity": "BLOCKER",
            "reason": "PyYAML nicht installiert — YAML-Pruefung nicht moeglich",
        })

    return blockers


# ── Stufe 2: Entity-Referenzen ───────────────────────────────────────────────


def check_entity_refs(filepath, json_mode):
    """Delegate entity reference check to lia-entity-check.py.

    Always calls with --json internally for reliable severity parsing.
    Human/JSON rendering happens in main() based on normalized findings.
    """
    tool = None
    state_dir = os.environ.get("LIA_STATE_DIR", "/config/.lily-agent")
    script_dir = os.path.dirname(os.path.abspath(__file__))
    candidates = [
        "/usr/local/bin/lily-agent.d/tools/lia_entity_check.py",
        "/usr/local/bin/lily-agent.d/tools/lia-entity-check.py",
        os.path.join(state_dir, "tools", "lia_entity_check.py"),
        os.path.join(state_dir, "tools", "lia-entity-check.py"),
        os.path.join(script_dir, "lia_entity_check.py"),
        os.path.join(script_dir, "lia-entity-check.py"),
    ]
    for c in candidates:
        if os.path.isfile(c):
            tool = c
            break

    if not tool:
        return [{"check": "entity_ref", "rule": "TOOL_MISSING", "lines": [],
                 "severity": "BLOCKER",
                 "reason": "lia-entity-check.py nicht gefunden — Entity-Check kann nicht ausfuehren (P-01)"}], None

    # Always use --json for structured parsing (F-001 fix)
    cmd = ["python3", tool, filepath, "--json"]

    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
        if result.returncode == 0:
            return [], None

        # Parse structured JSON output
        findings = []
        if result.stdout.strip():
            try:
                data = json.loads(result.stdout)
                items = []
                if isinstance(data, list):
                    items = data
                elif isinstance(data, dict):
                    for b in data.get("blockers", []):
                        b["_severity"] = "BLOCKER"
                        items.append(b)
                    for w in data.get("warnings", []):
                        w["_severity"] = "WARNING"
                        items.append(w)
                for item in items:
                    findings.append({
                        "check": "entity_ref",
                        "rule": "ENTITY",
                        "lines": item.get("lines", item.get("line", [])),
                        "severity": item.get("_severity", "BLOCKER" if result.returncode == 1 else "WARNING"),
                        "reason": item.get("reason", item.get("message", item.get("entity", "Unknown entity"))),
                    })
                if findings:
                    return findings, None
            except json.JSONDecodeError:
                pass

        # Non-zero exit without parseable JSON → BLOCKER (P-01: never silently OK)
        err_detail = (result.stdout.strip() or result.stderr.strip() or "Entity-Check non-zero ohne Ausgabe")[:200]
        findings.append({
            "check": "entity_ref",
            "rule": "TOOL_ERROR",
            "lines": [],
            "severity": "BLOCKER",
            "reason": f"Entity-Check Fehler: {err_detail}",
        })
        return findings, None
    except (subprocess.TimeoutExpired, FileNotFoundError) as e:
        return [{"check": "entity_ref", "rule": "TOOL_ERROR", "lines": [],
                 "severity": "BLOCKER",
                 "reason": f"Entity-Check fehlgeschlagen (P-01): {e}"}], None


# ── Stufe 3: Best-Practice ──────────────────────────────────────────────────


def best_practice_warnings(text):
    """Run simple regex-based BP rules."""
    warnings = []
    for rule in RULES:
        for i, line in enumerate(text.splitlines(), 1):
            if re.search(rule["pattern"], line):
                warnings.append({
                    "check": "best_practice",
                    "rule": rule["id"],
                    "lines": [i],
                    "severity": rule.get("severity", "INFO"),
                    "reason": rule["message"],
                })
    return warnings


# ── Stufe 4: FSM Anti-Pattern Enforcement ──────────────────────────────────
# Same checks as lia-fsm-gather.py ap_scan(), but in the WRITE path.
# BLOCKER = exit 1 = Write aborted. WARNING = exit 2 = Write allowed.


def _is_fsm_yaml(text, filepath):
    """Heuristic: file is FSM if it has FSM state machinery (input_select + timer).
    Package-only files (no trigger/action) are valid FSM artifacts too (F-003)."""
    name = os.path.basename(filepath).lower()
    # Exclude dashboard/lovelace cards (F-005)
    if "dashboard" in name or "card" in name or "lovelace" in name:
        return False
    has_fsm_markers = ("input_select" in text and "timer." in text)
    return has_fsm_markers


def check_fsm_anti_patterns(text):
    """FSM anti-pattern checks — hard enforcement in write path."""
    findings = []

    # AP-TI: Timer trigger to: idle without from: active → PHANTOM LOOP BUG
    # Block-local check (F-006): only count within same automation block
    for block_start, block_text in split_automation_blocks(text):
        timer_triggers = re.findall(r'to:\s*["\']?idle', block_text)
        from_active = re.findall(r'from:\s*["\']?active', block_text)
        if timer_triggers and len(from_active) < len(timer_triggers):
            findings.append({
                "check": "fsm_ap", "rule": "AP-TI",
                "lines": [block_start], "severity": "BLOCKER",
                "reason": f"Timer-Trigger to:idle ohne from:active ({len(timer_triggers)} Trigger, {len(from_active)} Guards) — Phantom-Loop-Bug",
            })

    # AP-09: timer.start without matching timer.cancel
    starts = len(re.findall(r'timer\.start', text))
    cancels = len(re.findall(r'timer\.cancel', text))
    if starts > 0 and cancels < starts:
        findings.append({
            "check": "fsm_ap", "rule": "AP-09",
            "lines": [], "severity": "BLOCKER",
            "reason": f"timer.start ({starts}x) ohne passenden timer.cancel ({cancels}x)",
        })

    # AP-05: homeassistant_started is INVALID trigger syntax
    if re.search(r'trigger:\s*homeassistant_started', text):
        findings.append({
            "check": "fsm_ap", "rule": "AP-05",
            "lines": [], "severity": "BLOCKER",
            "reason": "trigger: homeassistant_started ist ungueltig — Fix: trigger: homeassistant + event: start",
        })

    # AP-01: handled by check_ap01() — single source (F-005 dedup)

    # AP-10: initial: in input_select blocks state restore (block-local, F-005)
    try:
        import yaml
        # Sanitize HA tags before parsing (F-004: !secret/!input cause parse failure)
        _HA_TAGS = r"!(?:secret|include(?:_dir_(?:named|list|merge))?|input|env_var)"
        sanitized_text = re.sub(_HA_TAGS, "__HA_TAG__", text)
        docs = list(yaml.safe_load_all(sanitized_text))
        for doc in docs:
            if not isinstance(doc, dict):
                continue
            for key, val in doc.items():
                if "input_select" in str(key) and isinstance(val, dict):
                    for sel_name, sel_conf in val.items():
                        if isinstance(sel_conf, dict) and "initial" in sel_conf:
                            findings.append({
                                "check": "fsm_ap", "rule": "AP-10",
                                "lines": [], "severity": "BLOCKER",
                                "reason": f"initial: in input_select.{sel_name} blockiert State-Restore nach Neustart",
                            })
    except Exception:
        # Fallback: comment-stripped regex (less precise but safe)
        uncommented = "\n".join(l.split("#")[0] for l in text.splitlines())
        if re.search(r'input_select:', uncommented) and re.search(r'^\s+initial:', uncommented, re.MULTILINE):
            findings.append({
                "check": "fsm_ap", "rule": "AP-10",
                "lines": [], "severity": "BLOCKER",
                "reason": "initial: in input_select blockiert State-Restore nach Neustart (Regex-Fallback)",
            })

    # AP-12: mode: queued without max: → WARNING
    if re.search(r'mode:\s*queued', text) and not re.search(r'max:', text):
        findings.append({
            "check": "fsm_ap", "rule": "AP-12",
            "lines": [], "severity": "WARNING",
            "reason": "mode: queued ohne max: — Pflicht bei FSMs",
        })

    # AP-GR: Grace without sensor re-check → WARNING (heuristic)
    if re.search(r'grace', text, re.IGNORECASE) and not re.search(r'grace_expired|grace.*idle', text):
        findings.append({
            "check": "fsm_ap", "rule": "AP-GR",
            "lines": [], "severity": "WARNING",
            "reason": "Grace-Handler pruefen: mmWave braucht Sensor-Recheck bei grace_expired",
        })

    # AP-for: for: > 60s as timeout → WARNING (restart-unsafe)
    for_matches = re.findall(r'for:\s*(?:seconds:\s*)?(\d+)', text)
    long_fors = [int(m) for m in for_matches if int(m) > 60]
    if long_fors:
        findings.append({
            "check": "fsm_ap", "rule": "AP-for",
            "lines": [], "severity": "WARNING",
            "reason": f"for: {max(long_fors)}s als Timeout — restart-unsafe, timer.* verwenden",
        })

    # Template-Hint: suggest matching template if available
    tmpl_dir = "/config/templates/fsm"
    if not os.path.isdir(tmpl_dir):
        tmpl_dir = "/usr/local/bin/lily-agent.d/templates/fsm"
    if os.path.isdir(tmpl_dir):
        has_pir = bool(re.search(r'motion|pir|smi|spi|bewegung', text, re.IGNORECASE))
        has_mmwave = bool(re.search(r'mmwave|fp2|ld2410|ld2450|presence_pro|occupancy', text, re.IGNORECASE))
        has_taster = bool(re.search(r'taster|button|event|key_press', text, re.IGNORECASE))
        if has_pir:
            findings.append({
                "check": "fsm_ap", "rule": "TMPL",
                "lines": [], "severity": "INFO",
                "reason": "PIR erkannt — Template: templates/fsm/fsm_l3_pir_automation_template.yaml",
            })
        elif has_taster:
            findings.append({
                "check": "fsm_ap", "rule": "TMPL",
                "lines": [], "severity": "INFO",
                "reason": "Taster erkannt — Template: templates/fsm/fsm_l3_event_taster_patch.yaml",
            })
        elif has_mmwave:
            findings.append({
                "check": "fsm_ap", "rule": "TMPL",
                "lines": [], "severity": "INFO",
                "reason": "mmWave erkannt — L3-PIR-Template + AP-GR Grace-Recheck anpassen",
            })

    return findings


# ── Main ─────────────────────────────────────────────────────────────────────


def main():
    if len(sys.argv) < 2 or sys.argv[1] in ("-h", "--help"):
        print("Usage: python3 lia_validate.py <datei.yaml> [--json]")
        print("  Stufe 1: YAML-Blocker (Tabs, Parsefehler)")
        print("  Stufe 2: Entity-Referenzen gegen Registry")
        print("  Stufe 3: Best-Practice-Hinweise")
        print("  Stufe 4: FSM Anti-Patterns (AP-TI, AP-09, AP-05, AP-01 — BLOCKER)")
        print("  Exit 0 = OK | Exit 1 = Blocker | Exit 2 = nur Warnungen")
        sys.exit(2)

    filepath = sys.argv[1]
    json_mode = "--json" in sys.argv

    if not os.path.isfile(filepath):
        if json_mode:
            print(json.dumps({"error": f"Datei nicht gefunden: {filepath}"}))
        else:
            print(f"ERR: Datei nicht gefunden: {filepath}", file=sys.stderr)
        sys.exit(2)

    with open(filepath) as f:
        text = f.read()

    all_findings = []

    # Stufe 1: YAML-Blocker
    yaml_findings = check_yaml_blockers(text, filepath)
    all_findings.extend(yaml_findings)

    # Stufe 2: Entity-Referenzen (skip only if YAML has actual BLOCKERs)
    has_yaml_blockers = any(f["severity"] == "BLOCKER" for f in yaml_findings)
    if not has_yaml_blockers:
        entity_findings, _unused = check_entity_refs(filepath, json_mode)
        all_findings.extend(entity_findings)

    # Stufe 3: Best-Practice (always run)
    bp_warnings = best_practice_warnings(text)
    all_findings.extend(bp_warnings)

    # Kontextsensitive Checks
    ap01 = check_ap01(text)
    all_findings.extend(ap01)

    bools = check_unquoted_booleans(text)
    all_findings.extend(bools)

    # Stufe 4: FSM Anti-Pattern Enforcement (nur bei FSM-YAML)
    if _is_fsm_yaml(text, filepath):
        fsm_findings = check_fsm_anti_patterns(text)
        all_findings.extend(fsm_findings)

    # Determine exit code
    has_blockers = any(f["severity"] == "BLOCKER" for f in all_findings)
    has_warnings = any(f["severity"] in ("WARNING", "INFO") for f in all_findings)

    if json_mode:
        output = {
            "file": filepath,
            "findings": all_findings,
            "exit_code": 1 if has_blockers else (2 if has_warnings else 0),
        }
        print(json.dumps(output, indent=2, ensure_ascii=False))
    else:
        if not all_findings:
            print(f"✅ {filepath} — OK (3 Stufen geprueft)")
        else:
            for f in all_findings:
                sev = f["severity"]
                icon = "❌" if sev == "BLOCKER" else "⚠️" if sev == "WARNING" else "ℹ️"
                lines = f.get("lines", [])
                loc = f"Zeile {','.join(map(str, lines))}" if lines else ""
                print(f"  {icon} [{f['rule']}] {loc} {f['reason']}")

    sys.exit(1 if has_blockers else (2 if has_warnings else 0))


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
