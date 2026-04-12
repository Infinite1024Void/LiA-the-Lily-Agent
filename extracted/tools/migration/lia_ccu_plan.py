#!/usr/bin/env python3
"""
lia_ccu_plan.py
Phase 2: Migrationsplan generieren.

Nimmt Scan-Ergebnis (Report oder JSON), erzeugt:
  - Konkrete Reihenfolge der Migration
  - Pro Programm: was wird erstellt (Automation, Helper, utility_meter)
  - Abhängigkeiten (Sysvars vor Programmen, Helpers vor Automations)
  - Risiko-Bewertung
  - Batch-Gruppen für User-Bestätigung

Usage:
  plan = MigrationPlan(scan_result, matcher)
  plan.generate()
  plan.print_summary()
  plan.print_detail()

  # Oder standalone:
  python3 lia_ccu_plan.py /config/logs/lia-migration-2026-04-04_12-00.md
"""
from __future__ import annotations

import json
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

_script_dir = Path(__file__).parent
sys.path.insert(0, str(_script_dir))

# Keine Imports aus classify nötig — Sysvars kommen vorklassifiziert aus dem Scanner


# ── Datenstrukturen ──────────────────────────────────────────────────────────

@dataclass
class PlanItem:
    """Ein einzelner Migrationsschritt."""
    id: str                          # eindeutige ID im Plan
    source_type: str                 # "program" | "sysvar" | "counter"
    source_id: str                   # CCU-Programm-ID oder Sysvar-ID
    source_name: str                 # Name in der CCU
    action: str                      # "create_automation" | "create_helper" | "create_utility_meter" | "deactivate" | "skip"
    ha_type: str                     # "automation" | "input_boolean" | "input_number" | ... | "utility_meter"
    phase: int                       # 1 oder 2
    level: str                       # L0 | L1 | REVIEW | MANUAL
    risk: str                        # "low" | "medium" | "high"
    risk_reason: str = ""
    depends_on: list[str] = field(default_factory=list)  # IDs von PlanItems die vorher fertig sein müssen
    batch: str = ""                  # Batch-Gruppe für User-Bestätigung
    entity_ids: list[str] = field(default_factory=list)  # gematchte HA Entity-IDs
    notes: str = ""


@dataclass
class MigrationPlan:
    """Kompletter Migrationsplan."""

    def __init__(self, scan_result: dict, matcher=None):
        """
        Args:
            scan_result: Ein Element aus all_results des Scanners
                         {programs, sysvars, direct_links, entity_matching, ...}
            matcher: EntityMatcher Instanz (optional, für Entity-Auflösung)
        """
        self.scan = scan_result
        self.matcher = matcher
        self.items: list[PlanItem] = []
        self.warnings: list[str] = []
        self._counter = 0

    def _next_id(self, prefix: str) -> str:
        self._counter += 1
        return f"{prefix}-{self._counter:03d}"

    # ── Plan generieren ──────────────────────────────────────────────────────

    def generate(self) -> None:
        """Kompletten Plan aus Scan-Ergebnis generieren."""
        self.items.clear()
        self.warnings.clear()

        # 1. Sysvars die Helpers brauchen (müssen VOR Automations existieren)
        self._plan_sysvars()

        # 2. Programme Phase 1 (User-Programme)
        self._plan_programs_phase1()

        # 3. Zähler-Programme → utility_meter
        self._plan_programs_phase2()

        # 4. Bereits in HA → nur deaktivieren
        self._plan_already_in_ha()

        # 5. Obsolete → deaktivieren
        self._plan_obsolete()

        # 6. Reihenfolge + Batches zuweisen
        self._assign_order_and_batches()

    # ── Sysvars ──────────────────────────────────────────────────────────────

    def _plan_sysvars(self) -> None:
        """Beschreibbare Sysvars → HA Helpers."""
        for sv in self.scan.get("sysvars", []):
            if not sv.get("writable"):
                continue
            if sv.get("is_counter_sysvar"):
                continue  # Zähler-Sysvars werden in Phase 2 behandelt

            ha_type = sv.get("ha_type", "sensor")
            # Nur die echten Helper-Typen
            if not any(ha_type.startswith(t) for t in ["input_boolean", "input_number", "input_text", "input_select"]):
                continue

            base_type = ha_type.split()[0].split("[")[0]  # "input_select [a;b;c]" → "input_select"

            item = PlanItem(
                id=self._next_id("SV"),
                source_type="sysvar",
                source_id=str(sv.get("id", "")),
                source_name=sv.get("name", ""),
                action="create_helper",
                ha_type=base_type,
                phase=1,
                level="L0",
                risk="low",
                risk_reason="Helper erstellen ist reversibel",
                batch="helpers",
                notes=f"HAHM: {sv.get('hahm_status', '?')}",
            )

            if not sv.get("has_hahm"):
                item.risk = "medium"
                item.risk_reason = "HAHM-Marker fehlt — Helper erstellen, aber Write erst nach HAHM + Restart"
                self.warnings.append(f"Sysvar '{sv.get('name')}' braucht HAHM-Marker vor Write-Zugriff")

            self.items.append(item)

    # ── Phase 1 Programme ────────────────────────────────────────────────────

    def _plan_programs_phase1(self) -> None:
        """Migrierbare User-Programme → HA Automations."""
        for prog in self.scan.get("programs", []):
            if prog.get("category") != "MIGRATE" or prog.get("phase") != 1:
                continue

            level = prog.get("level", "L1")
            risk, risk_reason = self._assess_program_risk(prog)

            # Entity-IDs auflösen wenn Matcher vorhanden
            entity_ids = []
            if self.matcher:
                import re
                src = prog.get("script_src", "") or ""
                for m in re.finditer(r'\b([0-9A-Fa-f]{10,14})\b', src):
                    serial = m.group(1).upper()
                    result = self.matcher.match(serial)
                    if result:
                        for ent in result["entities"]:
                            if ent["entity_id"] not in entity_ids:
                                entity_ids.append(ent["entity_id"])

            # Abhängigkeiten: wenn Programm Sysvars referenziert, Helper muss vorher existieren
            depends = []
            src = prog.get("script_src", "") or ""
            for sv_item in self.items:
                if sv_item.source_type == "sysvar" and sv_item.source_name:
                    # Wortgrenzen-Match um False Positives zu vermeiden
                    # z.B. "Anwesenheit" soll nicht "Anwesen" matchen
                    if re.search(r'(?:^|["\s,;(])' + re.escape(sv_item.source_name) + r'(?:["\s,;)]|$)', src):
                        depends.append(sv_item.id)

            item = PlanItem(
                id=self._next_id("P1"),
                source_type="program",
                source_id=str(prog.get("id", "")),
                source_name=prog.get("name", ""),
                action="create_automation",
                ha_type="automation",
                phase=1,
                level=level,
                risk=risk,
                risk_reason=risk_reason,
                depends_on=depends,
                batch=f"phase1_{level.lower()}_{risk}",
                entity_ids=entity_ids,
            )
            self.items.append(item)

    # ── Phase 2 Zähler ───────────────────────────────────────────────────────

    def _plan_programs_phase2(self) -> None:
        """Zähler-Programme → utility_meter für User-Komfort.

        Sensoren existieren bereits in HA. utility_meter erstellt sichtbare
        Tages-/Monats-Entities für Dashboards und Automationen.
        """
        for prog in self.scan.get("programs", []):
            if prog.get("category") != "MIGRATE" or prog.get("phase") != 2:
                continue

            name_lower = (prog.get("name") or "").lower()
            if "energy" in name_lower:
                meter_type = "energy"
            elif "rain" in name_lower:
                meter_type = "rain"
            elif "sunshine" in name_lower:
                meter_type = "sunshine"
            else:
                meter_type = "unknown"

            self.items.append(PlanItem(
                id=self._next_id("P2"),
                source_type="counter",
                source_id=str(prog.get("id", "")),
                source_name=prog.get("name", ""),
                action="create_utility_meter",
                ha_type="utility_meter",
                phase=2,
                level="L1",
                risk="medium",
                risk_reason="utility_meter braucht ha core restart + Mitternacht-Reset verifizieren",
                batch=f"phase2_{meter_type}",
                notes=f"Typ: {meter_type}, daily + monthly. Sensor existiert — utility_meter für User-Komfort.",
            ))

        # Zähler-Sysvars für Cleanup markieren
        counter_svs = [sv for sv in self.scan.get("sysvars", []) if sv.get("is_counter_sysvar")]
        if counter_svs:
            self.warnings.append(
                f"{len(counter_svs)} Zähler-Sysvars können nach Phase 2 + 7 Tagen gelöscht werden"
            )

    # ── Already in HA ────────────────────────────────────────────────────────

    def _plan_already_in_ha(self) -> None:
        """Programme die HA schon abdeckt → nur CCU deaktivieren."""
        for prog in self.scan.get("programs", []):
            if prog.get("category") != "ALREADY_IN_HA":
                continue

            self.items.append(PlanItem(
                id=self._next_id("DA"),
                source_type="program",
                source_id=str(prog.get("id", "")),
                source_name=prog.get("name", ""),
                action="deactivate",
                ha_type="none",
                phase=1,
                level="L0",
                risk="low",
                risk_reason="HA hat bereits equivalente Automation",
                batch="deactivate_existing",
            ))

    # ── Obsolete ─────────────────────────────────────────────────────────────

    def _plan_obsolete(self) -> None:
        """Obsolete Programme → deaktivieren."""
        for prog in self.scan.get("programs", []):
            if prog.get("category") != "OBSOLET":
                continue

            self.items.append(PlanItem(
                id=self._next_id("OB"),
                source_type="program",
                source_id=str(prog.get("id", "")),
                source_name=prog.get("name", ""),
                action="deactivate",
                ha_type="none",
                phase=0,
                level="L0",
                risk="low",
                risk_reason="Nie ausgeführt / Altlast",
                batch="deactivate_obsolete",
            ))

    # ── Risiko-Bewertung ─────────────────────────────────────────────────────

    @staticmethod
    def _assess_program_risk(prog: dict) -> tuple[str, str]:
        """Risiko eines Programms bewerten."""
        level = prog.get("level", "")
        name_lower = (prog.get("name") or "").lower()
        script = prog.get("script_src", "") or ""

        # Leere Programme → review
        if not script.strip():
            return "medium", "Kein Script-Inhalt — prüfen ob Programm-Logik in Rules steckt"

        # Hohe Risiken
        if any(k in name_lower for k in ["heizung", "heating", "alarm", "sicherheit", "security"]):
            return "high", "Sicherheits-/Heizungsrelevant — einzeln testen"
        if any(k in script for k in ["system.Exec", "HM_EXEC", "CUxD"]):
            return "high", "Externe Kommandos — kann Seiteneffekte haben"

        # Mittlere Risiken
        if level in ("MANUAL", "REVIEW"):
            return "medium", "Komplexes Script — manuelle Prüfung nötig"
        if level == "L1":
            return "medium", "Mehrere Aktionen — sorgfältig testen"
        if any(k in name_lower for k in ["nacht", "night", "timer", "verzöger"]):
            return "medium", "Zeitabhängig — 24h+ Beobachtung nötig"

        # Niedriges Risiko (nur L0)
        return "low", "Einfache Logik, reversibel"

    # ── Reihenfolge + Batches ────────────────────────────────────────────────

    def _assign_order_and_batches(self) -> None:
        """Sortierung: Abhängigkeiten respektieren, einfachstes zuerst."""
        # Sortier-Score: Phase → Risiko → Level
        risk_order = {"low": 0, "medium": 1, "high": 2}
        level_order = {"L0": 0, "L1": 1, "REVIEW": 2, "MANUAL": 3}

        self.items.sort(key=lambda x: (
            x.phase,
            0 if x.action == "deactivate" else 1,  # Deaktivierungen zuerst
            0 if x.action == "create_helper" else 1,  # Helpers vor Automations
            risk_order.get(x.risk, 9),
            level_order.get(x.level, 9),
        ))

    # ── Output ───────────────────────────────────────────────────────────────

    def summary(self) -> dict:
        """Plan-Zusammenfassung als Dict."""
        by_action: dict[str, int] = {}
        by_phase: dict[int, int] = {}
        by_risk: dict[str, int] = {}
        by_batch: dict[str, int] = {}

        for item in self.items:
            by_action[item.action] = by_action.get(item.action, 0) + 1
            by_phase[item.phase] = by_phase.get(item.phase, 0) + 1
            by_risk[item.risk] = by_risk.get(item.risk, 0) + 1
            if item.batch:
                by_batch[item.batch] = by_batch.get(item.batch, 0) + 1

        return {
            "total_items": len(self.items),
            "by_action": by_action,
            "by_phase": dict(sorted(by_phase.items())),
            "by_risk": by_risk,
            "by_batch": by_batch,
            "warnings": self.warnings,
        }

    def to_markdown(self) -> str:
        """Kompletten Plan als Markdown ausgeben."""
        lines = []
        s = self.summary()

        lines += [
            "# CCU → HA Migrationsplan",
            f"<!-- Generiert aus Scan: {self.scan.get('title', '?')} -->",
            "",
            "## Zusammenfassung",
            "",
            f"**{s['total_items']} Schritte** in {len(s['by_phase'])} Phasen:",
            "",
        ]

        # Aktionen
        action_labels = {
            "create_automation": "Automationen erstellen",
            "create_helper": "Helpers erstellen",
            "create_utility_meter": "utility_meter erstellen",
            "deactivate": "CCU-Programme deaktivieren",
        }
        for action, count in s["by_action"].items():
            label = action_labels.get(action, action)
            lines.append(f"- **{count}** {label}")
        lines.append("")

        # Risiko
        lines += ["### Risiko-Verteilung", ""]
        risk_icons = {"low": "🟢", "medium": "🟡", "high": "🔴"}
        for risk, count in s["by_risk"].items():
            icon = risk_icons.get(risk, "⬜")
            lines.append(f"- {icon} {risk}: {count}")
        lines.append("")

        # Warnings
        if s["warnings"]:
            lines += ["### Hinweise", ""]
            for w in s["warnings"]:
                lines.append(f"- ⚠️ {w}")
            lines.append("")

        # Batches für User-Bestätigung
        lines += [
            "---",
            "",
            "## Batch-Bestätigung",
            "",
            "Statt jede Automation einzeln: bestätige pro Gruppe.",
            "",
        ]
        batches = self._group_by_batch()
        for batch_name, batch_items in batches.items():
            batch_labels = {
                "deactivate_obsolete": "🗑️ Obsolete Programme deaktivieren",
                "deactivate_existing": "✅ Bereits in HA — CCU deaktivieren",
                "helpers": "📦 Helpers erstellen",
                "phase1_l0_low": "🟢 Phase 1: Einfache Programme (sicher)",
                "phase1_l0_medium": "🟡 Phase 1: Einfache Programme (prüfen)",
                "phase1_l0_high": "🔴 Phase 1: Einfache Programme (kritisch)",
                "phase1_l1_low": "🟢 Phase 1: Mehrere Aktionen (sicher)",
                "phase1_l1_medium": "🟡 Phase 1: Mehrere Aktionen (prüfen)",
                "phase1_l1_high": "🔴 Phase 1: Mehrere Aktionen (kritisch)",
                "phase1_review_medium": "🟠 Phase 1: Review nötig",
                "phase1_review_high": "🔴 Phase 1: Review nötig (kritisch)",
                "phase1_manual_medium": "🟠 Phase 1: Manuell portieren",
                "phase1_manual_high": "🔴 Phase 1: Manuell portieren (kritisch)",
                "phase2_energy": "⚡ Energie-Zähler → utility_meter",
                "phase2_rain": "🌧️ Regen-Zähler → utility_meter",
                "phase2_sunshine": "☀️ Sonnenschein → utility_meter",
                "phase2_unknown": "📊 Sonstige Zähler → utility_meter",
            }
            label = batch_labels.get(batch_name, batch_name)
            risks = set(i.risk for i in batch_items)
            highest_risk = "high" if "high" in risks else "medium" if "medium" in risks else "low"
            risk_icon = risk_icons.get(highest_risk, "")

            lines += [
                f"### {label} ({len(batch_items)} Schritte) {risk_icon}",
                "",
                "| # | CCU-ID | Name | Aktion | Risiko |",
                "|---|--------|------|--------|--------|",
            ]
            for item in batch_items:
                lines.append(
                    f"| {item.id} | {item.source_id} | {item.source_name} | {item.action} | {item.risk} |"
                )
            lines += ["", f'→ **"Batch {batch_name} ausführen"** oder einzeln bestätigen', ""]

        # Detail-Plan
        lines += [
            "---",
            "",
            "## Detail-Plan (Reihenfolge)",
            "",
            "| # | Phase | Aktion | CCU-Name | HA-Typ | Level | Risiko | Abhängig von | Entities |",
            "|---|-------|--------|----------|--------|-------|--------|-------------|----------|",
        ]
        # Lookup für Abhängigkeits-Namen
        id_to_name = {i.id: i.source_name for i in self.items}
        action_labels = {
            "create_automation": "Automation erstellen",
            "create_helper": "Helper erstellen",
            "create_utility_meter": "Zähler erstellen",
            "deactivate": "Deaktivieren",
        }
        risk_labels = {"low": "🟢 Sicher", "medium": "🟡 Prüfen", "high": "🔴 Kritisch"}

        for item in self.items:
            deps_names = ", ".join(id_to_name.get(d, d) for d in item.depends_on) if item.depends_on else "—"
            entities = ", ".join(item.entity_ids[:3]) if item.entity_ids else "—"
            if len(item.entity_ids) > 3:
                entities += f" (+{len(item.entity_ids) - 3})"
            name = item.source_name.replace("|", "\\|")
            action_label = action_labels.get(item.action, item.action)
            risk_label = risk_labels.get(item.risk, item.risk)
            lines.append(
                f"| {item.id} | {item.phase} | {action_label} | {name} | "
                f"{item.ha_type} | {item.level} | {risk_label} | {deps_names} | {entities} |"
            )
        lines.append("")

        # Risiko-Details für high-risk Items
        high_risk = [i for i in self.items if i.risk == "high"]
        if high_risk:
            lines += [
                "---",
                "",
                "## 🔴 High-Risk Items — einzeln testen",
                "",
            ]
            for item in high_risk:
                lines += [
                    f"### [{item.id}] {item.source_name}",
                    f"- **Grund:** {item.risk_reason}",
                    f"- **Empfehlung:** Einzeln deployen, 48h beobachten, dann nächstes",
                    "",
                ]

        # Nächste Schritte
        lines += [
            "---",
            "",
            "## Nächste Schritte",
            "",
            'Sag einfach:',
            "",
        ]

        if any(i.batch == "deactivate_obsolete" for i in self.items):
            lines.append('- **"Obsolete deaktivieren"** — Batch deactivate_obsolete')
        if any(i.batch == "deactivate_existing" for i in self.items):
            lines.append('- **"Bereits migrierte deaktivieren"** — Batch deactivate_existing')
        if any(i.batch == "helpers" for i in self.items):
            lines.append('- **"Helpers erstellen"** — Batch helpers')
        lines += [
            '- **"Phase 1 starten"** — alle L0+L1 Automationen erstellen (deaktiviert)',
            '- **"Phase 2 starten"** — utility_meter für Tages-/Monats-Entities',
            '- **"Alles"** — kompletter Plan in Reihenfolge',
            '- **"Zeig mir Programm <ID>"** — einzelnes Programm erklären',
            "",
        ]

        return "\n".join(lines)

    def _group_by_batch(self) -> dict[str, list[PlanItem]]:
        """Items nach Batch gruppieren, Reihenfolge beibehalten."""
        batches: dict[str, list[PlanItem]] = {}
        for item in self.items:
            key = item.batch or "ungrouped"
            if key not in batches:
                batches[key] = []
            batches[key].append(item)
        return batches

    def to_json(self) -> str:
        """Plan als JSON (für programmatischen Zugriff)."""
        items_dicts = []
        for item in self.items:
            items_dicts.append({
                "id": item.id,
                "source_type": item.source_type,
                "source_id": item.source_id,
                "source_name": item.source_name,
                "action": item.action,
                "ha_type": item.ha_type,
                "phase": item.phase,
                "level": item.level,
                "risk": item.risk,
                "risk_reason": item.risk_reason,
                "depends_on": item.depends_on,
                "batch": item.batch,
                "entity_ids": item.entity_ids,
                "notes": item.notes,
            })
        return json.dumps({
            "summary": self.summary(),
            "items": items_dicts,
        }, indent=2, ensure_ascii=False)


# ── Standalone ───────────────────────────────────────────────────────────────

def main() -> None:
    """Standalone: Plan aus Scan-Result JSON generieren."""
    if len(sys.argv) < 2:
        print("Usage: python3 lia_ccu_plan.py <scan_result.json>")
        print("  Input: JSON mit {programs, sysvars, ...} (eine Anlage)")
        sys.exit(1)

    input_path = Path(sys.argv[1])
    if not input_path.exists():
        print(f"Datei nicht gefunden: {input_path}")
        sys.exit(1)

    scan_result = json.loads(input_path.read_text(encoding="utf-8"))

    # Wenn es ein vollständiger Report ist (mehrere Anlagen), erste nehmen
    if isinstance(scan_result, list):
        scan_result = scan_result[0]

    plan = MigrationPlan(scan_result)
    plan.generate()

    if "--json" in sys.argv:
        print(plan.to_json())
    else:
        print(plan.to_markdown())


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        print(f"Fehler: {e}", file=sys.stderr)
        import traceback
        traceback.print_exc(file=sys.stderr)
        sys.exit(1)
