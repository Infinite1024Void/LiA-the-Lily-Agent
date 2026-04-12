#!/usr/bin/env python3
"""
lia_ccu_dashboard.py
Dashboard-Builder für die CCU-Migration.

Erstellt:
  - Dashboard "ccu-migration" in der HA Sidebar
  - command_line Sensor der State-File liest
  - Registriert die Custom Card als Lovelace Resource
  - Löscht Dashboard nach Abschluss

Alles per WebSocket API — kein direkter .storage Write.
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import os
import re
import sys
from pathlib import Path

_SAFE_ID = re.compile(r'^[A-Za-z0-9_-]+$')

def _sanitize_id(sid: str) -> str:
    clean = sid.strip()
    if not clean or not _SAFE_ID.match(clean):
        clean = re.sub(r'[^A-Za-z0-9_-]', '', clean) or "default"
    return clean

SUPERVISOR_TOKEN = os.environ.get("SUPERVISOR_TOKEN", "")
WS_URL = "ws://supervisor/core/websocket"
CARD_SOURCE = Path("/config/www/lily-agent/lily-ccu-migration-card.js")
STATE_FILE = Path("/config/.lily-agent/ccu-migration-state.json")
SENSOR_SCRIPT = Path("/config/.lily-agent/tools/migration/ccu_migration_sensor.sh")


async def _ws_send(ws, msg_id: int, msg: dict) -> dict:
    """WebSocket Nachricht senden + Antwort empfangen."""
    import aiohttp
    msg["id"] = msg_id
    await ws.send_json(msg)
    while True:
        resp = await ws.receive_json()
        if resp.get("id") == msg_id:
            return resp


async def _ws_connect():
    """WebSocket Verbindung zu HA aufbauen."""
    import aiohttp
    session = aiohttp.ClientSession()
    ws = await session.ws_connect(WS_URL)

    # Auth
    auth_msg = await ws.receive_json()
    if auth_msg.get("type") == "auth_required":
        await ws.send_json({"type": "auth", "access_token": SUPERVISOR_TOKEN})
        auth_result = await ws.receive_json()
        if auth_result.get("type") != "auth_ok":
            raise RuntimeError(f"WS Auth fehlgeschlagen: {auth_result}")

    return session, ws


def create_dashboard(system_name: str = "CCU", system_id: str = "") -> dict:
    """Dashboard erstellen. Synchroner Wrapper."""
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        loop = None
    if loop and loop.is_running():
        import concurrent.futures
        with concurrent.futures.ThreadPoolExecutor() as pool:
            return pool.submit(asyncio.run, _create_dashboard_async(system_name, system_id)).result()
    return asyncio.run(_create_dashboard_async(system_name, system_id))


async def _create_dashboard_async(system_name: str, system_id: str) -> dict:
    system_id = _sanitize_id(system_id) if system_id else ""
    result = {"ok": False, "steps": [], "errors": []}

    try:
        session, ws = await _ws_connect()
    except Exception as e:
        result["errors"].append(f"WebSocket-Verbindung fehlgeschlagen: {e}")
        return result

    msg_id = 1
    try:
        # 1. Card-Datei deployen
        if not _deploy_card():
            result["errors"].append("Card-Datei nicht gefunden — lily-ccu-migration-card.js fehlt")
            return result
        result["steps"].append("Card deployed")

        # 2. Sensor-Script erstellen
        _create_sensor_script(system_id)
        result["steps"].append("Sensor-Script erstellt")

        # 3. Resource registrieren
        card_hash = _file_hash(CARD_SOURCE)
        resource_url = f"/local/lily-agent/lily-ccu-migration-card.js?v={card_hash}"

        resp = await _ws_send(ws, msg_id, {
            "type": "lovelace/resources/list",
        })
        msg_id += 1

        existing = [r for r in (resp.get("result") or [])
                    if "lily-ccu-migration-card" in r.get("url", "")]

        if existing:
            # Update
            await _ws_send(ws, msg_id, {
                "type": "lovelace/resources/update",
                "resource_id": existing[0]["id"],
                "url": resource_url,
                "res_type": "module",
            })
            result["steps"].append("Resource aktualisiert")
        else:
            # Create
            await _ws_send(ws, msg_id, {
                "type": "lovelace/resources/create",
                "url": resource_url,
                "res_type": "module",
            })
            result["steps"].append("Resource registriert")
        msg_id += 1

        # 4. Dashboard erstellen
        dashboard_url = "ccu-migration"
        if system_id:
            # Multi-CCU: pro System ein Dashboard
            suffix = system_id[:8].lower()
            dashboard_url = f"ccu-migration-{suffix}"

        # Prüfen ob Dashboard existiert
        resp = await _ws_send(ws, msg_id, {
            "type": "lovelace/dashboards/list",
        })
        msg_id += 1

        dashboard_exists = any(
            d.get("url_path") == dashboard_url
            for d in (resp.get("result") or [])
        )

        if not dashboard_exists:
            resp = await _ws_send(ws, msg_id, {
                "type": "lovelace/dashboards/create",
                "url_path": dashboard_url,
                "title": f"CCU Migration — {system_name}",
                "icon": "mdi:swap-horizontal",
                "require_admin": False,
                "mode": "storage",
            })
            msg_id += 1
            if not resp.get("success"):
                result["errors"].append(f"Dashboard erstellen fehlgeschlagen: {resp}")
            else:
                result["steps"].append(f"Dashboard '{dashboard_url}' erstellt")
        else:
            result["steps"].append(f"Dashboard '{dashboard_url}' existiert bereits")

        # 5. Dashboard-Config schreiben
        dashboard_config = _build_dashboard_config(system_name, system_id)
        resp = await _ws_send(ws, msg_id, {
            "type": "lovelace/config/save",
            "url_path": dashboard_url,
            "config": dashboard_config,
        })
        msg_id += 1
        if resp.get("success"):
            result["steps"].append("Dashboard-Config geschrieben")
        else:
            result["errors"].append(f"Config save fehlgeschlagen: {resp}")

        result["ok"] = len(result["errors"]) == 0
        result["url"] = f"/{dashboard_url}"

    except Exception as e:
        result["errors"].append(str(e))
    finally:
        await ws.close()
        await session.close()

    return result


def delete_dashboard(system_id: str = "") -> dict:
    """Dashboard löschen nach Abschluss."""
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        loop = None
    if loop and loop.is_running():
        import concurrent.futures
        with concurrent.futures.ThreadPoolExecutor() as pool:
            return pool.submit(asyncio.run, _delete_dashboard_async(system_id)).result()
    return asyncio.run(_delete_dashboard_async(system_id))


async def _delete_dashboard_async(system_id: str = "") -> dict:
    system_id = _sanitize_id(system_id) if system_id else ""
    result = {"ok": False}
    try:
        session, ws = await _ws_connect()
        msg_id = 1

        dashboard_url = "ccu-migration"
        if system_id:
            dashboard_url = f"ccu-migration-{system_id[:8].lower()}"

        resp = await _ws_send(ws, msg_id, {
            "type": "lovelace/dashboards/list",
        })
        msg_id += 1

        target = next(
            (d for d in (resp.get("result") or []) if d.get("url_path") == dashboard_url),
            None,
        )

        if target:
            resp = await _ws_send(ws, msg_id, {
                "type": "lovelace/dashboards/delete",
                "dashboard_id": target["id"],
            })
            result["ok"] = resp.get("success", False)
        else:
            result["ok"] = True  # schon weg

        await ws.close()
        await session.close()
    except Exception as e:
        result["error"] = str(e)

    return result


# ── Dashboard Config ─────────────────────────────────────────────────────────

def _build_dashboard_config(system_name: str, system_id: str) -> dict:
    """Dashboard-Config mit Views."""
    sensor = "sensor.ccu_migration_status"

    return {
        "views": [
            {
                "title": "Übersicht",
                "path": "overview",
                "icon": "mdi:view-dashboard",
                "cards": [
                    {
                        "type": "custom:lily-ccu-migration-card",
                        "entity": sensor,
                    },
                ],
            },
        ],
    }


# ── Sensor Script ────────────────────────────────────────────────────────────

def _create_sensor_script(system_id: str) -> None:
    """Sensor-Script ist nicht mehr nötig — Integration liefert sensor.ccu_migration_status.
    Funktion bleibt als No-Op für Abwärtskompatibilität."""
    pass


# ── Helpers ──────────────────────────────────────────────────────────────────

def _deploy_card() -> bool:
    """Card-JS nach /config/www/lily-agent/ kopieren. Returns False bei Fehler."""
    import shutil
    CARD_SOURCE.parent.mkdir(parents=True, exist_ok=True)
    source = Path("/usr/local/bin/lily-agent.d/frontend/lily-ccu-migration-card.js")
    if not source.exists():
        return False
    shutil.copy2(source, CARD_SOURCE)
    return True


def _file_hash(path: Path) -> str:
    """MD5 Hash einer Datei (für Cache-Buster)."""
    if not path.exists():
        return "0"
    return hashlib.md5(path.read_bytes()).hexdigest()[:8]


# ── CLI ──────────────────────────────────────────────────────────────────────

def main() -> None:
    args = sys.argv[1:]
    if not args or args[0] == "create":
        name = args[1] if len(args) > 1 else "CCU"
        sid = args[2] if len(args) > 2 else ""
        result = create_dashboard(name, sid)
        print(json.dumps(result, indent=2))
    elif args[0] == "delete":
        sid = args[1] if len(args) > 1 else ""
        result = delete_dashboard(sid)
        print(json.dumps(result, indent=2))
    else:
        print("Usage: python3 lia_ccu_dashboard.py [create|delete] [name] [system_id]")
        sys.exit(1)


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        print(f"Fehler: {e}", file=sys.stderr)
        sys.exit(1)
