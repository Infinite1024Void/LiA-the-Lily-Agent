#!/usr/bin/env python3
"""
lia_ccu_cleanup.py
Phase 5: Cleanup — nach erfolgreicher Migration aufräumen.

Erst ausführen wenn:
  - Alle Automations seit 4+ Wochen stabil laufen
  - Alle CCU-Programme seit 4+ Wochen deaktiviert sind
  - utility_meter Mitternacht-Resets verifiziert

Aktionen:
  - Deaktivierte CCU-Programme als löschbar markieren
  - Obsolete Sysvars identifizieren (Zähler, Migrations-Reste)
  - Reports archivieren
  - Status-Report generieren
"""
from __future__ import annotations

import json
import os
import shutil
import sys
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

SUPERVISOR_TOKEN = os.environ.get("SUPERVISOR_TOKEN", "")
HA_API = "http://supervisor/core/api"
LOG_DIR = Path("/config/logs")
ARCHIVE_DIR = Path("/config/logs/archive")


def ha_get(path: str, timeout: int = 30) -> dict | list:
    import urllib.request
    req = urllib.request.Request(
        f"{HA_API}{path}",
        headers={"Authorization": f"Bearer {SUPERVISOR_TOKEN}"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read())


@dataclass
class CleanupReport:
    """Ergebnis der Cleanup-Analyse."""
    ccu_programs_to_delete: list[dict] = field(default_factory=list)
    sysvars_to_delete: list[dict] = field(default_factory=list)
    reports_archived: list[str] = field(default_factory=list)
    automations_status: list[dict] = field(default_factory=list)
    utility_meters_status: list[dict] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


class CleanupAnalyzer:
    """Analysiert den Stand nach Migration und empfiehlt Cleanup-Aktionen."""

    def __init__(self, scan_result: dict | None = None, deploy_report: dict | None = None):
        self.scan = scan_result or {}
        self.deploy = deploy_report or {}
        self.report = CleanupReport()

    def analyze(self) -> CleanupReport:
        """Vollständige Cleanup-Analyse."""
        self.report = CleanupReport()

        self._check_automations()
        self._check_utility_meters()
        self._identify_deletable_programs()
        self._identify_deletable_sysvars()
        self._archive_reports()

        return self.report

    def _check_automations(self) -> None:
        """Prüfe ob migrierte Automations stabil laufen."""
        if not SUPERVISOR_TOKEN:
            self.report.warnings.append("SUPERVISOR_TOKEN nicht gesetzt — kann Automations nicht prüfen")
            return

        try:
            states = ha_get("/states")
        except Exception as e:
            self.report.warnings.append(f"HA API nicht erreichbar: {e}")
            return

        if not isinstance(states, list):
            self.report.warnings.append("HA API: unerwartetes Format (kein Array)")
            return

        for s in states:
            eid = s.get("entity_id", "")
            if not eid.startswith("automation.ccu_migration_"):
                continue

            attrs = s.get("attributes", {})
            status = {
                "entity_id": eid,
                "state": s.get("state", "unknown"),
                "friendly_name": attrs.get("friendly_name", ""),
                "last_triggered": attrs.get("last_triggered", "never"),
            }

            if s.get("state") == "on":
                status["ok"] = True
            else:
                status["ok"] = False
                self.report.warnings.append(f"{eid} ist nicht aktiv (state: {s.get('state')})")

            self.report.automations_status.append(status)

    def _check_utility_meters(self) -> None:
        """Prüfe ob utility_meter Entities funktionieren."""
        if not SUPERVISOR_TOKEN:
            return

        try:
            states = ha_get("/states")
        except Exception as exc:
            self.report.warnings.append(f"HA API nicht erreichbar für utility_meter Check: {exc}")
            return

        if not isinstance(states, list):
            self.report.warnings.append("HA API: unerwartetes Format für utility_meter Check (kein Array)")
            return

        for s in states:
            eid = s.get("entity_id", "")
            attrs = s.get("attributes", {})

            # utility_meter erkennen: hat source-Attribut
            if not (eid.startswith("sensor.") and attrs.get("source")):
                continue

            status = {
                "entity_id": eid,
                "state": s.get("state", "unknown"),
                "source": attrs.get("source", ""),
                "last_reset": attrs.get("last_reset", ""),
            }

            if s.get("state") not in ("unknown", "unavailable"):
                status["ok"] = True
            else:
                status["ok"] = False
                self.report.warnings.append(f"{eid} hat ungültigen State: {s.get('state')}")

            self.report.utility_meters_status.append(status)

    def _identify_deletable_programs(self) -> None:
        """CCU-Programme die gelöscht werden können."""
        for prog in self.scan.get("programs", []):
            # Nur deaktivierte Programme die migriert wurden
            category = prog.get("category", "")
            active = prog.get("active", True)

            if not active and category in ("MIGRATE", "ALREADY_IN_HA", "OBSOLET", "COUNTER_OBSOLETE"):
                self.report.ccu_programs_to_delete.append({
                    "id": prog.get("id"),
                    "name": prog.get("name", ""),
                    "category": category,
                    "reason": f"Deaktiviert, Kategorie: {category}",
                })

    def _identify_deletable_sysvars(self) -> None:
        """Sysvars die nach Migration gelöscht werden können."""
        for sv in self.scan.get("sysvars", []):
            if sv.get("is_counter_sysvar"):
                self.report.sysvars_to_delete.append({
                    "id": sv.get("id"),
                    "name": sv.get("name", ""),
                    "reason": "Zähler-Sysvar — utility_meter ersetzt die Funktion",
                })

    def _archive_reports(self) -> None:
        """Migrations-Reports archivieren."""
        if not LOG_DIR.exists():
            return

        ARCHIVE_DIR.mkdir(parents=True, exist_ok=True)

        for report_file in LOG_DIR.glob("lia-migration-*.md"):
            target = ARCHIVE_DIR / report_file.name
            if not target.exists():
                try:
                    shutil.move(str(report_file), str(target))
                    self.report.reports_archived.append(str(target))
                except OSError:
                    self.report.warnings.append(f"Archivierung fehlgeschlagen: {report_file}")

        for plan_file in LOG_DIR.glob("lia-migration-plan-*"):
            target = ARCHIVE_DIR / plan_file.name
            if not target.exists():
                try:
                    shutil.move(str(plan_file), str(target))
                    self.report.reports_archived.append(str(target))
                except OSError:
                    pass

    def to_markdown(self) -> str:
        """Cleanup-Report als Markdown."""
        r = self.report
        lines = [
            "# CCU Migration — Cleanup Report",
            f"<!-- {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M')} -->",
            "",
        ]

        # Automations Status
        if r.automations_status:
            active = [a for a in r.automations_status if a.get("ok")]
            inactive = [a for a in r.automations_status if not a.get("ok")]
            lines += [
                f"## Migrierte Automations: {len(active)}/{len(r.automations_status)} aktiv",
                "",
                "| Entity | Status | Letzter Trigger |",
                "|--------|--------|-----------------|",
            ]
            for a in r.automations_status:
                icon = "on" if a.get("ok") else "OFF"
                lines.append(f"| {a['entity_id']} | {icon} | {a['last_triggered']} |")
            lines.append("")

        # utility_meter Status
        if r.utility_meters_status:
            ok = [u for u in r.utility_meters_status if u.get("ok")]
            lines += [
                f"## utility_meter: {len(ok)}/{len(r.utility_meters_status)} OK",
                "",
            ]

        # Löschbare Programme
        if r.ccu_programs_to_delete:
            lines += [
                f"## CCU-Programme zum Löschen ({len(r.ccu_programs_to_delete)})",
                "",
                "Diese Programme sind deaktiviert und migriert. Nach 4 Wochen Stabilität löschen.",
                "",
                "| ID | Name | Kategorie |",
                "|----|------|-----------|",
            ]
            for p in r.ccu_programs_to_delete:
                lines.append(f"| {p['id']} | {p['name']} | {p['category']} |")
            lines.append("")

        # Löschbare Sysvars
        if r.sysvars_to_delete:
            lines += [
                f"## Sysvars zum Löschen ({len(r.sysvars_to_delete)})",
                "",
                "| ID | Name | Grund |",
                "|----|------|-------|",
            ]
            for sv in r.sysvars_to_delete:
                lines.append(f"| {sv['id']} | {sv['name']} | {sv['reason']} |")
            lines.append("")

        # Archivierte Reports
        if r.reports_archived:
            lines += [
                f"## Archivierte Reports ({len(r.reports_archived)})",
                "",
            ]
            for rp in r.reports_archived:
                lines.append(f"- {rp}")
            lines.append("")

        # Warnings
        if r.warnings:
            lines += ["## Hinweise", ""]
            for w in r.warnings:
                lines.append(f"- {w}")
            lines.append("")

        # Empfehlung
        all_ok = (
            all(a.get("ok") for a in r.automations_status) if r.automations_status else True
        ) and not r.warnings

        if all_ok:
            lines += [
                "---",
                "",
                "## Empfehlung: CLEANUP BEREIT",
                "",
                "Alle Automations aktiv, keine Warnings.",
                "CCU-Programme und Sysvars können gelöscht werden.",
            ]
        else:
            lines += [
                "---",
                "",
                "## Empfehlung: NOCH NICHT BEREIT",
                "",
                "Es gibt Warnings oder inaktive Automations.",
                "Erst die Probleme beheben, dann Cleanup.",
            ]

        return "\n".join(lines)
