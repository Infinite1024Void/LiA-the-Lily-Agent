# lia health — System-Diagnose

> **Hinweis:** Du tippst diese Befehle nicht selbst ein. Schreib Claude einfach was du willst — Claude nutzt diese Werkzeuge automatisch im Hintergrund. Diese Seite dokumentiert die technische Referenz.


`lia health` ist der zentrale Einstiegspunkt fuer System-Diagnose. Drei Modi fuer unterschiedliche Tiefe.

---

## lia health (Quick)

Schnelltest in 2 Sekunden: Sind die kritischen Dateien da? Stimmen die Versionen?

```
lia health
```

Prueft: lily-agent Binary, CLAUDE.md, settings.json, HA Core Config, Version-Konsistenz, Snapshot-Alter.

## lia health --diff

Vergleicht den gespeicherten System-Snapshot gegen den aktuellen Live-Zustand.

```
lia health --diff
```

Erkennt: neue/entfernte Entities, geaenderte Integrations, Area-Aenderungen, Addon-Aenderungen.

## lia health --deep

Erweiterter Check: Quick-Check plus vier weitere Pruefungen.

```
lia health --deep
```

| Phase | Was | Tool |
|-------|-----|------|
| 1 | Basis-Health (Quick) | intern |
| 2 | Automation Audit Summary | `lia audit --json` |
| 3 | Energy Dashboard | `lia energy-check --json` |
| 4 | Dashboard Integritaet | `lia dashboard check --json` |
| 5 | Update-Risiken | `lia update-check` |

---

## Wann welchen Modus

| Situation | Command |
|-----------|---------|
| Schnell-Check am Session-Start | `lia health` |
| Nach HA-Update oder Hardware-Aenderung | `lia health --diff` |
| Gruendlicher System-Check | `lia health --deep` |

---

*lily-agent · smarthomelily · GPL v3*
