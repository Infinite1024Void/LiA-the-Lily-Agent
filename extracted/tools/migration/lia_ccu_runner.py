#!/usr/bin/env python3
"""
lia_ccu_runner.py v2
FSM-Runner — Orchestriert die CCU-Migration über alle Phasen.

Jeder State-Übergang:
  1. Modul ausführen
  2. Ergebnis persistent speichern (JSON)
  3. Nächsten Schritt + Wiedereinstiegsbefehl anzeigen
  4. Bei Neustart: automatisch dort weitermachen wo wir waren

Usage:
  python3 lia_ccu_runner.py                   # Weitermachen / Status
  python3 lia_ccu_runner.py --start           # Neue Migration
  python3 lia_ccu_runner.py --resume          # Nach Pause
  python3 lia_ccu_runner.py --choice N        # User-Antwort
  python3 lia_ccu_runner.py --status          # Nur Status
  python3 lia_ccu_runner.py --system N        # System auswählen
  python3 lia_ccu_runner.py --switch N        # N-tes Programm umschalten
"""
from __future__ import annotations

import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

_script_dir = Path(__file__).parent
sys.path.insert(0, str(_script_dir))

from lia_ccu_fsm import MigrationFSM, State, USER_PROMPTS

# ── Config ────────────────────────────────────────────────────────────────────

SUPERVISOR_TOKEN = os.environ.get("SUPERVISOR_TOKEN", "")
DATA_DIR = Path("/config/.lily-agent/ccu-migration-data")
OUTPUT_BASE = Path("/config/logs")


def _data_path(system_id: str, name: str) -> Path:
    """Persistenz-Pfad für Zwischen-Ergebnisse einer Anlage."""
    d = DATA_DIR / system_id[:12]
    d.mkdir(parents=True, exist_ok=True)
    return d / name


def _save_json(path: Path, data) -> None:
    import tempfile
    content = json.dumps(data, indent=2, ensure_ascii=False)
    tmp_fd, tmp_path = tempfile.mkstemp(dir=str(path.parent), suffix=".tmp")
    try:
        with os.fdopen(tmp_fd, "w", encoding="utf-8") as f:
            f.write(content)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp_path, str(path))
    except OSError:
        try:
            os.unlink(tmp_path)
        except OSError:
            pass
        raise


def _load_json(path: Path):
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    return None


# ══════════════════════════════════════════════════════════════════════════════

class Runner:

    def __init__(self):
        self.fsm = MigrationFSM()
        self.output: list[str] = []

    def _p(self, msg: str) -> None:
        self.output.append(msg)
        print(msg)

    def _reentry_hint(self, system_id: str, state: State, next_action: str = "") -> None:
        """Wiedereinstiegspunkt anzeigen."""
        self._p("")
        self._p(f"── Stand: {state.value}")
        if next_action:
            self._p(f"→ {next_action}")
        self._p(f"→ Bei Neustart: lia ccu migrate (ich weiß wo wir waren)")
        self._p("")

    # ── Einstiegspunkte ──────────────────────────────────────────────────────

    def start(self) -> dict:
        if self.fsm.is_active():
            s = self.fsm.get_active_system()
            if s:
                self._p(f"Migration aktiv: {s.system_name} → {s.current_state}")
                self._p("Verwende --resume oder sag 'weiter'.")
                return {"action": "already_active", "state": s.current_state}

        configs = self._get_hmip_configs()
        if not configs:
            self._p("Keine homematicip_local Instanzen gefunden.")
            return {"action": "no_configs"}

        if len(configs) == 1:
            cfg = configs[0]
            self.fsm.register_system(cfg["entry_id"], cfg["title"], cfg["host"])
            self.fsm.set_active_system(cfg["entry_id"])
            self._p(f"CCU gefunden: {cfg['title']} ({cfg['host']})")
            return self._exec_state(cfg["entry_id"])
        else:
            self._p("Mehrere CCUs gefunden:\n")
            for i, cfg in enumerate(configs, 1):
                self._p(f"  {i}. {cfg['title']} ({cfg['host']})")
                self.fsm.register_system(cfg["entry_id"], cfg["title"], cfg["host"])
            self._p(f"\nWelche zuerst? (1-{len(configs)})")
            self._p(f"→ lia ccu migrate system <nummer>")
            return {"action": "choose_system", "configs": configs}

    def choose_system(self, index: int) -> dict:
        systems = self.fsm.get_all_systems_status()
        if 0 < index <= len(systems):
            sid = systems[index - 1]["system_id"]
            self.fsm.set_active_system(sid)
            return self._exec_state(sid)
        self._p("Ungültige Auswahl.")
        return {"action": "invalid_choice"}

    def resume(self) -> dict:
        s = self.fsm.get_active_system()
        if not s:
            self._p("Keine aktive Migration.")
            return {"action": "nothing"}

        warnings = self.fsm.validate_state(s.system_id)
        if warnings:
            self._p("Hinweise beim Fortsetzen:")
            for w in warnings:
                self._p(f"  ⚠️ {w}")

        if s.current_state == State.PAUSED.value:
            new = self.fsm.resume(s.system_id)
            if new:
                self._p(f"Fortgesetzt bei: {new.value}")
            else:
                self._p("Resume fehlgeschlagen.")
                return {"action": "resume_failed"}

        return self._exec_state(s.system_id)

    def status(self) -> dict:
        self._p(self.fsm.get_status_summary())
        for s in self.fsm.get_all_systems_status():
            cp = s.get("checkpoint", {})
            prog = f" ({cp.get('done', 0)}/{cp.get('total', 0)})" if cp.get("total") else ""
            self._p(f"  {s['name']}: {s['state']}{prog}")
        return {"action": "status"}

    def choice(self, option: int) -> dict:
        s = self.fsm.get_active_system()
        if not s:
            return {"action": "no_active"}
        return self._handle_choice(s.system_id, State(s.current_state), option)

    def switch_program(self, index: int) -> dict:
        """Einzelnes Programm umschalten."""
        s = self.fsm.get_active_system()
        if not s or s.current_state != State.SWITCHING.value:
            self._p("Nicht im SWITCHING State.")
            return {"action": "wrong_state"}
        return self._do_switch(s.system_id, index)

    # ── State Execution ──────────────────────────────────────────────────────

    def _exec_state(self, sid: str) -> dict:
        state = self.fsm.get_state(sid)
        if not state:
            return {"action": "unknown"}

        dispatch = {
            State.INIT: self._exec_scanning,
            State.SCANNING: self._exec_scanning,
            State.PLANNING: self._exec_planning,
            State.GENERATING: self._exec_generating,
            State.DEPLOYING: self._exec_deploying,
            State.CLEANUP: self._exec_cleanup,
        }

        if state in dispatch:
            return dispatch[state](sid)

        # User-States und Sonderfälle
        if state == State.SWITCHING:
            return self._show_switching(sid)
        if state in USER_PROMPTS:
            return self._show_prompt(sid, state)
        if state == State.DONE:
            self._p("✅ Migration abgeschlossen!")
            return {"action": "done"}
        if state == State.ABORTED:
            self._p("Migration wurde abgebrochen.")
            return {"action": "aborted"}

        self._p(f"Unbekannter State: {state.value}")
        return {"action": "unhandled", "state": state.value}

    # ── Phase Execution ──────────────────────────────────────────────────────

    def _exec_scanning(self, sid: str) -> dict:
        """SCANNING: CCU + HA auslesen, Entity Matching, Klassifizierung."""
        self.fsm.transition(sid, State.SCANNING)
        self._p("── Scanne CCU und HA...")

        try:
            from lia_ccu_entity_match import EntityMatcher
            from lia_ccu_classify import classify_program, classify_sysvar, _extract_serials_from_program

            sys_data = self.fsm.state.systems[sid]
            host = sys_data.get("ccu_host", "")
            matcher = EntityMatcher()
            ha_inv = matcher.ha_inventory()
            self._p(f"  HA: {ha_inv['total_devices']} Geräte, {ha_inv['total_entities']} Entities")

            # CCU scannen (vereinfacht — nutzt Scanner-Funktionen)
            from lia_ccu_migration_scan_v2 import (
                get_hmip_config, ccu_login, ccu_rpc, ccu_logout, get_ha_inventory as get_ha_inv,
                xmlrpc_call, CCU_RPC_TIMEOUT,
            )

            # Config für dieses System finden
            hmip_configs = get_hmip_config()
            cfg = next((c for c in hmip_configs if c["entry_id"] == sid), None)
            if not cfg:
                raise RuntimeError(f"Config für {sid} nicht gefunden")

            # Login + Programme + Sysvars
            session = ccu_login(host, cfg["username"], cfg["password"])
            if not session:
                raise RuntimeError(f"CCU Login fehlgeschlagen: {host}")

            try:
                prog_result = ccu_rpc(host, "Program.getAll", {}, session, timeout=CCU_RPC_TIMEOUT)
                programs_raw = prog_result.get("result", []) or []
                self._p(f"  CCU: {len(programs_raw)} Programme")

                sv_result = ccu_rpc(host, "SysVar.getAll", {}, session, timeout=CCU_RPC_TIMEOUT)
                sysvars_raw = sv_result.get("result", []) or []
                self._p(f"  CCU: {len(sysvars_raw)} Systemvariablen")
            finally:
                ccu_logout(host, session)

            # Entity Matching
            import re
            ccu_serials: set[str] = set()
            for p in programs_raw:
                ccu_serials.update(_extract_serials_from_program(p))
            match_result = matcher.match_rate(list(ccu_serials))
            self._p(f"  Match-Rate: {match_result['rate']:.0%}")

            # HA-Automations für ALREADY_IN_HA
            ha_referenced: set[str] = set()
            for s in ccu_serials:
                if matcher.ha_automations_referencing(s):
                    ha_referenced.add(s)

            # Klassifizierung
            programs = []
            for p in programs_raw:
                cls = classify_program(p, ha_referenced_serials=ha_referenced)
                programs.append({**p, **cls})

            sysvars = []
            for sv in sysvars_raw:
                cls = classify_sysvar(sv)
                sysvars.append({**sv, **cls})

            # Scan-Ergebnis persistent speichern
            scan_data = {
                "title": cfg["title"],
                "host": host,
                "entry_id": sid,
                "programs": programs,
                "sysvars": sysvars,
                "entity_matching": match_result,
                "ha_inventory": get_ha_inv(),
                "timestamp": _now(),
            }
            scan_path = _data_path(sid, "scan_result.json")
            _save_json(scan_path, scan_data)

            # Entity-Mapping speichern
            mapping_path = _data_path(sid, "entity_mapping.json")
            _save_json(mapping_path, ha_inv)

            self.fsm.transition(sid, State.REVIEW_SCAN,
                                scan_report_path=str(scan_path),
                                entity_mapping_path=str(mapping_path))

            # Zusammenfassung
            p_active = [p for p in programs if p.get("category") != "SKIP" and p.get("level") != "SKIP"]
            p_migrate = [p for p in p_active if p.get("category") == "MIGRATE"]
            self._p(f"\n✅ Scan fertig: {len(p_active)} aktive Programme, {len(p_migrate)} migrierbar")
            self._reentry_hint(sid, State.REVIEW_SCAN,
                               "Antworte mit 1 (Plan erstellen) oder lia ccu migrate choice 1")
            return self._show_prompt(sid, State.REVIEW_SCAN)

        except Exception as e:
            self.fsm.transition(sid, State.ERROR, error=str(e))
            self._reentry_hint(sid, State.ERROR, "lia ccu migrate choice 1 (Retry)")
            return self._show_prompt(sid, State.ERROR)

    def _exec_planning(self, sid: str) -> dict:
        """PLANNING: Migrationsplan aus Scan-Daten generieren."""
        self._p("── Erstelle Migrationsplan...")
        try:
            from lia_ccu_plan import MigrationPlan
            from lia_ccu_entity_match import EntityMatcher

            scan_data = _load_json(_data_path(sid, "scan_result.json"))
            if not scan_data:
                raise RuntimeError("Scan-Daten nicht gefunden — bitte nochmal scannen")

            matcher = EntityMatcher()
            plan = MigrationPlan(scan_data, matcher=matcher)
            plan.generate()

            # Plan persistent speichern
            plan_path = _data_path(sid, "migration_plan.json")
            _save_json(plan_path, json.loads(plan.to_json()))

            # Markdown für User
            plan_md_path = _data_path(sid, "migration_plan.md")
            plan_md_path.write_text(plan.to_markdown(), encoding="utf-8")

            s = plan.summary()
            self.fsm.transition(sid, State.REVIEW_PLAN, plan_path=str(plan_path))

            self._p(f"\n✅ Plan fertig: {s['total_items']} Schritte")
            self._p(f"  Details: {plan_md_path}")
            self._reentry_hint(sid, State.REVIEW_PLAN,
                               "Antworte mit 1 (Alles migrieren) oder lia ccu migrate choice 1")
            return self._show_prompt(sid, State.REVIEW_PLAN)

        except Exception as e:
            self.fsm.transition(sid, State.ERROR, error=str(e))
            return self._show_prompt(sid, State.ERROR)

    def _exec_generating(self, sid: str) -> dict:
        """GENERATING: YAML aus Plan generieren."""
        self._p("── Generiere YAML...")
        try:
            from lia_ccu_plan import MigrationPlan
            from lia_ccu_execute import PlanExecutor
            from lia_ccu_entity_match import EntityMatcher

            # Plan laden
            plan_data = _load_json(_data_path(sid, "migration_plan.json"))
            if not plan_data:
                raise RuntimeError("Plan-Daten nicht gefunden — bitte nochmal planen")

            scan_data = _load_json(_data_path(sid, "scan_result.json"))
            if not scan_data:
                raise RuntimeError("Scan-Daten nicht gefunden — bitte nochmal scannen")

            # Plan rekonstruieren
            matcher = EntityMatcher()
            plan = MigrationPlan(scan_data, matcher=matcher)
            plan.generate()

            # Scope aus User-Decision
            sys_data = self.fsm.state.systems[sid]
            decisions = sys_data.get("user_decisions") or {}
            scope = decisions.get("scope") or "all"

            # Execute
            executor = PlanExecutor(plan, matcher=matcher)
            batch_filter = None
            if scope == "phase1":
                batch_filter = "phase1"  # Prefix-Match TODO
            elif scope == "phase2":
                batch_filter = "phase2"
            result = executor.execute(batch_filter=batch_filter)

            # YAML-Dateien schreiben
            output_dir = _data_path(sid, "yaml_output")
            output_dir.mkdir(parents=True, exist_ok=True)
            files = executor.to_yaml_files(output_dir)

            # Execute-Ergebnis persistent speichern
            exec_data = {
                "automations": result.automations,
                "helpers": result.helpers,
                "utility_meters": result.utility_meters,
                "skipped": result.skipped,
                "warnings": result.warnings,
                "errors": result.errors,
            }
            _save_json(_data_path(sid, "execute_result.json"), exec_data)

            self._p(f"\n✅ YAML fertig: {executor.to_summary()}")
            for ftype, fpath in files.items():
                self._p(f"  {ftype}: {fpath}")

            self.fsm.transition(sid, State.DEPLOYING, output_dir=str(output_dir))
            self._reentry_hint(sid, State.DEPLOYING,
                               "Deploy startet automatisch. Bei Neustart: lia ccu migrate")
            return self._exec_deploying(sid)

        except Exception as e:
            self.fsm.transition(sid, State.ERROR, error=str(e))
            return self._show_prompt(sid, State.ERROR)

    def _exec_deploying(self, sid: str) -> dict:
        """DEPLOYING: YAML in HA deployen."""
        self._p("── Deploye nach HA...")
        try:
            from lia_ccu_deploy import Deployer
            from lia_ccu_execute import ExecuteResult

            # Execute-Ergebnis laden
            exec_data = _load_json(_data_path(sid, "execute_result.json"))
            if not exec_data:
                raise RuntimeError("Execute-Ergebnis nicht gefunden — bitte nochmal generieren")

            exec_result = ExecuteResult(
                automations=exec_data.get("automations", []),
                helpers=exec_data.get("helpers", {}),
                utility_meters=exec_data.get("utility_meters", {}),
                skipped=exec_data.get("skipped", []),
                warnings=exec_data.get("warnings", []),
                errors=exec_data.get("errors", []),
            )

            sys_data = self.fsm.state.systems[sid]
            output_dir = Path(sys_data.get("output_dir", ""))

            deployer = Deployer(exec_result, output_dir)
            deploy_result = deployer.deploy_all()

            # Deploy-Ergebnis speichern
            _save_json(_data_path(sid, "deploy_result.json"), {
                "deployed": deploy_result.deployed,
                "errors": deploy_result.errors,
                "warnings": deploy_result.warnings,
                "backups": deploy_result.backups,
            })

            if deploy_result.errors:
                self.fsm.transition(sid, State.ERROR,
                                    error="; ".join(deploy_result.errors))
                self._reentry_hint(sid, State.ERROR, "lia ccu migrate choice 1 (Retry)")
                return self._show_prompt(sid, State.ERROR)

            # Switching vorbereiten
            programs_to_switch = deploy_result.deployed
            _save_json(_data_path(sid, "switch_queue.json"), programs_to_switch)

            self.fsm.transition(sid, State.SWITCHING,
                                checkpoint={"total": len(programs_to_switch), "done": 0,
                                            "items_done": [], "items_failed": []})

            self._p(f"\n✅ Deploy fertig: {len(programs_to_switch)} Automations bereit")
            self._reentry_hint(sid, State.SWITCHING,
                               "Pro Programm umschalten: lia ccu migrate choice 1")
            return self._show_switching(sid)

        except Exception as e:
            self.fsm.transition(sid, State.ERROR, error=str(e))
            return self._show_prompt(sid, State.ERROR)

    def _exec_cleanup(self, sid: str) -> dict:
        """CLEANUP: Aufräumen."""
        self._p("── Cleanup...")
        try:
            from lia_ccu_cleanup import CleanupAnalyzer

            scan_data = _load_json(_data_path(sid, "scan_result.json")) or {}
            analyzer = CleanupAnalyzer(scan_result=scan_data)
            report = analyzer.analyze()

            # Report speichern
            cleanup_md = _data_path(sid, "cleanup_report.md")
            cleanup_md.write_text(analyzer.to_markdown(), encoding="utf-8")

            self._p(f"\n✅ Cleanup-Report: {cleanup_md}")
            if report.ccu_programs_to_delete:
                self._p(f"  {len(report.ccu_programs_to_delete)} CCU-Programme zum Löschen")
            if report.sysvars_to_delete:
                self._p(f"  {len(report.sysvars_to_delete)} Sysvars zum Löschen")

            self.fsm.transition(sid, State.DONE)
            self._reentry_hint(sid, State.DONE, "Migration abgeschlossen!")
            return {"action": "done"}

        except Exception as e:
            self.fsm.transition(sid, State.ERROR, error=str(e))
            return self._show_prompt(sid, State.ERROR)

    # ── SWITCHING Logic ──────────────────────────────────────────────────────

    def _show_switching(self, sid: str) -> dict:
        """SWITCHING Prompt: nächstes Programm anzeigen."""
        queue = _load_json(_data_path(sid, "switch_queue.json")) or []
        cp = self.fsm.state.systems[sid].get("checkpoint", {})
        done = cp.get("done", 0)
        total = cp.get("total", len(queue))

        if done >= total:
            # Alle fertig → OBSERVING
            self.fsm.transition(sid, State.OBSERVING)
            self._p(f"\n✅ Alle {total} Programme umgeschaltet.")
            self._reentry_hint(sid, State.OBSERVING,
                               "Beobachtungsphase. Antworte mit 1 wenn stabil.")
            return self._show_prompt(sid, State.OBSERVING)

        current = queue[done] if done < len(queue) else None
        if current:
            self._p(f"\nProgramm {done + 1}/{total}: {current.get('name', current.get('entity_id', '?'))}")

        prompt = USER_PROMPTS.get(State.SWITCHING, "")
        prompt = prompt.format(program_info=json.dumps(current, indent=2) if current else "—")
        self._p(prompt)
        self._reentry_hint(sid, State.SWITCHING,
                           f"lia ccu migrate choice 1 (umschalten) oder lia ccu migrate switch {done + 1}")
        return {"action": "awaiting_input", "state": "SWITCHING", "program_index": done}

    def _do_switch(self, sid: str, index: int | None = None) -> dict:
        """Ein Programm umschalten: HA an, CCU aus."""
        from lia_ccu_deploy import Deployer, automation_turn_on, automation_turn_off, verify_automation

        queue = _load_json(_data_path(sid, "switch_queue.json")) or []
        cp = self.fsm.state.systems[sid].get("checkpoint", {})
        done = cp.get("done", 0)

        # Sequentiell: immer das nächste Programm (done-Index)
        idx = done
        if index and (index - 1) != done:
            self._p(f"  Bitte der Reihe nach: aktuell ist Programm {done + 1}.")
            return self._show_switching(sid)
        if idx < 0 or idx >= len(queue):
            self._p("Ungültiger Index.")
            return {"action": "invalid"}

        prog = queue[idx]
        entity_id = prog.get("entity_id", "")
        name = prog.get("name", entity_id)

        self._p(f"  → {entity_id} einschalten...")
        if not automation_turn_on(entity_id):
            self._p(f"  ✗ turn_on fehlgeschlagen")
            cp.setdefault("items_failed", []).append(entity_id)
            self.fsm.update_checkpoint(sid, cp)
            return {"action": "switch_failed", "entity_id": entity_id}

        self._p(f"  → Verify (5s)...")
        verify = verify_automation(entity_id, wait_seconds=5)
        if verify["ok"]:
            self._p(f"  ✓ {name} läuft. CCU-Programm jetzt in CCU WebUI deaktivieren.")
            cp.setdefault("items_done", []).append(entity_id)
            cp["done"] = done + 1
            self.fsm.update_checkpoint(sid, cp)
        else:
            self._p(f"  ✗ Verify fehlgeschlagen: {', '.join(verify['errors'])}")
            self._p(f"  → Rollback: {entity_id} deaktivieren")
            automation_turn_off(entity_id)
            cp.setdefault("items_failed", []).append(entity_id)
            self.fsm.update_checkpoint(sid, cp)

        return self._show_switching(sid)

    # ── Prompt + Choice ──────────────────────────────────────────────────────

    def _show_prompt(self, sid: str, state: State) -> dict:
        prompt = USER_PROMPTS.get(state, "")
        sys_data = self.fsm.state.systems.get(sid, {})

        prompt = prompt.format(
            scan_summary=self.fsm.get_status_summary(),
            plan_summary=self.fsm.get_status_summary(),
            program_info="",
            observe_summary=self.fsm.get_status_summary(),
            error_info="\n".join(sys_data.get("errors", [])[-3:]),
            pause_summary=self.fsm.get_status_summary(),
        )
        self._p(prompt)
        return {"action": "awaiting_input", "state": state.value, "system_id": sid}

    def _handle_choice(self, sid: str, current: State, option: int) -> dict:

        if current == State.REVIEW_SCAN:
            if option == 1:
                self.fsm.transition(sid, State.PLANNING, user_decision={"scan_approved": True})
                return self._exec_planning(sid)
            elif option == 2:
                self._p("Details: Scan-Report lesen lassen (LIA zeigt an).")
                scan_path = self.fsm.state.systems[sid].get("scan_report_path", "")
                return {"action": "show_details", "path": scan_path}
            elif option == 3:
                self.fsm.transition(sid, State.SCANNING, user_decision={"rescan": True})
                return self._exec_scanning(sid)
            elif option == 4:
                self.fsm.transition(sid, State.ABORTED)
                self._p("Migration abgebrochen.")
                return {"action": "aborted"}

        elif current == State.REVIEW_PLAN:
            if option in (1, 2, 3):
                scope = {1: "all", 2: "phase1", 3: "phase2"}[option]
                self.fsm.transition(sid, State.GENERATING, user_decision={"scope": scope})
                return self._exec_generating(sid)
            elif option == 4:
                self.fsm.transition(sid, State.PLANNING, user_decision={"adjust": True})
                return self._exec_planning(sid)
            elif option == 5:
                self.fsm.transition(sid, State.ABORTED)
                return {"action": "aborted"}

        elif current == State.SWITCHING:
            if option == 1:
                return self._do_switch(sid)
            elif option == 2:
                # Skip: done hochzählen ohne umzuschalten
                cp = self.fsm.state.systems[sid].get("checkpoint", {})
                cp["done"] = cp.get("done", 0) + 1
                self.fsm.update_checkpoint(sid, cp)
                self._p("Übersprungen.")
                return self._show_switching(sid)
            elif option == 3:
                # Alle restlichen — mit Progress-Check
                queue = _load_json(_data_path(sid, "switch_queue.json")) or []
                cp = self.fsm.state.systems[sid].get("checkpoint", {})
                done_before = cp.get("done", 0)
                max_fails = 3
                consecutive_fails = 0
                for i in range(done_before, len(queue)):
                    self._do_switch(sid)
                    cp = self.fsm.state.systems[sid].get("checkpoint", {})
                    if cp.get("done", 0) > done_before + i - done_before:
                        consecutive_fails = 0
                    else:
                        consecutive_fails += 1
                    if consecutive_fails >= max_fails:
                        self._p(f"  ⚠️ {max_fails} Fehler hintereinander — stoppe.")
                        self.fsm.transition(sid, State.ERROR,
                                            error=f"{max_fails} aufeinanderfolgende Switch-Fehler")
                        return self._show_prompt(sid, State.ERROR)
                return self._show_switching(sid)
            elif option == 4:
                self.fsm.transition(sid, State.PAUSED)
                self._reentry_hint(sid, State.PAUSED, "lia ccu migrate resume")
                return {"action": "paused"}

        elif current == State.OBSERVING:
            if option == 1:
                self.fsm.transition(sid, State.CLEANUP, user_decision={"stable": True})
                return self._exec_cleanup(sid)
            elif option == 2:
                # Zurück zu SWITCHING für einzelnes Rollback
                self.fsm.transition(sid, State.SWITCHING)
                self._p("Zurück im Umstieg-Modus. Welches Programm? (lia ccu migrate switch N)")
                return self._show_switching(sid)
            elif option == 3:
                # Echten Rollback ausführen
                self._p("Rollback aller Automationen...")
                from lia_ccu_deploy import Deployer
                try:
                    exec_data = _load_json(_data_path(sid, "execute_result.json")) or {}
                    from lia_ccu_execute import ExecuteResult
                    exec_result = ExecuteResult(automations=exec_data.get("automations", []))
                    output_dir = Path(self.fsm.state.systems[sid].get("output_dir") or "")
                    deployer = Deployer(exec_result, output_dir)
                    # Backups aus gespeichertem Deploy-Ergebnis laden
                    deploy_data = _load_json(_data_path(sid, "deploy_result.json")) or {}
                    deployer.result.backups = deploy_data.get("backups") or {}
                    deployer.rollback_all()
                    self._p("Rollback abgeschlossen.")
                except Exception as e:
                    self._p(f"Rollback-Fehler: {e}")
                self.fsm.transition(sid, State.ABORTED)
                return {"action": "rolled_back"}
            elif option == 4:
                self._p("OK, weiter beobachten.")
                return {"action": "keep_observing"}

        elif current == State.ERROR:
            sys_data = self.fsm.state.systems.get(sid, {})
            source = sys_data.get("error_source_state", "SCANNING")
            if option == 1:
                try:
                    target = State(source)
                except ValueError:
                    target = State.SCANNING
                if not self.fsm.transition(sid, target):
                    self._p(f"⚠️  Transition ERROR→{target.value} nicht möglich")
                    return {"action": "error", "msg": f"Transition nach {target.value} fehlgeschlagen"}
                return self._exec_state(sid)
            elif option == 2:
                self.fsm.transition(sid, State.INIT)
                self._p("Komplett zurückgerollt.")
                return {"action": "rolled_back"}
            elif option == 3:
                for e in sys_data.get("errors", [])[-5:]:
                    self._p(f"  {e}")
                return {"action": "details"}
            elif option == 4:
                self.fsm.transition(sid, State.ABORTED)
                return {"action": "aborted"}

        elif current == State.PAUSED:
            if option == 1:
                return self.resume()
            elif option == 2:
                return self.status()
            elif option == 3:
                self.fsm.transition(sid, State.ABORTED)
                return {"action": "aborted"}

        self._p(f"Ungültige Option {option} für State {current.value}")
        return {"action": "invalid_choice"}

    # ── Helpers ──────────────────────────────────────────────────────────────

    def _get_hmip_configs(self) -> list[dict]:
        storage = Path("/config/.storage/core.config_entries")
        if not storage.exists():
            return []
        try:
            data = json.loads(storage.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return []
        storage = data.get("data") or {}
        results = []
        for e in storage.get("entries") or []:
            if e.get("domain") == "homematicip_local" and e.get("state") not in ("not_loaded", "disabled"):
                entry_data = e.get("data") or {}
                results.append({
                    "entry_id": e.get("entry_id") or "",
                    "title": e.get("title") or "?",
                    "host": entry_data.get("host") or "",
                })
        return results

    def get_output(self) -> str:
        return "\n".join(self.output)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()




# ── CLI ──────────────────────────────────────────────────────────────────────

def main() -> None:
    runner = Runner()
    args = sys.argv[1:]

    if not args:
        if runner.fsm.is_active():
            runner.resume()
        else:
            runner.status()
    elif args[0] == "--start":
        runner.start()
    elif args[0] == "--resume":
        runner.resume()
    elif args[0] == "--status":
        runner.status()
    elif args[0] == "--choice" and len(args) > 1:
        try:
            runner.choice(int(args[1]))
        except ValueError:
            print(f"Ungültige Option: {args[1]}", file=sys.stderr)
            sys.exit(1)
    elif args[0] == "--system" and len(args) > 1:
        try:
            runner.choose_system(int(args[1]))
        except ValueError:
            print(f"Ungültige Nummer: {args[1]}", file=sys.stderr)
            sys.exit(1)
    elif args[0] == "--switch" and len(args) > 1:
        try:
            runner.switch_program(int(args[1]))
        except ValueError:
            print(f"Ungültige Nummer: {args[1]}", file=sys.stderr)
            sys.exit(1)
    else:
        print("Usage: lia ccu migrate [--start|--resume|--status|--choice N|--system N|--switch N]")
        sys.exit(1)


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        print(f"Fehler: {e}", file=sys.stderr)
        sys.exit(1)
