#!/usr/bin/env python3
"""lia_battery.py — Battery monitoring for lily-agent.

Scans all entities with device_class: battery.
Groups by level: CRITICAL (<10%), LOW (<20%), OK, UNKNOWN.
Generates dashboard card YAML with exclude support.

Usage:
  python3 lia_battery.py status [--json]
  python3 lia_battery.py card [--mushroom]
"""

import json
import os
import sys
import urllib.request
from datetime import datetime, timezone

TOKEN = os.environ.get("SUPERVISOR_TOKEN", "")
THRESHOLD_CRITICAL = 10
THRESHOLD_LOW = 20


def _api_states() -> list:
    """Get all entity states from HA API."""
    if not TOKEN:
        return []
    try:
        req = urllib.request.Request(
            "http://supervisor/core/api/states",
            headers={"Authorization": f"Bearer {TOKEN}",
                     "Content-Type": "application/json"}
        )
        with urllib.request.urlopen(req, timeout=15) as resp:
            return json.load(resp)
    except Exception as e:
        print(f"  ❌ API-Fehler: {e}", file=sys.stderr)
        return []


def _find_battery_entities(states: list) -> list:
    """Find all battery entities: sensor.* with device_class battery + binary_sensor battery."""
    batteries = []

    for s in states:
        eid = s.get("entity_id", "")
        attrs = s.get("attributes", {}) or {}
        dc = attrs.get("device_class", "")
        state_val = s.get("state", "")

        if dc != "battery":
            continue

        domain = eid.split(".")[0]
        friendly = attrs.get("friendly_name", eid)
        last_changed = s.get("last_changed", "")

        entry = {
            "entity_id": eid,
            "friendly_name": friendly,
            "domain": domain,
            "state": state_val,
            "last_changed": last_changed,
            "unit": attrs.get("unit_of_measurement", "%"),
        }

        # Determine level
        if state_val in ("unavailable", "unknown", ""):
            entry["level"] = "UNKNOWN"
            entry["percent"] = None
        elif domain == "binary_sensor":
            # binary_sensor battery: on = low, off = ok
            entry["level"] = "LOW" if state_val == "on" else "OK"
            entry["percent"] = 5 if state_val == "on" else 100
        else:
            try:
                pct = int(float(state_val))
                entry["percent"] = pct
                if pct < THRESHOLD_CRITICAL:
                    entry["level"] = "CRITICAL"
                elif pct < THRESHOLD_LOW:
                    entry["level"] = "LOW"
                else:
                    entry["level"] = "OK"
            except (ValueError, TypeError):
                entry["level"] = "UNKNOWN"
                entry["percent"] = None

        batteries.append(entry)

    # Sort: CRITICAL first, then LOW, then UNKNOWN, then OK; within group by percent asc
    order = {"CRITICAL": 0, "LOW": 1, "UNKNOWN": 2, "OK": 3}
    batteries.sort(key=lambda b: (order.get(b["level"], 9), b.get("percent") or 999))

    return batteries


def _format_age(last_changed: str) -> str:
    """Format last_changed as relative time."""
    if not last_changed:
        return "?"
    try:
        dt = datetime.fromisoformat(last_changed.replace("Z", "+00:00"))
        now = datetime.now(timezone.utc)
        delta = now - dt
        days = delta.days
        if days == 0:
            hours = delta.seconds // 3600
            return f"{hours}h" if hours > 0 else "gerade"
        elif days < 30:
            return f"{days}d"
        else:
            return f"{days // 30}mo"
    except Exception:
        return "?"


def cmd_status(json_mode: bool = False):
    """Show battery status for all battery entities."""
    states = _api_states()
    if not states:
        print("  ❌ Keine API-Daten — SUPERVISOR_TOKEN gesetzt?")
        print("     → Im Claude Terminal Add-on ausfuehren")
        return

    batteries = _find_battery_entities(states)

    if not batteries:
        print("  ✅ Keine Batterie-Entities gefunden")
        return

    if json_mode:
        groups = {"CRITICAL": [], "LOW": [], "OK": [], "UNKNOWN": []}
        for b in batteries:
            groups[b["level"]].append(b)
        print(json.dumps({
            "total": len(batteries),
            "critical": len(groups["CRITICAL"]),
            "low": len(groups["LOW"]),
            "ok": len(groups["OK"]),
            "unknown": len(groups["UNKNOWN"]),
            "batteries": batteries,
        }, indent=2, default=str))
        return

    # Human-readable output
    crit = [b for b in batteries if b["level"] == "CRITICAL"]
    low = [b for b in batteries if b["level"] == "LOW"]
    ok = [b for b in batteries if b["level"] == "OK"]
    unknown = [b for b in batteries if b["level"] == "UNKNOWN"]

    print("")
    print("  ══════════════════════════════════════════════")
    print(f"  🔋 Batterie-Status — {len(batteries)} Entities")
    print("  ══════════════════════════════════════════════")
    print("")

    if crit:
        print(f"  🔴 KRITISCH (<{THRESHOLD_CRITICAL}%) — {len(crit)} Geraete")
        for b in crit:
            pct = f"{b['percent']}%" if b["percent"] is not None else "?"
            age = _format_age(b["last_changed"])
            print(f"     ❌ {b['friendly_name']}: {pct} (seit {age})")
        print("")

    if low:
        print(f"  🟡 NIEDRIG (<{THRESHOLD_LOW}%) — {len(low)} Geraete")
        for b in low:
            pct = f"{b['percent']}%" if b["percent"] is not None else "low"
            age = _format_age(b["last_changed"])
            print(f"     ⚠️  {b['friendly_name']}: {pct} (seit {age})")
        print("")

    if unknown:
        print(f"  ⚪ UNBEKANNT — {len(unknown)} Geraete")
        for b in unknown:
            print(f"     ❓ {b['friendly_name']}: {b['state']} ({b['entity_id']})")
        print("")

    print(f"  ✅ OK (>={THRESHOLD_LOW}%) — {len(ok)} Geraete")
    if len(ok) <= 10:
        for b in ok:
            print(f"     🟢 {b['friendly_name']}: {b['percent']}%")
    else:
        # Show lowest 5 OK batteries
        for b in ok[:5]:
            print(f"     🟢 {b['friendly_name']}: {b['percent']}%")
        print(f"     ... und {len(ok) - 5} weitere ueber {THRESHOLD_LOW}%")

    print("")
    total_warn = len(crit) + len(low)
    if total_warn > 0:
        print(f"  → {total_warn} Batterien muessen getauscht werden")
        print(f"  → Todo-Liste: 'Baue eine Batterie-Monitoring-Automation mit Todo-Liste'")
    else:
        print(f"  → Alle {len(ok)} Batterien im gruenen Bereich")
    print("")


def cmd_card(mushroom: bool = False, exclude: list = None,
             todo_entity: str = "todo.batterien_einkaufsliste",
             json_mode: bool = False):
    """Generate dashboard card definition. Output as JSON for Claude to write via yaml-write."""
    if exclude is None:
        exclude = []

    card = _build_card(mushroom=mushroom, exclude=exclude, todo_entity=todo_entity)

    if json_mode:
        print(json.dumps({"card": card, "exclude": exclude, "todo_entity": todo_entity,
                          "variant": "mushroom" if mushroom else "native"}, indent=2))
    else:
        # YAML output for Claude to use with lia yaml-write
        try:
            import yaml
            print(yaml.dump(card, default_flow_style=False, allow_unicode=True, sort_keys=False))
        except ImportError:
            print(json.dumps(card, indent=2))


def _build_card(mushroom: bool = False, exclude: list = None, todo_entity: str = "") -> dict:
    """Build card definition as dict."""
    if exclude is None:
        exclude = []

    # Build Jinja2 exclude list
    excl_str = ", ".join(f"'{e}'" for e in exclude)
    excl_block = f"{{% set exclude = [{excl_str}] %}}" if exclude else "{% set exclude = [] %}"

    # Markdown content — identical logic for both variants
    md_content = (
        f"{excl_block}\n"
        "{% set ns = namespace(crit=[], low=[], ok=[], unknown=[]) %}\n"
        "{% for state in states.sensor\n"
        "   | selectattr('attributes.device_class', '==', 'battery')\n"
        "   | rejectattr('entity_id', 'in', exclude) %}\n"
        "  {% set val = state.state | int(-1) %}\n"
        "  {% if val < 0 or state.state in ['unavailable', 'unknown'] %}\n"
        "    {% set ns.unknown = ns.unknown + [state] %}\n"
        "  {% elif val < 10 %}\n"
        "    {% set ns.crit = ns.crit + [state] %}\n"
        "  {% elif val < 20 %}\n"
        "    {% set ns.low = ns.low + [state] %}\n"
        "  {% else %}\n"
        "    {% set ns.ok = ns.ok + [state] %}\n"
        "  {% endif %}\n"
        "{% endfor %}\n"
        "{% for state in states.binary_sensor\n"
        "   | selectattr('attributes.device_class', '==', 'battery')\n"
        "   | selectattr('state', '==', 'on')\n"
        "   | rejectattr('entity_id', 'in', exclude) %}\n"
        "  {% set ns.low = ns.low + [state] %}\n"
        "{% endfor %}\n"
        "{% if ns.crit | length > 0 %}\n"
        "🔴 **Kritisch** ({{ns.crit | length}})\n"
        "{% for s in ns.crit | sort(attribute='state') %}\n"
        "- ❌ {{s.attributes.friendly_name}}: {{s.state}}%\n"
        "{% endfor %}\n"
        "{% endif %}\n"
        "{% if ns.low | length > 0 %}\n"
        "🟡 **Niedrig** ({{ns.low | length}})\n"
        "{% for s in ns.low | sort(attribute='state') %}\n"
        "- ⚠️ {{s.attributes.friendly_name}}: {{s.state}}%\n"
        "{% endfor %}\n"
        "{% endif %}\n"
        "{% if ns.unknown | length > 0 %}\n"
        "⚪ **Unbekannt** ({{ns.unknown | length}})\n"
        "{% for s in ns.unknown %}\n"
        "- ❓ {{s.attributes.friendly_name}}: {{s.state}}\n"
        "{% endfor %}\n"
        "{% endif %}\n"
        "✅ **OK**: {{ns.ok | length}} Geraete ueber 20%"
    )

    cards = []

    # Heading
    cards.append({
        "type": "heading",
        "heading": "Batterie-Monitor",
        "icon": "mdi:battery-alert",
        "heading_style": "title"
    })

    # Mushroom Chips (optional)
    if mushroom:
        chip_content = (
            "{% set ns = namespace(count=0) %}"
            f"{excl_block}"
            "{% for s in states.sensor"
            " | selectattr('attributes.device_class', '==', 'battery')"
            " | rejectattr('entity_id', 'in', exclude) %}"
            "{% if 0 <= s.state | int(-1) < 20 %}"
            "{% set ns.count = ns.count + 1 %}"
            "{% endif %}"
            "{% endfor %}"
            "🔋 {{ns.count}} niedrig"
        )
        cards.append({
            "type": "custom:mushroom-chips-card",
            "chips": [{
                "type": "template",
                "content": chip_content,
                "icon": "mdi:battery-alert",
                "icon_color": "{{ 'red' if ns.count > 0 else 'green' }}"
            }]
        })

    # Markdown detail
    cards.append({
        "type": "markdown",
        "content": md_content
    })

    # Todo list (conditional — only if entity exists)
    if todo_entity:
        cards.append({
            "type": "conditional",
            "conditions": [{
                "condition": "state",
                "entity": todo_entity,
                "state_not": "unavailable"
            }],
            "card": {
                "type": "todo-list",
                "entity": todo_entity,
                "title": "Batterien kaufen"
            }
        })

    return {"type": "vertical-stack", "cards": cards}



# ── Main ──────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
  try:
    args = sys.argv[1:]
    cmd = args[0] if args else "status"

    if cmd == "status":
        cmd_status(json_mode="--json" in args)
    elif cmd == "card":
        exclude = []
        todo = "todo.batterien_einkaufsliste"
        i = 1
        while i < len(args):
            if args[i] == "--exclude" and i + 1 < len(args):
                exclude = [e.strip() for e in args[i + 1].split(",")]
                i += 2
            elif args[i] == "--todo" and i + 1 < len(args):
                todo = args[i + 1]
                i += 2
            else:
                i += 1
        cmd_card(
            mushroom="--mushroom" in args,
            exclude=exclude,
            todo_entity=todo,
            json_mode="--json" in args,
        )
    else:
        print(f"Unbekannter Befehl: {cmd}")
        print("Usage: python3 lia_battery.py <status|card> [--json|--mushroom|--exclude E1,E2|--todo ENTITY]")
        sys.exit(1)
  except KeyboardInterrupt:
    sys.exit(130)
  except SystemExit:
    raise
  except Exception as _e:
    print(f"\u274c Interner Fehler: {_e}", file=sys.stderr)
    print(f"   Bitte melden: gitlab.com/smarthomelily/lily-agent/-/issues", file=sys.stderr)
    sys.exit(1)
