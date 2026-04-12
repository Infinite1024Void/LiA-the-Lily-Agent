#!/usr/bin/env python3
"""lia_review.py — Universal automation review for lily-agent.

Understands, questions, checks, and suggests improvements for ANY automation —
regardless of domain (light, climate, cover, media, notify, appliance, ...).

LIA acts as Senior Automation Engineer:
1. VERSTEHEN  — Domain-Klassifizierung, Entity-Rollen, Ablaufdiagramm
2. RUECKFRAGEN — Regelbasierte Fragen an den Nutzer (physischer Kontext, Edge Cases)
3. PRUEFEN    — Domain-spezifische Checks (Lux, Fenster, Wind, Cooldown, ...)
4. VERBESSERN — Kontext fuer Claude: YAML + States + Rollen + Verwandte + Checks

Output: structured JSON or human-readable text.

Usage:
  python3 lia_review.py <alias_or_id>           # full review with warnings + patches
  python3 lia_review.py <alias_or_id> --json     # JSON for Claude
  python3 lia_review.py <alias_or_id> --fix      # deterministic patches + "needs Claude" list
  python3 lia_review.py <alias_or_id> --fix --json  # patches as JSON
  python3 lia_review.py --list                    # list all automations
  python3 lia_review.py --file <path.yaml>        # review automation from file

Exit 0 = OK. Exit 1 = automation not found.
"""

import json
import os
import re
import sys
from collections import defaultdict
import importlib.util

_SELF_DIR = os.path.dirname(os.path.abspath(__file__))
_spec = importlib.util.spec_from_file_location("common", os.path.join(_SELF_DIR, "lia_common.py"))
common = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(common)

# ── Domain Classification ────────────────────────────────────────────────────

DOMAIN_HINTS = [
    (["light", "licht", "dim", "bright", "led", "lampe", "leuchte"], "lighting"),
    (["climate", "heizung", "thermostat", "temperatur", "trv", "fal", "fbh"], "climate"),
    (["cover", "rollo", "rolladen", "jalousie", "shutter", "blind", "markise"], "cover"),
    (["media_player", "tv", "audio", "speaker", "sonos", "receiver"], "media"),
    (["notify", "notification", "telegram", "push", "alert", "benachricht"], "notification"),
    (["presence", "motion", "bewegung", "pir", "praesenz", "occupancy", "anwesenheit"], "presence"),
    (["lock", "schloss", "alarm", "security", "sicher"], "security"),
    (["fan", "luefter", "ventilator", "lueftung", "ventilation"], "ventilation"),
    (["scene", "szene", "stimmung", "mood"], "scene"),
    (["vacuum", "saugroboter", "roborock", "mop"], "vacuum"),
    (["irrigation", "bewaesserung", "garten", "garden", "rasen", "sprinkler"], "irrigation"),
    (["energy", "solar", "strom", "power", "watt", "kwh", "pv", "wechselrichter"], "energy"),
    (["washing", "wasch", "trockner", "dryer", "spuel", "dishwash"], "appliance"),
    (["water", "wasser", "leak", "hochwasser", "rain", "regen"], "water"),
    (["smoke", "rauch", "co2", "gas", "feuer", "fire"], "safety"),
    (["morning", "morgen", "night", "nacht", "wakeup", "sleep", "routine"], "routine"),
    (["timer", "countdown", "delay", "zeitschalter"], "timer"),
    (["button", "taster", "remote", "fernbedienung", "schalter"], "input_device"),
]


def classify_domain(automation: dict) -> str:
    """Classify automation domain from alias, entities, and actions."""
    alias = str(automation.get("alias", automation.get("id", ""))).lower()
    entities = common.extract_entities(automation)
    all_text = alias + " " + " ".join(entities)

    scores = defaultdict(int)
    for keywords, domain in DOMAIN_HINTS:
        for kw in keywords:
            if kw in all_text:
                scores[domain] += 1

    # Also classify by entity domains
    entity_domains = defaultdict(int)
    for e in entities:
        d = e.split(".")[0]
        entity_domains[d] += 1

    domain_map = {
        "light": "lighting", "climate": "climate", "cover": "cover",
        "media_player": "media", "fan": "ventilation", "lock": "security",
        "vacuum": "vacuum", "scene": "scene",
    }
    for ed, count in entity_domains.items():
        if ed in domain_map:
            scores[domain_map[ed]] += count

    if scores:
        return max(scores, key=scores.get)
    return "generic"


# ── Domain-Specific Check Rules ──────────────────────────────────────────────

def domain_checks(automation: dict, domain: str, live_states: dict) -> list[dict]:
    """Run domain-specific quality checks. Returns list of findings."""
    findings = []
    raw = json.dumps(automation)
    alias = automation.get("alias", automation.get("id", "?"))
    entities = common.extract_entities(automation)

    # Universal checks (every domain)
    triggers = automation.get("trigger", automation.get("triggers", []))
    if not isinstance(triggers, list):
        triggers = [triggers]
    actions = automation.get("action", automation.get("actions", automation.get("sequence", [])))
    if not isinstance(actions, list):
        actions = [actions]

    if not triggers:
        findings.append({"severity": "P1", "check": "NO_TRIGGER",
                        "message": "Automation hat keinen Trigger"})
    if not actions:
        findings.append({"severity": "P1", "check": "NO_ACTION",
                        "message": "Automation hat keine Action"})

    # Check for hardcoded time values that should be helpers
    time_matches = re.findall(r"'(\d{2}:\d{2}(?::\d{2})?)'", raw)
    if len(time_matches) > 2:
        findings.append({"severity": "P3", "check": "HARDCODED_TIMES",
                        "message": f"{len(time_matches)} hardcodierte Zeitwerte — input_datetime Helper erwaegen"})

    # Check for missing condition (automation fires unconditionally)
    conditions = automation.get("condition", automation.get("conditions", []))
    if not conditions and len(triggers) > 0 and domain not in ("notification", "routine", "safety"):
        findings.append({"severity": "P3", "check": "NO_CONDITION",
                        "message": "Automation ohne Bedingung — feuert bei JEDEM Trigger. Gewollt?"})

    # Domain: lighting
    if domain == "lighting":
        has_lux = any("lux" in e or "illuminance" in e or "helligkeit" in e for e in entities)
        has_motion = any("motion" in e or "bewegung" in e or "presence" in e or "pir" in e for e in entities)
        if has_motion and not has_lux:
            findings.append({"severity": "P3", "check": "LIGHT_NO_LUX",
                            "message": "Bewegungsmelder ohne Lux-Bedingung — Licht schaltet auch bei Tageslicht"})
        has_timeout = (_has_trigger_with_for(triggers) or
                       _has_timer_entity(entities) or
                       _has_action_type(actions, ("delay",)))
        if not has_timeout and has_motion:
            findings.append({"severity": "P3", "check": "LIGHT_NO_TIMEOUT",
                            "message": "Bewegungslicht ohne Timeout (for: / timer / delay) — Licht bleibt ewig an"})

    # Domain: climate
    if domain == "climate":
        has_window = any("window" in e or "fenster" in e or "door" in e or "tuer" in e for e in entities)
        has_thermostat = any(e.startswith("climate.") for e in entities)
        if has_thermostat and not has_window:
            findings.append({"severity": "P3", "check": "CLIMATE_NO_WINDOW",
                            "message": "Heizungssteuerung ohne Fensterkontakt — heizt bei offenem Fenster weiter"})

    # Domain: cover
    if domain == "cover":
        has_wind = any("wind" in e for e in entities)
        if not has_wind and "sun" in raw:
            findings.append({"severity": "P3", "check": "COVER_NO_WIND",
                            "message": "Beschattung ohne Windschutz — Rollladen faehrt bei Sturm runter"})

    # Domain: notification
    if domain == "notification":
        has_cooldown = (_has_action_type(actions, ("delay", "wait_for_trigger")) or
                        _has_trigger_with_for(triggers) or
                        automation.get("mode") in ("single", "restart"))
        if not has_cooldown:
            has_state_trigger = any(
                isinstance(t, dict) and t.get("trigger", t.get("platform", "")) == "state"
                for t in triggers
            )
            if has_state_trigger:
                findings.append({"severity": "P3", "check": "NOTIFY_FLOOD",
                                "message": "State-Trigger Notification ohne Cooldown — kann bei flapping spammen"})

    # Domain: appliance (Waschmaschine etc)
    if domain == "appliance":
        has_power = any("power" in e or "watt" in e or "energy" in e for e in entities)
        if not has_power:
            findings.append({"severity": "P3", "check": "APPLIANCE_NO_POWER",
                            "message": "Geraete-Automation ohne Leistungssensor — Zustandserkennung unzuverlaessig"})

    # Check entity live states
    if live_states:
        for eid in entities:
            if eid in live_states:
                state = live_states[eid].get("state", "")
                if state in ("unavailable", "unknown"):
                    findings.append({"severity": "P2", "check": "ENTITY_OFFLINE",
                                    "message": f"{eid} ist aktuell {state}",
                                    "entity": eid})

    return findings


# ── Context Gathering ────────────────────────────────────────────────────────


def _has_action_type(actions: list, keys: tuple) -> bool:
    """Check if any action in the list (recursively through choose) contains a key."""
    for a in actions:
        if not isinstance(a, dict):
            continue
        if any(k in a for k in keys):
            return True
        # Recurse into choose branches
        if "choose" in a:
            for choice in a.get("choose", []):
                if isinstance(choice, dict):
                    if _has_action_type(choice.get("sequence", []), keys):
                        return True
            if _has_action_type(a.get("default", []), keys):
                return True
    return False


def _has_trigger_with_for(triggers: list) -> bool:
    """Check if any trigger has a 'for:' duration."""
    for t in triggers:
        if isinstance(t, dict) and "for" in t:
            return True
    return False


def _has_timer_entity(entities: set) -> bool:
    """Check if any entity is a timer."""
    return any(e.startswith("timer.") for e in entities)


# ── Behavior Summary (Intent Verification) ───────────────────────────────────

def generate_behavior_summary(automation: dict, domain: str, entities: set,
                              entity_states: dict) -> dict:
    """Generate plain-language description of what the automation actually does.

    Returns dict with:
    - summary: one-line human description
    - when: trigger description(s)
    - only_if: condition description(s)  (empty = fires always)
    - then: action description(s)
    - timeout: how/when it stops (empty = no auto-off)
    - mode_behavior: what happens on re-trigger
    - gaps: things the automation does NOT handle
    """
    triggers = automation.get("trigger", automation.get("triggers", []))
    if not isinstance(triggers, list):
        triggers = [triggers]
    conditions = automation.get("condition", automation.get("conditions", []))
    if not isinstance(conditions, list):
        conditions = [conditions]
    actions = automation.get("action", automation.get("actions", automation.get("sequence", [])))
    if not isinstance(actions, list):
        actions = [actions]
    mode = automation.get("mode", "single")

    # ── WHEN (triggers) ──────────────────────────────────────────────────────
    when = []
    for t in triggers:
        if not isinstance(t, dict):
            continue
        ttype = t.get("trigger", t.get("platform", ""))
        eid = t.get("entity_id", "")
        if isinstance(eid, list):
            eid = ", ".join(eid[:3])
        eid_short = eid.split(".")[-1] if "." in str(eid) else str(eid)
        to = t.get("to", "")
        frm = t.get("from", "")
        for_dur = t.get("for", "")
        tid = t.get("id", "")

        if ttype == "state":
            desc = f"{eid_short}"
            if to:
                desc += f" wechselt auf '{to}'"
            if frm:
                desc += f" (von '{frm}')"
            if for_dur:
                desc += f" fuer {for_dur}"
        elif ttype == "time":
            desc = f"Uhrzeit: {t.get('at', '?')}"
        elif ttype == "sun":
            event = t.get("event", "?")
            offset = t.get("offset", "")
            desc = f"Sonne: {event}" + (f" {offset}" if offset else "")
        elif ttype == "numeric_state":
            above = t.get("above", "")
            below = t.get("below", "")
            desc = f"{eid_short}"
            if above:
                desc += f" > {above}"
            if below:
                desc += f" < {below}"
        elif ttype == "homeassistant":
            desc = f"HA {t.get('event', 'start')}"
        elif ttype == "event":
            desc = f"Event: {t.get('event_type', '?')}"
        elif ttype == "device":
            desc = f"Geraet: {t.get('type', '?')} {t.get('subtype', '')}"
        elif ttype == "time_pattern":
            desc = f"Zyklisch: /{t.get('minutes', t.get('seconds', t.get('hours', '?')))}"
        else:
            desc = f"{ttype}: {eid_short}" if eid_short else ttype

        if tid:
            desc = f"[{tid}] {desc}"
        when.append(desc)

    # ── ONLY IF (conditions) ─────────────────────────────────────────────────
    only_if = []
    for c in conditions:
        if not isinstance(c, dict):
            continue
        ctype = c.get("condition", "")
        eid = c.get("entity_id", "")
        eid_short = eid.split(".")[-1] if isinstance(eid, str) and "." in eid else str(eid)
        state = c.get("state", "")
        above = c.get("above", "")
        below = c.get("below", "")

        if ctype == "state" and state:
            only_if.append(f"{eid_short} ist '{state}'")
        elif ctype == "numeric_state":
            desc = eid_short
            if above:
                desc += f" > {above}"
            if below:
                desc += f" < {below}"
            only_if.append(desc)
        elif ctype == "time":
            after = c.get("after", "")
            before = c.get("before", "")
            if after and before:
                only_if.append(f"zwischen {after} und {before}")
            elif after:
                only_if.append(f"nach {after}")
            elif before:
                only_if.append(f"vor {before}")
        elif ctype == "sun":
            only_if.append(f"Sonne {c.get('after', c.get('before', '?'))}")
        elif ctype == "template":
            tpl = str(c.get("value_template", ""))[:60]
            only_if.append(f"Template: {tpl}")
        elif ctype == "trigger":
            only_if.append(f"Trigger war: {c.get('id', '?')}")
        else:
            only_if.append(f"{ctype}: {eid_short}")

    # ── THEN (actions) ───────────────────────────────────────────────────────
    then = []
    def _describe_actions(action_list, depth=0):
        for a in action_list:
            if not isinstance(a, dict):
                continue
            if "choose" in a:
                then.append("VERZWEIGUNG (choose):")
                for ci, choice in enumerate(a.get("choose", [])):
                    if isinstance(choice, dict):
                        conds = choice.get("conditions", choice.get("condition", []))
                        label = "?"
                        if isinstance(conds, list):
                            for cc in conds:
                                if isinstance(cc, dict):
                                    if cc.get("condition") == "trigger" and cc.get("id"):
                                        label = f"Trigger={cc['id']}"
                                        break
                                    if cc.get("state"):
                                        label = f"State={cc['state']}"
                                        break
                        then.append(f"  WENN {label}:")
                        _describe_actions(choice.get("sequence", []), depth + 1)
                default = a.get("default", [])
                if default:
                    then.append("  SONST:")
                    _describe_actions(default, depth + 1)
            elif "delay" in a:
                then.append(f"{'  ' * depth}WARTE {a['delay']}")
            elif "wait_for_trigger" in a:
                then.append(f"{'  ' * depth}WARTE AUF Trigger")
            else:
                svc = a.get("action", a.get("service", ""))
                target = a.get("target", a.get("data", {}).get("entity_id", ""))
                if isinstance(target, dict):
                    target = target.get("entity_id", "")
                if isinstance(target, list):
                    target = ", ".join(t.split(".")[-1] for t in target[:3])
                elif isinstance(target, str) and "." in target:
                    target = target.split(".")[-1]
                svc_short = svc.split(".")[-1] if "." in svc else svc
                desc = f"{'  ' * depth}{svc_short}"
                if target:
                    desc += f" → {target}"
                data = a.get("data", {})
                if isinstance(data, dict):
                    for k, v in data.items():
                        if k not in ("entity_id",) and not isinstance(v, (dict, list)):
                            desc += f" ({k}={v})"
                            break
                then.append(desc)

    _describe_actions(actions)

    # ── TIMEOUT ──────────────────────────────────────────────────────────────
    timeout = None
    for t in triggers:
        if isinstance(t, dict) and t.get("for"):
            timeout = f"Trigger-for: {t['for']}"
            break
    if not timeout:
        timer_ents = [e for e in entities if e.startswith("timer.")]
        if timer_ents:
            timeout = f"Timer: {', '.join(timer_ents)}"
    if not timeout and _has_action_type(actions, ("delay",)):
        timeout = "delay in Actions"

    # ── MODE BEHAVIOR ────────────────────────────────────────────────────────
    mode_desc = {
        "single": "Bei erneutem Trigger waehrend Ausfuehrung: IGNORIERT",
        "restart": "Bei erneutem Trigger: laufende Ausfuehrung ABGEBROCHEN, neu gestartet",
        "queued": "Bei erneutem Trigger: in Warteschlange eingereiht",
        "parallel": "Bei erneutem Trigger: laeuft PARALLEL zur vorherigen",
    }

    # ── GAPS ─────────────────────────────────────────────────────────────────
    gaps = []
    if not only_if:
        gaps.append("Keine Bedingung — feuert bei JEDEM Trigger")
    if not timeout and domain in ("lighting", "presence"):
        gaps.append("Kein Timeout — kein automatisches Ausschalten")
    if not any("lux" in e or "illuminance" in e for e in entities) and domain == "lighting":
        gaps.append("Kein Helligkeitssensor — schaltet auch bei Tageslicht")
    if domain == "climate" and not any("window" in e or "fenster" in e for e in entities):
        gaps.append("Kein Fensterkontakt — heizt bei offenem Fenster weiter")
    if mode == "single" and _has_action_type(actions, ("delay", "wait_for_trigger")):
        gaps.append("mode: single + delay/wait — erneuter Trigger wird ignoriert")

    # One-line summary
    trigger_short = when[0] if when else "?"
    action_short = then[0] if then else "?"
    summary = f"WENN {trigger_short} → DANN {action_short}"
    if only_if:
        summary += f" (NUR WENN {only_if[0]})"

    return {
        "summary": summary,
        "when": when,
        "only_if": only_if if only_if else ["(keine Bedingung — feuert immer)"],
        "then": then,
        "timeout": timeout or "(kein Timeout)",
        "mode_behavior": mode_desc.get(mode, f"mode: {mode}"),
        "gaps": gaps,
    }


def generate_warnings(automation: dict, domain: str, entities: set,
                      entity_states: dict, related: list,
                      behavior: dict | None = None) -> list[dict]:
    """Generate machine-readable warnings from behavior gaps and YAML facts.

    Each warning is a concrete, verifiable fact — not a question.
    Claude reads these warnings and decides what to ask the user.

    Returns list of dicts: {code, severity, message}
    Severity: P1 = blocks correct behavior, P2 = risk, P3 = info

    Sources:
    1. behavior["gaps"]  → structural gaps detected by static analysis
    2. YAML value scan   → thresholds, for-durations, time triggers, choose branches
    3. Structural checks → multi-trigger types, mode+delay, related automations, offline entities
    """
    if behavior is None:
        behavior = {}
    warnings = []

    def _warn(code: str, severity: str, message: str):
        warnings.append({"code": code, "severity": severity, "message": message})

    triggers = automation.get("trigger", automation.get("triggers", []))
    if not isinstance(triggers, list):
        triggers = [triggers]
    actions = automation.get("action", automation.get("actions", automation.get("sequence", [])))
    if not isinstance(actions, list):
        actions = [actions]
    conditions = automation.get("condition", automation.get("conditions", []))
    if not isinstance(conditions, list):
        conditions = [conditions]
    mode = automation.get("mode", "single")

    # ── Helper ─────────────────────────────────────────────────────────────
    def _first_entity(*keywords) -> str:
        for e in sorted(entities):
            if any(k in e for k in keywords):
                return e.split(".")[-1]
        return ""

    def _first_trigger_entity() -> str:
        for t in triggers:
            if isinstance(t, dict):
                eid = t.get("entity_id", "")
                if isinstance(eid, list) and eid:
                    return eid[0].split(".")[-1]
                if isinstance(eid, str) and eid:
                    return eid.split(".")[-1]
        return ""

    gaps = behavior.get("gaps", [])
    _when = behavior.get("when", ["?"])
    when_desc = _when[0] if isinstance(_when, list) and _when else str(_when) if _when else "?"
    _then = behavior.get("then", ["?"])
    then_desc = _then[0] if isinstance(_then, list) and _then else str(_then) if _then else "?"

    # ── 1. GAP-DERIVED WARNINGS ────────────────────────────────────────────
    for gap in gaps:
        if "Keine Bedingung" in gap:
            _warn("NO_CONDITION", "P2",
                  f"Keine Bedingung: feuert bei jedem '{when_desc}' "
                  f"(auch nachts / Urlaub / Schlaf)")
        elif "kein automatisches Ausschalten" in gap or "Kein Timeout" in gap:
            target = _first_entity("light", "licht", "lamp", "lampe", "switch", "schalter")
            _warn("NO_TIMEOUT", "P2",
                  f"Kein Timeout: '{target or then_desc}' bleibt dauerhaft an "
                  f"— kein automatisches Ausschalten")
        elif "Helligkeitssensor" in gap or "Tageslicht" in gap:
            light = _first_entity("light", "licht", "lamp", "lampe")
            _warn("NO_LUX_SENSOR", "P3",
                  f"Kein Lux-Sensor: '{light or 'Licht'}' schaltet auch bei Tageslicht ein")
        elif "Fensterkontakt" in gap:
            climate = _first_entity("climate", "heiz", "thermostat")
            _warn("NO_WINDOW_CONTACT", "P3",
                  f"Kein Fensterkontakt: '{climate or 'Heizung'}' heizt auch bei offenem Fenster")
        elif "mode: single" in gap and "delay" in gap:
            trigger_ent = _first_trigger_entity()
            _warn("SINGLE_DELAY", "P2",
                  f"mode:single + delay/wait: erneuter Trigger "
                  f"'{trigger_ent or when_desc}' wird ignoriert waehrend Ausfuehrung laeuft")
        else:
            _warn("GAP", "P3", gap)

    # ── 2. YAML VALUE FACTS ────────────────────────────────────────────────
    for item in triggers + conditions:
        if not isinstance(item, dict):
            continue
        eid = item.get("entity_id", "")
        if isinstance(eid, list):
            eid = eid[0] if eid else ""
        eid_short = eid.split(".")[-1] if eid else ""
        above = item.get("above", "")
        below = item.get("below", "")
        if above and eid_short:
            _warn("THRESHOLD", "P3", f"Schwellwert: {eid_short} > {above}")
            break
        if below and eid_short:
            _warn("THRESHOLD", "P3", f"Schwellwert: {eid_short} < {below}")
            break

    for t in triggers:
        if isinstance(t, dict) and t.get("for"):
            eid = t.get("entity_id", "")
            if isinstance(eid, list):
                eid = eid[0] if eid else ""
            eid_short = eid.split(".")[-1] if eid else "Sensor"
            _warn("FOR_DURATION", "P3",
                  f"for-Debounce: '{eid_short}' muss {t['for']} im Zielzustand bleiben")
            break

    time_triggers = [t for t in triggers
                     if isinstance(t, dict)
                     and t.get("trigger", t.get("platform", "")) == "time"]
    if time_triggers:
        times = [str(t.get("at", "?")) for t in time_triggers[:2]]
        has_weekday_cond = any(
            isinstance(c, dict) and any(
                kw in str(c) for kw in ("weekday", "workday", "calendar")
            )
            for c in conditions
        )
        if not has_weekday_cond:
            _warn("TIME_NO_WEEKDAY", "P3",
                  f"Zeitgesteuert ({', '.join(times)}): keine Wochentag-/Kalender-Bedingung")

    def _has_choose_without_default(action_list) -> bool:
        for a in action_list:
            if not isinstance(a, dict):
                continue
            if "choose" in a and not a.get("default"):
                return True
            for sub_key in ("sequence", "then", "else"):
                if sub_key in a and isinstance(a[sub_key], list):
                    if _has_choose_without_default(a[sub_key]):
                        return True
        return False

    if _has_choose_without_default(actions):
        _warn("CHOOSE_NO_DEFAULT", "P2",
              "choose ohne default-Zweig: unbehandelter Fall moeglich")

    # ── 3. STRUCTURAL WARNINGS ─────────────────────────────────────────────
    if len(triggers) > 3:
        tr_types = set()
        for t in triggers:
            if isinstance(t, dict):
                tr_types.add(t.get("trigger", t.get("platform", "?")))
        if len(tr_types) > 1:
            _warn("MULTI_TRIGGER_TYPES", "P3",
                  f"{len(triggers)} Trigger, {len(tr_types)} verschiedene Typen: "
                  f"{', '.join(sorted(tr_types))}")

    has_delay_action = _has_action_type(actions, ("delay", "wait_for_trigger", "wait_template"))
    gap_already_covered = any("mode: single" in g for g in gaps)
    if mode == "single" and has_delay_action and not gap_already_covered:
        _warn("SINGLE_DELAY", "P2",
              f"mode:single + delay/wait: erneuter Trigger "
              f"'{_first_trigger_entity() or when_desc}' wird ignoriert")

    if related:
        top = related[0]
        if top.get("shared_count", 0) >= 3:
            shared = top.get("shared_entities", [])[:2]
            shared_str = (", ".join(e.split(".")[-1] for e in shared)
                          if shared else f"{top['shared_count']} Entities")
            _warn("RELATED_OVERLAP", "P3",
                  f"'{top['alias']}' teilt {top['shared_count']} Entities "
                  f"({shared_str}): Race Condition moeglich")

    offline = [e for e, s in entity_states.items()
               if s.get("state") in ("unavailable", "unknown")]
    if offline:
        offline_short = [e.split(".")[-1] for e in offline[:3]]
        _warn("ENTITY_OFFLINE", "P1",
              f"{len(offline)} Entity(s) offline: {', '.join(offline_short)}")

    return warnings


def generate_patches(warnings: list[dict], automation: dict,
                     entities: set, entity_states: dict) -> list[dict]:
    """Generate concrete deterministic YAML patches for actionable warnings.

    Each patch is a ready-to-apply fix — no LLM reasoning needed.
    Claude presents patches numbered, user selects, Claude applies.

    Returns list of dicts:
      {code, severity, title, patch_type, content, apply_hint}

    patch_type:
      "yaml_add"      — new YAML block to add (automation, helper, etc.)
      "yaml_replace"  — search/replace in existing file
      "mode_change"   — change automation mode field only
      "condition_add" — add condition block to existing automation
    """
    patches = []
    idx = [0]

    def _patch(code: str, severity: str, title: str,
               patch_type: str, content: str, apply_hint: str):
        idx[0] += 1
        patches.append({
            "idx":        idx[0],
            "code":       code,
            "severity":   severity,
            "title":      title,
            "patch_type": patch_type,
            "content":    content,
            "apply_hint": apply_hint,
        })

    # ── Helpers ───────────────────────────────────────────────────────────
    alias   = automation.get("alias", automation.get("id", "AUTOMATION"))
    mode    = automation.get("mode", "single")

    # Best-effort entity extraction
    trigger_entities = []
    triggers = automation.get("trigger", automation.get("triggers", []))
    if not isinstance(triggers, list): triggers = [triggers]
    for t in triggers:
        if isinstance(t, dict):
            eid = t.get("entity_id", "")
            if isinstance(eid, list): trigger_entities.extend(eid)
            elif eid: trigger_entities.append(eid)

    light_entities  = sorted(e for e in entities if e.startswith("light."))
    switch_entities = sorted(e for e in entities if e.startswith("switch."))
    sensor_entities = sorted(e for e in entities if e.startswith(("binary_sensor.", "sensor.")))
    target_entities = light_entities or switch_entities

    trigger_eid = trigger_entities[0] if trigger_entities else ""
    target_eid  = target_entities[0]  if target_entities  else ""

    # Compact names for YAML
    t_name = trigger_eid.split(".")[-1] if trigger_eid else "sensor"
    a_name = alias.lower().replace(" ", "_").replace("-", "_")[:30]

    # ── Patches per Warning Code ──────────────────────────────────────────

    warn_codes = {w["code"] for w in warnings}

    # SINGLE_DELAY → mode: restart
    if "SINGLE_DELAY" in warn_codes and mode == "single":
        _patch(
            code="SINGLE_DELAY",
            severity="P2",
            title="mode: single → mode: restart",
            patch_type="yaml_replace",
            content=f"search:  mode: single\nreplace: mode: restart",
            apply_hint=f"In '{alias}' — erneuter Trigger startet Automation neu statt ignoriert."
        )

    # CHOOSE_NO_DEFAULT → default-Zweig hinzufügen
    if "CHOOSE_NO_DEFAULT" in warn_codes:
        _patch(
            code="CHOOSE_NO_DEFAULT",
            severity="P2",
            title="choose: default-Zweig hinzufügen",
            patch_type="yaml_replace",
            content=(
                "Suche den choose:-Block ohne default: und ergänze:\n\n"
                "      default:\n"
                "        - action: system_log.write\n"
                "          data:\n"
                f"            message: \"{alias}: unbehandelter choose-Fall\"\n"
                "            level: warning"
            ),
            apply_hint="Verhindert stilles Ignorieren unbehandelter Zustände."
        )

    # NO_TIMEOUT → AUS-Automation mit Timer
    if "NO_TIMEOUT" in warn_codes and target_eid:
        t_short = target_eid.split(".")[-1]
        _patch(
            code="NO_TIMEOUT",
            severity="P2",
            title=f"AUS-Automation mit Timeout für '{t_short}'",
            patch_type="yaml_add",
            content=(
                f"- alias: \"{alias} AUS\"\n"
                f"  trigger:\n"
                f"    - trigger: state\n"
                f"      entity_id: {trigger_eid or 'binary_sensor.<sensor>'}\n"
                f"      to: \"off\"\n"
                f"      not_from: [unavailable, unknown]\n"
                f"      for: \"00:05:00\"  # ← Timeout anpassen\n"
                f"  action:\n"
                f"    - action: {target_eid.split('.')[0]}.turn_off\n"
                f"      target:\n"
                f"        entity_id: {target_eid}"
            ),
            apply_hint=f"Nach der bestehenden AN-Automation in automations.yaml einfügen."
        )

    # NO_CONDITION → Zeit-Bedingung Skeleton
    if "NO_CONDITION" in warn_codes:
        _patch(
            code="NO_CONDITION",
            severity="P2",
            title="Zeitbedingung hinzufügen (Skeleton)",
            patch_type="condition_add",
            content=(
                f"condition:\n"
                f"  - condition: time\n"
                f"    after: \"21:00:00\"  # ← Zeiten anpassen\n"
                f"    before: \"07:00:00\""
            ),
            apply_hint=f"In '{alias}' nach dem trigger:-Block einfügen."
        )

    # TIME_NO_WEEKDAY → workday-Bedingung
    if "TIME_NO_WEEKDAY" in warn_codes:
        _patch(
            code="TIME_NO_WEEKDAY",
            severity="P3",
            title="Wochentag-Bedingung hinzufügen",
            patch_type="condition_add",
            content=(
                f"  - condition: time\n"
                f"    weekday:\n"
                f"      - mon\n"
                f"      - tue\n"
                f"      - wed\n"
                f"      - thu\n"
                f"      - fri\n"
                f"  # Alternativ: workday-Sensor aus binary_sensor.workday_sensor"
            ),
            apply_hint=f"In '{alias}' zur bestehenden condition:-Liste hinzufügen."
        )

    # NO_LUX_SENSOR — nur Info-Patch (kein fix ohne echten Sensor)
    if "NO_LUX_SENSOR" in warn_codes:
        lux_candidates = sorted(
            e for e in entity_states
            if any(k in e for k in ("lux", "illuminance", "helligkeit"))
            and entity_states[e].get("state") not in ("unavailable", "unknown")
        )
        if lux_candidates:
            lux_eid = lux_candidates[0]
            _patch(
                code="NO_LUX_SENSOR",
                severity="P3",
                title=f"Lux-Bedingung mit '{lux_eid.split('.')[-1]}'",
                patch_type="condition_add",
                content=(
                    f"  - condition: numeric_state\n"
                    f"    entity_id: {lux_eid}\n"
                    f"    below: 50  # ← Lux-Schwelle aus echten Messungen setzen"
                ),
                apply_hint=f"Sensor '{lux_eid}' gefunden und aktuell verfügbar."
            )

    return patches


# ── Trace Analysis ───────────────────────────────────────────────────────────

def fetch_traces(automation_id: str) -> list[dict]:
    """Fetch last 5 automation traces from Supervisor API.

    Returns list of trace summaries: [{timestamp, trigger, condition_result,
    action_results, error}].
    """
    import urllib.request
    token = os.environ.get("SUPERVISOR_TOKEN", "")
    if not token or not automation_id:
        return []

    url = f"http://supervisor/core/api/trace/automation/{automation_id}"
    req = urllib.request.Request(url, headers={
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
    })
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            traces = json.loads(resp.read().decode())
    except Exception:
        return []

    summaries = []
    for trace in traces[:5]:
        summary = {
            "run_id": trace.get("run_id", ""),
            "timestamp": trace.get("timestamp", {}).get("start", ""),
            "state": trace.get("state", ""),
            "error": None,
            "trigger": None,
            "condition_passed": None,
            "steps_executed": 0,
            "stopped_at": None,
        }

        trace_data = trace.get("trace", {})

        # Trigger info
        trigger_steps = trace_data.get("trigger/0", trace_data.get("trigger", []))
        if isinstance(trigger_steps, list) and trigger_steps:
            t0 = trigger_steps[0] if trigger_steps else {}
            tv = t0.get("changed_variables", {}).get("trigger", {})
            summary["trigger"] = {
                "id": tv.get("id", ""),
                "platform": tv.get("platform", ""),
                "entity_id": tv.get("entity_id", ""),
                "from_state": tv.get("from_state", {}).get("state", "") if isinstance(tv.get("from_state"), dict) else "",
                "to_state": tv.get("to_state", {}).get("state", "") if isinstance(tv.get("to_state"), dict) else "",
            }

        # Condition result
        for key in trace_data:
            if key.startswith("condition/"):
                cond_steps = trace_data[key]
                if isinstance(cond_steps, list) and cond_steps:
                    result = cond_steps[-1].get("result", {})
                    summary["condition_passed"] = result.get("result", None)

        # Count executed steps + find errors
        steps = 0
        for key, step_list in trace_data.items():
            if isinstance(step_list, list):
                for step in step_list:
                    steps += 1
                    if step.get("error"):
                        summary["error"] = step["error"]
                        summary["stopped_at"] = key
        summary["steps_executed"] = steps

        summaries.append(summary)

    return summaries


def summarize_traces(traces: list[dict]) -> dict:
    """Analyze trace patterns for review output."""
    if not traces:
        return {"available": False}

    total = len(traces)
    successful = sum(1 for t in traces if t["state"] == "stopped" and not t.get("error"))
    failed_cond = sum(1 for t in traces if t.get("condition_passed") is False)
    errored = sum(1 for t in traces if t.get("error"))

    # Find common failure reasons
    failure_reasons = []
    for t in traces:
        if t.get("condition_passed") is False and t.get("trigger"):
            trigger = t["trigger"]
            failure_reasons.append(
                f"Condition false bei {trigger.get('entity_id', '?')} "
                f"{trigger.get('from_state', '?')} → {trigger.get('to_state', '?')}")
        elif t.get("error"):
            failure_reasons.append(f"Error: {t['error']}")

    return {
        "available": True,
        "total_runs": total,
        "successful": successful,
        "condition_failed": failed_cond,
        "errors": errored,
        "last_run": traces[0].get("timestamp", "") if traces else "",
        "failure_reasons": failure_reasons[:5],
        "traces": traces,
    }


# ── Template Sensor Review ───────────────────────────────────────────────────

def review_template_sensors(yaml_files: list, entity_registry: dict,
                            live_states: dict) -> list[dict]:
    """Review all template sensors for common problems.

    Checks: legacy format, unavailable sources, float() without default,
    missing availability template, device_class mismatch.
    """
    findings = []

    for fpath in yaml_files:
        try:
            with open(fpath, "r", errors="replace") as f:
                text = f.read()
        except Exception:
            continue

        # Detect legacy format (platform: template + sensors:)
        if re.search(r"^\s*-?\s*platform:\s*template\s*$", text, re.MULTILINE):
            if re.search(r"^\s+sensors:\s*$", text, re.MULTILINE):
                findings.append({
                    "severity": "P1",
                    "check": "TEMPLATE_LEGACY_FORMAT",
                    "message": f"{os.path.basename(fpath)}: Legacy 'platform: template' Format — "
                               f"MUSS vor 2026.6 auf modernes 'template:' Format migriert werden",
                    "file": fpath,
                })

        # Check modern template sensors
        doc = common.safe_yaml_load(text)
        if not isinstance(doc, dict):
            continue

        templates = doc.get("template", [])
        if not isinstance(templates, list):
            continue

        for tblock in templates:
            if not isinstance(tblock, dict):
                continue
            for sensor in tblock.get("sensor", []):
                if not isinstance(sensor, dict):
                    continue
                name = sensor.get("name", "?")
                state_tpl = sensor.get("state", "")
                unique_id = sensor.get("unique_id", "")

                # Extract source entities from state template
                source_entities = set()
                for m in re.finditer(r"states\(['\"]([a-z_]+\.[a-z0-9_]+)['\"]\)", str(state_tpl)):
                    source_entities.add(m.group(1))
                for m in re.finditer(r"state_attr\(['\"]([a-z_]+\.[a-z0-9_]+)['\"]", str(state_tpl)):
                    source_entities.add(m.group(1))

                # Check source entities live state
                if live_states:
                    for src in source_entities:
                        if src in live_states and live_states[src].get("state") in ("unavailable", "unknown"):
                            findings.append({
                                "severity": "P2",
                                "check": "TEMPLATE_SOURCE_OFFLINE",
                                "message": f"Template '{name}': Quelle {src} ist "
                                           f"{live_states[src]['state']} — Template wird unavailable",
                                "file": fpath,
                                "entity": src,
                            })

                # float() without default in state template
                if isinstance(state_tpl, str) and re.search(r"\|\s*float\s*(?:\(\s*\))?\s*(?!\()", state_tpl):
                    old_tpl = state_tpl
                    new_tpl = re.sub(r"\|\s*float\s*(?:\(\s*\))?", "| float(0)", state_tpl)
                    findings.append({
                        "severity": "P2",
                        "check": "TEMPLATE_FLOAT_NO_DEFAULT",
                        "message": f"Template '{name}': float() ohne Default — "
                                   f"wird unavailable wenn Quelle offline",
                        "file": fpath,
                        "fix": {"search": old_tpl, "replace": new_tpl, "file_path": fpath},
                    })

                # Missing unique_id
                if not unique_id:
                    slug = re.sub(r"[^a-z0-9_]+", "_", name.lower()).strip("_")
                    # Find actual indentation of name: in file
                    name_indent = "              "  # fallback
                    try:
                        with open(fpath, "r", errors="replace") as nf:
                            for nl in nf:
                                if f"name: {name}" in nl or f'name: "{name}"' in nl:
                                    name_indent = " " * (len(nl) - len(nl.lstrip()))
                                    break
                    except Exception:
                        pass
                    name_str = f'name: "{name}"' if '"' in str(sensor.get("name", "")) else f"name: {name}"
                    findings.append({
                        "severity": "P3",
                        "check": "TEMPLATE_NO_UNIQUE_ID",
                        "message": f"Template '{name}': Kein unique_id — "
                                   f"Entity kann nicht ueber UI konfiguriert werden",
                        "file": fpath,
                        "fix": {
                            "search": name_str,
                            "replace": f"{name_str}\n{name_indent}unique_id: tpl_{slug}",
                            "file_path": fpath,
                        },
                    })

                # Missing availability template (common cause of unavailable)
                has_availability = "availability" in tblock or "availability" in sensor
                if source_entities and not has_availability:
                    src_list = sorted(source_entities)
                    avail_tpl = " and ".join(
                        [f"has_value('{s}')" for s in src_list[:3]]
                    )
                    findings.append({
                        "severity": "P3",
                        "check": "TEMPLATE_NO_AVAILABILITY",
                        "message": f"Template '{name}': Kein availability-Template — "
                                   f"Sensor wird unavailable wenn Quellen ({len(source_entities)}) offline statt Fallback-Wert",
                        "file": fpath,
                        "fix": {
                            "search": f"state: {state_tpl}" if isinstance(state_tpl, str) and len(state_tpl) < 80 else None,
                            "replace": f"availability: >-\n              {{% {avail_tpl} %}}\n"
                                       f"            state: {state_tpl}" if isinstance(state_tpl, str) and len(state_tpl) < 80 else None,
                            "file_path": fpath,
                        } if isinstance(state_tpl, str) and len(state_tpl) < 80 else None,
                    })

    return findings

def gather_context(automation: dict, all_automations: list,
                   entity_registry: dict, live_states: dict,
                   preloaded_yaml_files: list | None = None,
                   device_registry: dict | None = None) -> dict:
    """Gather full context for Claude to review an automation."""
    alias = automation.get("alias", automation.get("id", "?"))
    source_file = automation.get("_source_file", "")
    entities = common.extract_entities(automation)
    domain = classify_domain(automation)

    # Device registry for manufacturer/model lookup — use preloaded if available
    if device_registry is None:
        device_registry = common.load_device_registry()

    # Entity live states + device info
    entity_states = {}
    for eid in sorted(entities):
        entry = {}
        if eid in live_states:
            ls = live_states[eid]
            entry = {
                "state": ls.get("state", "?"),
                "last_changed": ls.get("last_changed", ""),
                "attributes": {k: v for k, v in ls.get("attributes", {}).items()
                              if k in ("friendly_name", "device_class", "unit_of_measurement",
                                       "supported_features", "min", "max", "options",
                                       "current_temperature", "temperature")},
            }
        elif eid in entity_registry:
            entry = {"state": "(not in live states)", "registry": True}
        else:
            entry = {"state": "(unknown — nicht in Registry)"}

        # Add device info (manufacturer, model)
        if eid in entity_registry:
            dev_id = entity_registry[eid].get("device_id", "")
            if dev_id and dev_id in device_registry:
                dev = device_registry[dev_id]
                if dev.get("manufacturer") or dev.get("model"):
                    entry["device"] = {
                        "manufacturer": dev.get("manufacturer", ""),
                        "model": dev.get("model", ""),
                    }

        entity_states[eid] = entry

    # Entity roles
    entity_roles = {}
    for eid in entities:
        roles = common.classify_entity_role(eid, automation)
        entity_roles[eid] = roles

    # Related automations (sharing ≥1 entity)
    related = []
    for other in all_automations:
        if other is automation:
            continue
        other_entities = common.extract_entities(other)
        shared = entities & other_entities
        if shared:
            related.append({
                "alias": other.get("alias", other.get("id", "?")),
                "file": os.path.basename(other.get("_source_file", "")),
                "shared_entities": sorted(shared)[:5],
                "shared_count": len(shared),
            })
    related.sort(key=lambda x: x["shared_count"], reverse=True)

    # Referenced scripts — load content for full understanding
    referenced_scripts = {}
    scripts_path = f"{common.CONFIG_DIR}/scripts.yaml"
    script_entities = [e for e in entities if e.startswith("script.")]
    if script_entities and os.path.isfile(scripts_path):
        try:
            with open(scripts_path, "r", errors="replace") as f:
                scripts_doc = common.safe_yaml_load(f.read())
            if isinstance(scripts_doc, dict):
                for se in script_entities:
                    script_name = se.split(".", 1)[1] if "." in se else se
                    if script_name in scripts_doc:
                        sdef = scripts_doc[script_name]
                        referenced_scripts[se] = {
                            "alias": sdef.get("alias", script_name) if isinstance(sdef, dict) else script_name,
                            "content": sdef,
                        }
        except Exception:
            pass

    # Domain checks
    checks = domain_checks(automation, domain, live_states)

    # Behavior summary — plain-language "what does this automation do?"
    behavior = generate_behavior_summary(automation, domain, entities, entity_states)

    # Trace analysis (Supervisor API — last 5 runs)
    auto_id = automation.get("id", "")
    trace_summary = summarize_traces(fetch_traces(auto_id))

    # LIA's machine-readable warnings (facts for Claude, not questions for user)
    warnings = generate_warnings(automation, domain, entities, entity_states, related, behavior)

    # Add trace-based warnings
    if trace_summary.get("available"):
        if trace_summary.get("condition_failed", 0) > trace_summary.get("successful", 0):
            warnings.append({"code": "TRACE_CONDITION", "severity": "P2",
                             "message": f"Condition fehlgeschlagen in "
                             f"{trace_summary['condition_failed']} von "
                             f"{trace_summary['total_runs']} Runs"})
        if trace_summary.get("errors", 0) > 0:
            warnings.append({"code": "TRACE_ERRORS", "severity": "P1",
                             "message": f"{trace_summary['errors']} von "
                             f"{trace_summary['total_runs']} Runs hatten Fehler"})

    # Deterministic patches for actionable warnings
    patches = generate_patches(warnings, automation, entities, entity_states)

    # Template sensor review — only findings relevant to this automation's entities
    all_yaml = preloaded_yaml_files[:] if preloaded_yaml_files is not None else common.discover_yaml_files()
    config_yaml = f"{common.CONFIG_DIR}/configuration.yaml"
    if os.path.isfile(config_yaml) and config_yaml not in all_yaml:
        all_yaml.append(config_yaml)
    all_template_findings = review_template_sensors(all_yaml, entity_registry, live_states)
    # Filter: only findings where the template or its sources overlap with automation entities
    template_findings = []
    for tf in all_template_findings:
        ent = tf.get("entity", "")
        if ent and ent in entities:
            template_findings.append(tf)
        elif tf.get("file") == source_file:
            template_findings.append(tf)
        elif tf["check"] == "TEMPLATE_LEGACY_FORMAT" and tf.get("file") == source_file:
            template_findings.append(tf)

    # Flowchart (Mermaid) — deferred
    flowchart = ""

    # Build clean automation dict (without internal keys)
    auto_clean = {k: v for k, v in automation.items() if not k.startswith("_")}

    return {
        "alias": alias,
        "source_file": os.path.basename(source_file),
        "domain": domain,
        "mode": automation.get("mode", "single (default)"),
        "entity_count": len(entities),
        "entities": entity_states,
        "entity_roles": entity_roles,
        "referenced_scripts": referenced_scripts,
        "related_automations": related[:10],
        "behavior": behavior,
        "checks": checks,
        "check_summary": {
            "p1": len([c for c in checks if c["severity"] == "P1"]),
            "p2": len([c for c in checks if c["severity"] == "P2"]),
            "p3": len([c for c in checks if c["severity"] == "P3"]),
        },
        "traces": trace_summary,
        "template_findings": template_findings,
        "warnings": warnings,
        "patches":  patches,
        "flowchart_mermaid": flowchart,
        # automation_yaml bewusst NICHT im JSON-Output — Claude hat die Datei bereits.
        # Spart 200-500+ Tokens pro Review. Volle YAML nur im Human-Mode sichtbar.
    }


# ── Main ─────────────────────────────────────────────────────────────────────

def find_automation(search: str, automations: list) -> dict | None:
    """Find automation by alias, id, or partial match."""
    search_lower = search.lower().strip()
    # Exact match on alias or id
    for auto in automations:
        alias = str(auto.get("alias", "")).lower()
        aid = str(auto.get("id", "")).lower()
        if alias == search_lower or aid == search_lower:
            return auto
    # Partial match
    candidates = []
    for auto in automations:
        alias = str(auto.get("alias", "")).lower()
        aid = str(auto.get("id", "")).lower()
        if search_lower in alias or search_lower in aid:
            candidates.append(auto)
    if len(candidates) == 1:
        return candidates[0]
    if len(candidates) > 1:
        print(f"  Mehrere Treffer fuer '{search}':", file=sys.stderr)
        for c in candidates[:10]:
            print(f"    → {c.get('alias', c.get('id', '?'))}", file=sys.stderr)
        return None
    return None


def main():
    json_mode = "--json" in sys.argv
    fix_mode = "--fix" in sys.argv
    list_mode = "--list" in sys.argv
    file_mode = "--file" in sys.argv

    all_automations = common.discover_all_automations()
    entity_registry = common.load_entity_registry()
    live_states = common.load_live_states()
    all_yaml_files = common.discover_yaml_files()
    device_registry = common.load_device_registry()

    if list_mode:
        if json_mode:
            items = []
            for auto in all_automations:
                items.append({
                    "alias": auto.get("alias", auto.get("id", "?")),
                    "file": os.path.basename(auto.get("_source_file", "")),
                    "domain": classify_domain(auto),
                    "mode": auto.get("mode", "single"),
                    "entity_count": len(common.extract_entities(auto)),
                })
            common.output_json({"automations": items, "total": len(items)})
        else:
            common.output_text_header("lia review --list")
            for auto in all_automations:
                alias = auto.get("alias", auto.get("id", "?"))
                domain = classify_domain(auto)
                ent_count = len(common.extract_entities(auto))
                mode = auto.get("mode", "single")
                fname = os.path.basename(auto.get("_source_file", ""))
                print(f"  {common.C}{domain:<14}{common.NC} {alias}  "
                      f"({ent_count} Entities, mode:{mode})  {common.Y}{fname}{common.NC}")
            print(f"\n  {len(all_automations)} Automationen gefunden.\n")
        sys.exit(0)

    # Find target automation
    search = ""
    file_path = ""
    for i, a in enumerate(sys.argv[1:], 1):
        if a.startswith("-"):
            if a == "--file" and i < len(sys.argv) - 1:
                file_path = sys.argv[i + 1]
            continue
        if not a.startswith("-"):
            search = a
            break

    if file_path:
        # Load from file
        autos = common.load_automations_from_file(file_path)
        if not autos:
            print(f"ERR: Keine Automations in {file_path}", file=sys.stderr)
            sys.exit(1)
        automation = autos[0]  # first automation in file
    elif search:
        automation = find_automation(search, all_automations)
        if not automation:
            print(f"ERR: Automation '{search}' nicht gefunden.", file=sys.stderr)
            print(f"     lia review --list zeigt alle Automationen.", file=sys.stderr)
            sys.exit(1)
    else:
        print(__doc__)
        sys.exit(0)

    context = gather_context(automation, all_automations, entity_registry, live_states,
                             preloaded_yaml_files=all_yaml_files,
                             device_registry=device_registry)

    if fix_mode:
        # Collect all fixable findings from checks + template findings
        all_findings = context.get("checks", []) + context.get("template_findings", [])
        fixable = [f for f in all_findings if f.get("fix") and f["fix"] is not None
                   and f["fix"].get("search") and f["fix"].get("replace")]

        if json_mode:
            fixes = []
            for f in fixable:
                fx = f["fix"]
                fixes.append({
                    "check": f["check"],
                    "file": fx.get("file_path", f.get("file", "")),
                    "search": fx["search"],
                    "replace": fx["replace"],
                })
            # Add non-fixable as "needs_claude"
            needs_claude = [f for f in all_findings if not f.get("fix")
                          or f["fix"] is None or not f["fix"].get("search")]
            common.output_json({
                "automation": context["alias"],
                "domain": context["domain"],
                "fixes": fixes,
                "needs_claude": [{"check": f["check"], "message": f["message"]} for f in needs_claude],
                "fixable_count": len(fixes),
                "needs_claude_count": len(needs_claude),
            })
        else:
            common.output_text_header(f"lia review --fix — {context['alias']}")
            print(f"  Domain: {common.C}{context['domain']}{common.NC}")
            print()

            if fixable:
                print(f"  {common.G}{len(fixable)} automatisch fixbar:{common.NC}")
                print()
                for f in fixable:
                    fx = f["fix"]
                    rel = os.path.basename(fx.get("file_path", f.get("file", "?")))
                    print(f"  # [{f['check']}] {f['message'][:60]}")
                    print(f"  # Datei: {rel}")
                    print(f"  search:")
                    for sl in str(fx["search"]).splitlines():
                        print(f"    {sl}")
                    print(f"  replace:")
                    for rl in str(fx["replace"]).splitlines():
                        print(f"    {rl}")
                    print()

            # Non-fixable
            needs_claude = [f for f in all_findings if not f.get("fix")
                          or f["fix"] is None or not f["fix"].get("search")]
            if needs_claude:
                print(f"  {common.Y}{len(needs_claude)} brauchen Claude:{common.NC}")
                for f in needs_claude:
                    print(f"    → {f['check']}: {f['message'][:70]}")
                print()

            if not fixable and not needs_claude:
                print(f"  {common.G}Keine Probleme gefunden.{common.NC}")
                print()

            print(common.fmt_hdr("=" * 60))
            print(f"  {len(fixable)} Patches | {len(needs_claude)} brauchen Claude | ha core check nach Anwendung")
            print(common.fmt_hdr("=" * 60))
            print()

        sys.exit(0)

    if json_mode:
        common.output_json(context)
    else:
        behavior = context.get("behavior", {})
        warnings = context.get("warnings", [])
        checks   = context["checks"]

        # ── HEADER (1 Zeile) ──────────────────────────────────────────────
        alias  = context["alias"]
        domain = context["domain"]
        mode   = context["mode"]
        print(f"\n  {common.BOLD}{alias}{common.NC}  "
              f"[{common.C}{domain}{common.NC}]  mode:{mode}  "
              f"entities:{context['entity_count']}")
        print()

        # ── BEHAVIOR SUMMARY (immer zuerst — kanonischer Block fuer Claude) ─
        if behavior:
            print(f"  {common.BOLD}WENN:{common.NC}")
            for w in behavior.get("when", []):
                print(f"    → {w}")
            print(f"  {common.BOLD}NUR WENN:{common.NC}")
            for c in behavior.get("only_if", []):
                print(f"    → {c}")
            print(f"  {common.BOLD}DANN:{common.NC}")
            for t in behavior.get("then", []):
                print(f"    → {t}")
            print(f"  {common.BOLD}TIMEOUT:{common.NC}    {behavior.get('timeout', '(kein Timeout)')}")
            print(f"  {common.BOLD}RETRIGGER:{common.NC}  {behavior.get('mode_behavior', '?')}")
            print()

        # ── WARNUNGEN (P1 zuerst — Fakten fuer Claude) ───────────────────
        p1 = [w for w in warnings if w.get("severity") == "P1"]
        p2 = [w for w in warnings if w.get("severity") == "P2"]
        p3 = [w for w in warnings if w.get("severity") == "P3"]
        if warnings:
            for w in p1:
                print(f"  {common.R}⚠ P1{common.NC}  {w['code']}: {w['message']}")
            for w in p2:
                print(f"  {common.Y}⚠ P2{common.NC}  {w['code']}: {w['message']}")
            for w in p3:
                print(f"     P3  {w['code']}: {w['message']}")
            print()

        # ── CHECKS (AP/strukturell) ───────────────────────────────────────
        if checks:
            for c in checks:
                sev  = c["severity"]
                icon = (common.R + "⚠ P1" + common.NC if sev == "P1" else
                        common.Y + "⚠ P2" + common.NC if sev == "P2" else "   P3")
                print(f"  {icon}  {c['check']}: {c['message']}")
            print()

        # ── OFFLINE ENTITIES (nur unavailable/unknown) ────────────────────
        offline = {eid: info for eid, info in context["entities"].items()
                   if info.get("state") in ("unavailable", "unknown")}
        if offline:
            print(f"  {common.BOLD}Offline:{common.NC}")
            for eid, info in offline.items():
                roles = context["entity_roles"].get(eid, [])
                print(f"    {common.R}{eid}{common.NC}  [{','.join(roles)}]")
            print()

        # ── TRACES (nur bei Findings) ─────────────────────────────────────
        traces = context.get("traces", {})
        if traces.get("available"):
            cf  = traces.get("condition_failed", 0)
            err = traces.get("errors", 0)
            ok  = traces.get("successful", 0)
            if cf > 0 or err > 0:
                total = traces["total_runs"]
                print(f"  {common.BOLD}Traces:{common.NC} {total} Runs — "
                      f"{common.G}{ok} OK{common.NC}"
                      + (f" | {common.Y}{cf} Condition false{common.NC}" if cf else "")
                      + (f" | {common.R}{err} Fehler{common.NC}" if err else ""))
                for reason in traces.get("failure_reasons", [])[:2]:
                    print(f"    ⚠ {reason}")
                print()

        # ── TEMPLATE FINDINGS ─────────────────────────────────────────────
        tpl_findings = context.get("template_findings", [])
        if tpl_findings:
            for tf in tpl_findings:
                sev  = tf["severity"]
                icon = (common.R + "⚠ P1" + common.NC if sev == "P1" else
                        common.Y + "⚠ P2" + common.NC if sev == "P2" else "   P3")
                print(f"  {icon}  {tf['check']}: {tf['message']}")
            print()

        # ── RELATED (nur bei starkem Overlap) ────────────────────────────
        related = [r for r in context["related_automations"] if r.get("shared_count", 0) >= 3]
        if related:
            print(f"  {common.BOLD}Verwandt:{common.NC}")
            for r in related[:3]:
                shared = ", ".join(r["shared_entities"][:2])
                print(f"    → {r['alias']}  ({r['shared_count']} gemeinsame: {shared})")
            print()

        # ── PATCHES (deterministisch, sofort anwendbar) ───────────────────
        patches = context.get("patches", [])
        if patches:
            print(f"  {common.BOLD}Patches ({len(patches)} — sofort anwendbar):{common.NC}")
            for p in patches:
                sev_color = (common.R if p["severity"] == "P1" else
                             common.Y if p["severity"] == "P2" else "")
                print(f"\n  [{p['idx']}] {sev_color}{p['title']}{common.NC}")
                print(f"      {p['apply_hint']}")
                for line in p["content"].splitlines():
                    print(f"      {line}")
            print()

        # ── FOOTER ────────────────────────────────────────────────────────
        print(common.fmt_hdr("-" * 55))
        n_issues  = len(p1) + len(p2) + len(checks)
        n_patches = len(patches)
        if n_patches:
            print(f"  {n_issues} Findings · {common.G}{n_patches} Patches bereit{common.NC}")
            print(f"  Claude: Stimmt das so? Welche Patches anwenden? (z.B. '1 und 3')")
        elif n_issues:
            print(f"  {n_issues} Findings · Claude: Stimmt das so? Was soll anders sein?")
        else:
            print(f"  Claude: Stimmt das so? Was soll anders sein?")
        print()

    sys.exit(0)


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
