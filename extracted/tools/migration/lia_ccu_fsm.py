#!/usr/bin/env python3
"""
lia_ccu_fsm.py v2
CCU-Migration State Machine — Orchestrator für alle Migrations-Module.

Steuert den Flow, LIA führt die Actions aus.
FSM entscheidet WAS passiert, LIA entscheidet WIE.
Persistent in /config/.lily-agent/ccu-migration-state.json.

States aus USER-Perspektive:
  INIT → SCANNING → REVIEW_SCAN → PLANNING → REVIEW_PLAN →
  GENERATING → DEPLOYING → SWITCHING → OBSERVING → CLEANUP → DONE

Zusätzlich: ERROR, PAUSED, ABORTED (von überall erreichbar)

v2 Fixes (Codex + Gemini Review):
  - Alle Error-Transitions für jeden modulgetriebenen State
  - Alle User-Prompt-Optionen als echte Transitions
  - update_checkpoint() ohne State-Wechsel
  - File-Lock bei _save()
  - validate_state() prüft plan_path + CCU-Erreichbarkeit
  - PAUSED Prompt + previous_state Validierung
  - set_active_system() mit Existenzprüfung
  - Checkpoint-Reset bei State-Wechsel
  - active_system wird bei transition() mitgeführt
  - Entity-Mapping Pfad im SystemState
"""
from __future__ import annotations

import fcntl
import json
import os
import tempfile
import time
from dataclasses import dataclass, field, asdict
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path


# ── State Definitions ────────────────────────────────────────────────────────

class State(str, Enum):
    INIT = "INIT"
    SCANNING = "SCANNING"
    REVIEW_SCAN = "REVIEW_SCAN"
    PLANNING = "PLANNING"
    REVIEW_PLAN = "REVIEW_PLAN"
    GENERATING = "GENERATING"
    DEPLOYING = "DEPLOYING"
    SWITCHING = "SWITCHING"
    OBSERVING = "OBSERVING"
    CLEANUP = "CLEANUP"
    DONE = "DONE"
    ERROR = "ERROR"
    PAUSED = "PAUSED"
    ABORTED = "ABORTED"


# ── Transitions ──────────────────────────────────────────────────────────────

T = dict  # shorthand for transition dict

def _t(trigger: str, guard: str = "", module: str = "", ttype: str = "auto") -> T:
    return {"trigger": trigger, "guard": guard, "module": module, "type": ttype}

TRANSITIONS: dict[tuple[State, State], T] = {
    # ══ Happy Path ═══════════════════════════════════════════════════════════
    (State.INIT, State.SCANNING):         _t("start", "SUPERVISOR_TOKEN + CCU erreichbar", "scan_v2 + entity_match"),
    (State.SCANNING, State.REVIEW_SCAN):  _t("scan_complete", "Report geschrieben"),
    (State.REVIEW_SCAN, State.PLANNING):  _t("user_approves_scan", "User wählt Option 1", "plan", "user"),
    (State.PLANNING, State.REVIEW_PLAN):  _t("plan_complete", "Plan generiert"),
    (State.REVIEW_PLAN, State.GENERATING):_t("user_approves_plan", "User bestätigt Scope", "execute", "user"),
    (State.GENERATING, State.DEPLOYING):  _t("yaml_complete", "YAML geschrieben, keine Errors", "deploy"),
    (State.DEPLOYING, State.SWITCHING):   _t("deploy_complete", "ha core check OK, Automations deaktiviert"),
    (State.SWITCHING, State.OBSERVING):   _t("all_switched", "Alle Programme umgeschaltet"),
    (State.OBSERVING, State.CLEANUP):     _t("user_confirms_stable", "User bestätigt Stabilität", "cleanup", "user"),
    (State.CLEANUP, State.DONE):          _t("cleanup_complete", "Reports archiviert"),

    # ══ Rücksprünge (User-Optionen in Prompts) ═══════════════════════════════
    (State.REVIEW_SCAN, State.SCANNING):  _t("user_rescan", "User wählt Option 3 (Scan wiederholen)", "scan_v2", "user"),
    (State.REVIEW_PLAN, State.PLANNING):  _t("user_adjust_plan", "User wählt Option 4 (Plan anpassen)", "plan", "user"),
    (State.OBSERVING, State.SWITCHING):   _t("user_rollback_one", "User wählt Option 2 (Rollback einzeln)", "deploy", "user"),

    # ══ Error-Pfade (für JEDEN modulgetriebenen State) ════════════════════════
    (State.SCANNING, State.ERROR):   _t("scan_failed", "CCU nicht erreichbar / Login fehlgeschlagen"),
    (State.PLANNING, State.ERROR):   _t("plan_failed", "Klassifizierung fehlgeschlagen"),
    (State.GENERATING, State.ERROR): _t("generate_failed", "YAML-Generierung fehlgeschlagen"),
    (State.DEPLOYING, State.ERROR):  _t("deploy_failed", "ha core check FAIL → Rollback", "deploy.rollback"),
    (State.SWITCHING, State.ERROR):  _t("switch_failed", "Verify fehlgeschlagen → CCU wieder an"),
    (State.CLEANUP, State.ERROR):    _t("cleanup_failed", "Archivierung fehlgeschlagen"),

    # ══ Recovery aus ERROR ════════════════════════════════════════════════════
    (State.ERROR, State.SCANNING):   _t("user_retry_scan", "User wählt Retry → Scan", ttype="user"),
    (State.ERROR, State.PLANNING):   _t("user_retry_plan", "User wählt Retry → Plan", ttype="user"),
    (State.ERROR, State.GENERATING): _t("user_retry_generate", "User wählt Retry → Generate", ttype="user"),
    (State.ERROR, State.DEPLOYING):  _t("user_retry_deploy", "User wählt Retry → Deploy", ttype="user"),
    (State.ERROR, State.SWITCHING):  _t("user_retry_switch", "User wählt Retry → Switch", ttype="user"),
    (State.ERROR, State.CLEANUP):   _t("user_retry_cleanup", "User wählt Retry → Cleanup", ttype="user"),
    (State.ERROR, State.INIT):       _t("user_rollback_all", "User wählt kompletten Rollback", ttype="user"),
    (State.ERROR, State.ABORTED):    _t("user_abort", "User bricht ab", ttype="user"),

    # ══ Abort (von jedem Review/Observe State) ════════════════════════════════
    (State.REVIEW_SCAN, State.ABORTED): _t("user_abort", "User wählt Abbrechen", ttype="user"),
    (State.REVIEW_PLAN, State.ABORTED): _t("user_abort", "User wählt Abbrechen", ttype="user"),
    (State.OBSERVING, State.ABORTED):   _t("user_abort_all", "User wählt alles zurückrollen", "deploy.rollback", "user"),
    (State.PAUSED, State.ABORTED):      _t("user_abort", "User bricht ab aus Pause", ttype="user"),
}


# ── User Prompts ─────────────────────────────────────────────────────────────

USER_PROMPTS: dict[State, str] = {
    State.REVIEW_SCAN: """Scan abgeschlossen.

{scan_summary}

Was möchtest du tun?
1. Weiter → Migrationsplan erstellen
2. Details anzeigen (Programme, Sysvars, Direkt-Links)
3. Scan wiederholen
4. Abbrechen""",

    State.REVIEW_PLAN: """Migrationsplan erstellt.

{plan_summary}

Was möchtest du tun?
1. Alles migrieren
2. Nur Phase 1 (User-Programme)
3. Nur Phase 2 (Zähler → utility_meter)
4. Plan anpassen (Programme auswählen)
5. Abbrechen""",

    State.SWITCHING: """Programm umschalten:

{program_info}

1. Umschalten (HA an, CCU aus)
2. Überspringen
3. Alle restlichen umschalten
4. Pause""",

    State.OBSERVING: """Migration läuft. Beobachtungsphase.

{observe_summary}

1. Alles stabil → weiter zu Cleanup
2. Problem bei Programm → Rollback für dieses Programm
3. Alles zurückrollen
4. Weiter beobachten""",

    State.ERROR: """Fehler aufgetreten:

{error_info}

1. Nochmal versuchen
2. Komplett zurückrollen
3. Details anzeigen
4. Abbrechen""",

    State.PAUSED: """Migration pausiert.

{pause_summary}

1. Weitermachen (dort wo wir waren)
2. Status anzeigen
3. Abbrechen""",
}


# ── Persistent State ─────────────────────────────────────────────────────────

STATE_DIR = Path("/config/.lily-agent")
STATE_FILE = STATE_DIR / "ccu-migration-state.json"
LOCK_FILE = STATE_DIR / "ccu-migration-state.lock"


@dataclass
class SystemState:
    system_id: str
    system_name: str
    ccu_host: str
    current_state: str = State.INIT.value
    previous_state: str = ""
    error_source_state: str = ""         # welcher State den ERROR ausgelöst hat
    checkpoint: dict = field(default_factory=dict)
    scan_report_path: str = ""
    plan_path: str = ""
    output_dir: str = ""
    entity_mapping_path: str = ""        # #14: Entity-Mapping persistent
    errors: list[str] = field(default_factory=list)
    user_decisions: dict = field(default_factory=dict)
    started_at: str = ""
    updated_at: str = ""
    history: list[dict] = field(default_factory=list)


@dataclass
class MigrationState:
    version: str = "2.0"
    active_system: str = ""
    systems: dict[str, dict] = field(default_factory=dict)
    created_at: str = ""
    updated_at: str = ""


class MigrationFSM:

    def __init__(self):
        self.state: MigrationState = MigrationState()
        self._load()

    # ── Persistence (with file lock) ─────────────────────────────────────────

    def _load(self) -> None:
        if not STATE_FILE.exists():
            return
        try:
            data = json.loads(STATE_FILE.read_text(encoding="utf-8"))
            self.state = MigrationState(**{
                k: v for k, v in data.items()
                if k in MigrationState.__dataclass_fields__
            })
        except (json.JSONDecodeError, TypeError, OSError):
            self.state = MigrationState()

    def _save(self) -> None:
        """Atomic write mit File-Lock."""
        self.state.updated_at = datetime.now(timezone.utc).isoformat()
        STATE_DIR.mkdir(parents=True, exist_ok=True)
        data = json.dumps(asdict(self.state), indent=2, ensure_ascii=False)

        tmp = None
        try:
            # File-Lock für Concurrency-Schutz
            lock_fd = os.open(str(LOCK_FILE), os.O_CREAT | os.O_RDWR)
            try:
                fcntl.flock(lock_fd, fcntl.LOCK_EX)
                fd, tmp = tempfile.mkstemp(dir=str(STATE_DIR), suffix=".tmp")
                with os.fdopen(fd, "w", encoding="utf-8") as f:
                    f.write(data)
                    f.flush()
                    os.fsync(f.fileno())
                os.replace(tmp, str(STATE_FILE))
                tmp = None  # erfolgreich, nicht löschen
            finally:
                fcntl.flock(lock_fd, fcntl.LOCK_UN)
                os.close(lock_fd)
        except OSError as exc:
            import logging
            logging.getLogger(__name__).error("FSM State-Save fehlgeschlagen: %s", exc)
            raise
        finally:
            if tmp:
                try:
                    os.unlink(tmp)
                except OSError:
                    pass

    # ── System Management ────────────────────────────────────────────────────

    def register_system(self, system_id: str, name: str, host: str) -> None:
        if system_id not in self.state.systems:
            s = SystemState(system_id=system_id, system_name=name, ccu_host=host,
                            started_at=datetime.now(timezone.utc).isoformat())
            self.state.systems[system_id] = asdict(s)
            if not self.state.created_at:
                self.state.created_at = datetime.now(timezone.utc).isoformat()
            self._save()

    def set_active_system(self, system_id: str) -> bool:
        """Aktive Anlage setzen. Returns False wenn nicht registriert."""
        if system_id not in self.state.systems:
            return False
        self.state.active_system = system_id
        self._save()
        return True

    def get_active_system(self) -> SystemState | None:
        sid = self.state.active_system
        if sid and sid in self.state.systems:
            return SystemState(**{
                k: v for k, v in self.state.systems[sid].items()
                if k in SystemState.__dataclass_fields__
            })
        return None

    # ── State Transitions ────────────────────────────────────────────────────

    def transition(self, system_id: str, new_state: State, **kwargs) -> bool:
        if system_id not in self.state.systems:
            return False

        sys_data = self.state.systems[system_id]
        current = State(sys_data["current_state"])

        # Pause: immer erlaubt (außer DONE, ABORTED)
        if new_state == State.PAUSED and current not in (State.DONE, State.ABORTED):
            sys_data["previous_state"] = current.value
            sys_data["current_state"] = State.PAUSED.value
            self._add_history(sys_data, current, State.PAUSED, "user_pause")
            self.state.active_system = system_id
            self._save()
            return True

        # Prüfe ob Transition definiert
        key = (current, new_state)
        if key not in TRANSITIONS:
            return False

        # Checkpoint zurücksetzen bei State-Wechsel (außer wenn neuer übergeben)
        if "checkpoint" not in kwargs:
            sys_data["checkpoint"] = {}

        # Bei Übergang nach ERROR: merken woher wir kamen
        if new_state == State.ERROR:
            sys_data["error_source_state"] = current.value

        sys_data["previous_state"] = current.value
        sys_data["current_state"] = new_state.value
        sys_data["updated_at"] = datetime.now(timezone.utc).isoformat()

        # Kwargs verarbeiten
        for key_name in ("checkpoint", "scan_report_path", "plan_path",
                         "output_dir", "entity_mapping_path"):
            if key_name in kwargs:
                sys_data[key_name] = kwargs[key_name]
        if "error" in kwargs:
            sys_data.setdefault("errors", []).append(kwargs["error"])
        if "user_decision" in kwargs:
            sys_data.setdefault("user_decisions", {}).update(kwargs["user_decision"])

        trigger = TRANSITIONS[key].get("trigger", "unknown")
        self._add_history(sys_data, current, new_state, trigger)
        self.state.active_system = system_id
        self._save()
        return True

    def update_checkpoint(self, system_id: str, checkpoint: dict) -> bool:
        """Fortschritt innerhalb eines States aktualisieren (ohne State-Wechsel)."""
        if system_id not in self.state.systems:
            return False
        self.state.systems[system_id]["checkpoint"] = checkpoint
        self.state.systems[system_id]["updated_at"] = datetime.now(timezone.utc).isoformat()
        self._save()
        return True

    def resume(self, system_id: str) -> State | None:
        if system_id not in self.state.systems:
            return None
        sys_data = self.state.systems[system_id]
        if sys_data["current_state"] != State.PAUSED.value:
            return None
        prev = sys_data.get("previous_state", "")
        # Validiere previous_state
        try:
            prev_state = State(prev)
        except ValueError:
            return None
        sys_data["current_state"] = prev_state.value
        self._add_history(sys_data, State.PAUSED, prev_state, "resume")
        self.state.active_system = system_id
        self._save()
        return prev_state

    # ── Queries ──────────────────────────────────────────────────────────────

    def get_state(self, system_id: str) -> State | None:
        if system_id not in self.state.systems:
            return None
        try:
            return State(self.state.systems[system_id]["current_state"])
        except ValueError:
            return None

    def get_prompt(self, system_id: str) -> str | None:
        state = self.get_state(system_id)
        if state and state in USER_PROMPTS:
            return USER_PROMPTS[state]
        return None

    def get_all_systems_status(self) -> list[dict]:
        return [{
            "system_id": sid,
            "name": d.get("system_name", ""),
            "state": d.get("current_state", "INIT"),
            "checkpoint": d.get("checkpoint", {}),
            "updated": d.get("updated_at", ""),
        } for sid, d in self.state.systems.items()]

    def is_active(self) -> bool:
        return bool(self.state.active_system and
                     self.state.active_system in self.state.systems)

    def get_status_summary(self) -> str:
        if not self.is_active():
            return "Keine aktive CCU-Migration."
        sys = self.state.systems.get(self.state.active_system, {})
        name = sys.get("system_name", "?")
        state = sys.get("current_state", "?")
        cp = sys.get("checkpoint", {})
        done = cp.get("done", 0)
        total = cp.get("total", 0)
        if total:
            return f"CCU-Migration {name}: {state} ({done}/{total})"
        return f"CCU-Migration {name}: {state}"

    # ── Zustandsvalidierung ──────────────────────────────────────────────────

    def validate_state(self, system_id: str) -> list[str]:
        """Prüfe ob die Realität noch zum gespeicherten State passt."""
        warnings: list[str] = []
        if system_id not in self.state.systems:
            return ["System nicht registriert"]

        sys_data = self.state.systems[system_id]
        state_val = sys_data.get("current_state", "INIT")

        # PAUSED: previous_state validieren
        if state_val == State.PAUSED.value:
            prev = sys_data.get("previous_state", "")
            try:
                State(prev)
            except ValueError:
                warnings.append(f"previous_state ungültig: '{prev}' — Resume nicht möglich")

        # Scan-Report vorhanden?
        if state_val in ("REVIEW_SCAN", "PLANNING", "REVIEW_PLAN", "GENERATING"):
            path = sys_data.get("scan_report_path", "")
            if path and not Path(path).exists():
                warnings.append(f"Scan-Report fehlt: {path}")

        # Plan vorhanden?
        if state_val in ("REVIEW_PLAN", "GENERATING", "DEPLOYING"):
            path = sys_data.get("plan_path", "")
            if path and not Path(path).exists():
                warnings.append(f"Migrationsplan fehlt: {path}")

        # Output-Dir vorhanden?
        if state_val in ("DEPLOYING", "SWITCHING"):
            path = sys_data.get("output_dir", "")
            if path and not Path(path).exists():
                warnings.append(f"Output-Verzeichnis fehlt: {path}")

        # Entity-Mapping vorhanden?
        if state_val in ("REVIEW_SCAN", "PLANNING", "REVIEW_PLAN", "GENERATING", "DEPLOYING"):
            path = sys_data.get("entity_mapping_path", "")
            if path and not Path(path).exists():
                warnings.append(f"Entity-Mapping fehlt: {path}")

        # CCU-Erreichbarkeit (schneller Check)
        if state_val in ("SCANNING", "SWITCHING"):
            host = sys_data.get("ccu_host", "")
            if host:
                try:
                    import urllib.request
                    req = urllib.request.Request(f"http://{host}/api/homematic.cgi",
                                                 method="HEAD")
                    urllib.request.urlopen(req, timeout=3)
                except Exception:
                    warnings.append(f"CCU {host} nicht erreichbar")

        # Alter prüfen
        updated = sys_data.get("updated_at", "")
        if updated:
            try:
                last = datetime.fromisoformat(updated)
                age_days = (datetime.now(timezone.utc) - last).days
                if age_days > 30:
                    warnings.append(f"State ist {age_days} Tage alt — Scan-Daten evtl. veraltet")
                elif age_days > 7:
                    warnings.append(f"State ist {age_days} Tage alt — Zustand prüfen")
            except (ValueError, TypeError):
                pass

        return warnings

    # ── Internal ─────────────────────────────────────────────────────────────

    @staticmethod
    def _add_history(sys_data: dict, from_state: State, to_state: State, trigger: str) -> None:
        if "history" not in sys_data:
            sys_data["history"] = []
        sys_data["history"].append({
            "from": from_state.value,
            "to": to_state.value,
            "trigger": trigger,
            "ts": datetime.now(timezone.utc).isoformat(),
        })
        if len(sys_data["history"]) > 100:
            sys_data["history"] = sys_data["history"][-100:]
