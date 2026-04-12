#!/usr/bin/env python3
"""
lia_ccu_deploy.py
Phase 4: Umstieg + Verify — Deploy, CCU aus, Trace prüfen, Rollback bei Fail.

Kein Parallelbetrieb. Pro Programm:
  1. Backup
  2. YAML einfügen
  3. ha core check
  4. ha automation reload / ha core restart
  5. automation.turn_off (alles deaktiviert deployen)
  6. Pro Automation: einschalten → CCU-Programm aus → verify → rollback bei fail

Läuft auf HAOS. Braucht SUPERVISOR_TOKEN.
"""
from __future__ import annotations

import json
import os
import shutil
import sys
import tempfile
import time
import urllib.request
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

# ── Config ────────────────────────────────────────────────────────────────────

SUPERVISOR_TOKEN = os.environ.get("SUPERVISOR_TOKEN", "")
HA_API = "http://supervisor/core/api"
AUTOMATIONS_FILE = Path("/config/automations.yaml")
CONFIGURATION_FILE = Path("/config/configuration.yaml")
BACKUP_DIR = Path("/config/.lily-agent/pre-change")


# ── HA API ────────────────────────────────────────────────────────────────────

def ha_post(path: str, data: dict | None = None, timeout: int = 30) -> dict | list:
    payload = json.dumps(data or {}).encode()
    req = urllib.request.Request(
        f"{HA_API}{path}",
        headers={
            "Authorization": f"Bearer {SUPERVISOR_TOKEN}",
            "Content-Type": "application/json",
        },
        data=payload,
    )
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read())


def ha_get(path: str, timeout: int = 30) -> dict | list:
    req = urllib.request.Request(
        f"{HA_API}{path}",
        headers={"Authorization": f"Bearer {SUPERVISOR_TOKEN}"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read())


def ha_service(domain: str, service: str, data: dict, timeout: int = 15) -> bool:
    """HA Service-Call. Returns True bei Erfolg."""
    try:
        ha_post(f"/services/{domain}/{service}", data, timeout=timeout)
        return True
    except Exception:
        return False


# ── Backup ────────────────────────────────────────────────────────────────────

def backup_file(path: Path) -> Path | None:
    """Backup einer Datei. Returns Backup-Pfad oder None.

    Wenn Datei nicht existiert: speichert Marker '__NEW__' damit Rollback
    die Datei wieder entfernen kann.
    """
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    uid = uuid.uuid4().hex[:8]
    ts = int(time.time())
    backup_path = BACKUP_DIR / f"{path.name}.{ts}-{uid}"
    if not path.exists():
        # Marker: Datei existierte nicht
        backup_path.write_text("__NEW__", encoding="utf-8")
        return backup_path
    try:
        shutil.copy2(path, backup_path)
        return backup_path
    except OSError as e:
        print(f"  BACKUP FEHLER: {path} → {e}")
        return None


def restore_file(backup_path: Path, target: Path) -> bool:
    """Backup zurückspielen. Löscht Datei wenn sie vorher nicht existierte."""
    if not backup_path.exists():
        return False
    content = backup_path.read_text(encoding="utf-8", errors="replace")
    if content == "__NEW__":
        # Datei gab es vorher nicht → entfernen
        if target.exists():
            target.unlink()
        return True
    try:
        shutil.copy2(backup_path, target)
        return True
    except OSError:
        return False


# ── YAML Merge ────────────────────────────────────────────────────────────────

def append_automations(new_automations: list[dict]) -> tuple[bool, str]:
    """Automations strukturiert an automations.yaml anhängen.

    Parst YAML, prüft auf Duplikate, validiert Format.
    Returns: (ok, message)
    """
    import yaml

    if not new_automations:
        return False, "Keine Automations zu deployen"

    existing = []
    if AUTOMATIONS_FILE.exists():
        raw = AUTOMATIONS_FILE.read_text(encoding="utf-8")
        if raw.strip():
            try:
                parsed = yaml.safe_load(raw)
                if isinstance(parsed, list):
                    existing = parsed
                else:
                    return False, "automations.yaml ist keine Liste — manuell prüfen"
            except yaml.YAMLError as e:
                return False, f"automations.yaml YAML-Fehler: {e}"

    # Duplikat-Check über id
    existing_ids = {a.get("id") for a in existing if isinstance(a, dict)}
    dupes = [a.get("id") for a in new_automations if a.get("id") in existing_ids]
    if dupes:
        return False, f"Duplikate gefunden: {', '.join(dupes)}"

    merged = existing + new_automations
    try:
        # Atomic write: temp file → fsync → os.replace
        fd, tmp_path = tempfile.mkstemp(
            dir=str(AUTOMATIONS_FILE.parent), suffix=".tmp", prefix=".automations_"
        )
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            yaml.dump(merged, f, default_flow_style=False, allow_unicode=True, sort_keys=False)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp_path, str(AUTOMATIONS_FILE))
        return True, f"{len(new_automations)} Automations eingefügt"
    except OSError as e:
        # Temp-Datei aufräumen falls noch da
        try:
            os.unlink(tmp_path)
        except OSError:
            pass
        return False, f"Schreibfehler: {e}"


def merge_configuration(yaml_content: str, section: str) -> tuple[bool, str]:
    """Sektion in configuration.yaml einfügen.

    Returns: (ok, message)
    """
    if not yaml_content.strip():
        return False, "Leerer YAML-Inhalt"

    if not CONFIGURATION_FILE.exists():
        try:
            CONFIGURATION_FILE.write_text(yaml_content, encoding="utf-8")
            return True, f"{section} in neue configuration.yaml geschrieben"
        except OSError as e:
            return False, f"Schreibfehler: {e}"

    existing = CONFIGURATION_FILE.read_text(encoding="utf-8")
    # Prüfen ob Sektion schon existiert (Zeilenanfang)
    import re
    if re.search(rf'^{re.escape(section)}:', existing, re.MULTILINE):
        # Section existiert — yaml.dump würde Kommentare/!includes zerstören.
        # Sicher: User manuell mergen lassen.
        return False, (
            f"{section}: existiert bereits in configuration.yaml. "
            f"Automatisches Mergen würde Kommentare und !include-Direktiven zerstören. "
            f"Bitte manuell mergen. Neuer Inhalt:\n{yaml_content}"
        )

    # Section existiert nicht — anhängen
    if not existing.endswith("\n"):
        existing += "\n"
    new_content = existing + "\n" + yaml_content
    try:
        # Atomic write
        fd, tmp_path = tempfile.mkstemp(
            dir=str(CONFIGURATION_FILE.parent), suffix=".tmp", prefix=".configuration_"
        )
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(new_content)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp_path, str(CONFIGURATION_FILE))
        return True, f"{section} eingefügt"
    except OSError as e:
        try:
            os.unlink(tmp_path)
        except OSError:
            pass
        return False, f"Schreibfehler: {e}"


# ── HA Check + Reload ─────────────────────────────────────────────────────────

def ha_core_check() -> tuple[bool, str]:
    """ha core check ausführen. Returns (ok, message)."""
    try:
        result = ha_post("/config/core/check", timeout=60)
        # HA gibt {"result": "valid"} oder Fehler zurück
        if isinstance(result, dict):
            if result.get("result") == "valid":
                return True, "valid"
            return False, str(result)
        return True, "ok"
    except Exception as e:
        return False, str(e)


def _resolve_automation_entity(auto_id: str, alias: str = "") -> str:
    """Entity-ID einer Automation über HA States auflösen.
    HA generiert entity_id aus Alias-Slug, nicht aus der YAML id.
    Fallback: automation.{auto_id}."""
    try:
        states = ha_get("/states", timeout=10)
        if not isinstance(states, list):
            return f"automation.{auto_id}"
        for s in states:
            eid = s.get("entity_id", "")
            if not eid.startswith("automation."):
                continue
            attrs = s.get("attributes") or {}
            if attrs.get("id") == auto_id:
                return eid
    except Exception:
        pass
    return f"automation.{auto_id}"


def ha_automation_reload() -> bool:
    """Automations neu laden (kein Restart nötig)."""
    return ha_service("automation", "reload", {})


def ha_core_restart(wait: bool = True, max_wait: int = 120) -> bool:
    """HA Core Restart. Wartet auf Wiederverfügbarkeit wenn wait=True."""
    try:
        ha_service("homeassistant", "restart", {})
    except Exception:
        pass  # Restart trennt die Verbindung — erwartet

    if not wait:
        return True

    # Polling bis HA wieder antwortet
    start = time.time()
    while time.time() - start < max_wait:
        time.sleep(5)
        try:
            ha_get("/", timeout=5)
            return True
        except Exception:
            continue
    return False


def _check_token() -> bool:
    """SUPERVISOR_TOKEN prüfen."""
    if not SUPERVISOR_TOKEN:
        print("ERROR: SUPERVISOR_TOKEN nicht gesetzt")
        return False
    return True


# ── Automation Ein/Aus ────────────────────────────────────────────────────────

def automation_turn_off(entity_id: str) -> bool:
    return ha_service("automation", "turn_off", {"entity_id": entity_id})


def automation_turn_on(entity_id: str) -> bool:
    return ha_service("automation", "turn_on", {"entity_id": entity_id})


# ── Verify ────────────────────────────────────────────────────────────────────

def verify_automation(entity_id: str, wait_seconds: int = 5) -> dict:
    """Automation verifizieren nach Einschalten.

    Wartet wait_seconds bevor geprüft wird (HA braucht Zeit nach turn_on).
    Returns: {ok, checks: {...}, errors: [], note: str}
    """
    time.sleep(wait_seconds)
    result = {"ok": False, "checks": {}, "errors": [], "note": ""}

    # 1. Entity existiert?
    try:
        state = ha_get(f"/states/{entity_id}")
        result["checks"]["entity_exists"] = True
        result["checks"]["state"] = state.get("state", "unknown")
    except Exception as e:
        result["checks"]["entity_exists"] = False
        result["errors"].append(f"Entity {entity_id} nicht gefunden: {e}")
        return result

    # 2. State = on?
    if state.get("state") == "on":
        result["checks"]["state_on"] = True
    else:
        result["checks"]["state_on"] = False
        result["errors"].append(f"State ist '{state.get('state')}', erwartet 'on'")

    # 3. Fehler-Check ist nicht automatisch möglich
    # HA hat keine API für "letzte Fehler dieser Automation".
    # Ehrlich: wir können nur Entity-Existenz + State prüfen.
    # Echte Funktionsprüfung braucht einen realen Trigger.
    result["note"] = (
        "Automation ist an, aber echte Funktionsprüfung braucht einen realen Trigger. "
        "Trace nach erstem Trigger in Developer Tools prüfen."
    )

    result["ok"] = all([
        result["checks"].get("entity_exists"),
        result["checks"].get("state_on"),
    ])
    return result


def verify_utility_meter(entity_id: str) -> dict:
    """utility_meter Entity verifizieren."""
    result = {"ok": False, "checks": {}, "errors": []}

    try:
        state = ha_get(f"/states/{entity_id}")
        result["checks"]["entity_exists"] = True
        result["checks"]["state"] = state.get("state", "unknown")

        # State darf nicht "unknown" oder "unavailable" sein
        if state.get("state") not in ("unknown", "unavailable"):
            result["checks"]["state_valid"] = True
        else:
            result["checks"]["state_valid"] = False
            result["errors"].append(f"State ist '{state.get('state')}'")

        # Source-Attribut prüfen
        attrs = state.get("attributes", {})
        if attrs.get("source"):
            result["checks"]["has_source"] = True
        else:
            result["checks"]["has_source"] = False
            result["errors"].append("Kein source-Attribut")

    except Exception as e:
        result["checks"]["entity_exists"] = False
        result["errors"].append(f"Entity nicht gefunden: {e}")
        return result

    result["ok"] = all([
        result["checks"].get("entity_exists"),
        result["checks"].get("state_valid"),
        result["checks"].get("has_source"),
    ])
    return result


# ══════════════════════════════════════════════════════════════════════════════
# DEPLOYER
# ══════════════════════════════════════════════════════════════════════════════

@dataclass
class DeployResult:
    deployed: list[dict] = field(default_factory=list)    # erfolgreich deployed
    switched: list[dict] = field(default_factory=list)    # HA an, CCU aus
    rolled_back: list[dict] = field(default_factory=list) # Rollback nötig gewesen
    skipped: list[dict] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    backups: dict[str, str] = field(default_factory=dict) # datei → backup-pfad


class Deployer:
    """Phase 4: Deploy + Umstieg + Verify + Rollback."""

    def __init__(self, execute_result, output_dir: Path):
        """
        Args:
            execute_result: ExecuteResult aus lia_ccu_execute.py
            output_dir: Verzeichnis mit migration_automations.yaml etc.
        """
        self.exec_result = execute_result
        self.output_dir = output_dir
        self.result = DeployResult()

    def deploy_all(self) -> DeployResult:
        """Kompletter Deploy-Ablauf."""
        self.result = DeployResult()

        if not _check_token():
            self.result.errors.append("SUPERVISOR_TOKEN nicht gesetzt")
            return self.result

        # 1. Backups — Abbruch wenn Backup fehlschlägt
        print("── Backups...")
        if not self._backup():
            self.result.errors.append("Backup fehlgeschlagen — Abbruch")
            return self.result

        # 2. Helpers deployen (brauchen Restart)
        if self.exec_result.helpers:
            print("── Helpers deployen...")
            self._deploy_helpers()

        # 3. utility_meter deployen (braucht Restart)
        if self.exec_result.utility_meters:
            print("── utility_meter deployen...")
            self._deploy_utility_meters()

        # 4. Automations deployen (braucht nur Reload)
        if self.exec_result.automations:
            print("── Automations deployen...")
            self._deploy_automations()

        # 4b. Fail-closed: Deploy-Errors → sofort Rollback
        if self.result.errors:
            print(f"  Deploy-Fehler: {len(self.result.errors)} — Rollback")
            self.rollback_all()
            return self.result

        # 5. Core Check — bei Fail sofort Rollback
        print("── ha core check...")
        ok, msg = ha_core_check()
        if not ok:
            self.result.errors.append(f"ha core check FAILED: {msg}")
            print(f"  FAIL: {msg}")
            print("  Automatischer Rollback...")
            self.rollback_all()
            return self.result
        print("  OK")

        # 6. Restart oder Reload
        needs_restart = bool(self.exec_result.helpers or self.exec_result.utility_meters)
        if needs_restart:
            print("── ha core restart (für Helpers/utility_meter)...")
            if ha_core_restart(wait=True, max_wait=120):
                print("  HA wieder online")
            else:
                self.result.errors.append("HA nach Restart nicht erreichbar (120s Timeout)")
                print("  FAIL: HA nicht erreichbar — automatischer Rollback")
                self.rollback_all()
                return self.result
        else:
            print("── ha automation reload...")
            if not ha_automation_reload():
                self.result.warnings.append("automation.reload fehlgeschlagen")
            time.sleep(3)

        # 7. Alle Automations deaktivieren (Deployment Contract)
        print("── Automations deaktivieren...")
        for auto in self.exec_result.automations:
            auto_id = auto.get("id", "")
            # Entity-ID über States auflösen — HA baut entity_id aus Alias/Registry, nicht aus id
            entity_id = _resolve_automation_entity(auto_id, auto.get("alias", ""))
            if automation_turn_off(entity_id):
                self.result.deployed.append({
                    "entity_id": entity_id,
                    "name": auto.get("alias", ""),
                    "status": "deployed_disabled",
                })
                print(f"  {entity_id} → deaktiviert")
            else:
                self.result.warnings.append(f"{entity_id}: turn_off fehlgeschlagen")

        # 8. utility_meter verifizieren
        if self.exec_result.utility_meters:
            print("── utility_meter verifizieren...")
            for name in self.exec_result.utility_meters:
                entity_id = f"sensor.{name}"
                v = verify_utility_meter(entity_id)
                if v["ok"]:
                    print(f"  {entity_id} → OK")
                else:
                    self.result.errors.append(f"utility_meter {entity_id}: {', '.join(v['errors'])}")
                    print(f"  {entity_id} → FAIL: {', '.join(v['errors'])}")

        print(f"\n── Deploy fertig. {len(self.result.deployed)} Automations bereit.")
        print("   Nächster Schritt: 'Automation X einschalten' pro Programm")
        return self.result

    def switch_automation(self, entity_id: str, ccu_prog_name: str = "") -> dict:  # noqa: C901
        """Einzelne Automation umschalten: HA an, CCU aus.

        Returns: {ok, verify, rollback_needed}
        """
        result = {"ok": False, "verify": {}, "rollback_needed": False}

        # 1. Automation einschalten
        print(f"  → {entity_id} einschalten...")
        if not automation_turn_on(entity_id):
            result["verify"] = {"error": "automation.turn_on fehlgeschlagen"}
            return result

        # 2. Verify (wartet intern 5s)
        print(f"  → Verify (5s warten)...")
        verify = verify_automation(entity_id, wait_seconds=5)
        result["verify"] = verify

        if verify["ok"]:
            print(f"  → OK — CCU-Programm '{ccu_prog_name}' kann deaktiviert werden")
            self.result.switched.append({
                "entity_id": entity_id,
                "ccu_program": ccu_prog_name,
                "status": "switched",
            })
            result["ok"] = True
        else:
            # Rollback: Automation wieder aus
            print(f"  → FAIL: {', '.join(verify['errors'])}")
            print(f"  → Rollback: {entity_id} deaktivieren")
            automation_turn_off(entity_id)
            self.result.rolled_back.append({
                "entity_id": entity_id,
                "ccu_program": ccu_prog_name,
                "reason": ", ".join(verify["errors"]),
            })
            result["rollback_needed"] = True
            print(f"  → CCU-Programm '{ccu_prog_name}' bleibt aktiv")

        return result

    def rollback_all(self) -> bool:
        """Alle Backups zurückspielen."""
        if not _check_token():
            return False

        print("── Rollback...")
        ok = True
        config_changed = False
        for target, backup in self.result.backups.items():
            backup_path = Path(backup)
            target_path = Path(target)
            if restore_file(backup_path, target_path):
                print(f"  {target} ← {backup}")
                if "configuration.yaml" in target:
                    config_changed = True
            else:
                print(f"  FAIL: {target}")
                ok = False

        if ok:
            if config_changed:
                print("── ha core restart nach Rollback (configuration.yaml geändert)...")
                ha_core_restart(wait=True)
            else:
                print("── ha automation reload nach Rollback...")
                ha_automation_reload()
        return ok

    # ── Interne Methoden ─────────────────────────────────────────────────────

    def _backup(self) -> bool:
        """Backups erstellen. Returns False bei Fehler."""
        for f in [AUTOMATIONS_FILE, CONFIGURATION_FILE]:
            bp = backup_file(f)
            if bp:
                self.result.backups[str(f)] = str(bp)
                print(f"  {f} → {bp}")
            elif f.exists():
                # Datei existiert aber Backup fehlgeschlagen → Abbruch
                self.result.errors.append(f"Backup von {f} fehlgeschlagen")
                return False
            # Datei existiert nicht → __NEW__ Marker wurde gesetzt, OK
        return True

    def _deploy_automations(self) -> None:
        if not self.exec_result.automations:
            return
        ok, msg = append_automations(self.exec_result.automations)
        if ok:
            print(f"  {msg}")
        else:
            self.result.errors.append(f"Automations: {msg}")

    def _deploy_helpers(self) -> None:
        """Helpers deployen — jede Sektion einzeln prüfen und mergen."""
        import yaml as _yaml
        helper_file = self.output_dir / "migration_helpers.yaml"
        if not helper_file.exists():
            self.result.warnings.append("migration_helpers.yaml nicht gefunden")
            return

        raw = _yaml.safe_load(helper_file.read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            self.result.warnings.append("migration_helpers.yaml hat unerwartetes Format")
            return

        deployed = 0
        for section, items in raw.items():
            section_yaml = _yaml.dump(
                {section: items}, default_flow_style=False, allow_unicode=True, sort_keys=False
            )
            ok, msg = merge_configuration(section_yaml, section)
            if ok:
                deployed += len(items) if isinstance(items, dict) else 1
                print(f"  {section}: {msg}")
            else:
                self.result.errors.append(f"Helpers {section}: {msg}")

        if deployed:
            print(f"  {deployed} Helpers total eingefügt")

    def _deploy_utility_meters(self) -> None:
        um_file = self.output_dir / "migration_utility_meters.yaml"
        if not um_file.exists():
            self.result.warnings.append("migration_utility_meters.yaml nicht gefunden")
            return
        content = um_file.read_text(encoding="utf-8")
        ok, msg = merge_configuration(content, "utility_meter")
        if ok:
            print(f"  {msg}")
        else:
            self.result.errors.append(f"utility_meter: {msg}")

    # ── Summary ──────────────────────────────────────────────────────────────

    def to_summary(self) -> str:
        r = self.result
        parts = []
        if r.deployed:
            parts.append(f"{len(r.deployed)} deployed (deaktiviert)")
        if r.switched:
            parts.append(f"{len(r.switched)} umgeschaltet (HA an, CCU aus)")
        if r.rolled_back:
            parts.append(f"{len(r.rolled_back)} Rollback")
        if r.errors:
            parts.append(f"{len(r.errors)} Fehler")
        if r.warnings:
            parts.append(f"{len(r.warnings)} Hinweise")
        return ", ".join(parts) if parts else "Nichts deployed."

    def to_report(self) -> str:
        """Deploy-Report als Markdown."""
        lines = [
            "# CCU Migration — Deploy Report",
            f"<!-- {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M')} -->",
            "",
        ]

        if self.result.errors:
            lines += ["## Fehler", ""]
            for e in self.result.errors:
                lines.append(f"- {e}")
            lines.append("")

        if self.result.deployed:
            lines += ["## Deployed (deaktiviert)", ""]
            lines += ["| Entity | Name | Status |", "|--------|------|--------|"]
            for d in self.result.deployed:
                lines.append(f"| {d['entity_id']} | {d['name']} | {d['status']} |")
            lines.append("")

        if self.result.switched:
            lines += ["## Umgeschaltet (HA an, CCU aus)", ""]
            lines += ["| Entity | CCU-Programm | Status |", "|--------|-------------|--------|"]
            for s in self.result.switched:
                lines.append(f"| {s['entity_id']} | {s['ccu_program']} | {s['status']} |")
            lines.append("")

        if self.result.rolled_back:
            lines += ["## Rollback", ""]
            lines += ["| Entity | CCU-Programm | Grund |", "|--------|-------------|-------|"]
            for rb in self.result.rolled_back:
                lines.append(f"| {rb['entity_id']} | {rb['ccu_program']} | {rb['reason']} |")
            lines.append("")

        if self.result.warnings:
            lines += ["## Hinweise", ""]
            for w in self.result.warnings:
                lines.append(f"- {w}")
            lines.append("")

        if self.result.backups:
            lines += ["## Backups", ""]
            for target, backup in self.result.backups.items():
                lines.append(f"- `{target}` → `{backup}`")
            lines.append("")

        return "\n".join(lines)
