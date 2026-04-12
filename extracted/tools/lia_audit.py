#!/usr/bin/env python3
"""lia_audit.py — Bulk automation health check for lily-agent.

Scans ALL automations + packages for common problems.
Checks derived from SDV filters, Forum knowledge (Gerti/Black/deimos),
Community tools (Watchman, H.A.C.A, Automation Inspector), and real-world HA anti-patterns.

Usage:
  python3 lia_audit.py                     # full audit, text output
  python3 lia_audit.py --json              # JSON output for Claude
  python3 lia_audit.py --fix               # deterministic patches (search/replace)
  python3 lia_audit.py --fix --json        # patches as JSON
  python3 lia_audit.py --scope hmip        # HmIP-specific checks only
  python3 lia_audit.py --scope orphans     # orphan checks only
  python3 lia_audit.py --scope live        # live-state checks (battery, unavailable, stale)
  python3 lia_audit.py --scope syntax      # syntax + complexity checks only

Exit 0 = clean. Exit 1 = P1 findings. Exit 2 = P2/P3 only (or fixable with --fix).

Checks (23):
  orphans:  ORPHAN_TIMER, GHOST_AUTOMATION, ORPHAN_HELPER
  syntax:   DEPRECATED_PLATFORM, DEPRECATED_SERVICE, UNQUOTED_BOOLEAN,
            MISSING_NOT_FROM, RESTART_UNSAFE_DELAY, FLOAT_NO_DEFAULT,
            HIGH_COMPLEXITY, MISSING_MODE, DUPLICATE_CANDIDATE,
            NAMING_NO_PREFIX, NAMING_MIXED_LANG, NAMING_NO_FRIENDLY,
            BLUEPRINT_MISSING, BLUEPRINT_STALE_INPUT,
            LEGACY_TEMPLATE, LEGACY_TEMPLATE_INCLUDE
  hmip:     HMIP_DC_RISK, HMIP_BURST_WAKEUP, HMIP_FAL_WP
  live:     STALE_AUTOMATION, UNAVAILABLE_ENTITY, LOW_BATTERY,
            MISSING_SERVICE, DISABLED_AUTOMATION
"""

import json
import os
import re
import sys
from collections import defaultdict
import importlib.util

# ── Load shared infrastructure ───────────────────────────────────────────────
_SELF_DIR = os.path.dirname(os.path.abspath(__file__))
_spec = importlib.util.spec_from_file_location("common", os.path.join(_SELF_DIR, "lia_common.py"))
common = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(common)

# ── Check Definitions ────────────────────────────────────────────────────────
# Each check: id, severity, description, category, check_fn(context) -> list[finding]

FINDINGS = []  # global collector


def _add(check_id: str, severity: str, message: str,
         file: str = "", automation: str = "", entities: list = None,
         fix: dict = None):
    """Add a finding. Optional fix dict: {search, replace, file_path, line}."""
    FINDINGS.append({
        "check": check_id,
        "severity": severity,
        "message": message,
        "file": os.path.basename(file) if file else "",
        "_file_path": file,  # full path for fix generator
        "automation": automation,
        "entities": entities or [],
        "fix": fix,
    })


# ── Check: ORPHAN_TIMER ─────────────────────────────────────────────────────
# SDV: DisabledZeitmodulInEnabledProgram.flt

def check_orphan_timers(automations: list, config_entities: dict):
    """Timer entities defined but not referenced in any automation."""
    timer_entities = {e for e in config_entities if e.startswith("timer.")}
    referenced = set()
    for auto in automations:
        refs = common.extract_entities(auto)
        referenced.update(e for e in refs if e.startswith("timer."))

    for t in sorted(timer_entities - referenced):
        _add("ORPHAN_TIMER", "P2",
             f"Timer {t} definiert aber in keiner Automation referenziert",
             entities=[t])


# ── Check: GHOST_AUTOMATION ──────────────────────────────────────────────────
# SDV: PROGRAM_GeisterProg_CopyID.flt

def check_ghost_automations(automations: list, entity_registry: dict):
    """Automations where all trigger entities no longer exist."""
    for auto in automations:
        triggers = auto.get("trigger", auto.get("triggers", []))
        if not isinstance(triggers, list):
            triggers = [triggers]
        if not triggers:
            _add("GHOST_AUTOMATION", "P1",
                 f"Automation ohne Trigger",
                 file=auto.get("_source_file", ""),
                 automation=auto.get("alias", auto.get("id", "?")))
            continue

        trigger_entities = set()
        for t in triggers:
            if isinstance(t, dict):
                eid = t.get("entity_id", "")
                if isinstance(eid, str) and "." in eid:
                    trigger_entities.add(eid)
                elif isinstance(eid, list):
                    trigger_entities.update(e for e in eid if isinstance(e, str))

        if not trigger_entities:
            continue  # event triggers, time triggers etc — no entity to check

        dead = [e for e in trigger_entities if e not in entity_registry]
        if dead and len(dead) == len(trigger_entities):
            _add("GHOST_AUTOMATION", "P1",
                 f"Alle Trigger-Entities geloescht: {', '.join(dead[:3])}",
                 file=auto.get("_source_file", ""),
                 automation=auto.get("alias", auto.get("id", "?")),
                 entities=dead)


# ── Check: ORPHAN_HELPER ────────────────────────────────────────────────────
# SDV: SYSVAR_VerwaisterChannel.flt

def check_orphan_helpers(automations: list, config_entities: dict):
    """input_* helpers defined but never referenced in automations."""
    helper_prefixes = ("input_boolean.", "input_select.", "input_number.",
                       "input_text.", "input_datetime.")
    helpers = {e for e in config_entities if any(e.startswith(p) for p in helper_prefixes)}

    referenced = set()
    for auto in automations:
        refs = common.extract_entities(auto)
        referenced.update(e for e in refs if any(e.startswith(p) for p in helper_prefixes))

    for h in sorted(helpers - referenced):
        _add("ORPHAN_HELPER", "P3",
             f"Helper {h} definiert aber in keiner Automation referenziert",
             entities=[h])


# ── Check: DEPRECATED_SYNTAX ────────────────────────────────────────────────

def check_deprecated_syntax(automations: list, yaml_texts: dict):
    """Deprecated platform: and service: syntax in automation YAML."""
    for fpath, content in yaml_texts.items():
        lines = content.splitlines(True)

        for i, line in enumerate(lines, 1):
            stripped = line.strip()
            m_plat = re.match(r"(-?\s*)platform:(\s+\w+)", stripped)
            if m_plat:
                old = line.rstrip("\n")
                new = line.replace("platform:", "trigger:", 1).rstrip("\n")
                _add("DEPRECATED_PLATFORM", "P3",
                     f"Zeile {i}: platform: ist deprecated — trigger: verwenden",
                     file=fpath,
                     fix={"search": old, "replace": new, "file_path": fpath, "line": i})
            m_svc = re.match(r"(-?\s*)service:(\s+\w+\.\w+)", stripped)
            if m_svc:
                old = line.rstrip("\n")
                new = line.replace("service:", "action:", 1).rstrip("\n")
                _add("DEPRECATED_SERVICE", "P3",
                     f"Zeile {i}: service: ist deprecated — action: verwenden",
                     file=fpath,
                     fix={"search": old, "replace": new, "file_path": fpath, "line": i})


# ── Check: MISSING_NOT_FROM ──────────────────────────────────────────────────


def _build_not_from_fix(file_path: str, entity_id: str) -> dict | None:
    """Build fix for missing not_from by finding the entity_id line in the file."""
    if not file_path or not os.path.isfile(file_path):
        return None
    try:
        with open(file_path, "r", errors="replace") as f:
            lines = f.readlines()
        eid_str = entity_id if isinstance(entity_id, str) else str(entity_id)
        for i, line in enumerate(lines):
            if eid_str in line and "entity_id" in line:
                old = line.rstrip("\n")
                indent = len(line) - len(line.lstrip())
                new = old + "\n" + " " * indent + "not_from:\n" + " " * indent + "  - unavailable\n" + " " * indent + "  - unknown"
                return {"search": old, "replace": new, "file_path": file_path, "line": i + 1}
    except Exception:
        pass
    return None

def check_missing_not_from(automations: list):
    """State triggers without not_from: [unavailable, unknown]."""
    for auto in automations:
        triggers = auto.get("trigger", auto.get("triggers", []))
        if not isinstance(triggers, list):
            triggers = [triggers]
        for t in triggers:
            if not isinstance(t, dict):
                continue
            ttype = t.get("trigger", t.get("platform", ""))
            if ttype != "state":
                continue
            eid = t.get("entity_id", "")
            if not eid:
                continue
            # Skip if not_from is already set
            if "not_from" in t:
                continue
            # Skip if from: is set (explicit transition check)
            if "from" in t:
                continue
            _add("MISSING_NOT_FROM", "P2",
                 f"State-Trigger auf {eid} ohne not_from: [unavailable, unknown]",
                 file=auto.get("_source_file", ""),
                 automation=auto.get("alias", auto.get("id", "?")),
                 entities=[eid] if isinstance(eid, str) else eid[:3],
                 fix=_build_not_from_fix(auto.get("_source_file", ""), eid))


# ── Check: UNQUOTED_OFF ─────────────────────────────────────────────────────

def check_unquoted_off(yaml_texts: dict):
    """Unquoted OFF/ON in input_select options (YAML boolean trap)."""
    for fpath, content in yaml_texts.items():
        lines = content.splitlines(True)
        in_options = False
        for i, line in enumerate(lines, 1):
            stripped = line.strip()
            if re.match(r"(options|choices)\s*:", stripped):
                in_options = True
                continue
            if in_options and stripped.startswith("- "):
                val = stripped[2:].strip()
                if val in ("OFF", "ON", "YES", "NO", "TRUE", "FALSE"):
                    old = line.rstrip("\n")
                    new = line.replace(f"- {val}", f'- "{val}"', 1).rstrip("\n")
                    _add("UNQUOTED_BOOLEAN", "P2",
                         f"Zeile {i}: Unquoted '{val}' in options — quoten: '\"{val}\"'",
                         file=fpath,
                         fix={"search": old, "replace": new, "file_path": fpath, "line": i})
            elif in_options and stripped and not stripped.startswith("#") and not stripped.startswith("- "):
                in_options = False


# ── Check: RESTART_UNSAFE_DELAY ──────────────────────────────────────────────

def check_restart_unsafe_delay(automations: list, yaml_texts: dict):
    """delay: >2s as timeout (restart-unsafe, should use timer.*)."""
    for fpath, text in yaml_texts.items():
        # Find delay: with long values
        for m in re.finditer(r"delay:\s*['\"]?(\S+?)['\"]?\s*$", text, re.MULTILINE):
            val = m.group(1)
            try:
                if ":" in val:
                    parts = val.split(":")
                    secs = int(parts[-1]) + int(parts[-2]) * 60
                    if len(parts) > 2:
                        secs += int(parts[-3]) * 3600
                elif val.isdigit():
                    secs = int(val)
                else:
                    continue
                if secs > 60:
                    _add("RESTART_UNSAFE_DELAY", "P2",
                         f"delay: {val} ({secs}s) ist restart-unsafe — timer.* verwenden",
                         file=fpath)
            except (ValueError, IndexError):
                continue


# ── Check: FLOAT_WITHOUT_DEFAULT ─────────────────────────────────────────────

def check_float_without_default(yaml_texts: dict):
    """Template sensors using float() without default (crashes on unavailable)."""
    for fpath, content in yaml_texts.items():
        lines = content.splitlines(True)
        text = content
        for m in re.finditer(r"\|\s*float\s*(?:\(\s*\))?\s*(?!\()", text):
            line_num = text[:m.start()].count("\n") + 1
            matched = m.group(0)
            if "()" in matched:
                fixed = matched.replace("()", "(0)")
            else:
                fixed = matched.rstrip() + "(0) "
            line_text = lines[line_num - 1].rstrip("\n") if line_num <= len(lines) else ""
            new_line = line_text.replace(matched.strip(), fixed.strip(), 1)
            _add("FLOAT_NO_DEFAULT", "P2",
                 f"Zeile {line_num}: float() ohne Default — float(0) oder float(none) verwenden",
                 file=fpath,
                 fix={"search": line_text, "replace": new_line,
                      "file_path": fpath, "line": line_num} if line_text != new_line else None)


# ── HmIP-Specific Checks ────────────────────────────────────────────────────

def check_hmip_dc_risk(automations: list, entity_registry: dict):
    """>20 HmIP entities in one automation action without delay."""
    hmip_entities = {e for e, d in entity_registry.items()
                     if d.get("platform", "") in ("homematicip_local", "homematic")}
    for auto in automations:
        action_entities = set()
        actions = auto.get("action", auto.get("actions", auto.get("sequence", [])))
        if not isinstance(actions, list):
            actions = [actions]
        for a in actions:
            if isinstance(a, dict):
                ents = set()
                common._extract_entities_from_obj(a, ents)
                action_entities.update(ents & hmip_entities)

        if len(action_entities) > 20:
            # Check if there's a delay between them
            raw = json.dumps(actions)
            if "delay" not in raw:
                _add("HMIP_DC_RISK", "P2",
                     f"{len(action_entities)} HmIP-Aktoren ohne delay — DutyCycle-Risiko",
                     file=auto.get("_source_file", ""),
                     automation=auto.get("alias", auto.get("id", "?")))


def check_hmip_burst_wakeup(automations: list, entity_registry: dict):
    """Battery actors addressed <1s after another command."""
    # Heuristic: find action sequences with HmIP battery entities and no delay
    hmip_battery_patterns = re.compile(
        r"hmip.*(smi|spi|swdo|etrv|wth|krc|wrc|spdr|src)", re.IGNORECASE
    )
    for auto in automations:
        actions = auto.get("action", auto.get("actions", auto.get("sequence", [])))
        if not isinstance(actions, list):
            actions = [actions]
        prev_had_hmip = False
        for a in actions:
            if not isinstance(a, dict):
                continue
            raw = json.dumps(a)
            has_hmip_battery = bool(hmip_battery_patterns.search(raw))
            is_delay = "delay" in a
            if has_hmip_battery and prev_had_hmip and not is_delay:
                _add("HMIP_BURST_WAKEUP", "P1",
                     f"Batterie-Aktor <1s nach anderem Befehl — delay: 1 einfuegen",
                     file=auto.get("_source_file", ""),
                     automation=auto.get("alias", auto.get("id", "?")))
                break
            prev_had_hmip = has_hmip_battery
            if is_delay:
                prev_had_hmip = False


def check_hmip_fal_wp(entity_registry: dict):
    """FAL entity + climate.wp detected — check load distribution mode."""
    has_fal = any("fal" in e.lower() for e in entity_registry
                  if e.startswith("climate."))
    has_wp = any(
        any(kw in e.lower() for kw in ("waermepumpe", "wp_", "heat_pump"))
        for e in entity_registry
        if e.startswith("climate.") or e.startswith("sensor.")
    )
    if has_fal and has_wp:
        _add("HMIP_FAL_WP", "P2",
             "FAL + Waermepumpe erkannt — Lastverteilung pruefen (AP-HmIP-FAL-LV: Lastsammlung bei WP)")


# ── Check: STALE_AUTOMATION (inspired by Automation Inspector) ───────────────

def check_stale_automations(live_states: dict):
    """Automations not triggered in >90 days — likely dead or forgotten."""
    from datetime import datetime, timezone, timedelta
    now = datetime.now(timezone.utc)
    threshold = timedelta(days=90)

    for eid, state in live_states.items():
        if not eid.startswith("automation."):
            continue
        last_triggered = state.get("attributes", {}).get("last_triggered")
        if not last_triggered:
            alias = state.get("attributes", {}).get("friendly_name", eid)
            _add("STALE_AUTOMATION", "P3",
                 f"{alias} — nie ausgeloest seit Installation",
                 automation=alias)
            continue
        try:
            lt = datetime.fromisoformat(last_triggered.replace("Z", "+00:00"))
            age = now - lt
            if age > threshold:
                alias = state.get("attributes", {}).get("friendly_name", eid)
                days = age.days
                _add("STALE_AUTOMATION", "P3",
                     f"{alias} — seit {days} Tagen nicht ausgeloest",
                     automation=alias)
        except (ValueError, TypeError):
            pass


# ── Check: UNAVAILABLE_ENTITIES (inspired by Offline Device Blueprint) ───────

def check_unavailable_entities(automations: list, live_states: dict):
    """Entities referenced in automations that are currently unavailable/unknown."""
    # Collect all referenced entities across all automations
    all_refs = set()
    for auto in automations:
        all_refs.update(common.extract_entities(auto))

    unavailable = []
    for eid in sorted(all_refs):
        if eid not in live_states:
            continue  # not in states = might be config-only (timer, input_*)
        state = live_states[eid].get("state", "")
        if state in ("unavailable", "unknown"):
            unavailable.append(eid)

    if len(unavailable) > 20:
        # Mass unavailable — likely system issue, not per-entity
        _add("MASS_UNAVAILABLE", "P1",
             f"{len(unavailable)} Entities in Automationen sind unavailable/unknown — Systemfehler?",
             entities=unavailable[:10])
    else:
        for eid in unavailable:
            _add("UNAVAILABLE_ENTITY", "P2",
                 f"{eid} ist aktuell unavailable/unknown — Automation fehlerhaft",
                 entities=[eid])


# ── Check: LOW_BATTERY (inspired by H.A.C.A) ────────────────────────────────

def check_low_battery(live_states: dict):
    """Battery entities below 20% threshold."""
    for eid, state in live_states.items():
        if not eid.startswith("sensor."):
            continue
        attrs = state.get("attributes", {})
        device_class = attrs.get("device_class", "")
        unit = attrs.get("unit_of_measurement", "")
        name = eid.lower()
        # Match battery sensors by device_class or naming
        is_battery = (
            device_class == "battery" or
            unit == "%" and any(kw in name for kw in ("battery", "batterie", "batt_level", "akku"))
        )
        if not is_battery:
            continue
        try:
            level = float(state.get("state", ""))
            if level < 20:
                friendly = attrs.get("friendly_name", eid)
                _add("LOW_BATTERY", "P2",
                     f"{friendly}: {level:.0f}% — Batterie bald leer",
                     entities=[eid])
        except (ValueError, TypeError):
            pass


# ── Check: MISSING_SERVICE (inspired by Watchman) ────────────────────────────

def check_missing_services(automations: list, live_states: dict):
    """Service domains in automation actions that don't exist as integrations."""
    if not live_states:
        return  # Can't check without live states (no Supervisor API)

    # Build known service domains from live states
    known_domains = set()
    for eid in live_states:
        domain = eid.split(".")[0]
        known_domains.add(domain)
    # Add built-in HA domains that always exist
    known_domains.update({
        "homeassistant", "automation", "script", "scene", "input_boolean",
        "input_select", "input_number", "input_text", "input_datetime",
        "input_button", "timer", "counter", "group", "persistent_notification",
        "logbook", "logger", "system_log", "recorder", "frontend", "hassio",
        "backup", "conversation", "tts", "cloud", "rest_command",
        "shell_command", "mqtt", "notify", "media_player",
    })

    for auto in automations:
        actions = auto.get("action", auto.get("actions", auto.get("sequence", [])))
        if not isinstance(actions, list):
            actions = [actions]
        for a in actions:
            if not isinstance(a, dict):
                continue
            service = a.get("action", a.get("service", ""))
            if not isinstance(service, str) or "." not in service:
                continue
            svc_domain = service.split(".")[0]
            if svc_domain not in known_domains:
                alias = auto.get("alias", auto.get("id", "?"))
                _add("MISSING_SERVICE", "P1",
                     f"Service-Domain '{svc_domain}' nicht vorhanden — Integration fehlt? ({service})",
                     file=auto.get("_source_file", ""),
                     automation=alias)


# ── Check: COMPLEXITY_SCORE (inspired by H.A.C.A) ───────────────────────────

def check_complexity(automations: list):
    """Flag automations with high complexity (many triggers × actions × conditions)."""
    for auto in automations:
        triggers = auto.get("trigger", auto.get("triggers", []))
        if not isinstance(triggers, list):
            triggers = [triggers]
        conditions = auto.get("condition", auto.get("conditions", []))
        if not isinstance(conditions, list):
            conditions = [conditions]
        actions = auto.get("action", auto.get("actions", auto.get("sequence", [])))
        if not isinstance(actions, list):
            actions = [actions]

        n_t = len(triggers)
        n_c = len(conditions)
        n_a = len(actions)

        # Count template usage (indicates Jinja2 complexity)
        raw = json.dumps(auto)
        n_templates = raw.count("{{") + raw.count("{%")

        # Score: triggers × max(actions, 1) + conditions + templates
        score = n_t * max(n_a, 1) + n_c + n_templates

        if score > 20:
            alias = auto.get("alias", auto.get("id", "?"))
            _add("HIGH_COMPLEXITY", "P3",
                 f"{alias} — Komplexitaet {score} ({n_t}T/{n_c}C/{n_a}A/{n_templates}TPL) — Refactoring erwaegen",
                 file=auto.get("_source_file", ""),
                 automation=alias)


# ── Check: DISABLED_AUTOMATION (inspired by Watchman) ────────────────────────

def check_disabled_automations(live_states: dict):
    """Automations that are disabled — likely forgotten after testing."""
    for eid, state in live_states.items():
        if not eid.startswith("automation."):
            continue
        if state.get("state") == "off":
            alias = state.get("attributes", {}).get("friendly_name", eid)
            _add("DISABLED_AUTOMATION", "P3",
                 f"{alias} — deaktiviert. Vergessen oder bewusst?",
                 automation=alias)


# ── Check: MISSING_MODE (common community mistake) ──────────────────────────


def _build_mode_fix(file_path: str, alias: str) -> dict | None:
    """Build fix for missing mode: by finding the alias line and inserting mode: queued."""
    if not file_path or not os.path.isfile(file_path):
        return None
    try:
        with open(file_path, "r", errors="replace") as f:
            lines = f.readlines()
        for i, line in enumerate(lines):
            if "alias:" in line and alias in line:
                old = line.rstrip("\n")
                indent = len(line) - len(line.lstrip())
                new = old + "\n" + " " * indent + "mode: queued"
                return {"search": old, "replace": new, "file_path": file_path, "line": i + 1}
    except Exception:
        pass
    return None

def check_missing_mode(automations: list):
    """Automations without explicit mode: — default single is often unintended."""
    for auto in automations:
        if "mode" in auto:
            continue
        # Only flag if automation has multiple triggers or delay/wait
        triggers = auto.get("trigger", auto.get("triggers", []))
        if not isinstance(triggers, list):
            triggers = [triggers]
        raw = json.dumps(auto)
        has_delay = "delay" in raw
        has_wait = "wait_for_trigger" in raw or "wait_template" in raw
        if len(triggers) > 2 or has_delay or has_wait:
            alias = auto.get("alias", auto.get("id", "?"))
            fpath = auto.get("_source_file", "")
            _add("MISSING_MODE", "P3",
                 f"{alias} — kein explizites mode: (Default: single). Bei {len(triggers)} Triggern"
                 + (" + delay" if has_delay else "")
                 + (" + wait" if has_wait else "")
                 + " → mode: queued oder restart erwaegen",
                 file=fpath,
                 automation=alias,
                 fix=_build_mode_fix(fpath, alias))


# ── Check: DUPLICATE_CANDIDATE (inspired by H.A.C.A) ────────────────────────

def check_duplicate_candidates(automations: list):
    """Automations with >80% entity overlap — likely consolidation candidates."""
    # Build entity sets per automation
    auto_entities = []
    for auto in automations:
        entities = common.extract_entities(auto)
        if len(entities) < 2:
            continue  # skip trivial automations
        auto_entities.append({
            "alias": auto.get("alias", auto.get("id", "?")),
            "file": auto.get("_source_file", ""),
            "entities": entities,
        })

    # Pairwise comparison (O(n²) but n is small for typical HA systems)
    seen_pairs = set()
    for i, a1 in enumerate(auto_entities):
        for a2 in auto_entities[i + 1:]:
            e1, e2 = a1["entities"], a2["entities"]
            union = e1 | e2
            if not union:
                continue
            overlap = len(e1 & e2) / len(union)
            if overlap >= 0.8:
                pair_key = tuple(sorted([a1["alias"], a2["alias"]]))
                if pair_key in seen_pairs:
                    continue
                seen_pairs.add(pair_key)
                _add("DUPLICATE_CANDIDATE", "P3",
                     f"'{a1['alias']}' + '{a2['alias']}' — {overlap:.0%} Entity-Ueberlappung. Konsolidierung pruefen.",
                     file=os.path.basename(a1.get("file", "")),
                     entities=sorted(e1 & e2)[:5])


# ── Check: NAMING_ISSUES (community feedback) ───────────────────────────────

def check_naming(automations: list, entity_registry: dict):
    """Flag naming inconsistencies: missing area prefix, mixed languages, no friendly_name."""
    # 1. Automation aliases without area prefix (XX_ pattern)
    area_prefix_re = re.compile(r"^\d{2}_")
    no_prefix = []
    for auto in automations:
        alias = auto.get("alias", "")
        if alias and not area_prefix_re.match(alias):
            no_prefix.append(alias)
    if no_prefix and len(no_prefix) < len(automations):
        # Only flag if SOME automations have prefix (= convention exists but inconsistent)
        _add("NAMING_NO_PREFIX", "P3",
             f"{len(no_prefix)} Automations ohne Area-Prefix (XX_). "
             f"Beispiele: {', '.join(no_prefix[:3])}",
             entities=[])

    # 2. Mixed DE/EN in automation aliases
    de_keywords = re.compile(r"(licht|schalter|heizung|fenster|tuer|bewegung|nacht|morgen)", re.I)
    en_keywords = re.compile(r"(light|switch|heating|window|door|motion|night|morning)", re.I)
    has_de = sum(1 for a in automations if de_keywords.search(a.get("alias", "")))
    has_en = sum(1 for a in automations if en_keywords.search(a.get("alias", "")))
    if has_de > 0 and has_en > 0 and min(has_de, has_en) > 2:
        minority = "EN" if has_de > has_en else "DE"
        _add("NAMING_MIXED_LANG", "P3",
             f"Gemischte Sprachen in Aliases: {has_de} DE + {has_en} EN. "
             f"Vereinheitlichen auf eine Sprache (Minderheit: {minority})")

    # 3. Entities without friendly_name (config-defined helpers)
    no_friendly = []
    for eid, info in entity_registry.items():
        if not eid.startswith(("input_boolean.", "input_select.", "input_number.", "timer.")):
            continue
        if not info.get("original_name"):
            no_friendly.append(eid)
    if no_friendly:
        _add("NAMING_NO_FRIENDLY", "P3",
             f"{len(no_friendly)} Helper ohne friendly_name: {', '.join(no_friendly[:3])}"
             + (f" +{len(no_friendly)-3}" if len(no_friendly) > 3 else ""),
             entities=no_friendly[:5])


# ── Check: BLUEPRINT_ISSUES (community feedback) ────────────────────────────

def check_blueprints(automations: list, entity_registry: dict):
    """Check blueprint-based automations for stale references and missing blueprints."""
    blueprint_dir = f"{common.CONFIG_DIR}/blueprints/automation"

    for auto in automations:
        # Detect blueprint-based automations
        use_bp = auto.get("use_blueprint", None)
        if not use_bp or not isinstance(use_bp, dict):
            continue

        alias = auto.get("alias", auto.get("id", "?"))
        bp_path = use_bp.get("path", "")
        bp_input = use_bp.get("input", {})

        # 1. Blueprint file missing
        if bp_path:
            full_path = os.path.join(blueprint_dir, bp_path)
            if not os.path.isfile(full_path):
                _add("BLUEPRINT_MISSING", "P2",
                     f"{alias} — Blueprint-Datei fehlt: {bp_path}",
                     file=auto.get("_source_file", ""),
                     automation=alias)
                continue

        # 2. Blueprint inputs referencing deleted entities
        if isinstance(bp_input, dict):
            for input_key, input_val in bp_input.items():
                if not isinstance(input_val, str):
                    continue
                # Check if value looks like an entity_id
                if "." in input_val and not input_val.startswith(("/", "http", "!")):
                    domain = input_val.split(".")[0]
                    if domain in common.ENTITY_DOMAINS:
                        if input_val not in entity_registry:
                            _add("BLUEPRINT_STALE_INPUT", "P2",
                                 f"{alias} — Blueprint-Input '{input_key}' referenziert "
                                 f"geloeschte Entity: {input_val}",
                                 file=auto.get("_source_file", ""),
                                 automation=alias,
                                 entities=[input_val])


# ── Check: LEGACY_TEMPLATE (Deadline 2026.6!) ───────────────────────────────

def check_legacy_templates(yaml_texts: dict):
    """Detect legacy 'platform: template' format. Must migrate before 2026.6.

    Legacy format:
      sensor:
        - platform: template
          sensors:
            my_sensor:
              value_template: "{{ states('sensor.x') }}"

    Modern format:
      template:
        - sensor:
            - name: My Sensor
              state: "{{ states('sensor.x') }}"
    """
    for fpath, content in yaml_texts.items():
        lines = content.splitlines(True)

        in_legacy_block = False
        block_start = 0
        for i, line in enumerate(lines, 1):
            stripped = line.strip()
            if re.match(r"-?\s*platform:\s*template\s*$", stripped):
                in_legacy_block = True
                block_start = i
                # Build fix: the line itself
                old = line.rstrip("\n")
                _add("LEGACY_TEMPLATE", "P1",
                     f"Zeile {i}: 'platform: template' ist DEPRECATED (Deadline 2026.6). "
                     f"Migration auf modernes 'template:' Format erforderlich. "
                     f"Datei: {os.path.basename(fpath)}",
                     file=fpath,
                     fix={
                         "search": old,
                         "replace": "# LEGACY FORMAT — Migration erforderlich!\n"
                                    "# Alt:  sensor: / - platform: template / sensors: / name: / value_template:\n"
                                    "# Neu:  template: / - sensor: / - name: / state:\n"
                                    "# Anleitung: https://www.home-assistant.io/integrations/template/\n"
                                    + old,
                         "file_path": fpath,
                         "line": i,
                     })
            if in_legacy_block and stripped.startswith("sensors:"):
                in_legacy_block = False

    # Also scan configuration.yaml for legacy sensor includes
    config_yaml = f"{common.CONFIG_DIR}/configuration.yaml"
    if os.path.isfile(config_yaml):
        try:
            with open(config_yaml, "r", errors="replace") as f:
                text = f.read()
            # Check for legacy sensor: !include pattern that might contain platform: template
            if re.search(r"^sensor:\s*!include", text, re.MULTILINE):
                _add("LEGACY_TEMPLATE_INCLUDE", "P3",
                     "configuration.yaml hat 'sensor: !include' — "
                     "pruefen ob eingebundene Datei 'platform: template' enthaelt",
                     file=config_yaml)
        except Exception:
            pass


# ── Check: MISSING_GRACE_PERIOD (motion sensors without debounce) ────────────

def check_missing_grace(automations: list, yaml_texts: dict):
    """Detect motion/presence triggers without for: debounce on OFF transition."""
    motion_patterns = re.compile(
        r"entity_id:\s*(binary_sensor\.\S*(?:motion|presence|pir|mmwave|occupancy)\S*)",
        re.IGNORECASE
    )
    for auto in automations:
        alias = auto.get("alias", auto.get("id", "?"))
        aid = auto.get("id", alias)
        text = yaml_texts.get(aid, "")
        if not text:
            continue
        # Skip FSM automations (they handle grace via timers, not for:)
        if re.search(r"input_select\.\S*(?:fsm|state|motion_state)", text, re.I):
            continue
        # Check if ANY trigger block with this entity going to off has for:
        for m in motion_patterns.finditer(text):
            entity = m.group(1)
            # Find the trigger block containing this entity
            # Look backwards for "- trigger:" or "- platform:" and forwards for next trigger
            block_start = text.rfind("- trigger:", 0, m.start())
            if block_start < 0:
                block_start = text.rfind("- platform:", 0, m.start())
            if block_start < 0:
                block_start = max(0, m.start() - 200)
            # Find next trigger block
            next_trigger = text.find("- trigger:", m.end())
            if next_trigger < 0:
                next_trigger = text.find("- platform:", m.end())
            block_end = next_trigger if next_trigger > 0 else min(m.end() + 300, len(text))
            block = text[block_start:block_end]
            if ('to: "off"' in block or "to: 'off'" in block) and "for:" not in block:
                _add("MISSING_GRACE_PERIOD", "P3",
                     f"Motion-Trigger {entity} wechselt zu OFF ohne for:-Debounce "
                     f"(Flattern moeglich, min. 30s empfohlen)",
                     automation=alias)


# ── Check: NO_MANUAL_OVERRIDE ────────────────────────────────────────────────

def check_manual_override_missing(automations: list, yaml_texts: dict):
    """Detect light automations that lack manual override awareness."""
    for auto in automations:
        alias = auto.get("alias", auto.get("id", "?"))
        aid = auto.get("id", alias)
        text = yaml_texts.get(aid, "")
        if not text:
            continue
        has_light_action = bool(re.search(r"(light\.turn_on|light\.toggle)", text))
        has_motion_trigger = bool(re.search(
            r"entity_id:\s*binary_sensor\.\S*(?:motion|presence|pir|mmwave|occupancy)", text, re.I))
        # Check for any override mechanism: input_boolean, input_select (incl. FSM states)
        has_override = bool(re.search(
            r"(input_boolean|input_select)\.\S*(?:override|manual|manuell|auto_off|blockiert|fsm|motion_state)",
            text, re.I))
        if has_light_action and has_motion_trigger and not has_override:
            _add("NO_MANUAL_OVERRIDE", "P3",
                 f"Motion-Licht-Automation ohne Override-Entity — "
                 f"manuelles Einschalten wird vom naechsten motion-off ueberschrieben. "
                 f"Empfehlung: input_boolean fuer Override oder FSM L2+",
                 automation=alias)


# ── Check: HELPER_FIRST (inline template sensors that should be helpers) ─────

def check_helper_first(yaml_texts: dict):
    """Detect inline value_template in automation actions (not conditions)."""
    for aid, text in yaml_texts.items():
        # Only count value_template in action section, not in condition/trigger
        action_start = text.find("action:")
        if action_start < 0:
            continue
        action_text = text[action_start:]
        templates = re.findall(r"value_template:", action_text)
        if len(templates) >= 3:
            _add("HELPER_FIRST", "P3",
                 f"Automation hat {len(templates)} value_template in Actions — "
                 f"als Template-Sensoren (Helpers) auslagern fuer Testbarkeit und Wiederverwendung",
                 automation=aid)


# ── Check: COPY_PASTE_CYCLES (Gerti-Pattern: fensterwarnung) ─────────────────

def check_copy_paste_cycles(yaml_texts: dict):
    """3+ identical delay+condition+service blocks → suggest repeat:."""
    for fpath, content in yaml_texts.items():
        # Count delay: lines in sequence — proxy for copy-paste cycles
        delay_lines = [l.strip() for l in content.splitlines() if re.match(r"- delay:", l.strip())]
        if len(delay_lines) >= 3:
            # Check for identical delay values (sign of copy-paste)
            unique_delays = set(delay_lines)
            if len(unique_delays) < len(delay_lines) / 2:
                _add("COPY_PASTE_CYCLES", "P3",
                     f"{len(delay_lines)} delay:-Bloecke gefunden, davon {len(delay_lines)-len(unique_delays)} Duplikate"
                     " — repeat: verwenden statt copy-paste Zyklen",
                     file=fpath)


# ── Check: RESTART_MODE_WITH_DELAY (Gerti-Pattern: bwm_reset) ────────────────

def check_restart_mode_with_delay(automations: list, yaml_texts: dict):
    """mode: restart + delay: > 5s → restart kills delay, use timer.start."""
    for auto in automations:
        mode = auto.get("mode", "single")
        if mode != "restart":
            continue
        fpath = auto.get("_source_file", "")
        if not fpath or fpath not in yaml_texts:
            continue
        content = yaml_texts[fpath]
        # Find delay: in same file with >5s
        delay_re = re.compile(r"delay:\s*(\S+)\s*$", re.MULTILINE)
        for m in delay_re.finditer(content):
            val = m.group(1).strip("'\"")
            try:
                if ":" in val and not val.startswith("{"):
                    parts = val.split(":")
                    secs = int(parts[-1]) + int(parts[-2]) * 60
                    if len(parts) > 2:
                        secs += int(parts[-3]) * 3600
                elif val.isdigit():
                    secs = int(val)
                else:
                    continue
                if secs > 5:
                    alias = auto.get("alias", auto.get("id", fpath))
                    _add("RESTART_WITH_DELAY", "P2",
                         f"'{alias}': mode: restart + delay: {val} ({secs}s)"
                         " — Restart bricht laufenden Delay ab; timer.start verwenden (restart-sicher)",
                         file=fpath)
                    break
            except (ValueError, IndexError, AttributeError):
                continue


# ── Check: HARDCODED_BLUEPRINT_ENTITIES (Gerti-Pattern: rollladen*) ──────────

def check_hardcoded_blueprint_entities(automations: list, yaml_texts: dict):
    """Blueprint actions reference non-parametrized (hardcoded) entity_ids."""
    # Common globally-hardcoded helpers seen in Gerti's patterns
    hardcoded_patterns = [
        r"input_select\.rollladenmodus",
        r"input_number\.rollladenposition_",
        r"input_select\.tagesabschnitt",
        r"sensor\.wetterstation_temperatur",
    ]
    for fpath, content in yaml_texts.items():
        # Only check files that look like blueprints
        if "blueprint:" not in content:
            continue
        for pattern in hardcoded_patterns:
            if re.search(pattern, content):
                entity = re.search(pattern, content).group(0)
                _add("HARDCODED_BLUEPRINT_ENTITY", "P2",
                     f"Blueprint referenziert nicht-parametrierte Entity '{entity}'"
                     " — als blueprint input: Parameter auslagern",
                     file=fpath)


# ── Main ─────────────────────────────────────────────────────────────────────

def main():
    json_mode = "--json" in sys.argv
    fix_mode = "--fix" in sys.argv
    scope = "full"
    for i, a in enumerate(sys.argv):
        if a == "--scope" and i + 1 < len(sys.argv):
            scope = sys.argv[i + 1]

    # Discover
    yaml_files = common.discover_yaml_files()
    automations = common.discover_all_automations()
    entity_registry = common.load_entity_registry()

    # Pre-load raw text once — avoids repeated file reads in check_* functions
    yaml_texts: dict[str, str] = {}
    for _f in yaml_files:
        try:
            with open(_f, "r", errors="replace") as _fh:
                yaml_texts[_f] = _fh.read()
        except OSError:
            yaml_texts[_f] = ""

    # Live states from Supervisor API (best-effort, empty dict if unavailable)
    live_states = common.load_live_states()

    # Build config-defined entity set
    config_entities = set(entity_registry.keys())

    if not automations and not yaml_files:
        if json_mode:
            common.output_json({"findings": [], "summary": "Keine Automationen gefunden"})
        else:
            print(common.fmt_wrn("Keine Automationen gefunden"))
        sys.exit(0)

    # Run checks based on scope
    if scope in ("full", "orphans"):
        check_orphan_timers(automations, config_entities)
        check_ghost_automations(automations, entity_registry)
        check_orphan_helpers(automations, config_entities)

    if scope in ("full", "syntax"):
        check_deprecated_syntax(automations, yaml_texts)
        check_unquoted_off(yaml_texts)
        check_missing_not_from(automations)
        check_restart_unsafe_delay(automations, yaml_texts)
        check_float_without_default(yaml_texts)
        check_complexity(automations)
        check_missing_mode(automations)
        check_duplicate_candidates(automations)
        check_naming(automations, entity_registry)
        check_blueprints(automations, entity_registry)
        check_legacy_templates(yaml_texts)
        check_missing_grace(automations, yaml_texts)
        check_manual_override_missing(automations, yaml_texts)
        check_helper_first(yaml_texts)
        check_copy_paste_cycles(yaml_texts)
        check_restart_mode_with_delay(automations, yaml_texts)
        check_hardcoded_blueprint_entities(automations, yaml_texts)

    if scope in ("full", "hmip"):
        check_hmip_dc_risk(automations, entity_registry)
        check_hmip_burst_wakeup(automations, entity_registry)
        check_hmip_fal_wp(entity_registry)

    if scope in ("full", "live") and live_states:
        check_stale_automations(live_states)
        check_unavailable_entities(automations, live_states)
        check_low_battery(live_states)
        check_missing_services(automations, live_states)
        check_disabled_automations(live_states)

    # Output
    p1 = [f for f in FINDINGS if f["severity"] == "P1"]
    p2 = [f for f in FINDINGS if f["severity"] == "P2"]
    p3 = [f for f in FINDINGS if f["severity"] == "P3"]
    fixable = [f for f in FINDINGS if f.get("fix")]

    if fix_mode:
        # --fix mode: output only fixable findings as search/replace blocks
        if json_mode:
            fixes = []
            for f in fixable:
                fx = f["fix"]
                fixes.append({
                    "check": f["check"],
                    "file": fx.get("file_path", ""),
                    "line": fx.get("line", 0),
                    "search": fx["search"],
                    "replace": fx["replace"],
                })
            common.output_json({"fixes": fixes, "fixable_count": len(fixes),
                               "total_findings": len(FINDINGS)})
        else:
            common.output_text_header("lia audit --fix — Deterministische Patches")
            if not fixable:
                print(f"  {common.G}Keine automatisch fixbaren Probleme.{common.NC}")
            else:
                print(f"  {len(fixable)} von {len(FINDINGS)} Findings automatisch fixbar.")
                print(f"  Patches pruefen, dann manuell anwenden + ha core check.")
                print()

                # Group by file
                by_file = defaultdict(list)
                for f in fixable:
                    fx = f["fix"]
                    by_file[fx.get("file_path", "?")].append(f)

                for fpath, findings in sorted(by_file.items()):
                    rel = fpath.replace("/config/", "") if fpath else "?"
                    print(common.fmt_hdr(f"  --- {rel} ---"))
                    print()
                    for f in sorted(findings, key=lambda x: x["fix"].get("line", 0)):
                        fx = f["fix"]
                        print(f"  # [{f['check']}] Zeile {fx.get('line', '?')}: {f['message']}")
                        print(f"  search:")
                        for sl in fx["search"].splitlines():
                            print(f"    {sl}")
                        print(f"  replace:")
                        for rl in fx["replace"].splitlines():
                            print(f"    {rl}")
                        print()

            print(common.fmt_hdr("=" * 60))
            print(f"  {len(fixable)} Patches | {len(FINDINGS) - len(fixable)} manuell | ha core check nach Anwendung")
            print(common.fmt_hdr("=" * 60))
            print()

        sys.exit(0 if not fixable else 2)

    if json_mode:
        # Include fix data in regular JSON output
        clean_findings = []
        for f in FINDINGS:
            cf = {k: v for k, v in f.items() if not k.startswith("_")}
            if cf.get("fix"):
                cf["fix"] = {k: v for k, v in cf["fix"].items() if k != "file_path"}
            clean_findings.append(cf)
        common.output_json({
            "findings": clean_findings,
            "summary": {
                "total": len(FINDINGS),
                "p1": len(p1),
                "p2": len(p2),
                "p3": len(p3),
                "fixable": len(fixable),
                "automations_scanned": len(automations),
                "files_scanned": len(yaml_files),
            },
        })
    else:
        common.output_text_header("lia audit — Automations-Gesundheitscheck")
        print(f"  Gescannt: {len(yaml_files)} Dateien, {len(automations)} Automationen")
        print(f"  Scope: {scope}")
        print()

        if not FINDINGS:
            print(f"  {common.G}Keine Probleme gefunden.{common.NC}")
        else:
            if p1:
                print(f"  {common.R}{common.BOLD}P1 — Kritisch ({len(p1)}){common.NC}")
                print()
                for f in p1:
                    loc = f"  {common.C}{f['file']}{common.NC}" if f["file"] else ""
                    auto = f"  [{f['automation']}]" if f["automation"] else ""
                    print(f"  {common.R}[P1]{common.NC} {f['check']}: {f['message']}{loc}{auto}")
                print()

            if p2:
                print(f"  {common.Y}{common.BOLD}P2 — Wichtig ({len(p2)}){common.NC}")
                print()
                for f in p2:
                    loc = f"  {common.C}{f['file']}{common.NC}" if f["file"] else ""
                    auto = f"  [{f['automation']}]" if f["automation"] else ""
                    print(f"  {common.Y}[P2]{common.NC} {f['check']}: {f['message']}{loc}{auto}")
                print()

            if p3:
                print(f"  P3 — Hinweise ({len(p3)})")
                print()
                for f in p3:
                    loc = f"  {common.C}{f['file']}{common.NC}" if f["file"] else ""
                    print(f"  [P3] {f['check']}: {f['message']}{loc}")
                print()

        print(common.fmt_hdr("=" * 60))
        total_str = f"{len(p1)} P1 | {len(p2)} P2 | {len(p3)} P3"
        print(f"  Ergebnis: {total_str} in {len(automations)} Automationen")
        print(common.fmt_hdr("=" * 60))
        print()

    _exit_rc = 1 if p1 else (2 if p2 else 0)
    common.log_activity("audit", _exit_rc,
                        p1=len(p1), p2=len(p2), p3=len(p3),
                        fixable=len(fixable), automations=len(automations),
                        files=len(yaml_files), scope=scope)
    sys.exit(_exit_rc)



# ── Proportionalitätsprüfung ─────────────────────────────────────────────────

from typing import Optional as _Optional

FSM_LEVEL_RANK: dict[str, int] = {"L0": 0, "L1": 1, "L2": 2, "L3": 3, "L4": 4, "L5": 5}


def check_proportionality(automation: dict, proposed_level: str) -> _Optional[dict]:
    """Warn if proposed FSM level is over-engineered for the use case."""
    triggers = automation.get("trigger", automation.get("triggers", []))
    if not isinstance(triggers, list): triggers = [triggers]
    actions = automation.get("action", automation.get("actions", []))
    if not isinstance(actions, list): actions = [actions]
    conditions = automation.get("condition", automation.get("conditions", []))
    if not isinstance(conditions, list): conditions = [conditions]

    needs_override = any(
        isinstance(a, dict) and a.get("action", a.get("service", "")) in (
            "input_select.select_option", "input_boolean.turn_on", "input_boolean.turn_off")
        for a in actions)
    # Only timer.* service calls, NOT entities that happen to be timer targets
    needs_timer = any(
        isinstance(a, dict) and str(a.get("action", a.get("service", ""))).startswith("timer.")
        for a in actions)
    has_multiple_triggers = len(triggers) > 2
    has_recovery = any("homeassistant_started" in str(t) or "not_from" in str(t) for t in triggers)

    if has_recovery or (needs_override and needs_timer and has_multiple_triggers):
        minimum = "L3"
    elif needs_override and needs_timer:
        minimum = "L2"
    elif needs_override or needs_timer or len(conditions) > 0:
        minimum = "L1"
    else:
        minimum = "L0"

    proposed_rank = FSM_LEVEL_RANK.get(proposed_level, 0)
    minimum_rank = FSM_LEVEL_RANK.get(minimum, 0)
    if proposed_rank > minimum_rank + 1:
        return {"code": "OVERENGINEERED", "severity": "P3",
                "message": f"Level {proposed_level} ueberdimensioniert — nur {minimum} benoetigt. Trotzdem {proposed_level}?",
                "proposed": proposed_level, "recommended": minimum}
    return None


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
