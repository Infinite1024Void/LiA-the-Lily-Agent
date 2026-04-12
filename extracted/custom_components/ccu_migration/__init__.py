"""
CCU Migration — Custom Integration für lily-agent.

Stellt Services bereit für die CCU-Migration Custom Card:
  - ccu_migration.save_selection: User-Auswahl (Checkboxen) speichern
  - ccu_migration.get_state: Aktuellen Migrationsstatus laden
  - ccu_migration.save_user_note: User-Notiz zu einem Programm speichern

Daten werden in /config/.lily-agent/ccu-migration-data/ gespeichert.
Keine externen Dependencies.
"""
from __future__ import annotations

import json
import logging
import os
from pathlib import Path

from datetime import timedelta

from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.config_entries import ConfigEntry
from homeassistant.helpers.event import async_track_time_interval

_LOGGER = logging.getLogger(__name__)

DOMAIN = "ccu_migration"
DATA_DIR = Path("/config/.lily-agent/ccu-migration-data")
STATE_FILE = Path("/config/.lily-agent/ccu-migration-state.json")

import re
_SAFE_ID = re.compile(r'^[A-Za-z0-9_-]+$')

def _sanitize_id(system_id: str) -> str:
    """system_id auf sichere Zeichen beschränken. Verhindert Path-Traversal."""
    if not system_id:
        system_id = "default"
    clean = str(system_id).strip()
    if not _SAFE_ID.match(clean):
        raise ValueError(f"Ungültige system_id: {system_id}")
    return clean


async def async_setup(hass: HomeAssistant, config: dict) -> bool:
    """Set up the CCU Migration integration."""

    await hass.async_add_executor_job(lambda: DATA_DIR.mkdir(parents=True, exist_ok=True))

    async def handle_save_selection(call: ServiceCall) -> None:
        """User-Auswahl (welche Programme migrieren) speichern."""
        system_id = _sanitize_id(call.data.get("system_id") or "default")
        selection = call.data.get("selection") or []
        if not isinstance(selection, list):
            selection = []

        selection_file = DATA_DIR / system_id / "user_selection.json"

        await hass.async_add_executor_job(
            lambda p=selection_file: p.parent.mkdir(parents=True, exist_ok=True)
        )
        await hass.async_add_executor_job(
            _write_json, selection_file, {
                "system_id": system_id,
                "selection": selection,
                "updated_at": _now(),
            }
        )
        _LOGGER.info("CCU Migration: Selection saved for %s (%d programs)", system_id, len(selection))

    async def handle_get_state(call: ServiceCall) -> None:
        """Aktuellen Migrationsstatus als persistent_notification anzeigen."""
        state = await hass.async_add_executor_job(_read_json, STATE_FILE)
        if state is None:
            msg = "Keine aktive CCU-Migration."
        else:
            active = state.get("active_system") or ""
            systems = state.get("systems") or {}
            sys = systems.get(active) or {}
            msg = f"System: {sys.get('system_name') or '?'}\nState: {sys.get('current_state') or '?'}"
        await hass.services.async_call("persistent_notification", "create", {
            "title": "CCU Migration Status",
            "message": msg,
            "notification_id": "ccu_migration_status",
        })

    async def handle_save_user_note(call: ServiceCall) -> None:
        """User-Notiz zu einem Programm speichern."""
        system_id = _sanitize_id(call.data.get("system_id", "default"))
        program_id = call.data.get("program_id", "")
        note = call.data.get("note", "")

        notes_file = DATA_DIR / system_id / "user_notes.json"

        await hass.async_add_executor_job(
            lambda p=notes_file: p.parent.mkdir(parents=True, exist_ok=True)
        )
        existing = await hass.async_add_executor_job(_read_json, notes_file) or {}
        existing[str(program_id)] = {"note": note, "updated_at": _now()}

        await hass.async_add_executor_job(_write_json, notes_file, existing)

    # Services registrieren
    hass.services.async_register(DOMAIN, "save_selection", handle_save_selection)
    hass.services.async_register(DOMAIN, "get_state", handle_get_state)
    hass.services.async_register(DOMAIN, "save_user_note", handle_save_user_note)

    # Sensor-Status per hass.states.async_set (kein EntityComponent!)
    # EntityComponent("sensor") würde die Core-Sensor-Domain überschreiben.
    _SENSOR_ENTITY = "sensor.ccu_migration_status"

    def _build_sensor_state() -> tuple[str, dict]:
        """State + Attribute aus JSON-Dateien bauen (blocking I/O, NICHT im Eventloop!)."""
        data = _read_json(STATE_FILE)
        if data is None:
            return "idle", {
                "state_json": "{}", "programs_json": "[]", "selection_json": "[]",
                "friendly_name": "CCU Migration Status",
            }

        active = data.get("active_system") or ""
        systems = data.get("systems") or {}
        sys_data = systems.get(active) or {}
        state_val = sys_data.get("current_state") or "idle"

        # Programs aus scan_result.json laden
        programs = []
        scan_path = sys_data.get("scan_report_path") or ""
        if scan_path:
            scan_data = _read_json(Path(scan_path))
            if scan_data:
                programs = scan_data.get("programs") or []
        if not programs:
            programs = sys_data.get("programs") or []

        # Selection: Card erwartet Array
        selection = []
        if active:
            sel_data = _read_json(DATA_DIR / active / "user_selection.json")
            if sel_data and isinstance(sel_data, dict):
                selection = sel_data.get("selection") or []
            elif isinstance(sel_data, list):
                selection = sel_data

        attrs = {
            "state_json": json.dumps(data, ensure_ascii=False),
            "programs_json": json.dumps(programs, ensure_ascii=False),
            "selection_json": json.dumps(selection, ensure_ascii=False),
            "friendly_name": "CCU Migration Status",
        }
        return state_val, attrs

    async def _async_update_sensor(_now=None) -> None:
        """Sensor-Update: File-I/O im Executor, State-Set im Eventloop."""
        state_val, attrs = await hass.async_add_executor_job(_build_sensor_state)
        hass.states.async_set(_SENSOR_ENTITY, state_val, attrs)

    # Initial + alle 30 Sekunden aktualisieren
    await _async_update_sensor()
    async_track_time_interval(hass, _async_update_sensor, timedelta(seconds=30))

    _LOGGER.info("CCU Migration integration loaded")
    return True


def _write_json(path: Path, data: dict) -> None:
    """Atomic JSON write."""
    import tempfile
    tmp_fd, tmp_path = tempfile.mkstemp(dir=str(path.parent), suffix=".tmp")
    try:
        with os.fdopen(tmp_fd, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp_path, str(path))
    except OSError:
        try:
            os.unlink(tmp_path)
        except OSError:
            pass
        raise


def _read_json(path: Path) -> dict | None:
    """JSON lesen, None bei Fehler."""
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError) as exc:
        _LOGGER.warning("CCU Migration: Fehler beim Lesen von %s: %s", path, exc)
        return None


def _now() -> str:
    from datetime import datetime, timezone
    return datetime.now(timezone.utc).isoformat()
