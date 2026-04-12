#!/usr/bin/env python3
"""lia_hmip_card.py — HmIP Schedule Card Generator for lily-agent.

Commands:
  list [--json]
  resources [--json]
  room <entity_id> [--json]
  overview [--json]

The generated card uses /local/lily-agent/lily-hmip-schedule-card.js
and writes via homematicip_local.set_schedule_weekday.
"""

from __future__ import annotations

import json
import os
import sys
import urllib.request
from pathlib import Path
from typing import Any

TOKEN = os.environ.get("SUPERVISOR_TOKEN", "")
WEEKDAYS = ["MONDAY", "TUESDAY", "WEDNESDAY", "THURSDAY", "FRIDAY", "SATURDAY", "SUNDAY"]
HMIP_MARKERS = (
    "schedule_data", "available_profiles", "schedule_api_version",
    "config_entry_id", "address", "interface_id",
)


def _version() -> str:
    candidates = [
        Path("/usr/local/bin/lily-agent.d/VERSION"),
        Path(__file__).resolve().parent.parent / "VERSION",
    ]
    for cand in candidates:
        try:
            text = cand.read_text(encoding="utf-8").strip()
            if text:
                return text
        except Exception:
            pass
    return "dev"


def _resource_url() -> str:
    return f"/local/lily-agent/lily-hmip-schedule-card.js?v={_version()}"


def _api_states() -> list[dict[str, Any]]:
    if not TOKEN:
        print("❌ Kein SUPERVISOR_TOKEN — lia hmip card braucht Supervisor API", file=sys.stderr)
        sys.exit(1)
    try:
        req = urllib.request.Request(
            "http://supervisor/core/api/states",
            headers={
                "Authorization": f"Bearer {TOKEN}",
                "Content-Type": "application/json",
            },
        )
        with urllib.request.urlopen(req, timeout=15) as resp:
            return json.load(resp)
    except Exception as exc:
        print(f"❌ API-Fehler: {exc}", file=sys.stderr)
        sys.exit(1)


def _is_hmip_climate(state: dict[str, Any]) -> bool:
    entity_id = state.get("entity_id", "")
    if not entity_id.startswith("climate."):
        return False
    attrs = state.get("attributes", {}) or {}
    integration = str(attrs.get("integration", "")).lower()
    manufacturer = str(attrs.get("manufacturer", "")).lower()
    model = str(attrs.get("model", "")).lower()
    entity_id_l = entity_id.lower()
    return (
        "hmip" in entity_id_l
        or "homematic" in entity_id_l
        or any(m in attrs for m in HMIP_MARKERS)
        or any(t in integration for t in ("homematicip_local", "homematicip", "homematic"))
        or any(t in manufacturer for t in ("eq-3", "homematic"))
        or any(t in model for t in ("hmip", "homematic"))
    )


def _hmip_schedule_entities(states: list[dict[str, Any]]) -> list[dict[str, Any]]:
    result = [
        s for s in states
        if _is_hmip_climate(s) and (s.get("attributes", {}) or {}).get("schedule_data")
    ]
    result.sort(key=lambda s: str(
        (s.get("attributes", {}) or {}).get("friendly_name", s.get("entity_id", ""))
    ).lower())
    return result


def _build_room_card(state: dict[str, Any]) -> dict[str, Any]:
    attrs = state.get("attributes", {}) or {}
    return {
        "type": "custom:lily-hmip-schedule-card",
        "entity": state.get("entity_id", ""),
        "title": attrs.get("friendly_name") or state.get("entity_id", ""),
    }


def _build_overview(states: list[dict[str, Any]]) -> dict[str, Any]:
    cards: list[dict[str, Any]] = [
        {"type": "heading", "heading": "HmIP Wochenprogramme", "icon": "mdi:radiator"}
    ]
    for s in states:
        cards.append(_build_room_card(s))
    return {"type": "vertical-stack", "cards": cards}


def _emit_yaml(data: Any) -> None:
    try:
        import yaml
        print(yaml.dump(data, default_flow_style=False, allow_unicode=True, sort_keys=False),
              end="")
    except ImportError:
        print(json.dumps(data, indent=2, ensure_ascii=False))


def _cmd_list(json_mode: bool) -> None:
    states = _hmip_schedule_entities(_api_states())
    if json_mode:
        entries = []
        for s in states:
            attrs = s.get("attributes", {}) or {}
            sched = attrs.get("schedule_data") or {}
            entries.append({
                "entity_id": s.get("entity_id"),
                "friendly_name": attrs.get("friendly_name"),
                "address": attrs.get("address"),
                "profile": attrs.get("current_schedule_profile") or attrs.get("preset_mode"),
                "days": [d for d in WEEKDAYS if isinstance(sched.get(d), dict)],
            })
        print(json.dumps({"total": len(entries), "entities": entries}, indent=2,
                         ensure_ascii=False))
        return
    if not states:
        print("  ℹ️  Keine HmIP-Climate-Entities mit schedule_data gefunden")
        return
    print(f"\n  🌡️  HmIP Schedule Entities — {len(states)} gefunden\n")
    for s in states:
        attrs = s.get("attributes", {}) or {}
        sched = attrs.get("schedule_data") or {}
        days = [d for d in WEEKDAYS if isinstance(sched.get(d), dict)]
        print(f"  • {attrs.get('friendly_name', s['entity_id'])}")
        print(f"    Entity:  {s['entity_id']}")
        print(f"    Adresse: {attrs.get('address', '-')}")
        print(f"    Profil:  {attrs.get('current_schedule_profile') or attrs.get('preset_mode') or '-'}")
        print(f"    Tage:    {', '.join(days) if days else '-'}")
        print()


def _cmd_resources(json_mode: bool) -> None:
    resource = {"url": _resource_url(), "type": "module"}
    if json_mode:
        print(json.dumps({"resource": resource}, indent=2, ensure_ascii=False))
        return
    print(f"\n  Resource-Eintrag für Lovelace-YAML:\n")
    _emit_yaml([resource])
    print(f"\n  Oder manuell in Lovelace: Einstellungen → Dashboards → Ressourcen → Hinzufügen")
    print(f"  URL: {_resource_url()}")
    print(f"  Typ: JavaScript-Modul\n")


def _cmd_room(states: list[dict[str, Any]], entity_id: str, json_mode: bool) -> None:
    match = next((s for s in states if s.get("entity_id") == entity_id), None)
    if not match:
        print(f"❌ Entity nicht gefunden oder kein schedule_data: {entity_id}", file=sys.stderr)
        sys.exit(1)
    card = _build_room_card(match)
    resource = {"url": _resource_url(), "type": "module"}
    if json_mode:
        print(json.dumps({"card": card, "resource": resource}, indent=2, ensure_ascii=False))
        return
    print(f"\n  # Resource (einmalig in Lovelace registrieren):")
    _emit_yaml([resource])
    print(f"\n  # Card-YAML:")
    _emit_yaml(card)


def _cmd_overview(states: list[dict[str, Any]], json_mode: bool) -> None:
    overview = _build_overview(states)
    resource = {"url": _resource_url(), "type": "module"}
    if json_mode:
        print(json.dumps({"card": overview, "resource": resource}, indent=2, ensure_ascii=False))
        return
    print(f"\n  # Resource (einmalig in Lovelace registrieren):")
    _emit_yaml([resource])
    print(f"\n  # Overview-Card-YAML:")
    _emit_yaml(overview)


def main() -> None:
    args = sys.argv[1:]
    if not args or args[0] in ("help", "-h", "--help"):
        print(__doc__)
        sys.exit(0)

    cmd = args[0]
    json_mode = "--json" in args

    if cmd == "list":
        _cmd_list(json_mode)
        return

    if cmd == "resources":
        _cmd_resources(json_mode)
        return

    if cmd in ("room", "overview"):
        states = _hmip_schedule_entities(_api_states())
        if cmd == "room":
            if len(args) < 2 or args[1].startswith("-"):
                print("❌ room braucht <entity_id>", file=sys.stderr)
                sys.exit(1)
            _cmd_room(states, args[1], json_mode)
        else:
            _cmd_overview(states, json_mode)
        return

    print(f"❌ Unbekannter Subcommand: {cmd}", file=sys.stderr)
    print("Verfügbar: list, resources, room, overview", file=sys.stderr)
    sys.exit(1)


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
