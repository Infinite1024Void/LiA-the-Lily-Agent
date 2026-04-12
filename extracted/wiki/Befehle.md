# Befehle — Technische Referenz

> **Hinweis:** Du tippst diese Befehle nicht selbst ein. Schreib Claude einfach was du willst — Claude nutzt diese Werkzeuge automatisch im Hintergrund. Diese Seite ist die vollstaendige Befehlsreferenz.

## Alle Befehle

### System & Diagnose

| Befehl | Aufgabe | Details |
|---|---|---|
| `lia health` | System-Gesundheitscheck | [lia-health](lia-health) |
| `lia diagnose` | Erweiterte Diagnose | [lia-tools-misc](lia-tools-misc) |
| `lia inventory` | Entity-Inventar erstellen | [lia-tools-misc](lia-tools-misc) |
| `lia dashboard` | Dashboard-Verwaltung | [lia-dashboard](lia-dashboard) |
| `lia battery` | Batterie-Status aller Geraete | [lia-battery](lia-battery) |
| `lia update-check` | Auf Updates pruefen | [lia-update-check](lia-update-check) |
| `lia update` | LIA aktualisieren | [lia-update-check](lia-update-check) |

### Analyse & Review

| Befehl | Aufgabe | Details |
|---|---|---|
| `lia scan` | System scannen | [lia-tools-misc](lia-tools-misc) |
| `lia audit` | System-Audit | [lia-review-audit](lia-review-audit) |
| `lia review` | Code/Config Review | [lia-review-audit](lia-review-audit) |
| `lia validate` | Konfiguration validieren | [lia-tools-misc](lia-tools-misc) |
| `lia can-edit` | Schreibbarkeit pruefen | [lia-can-edit](lia-can-edit) |
| `lia refcheck` | Referenz-Check | [lia-tools-misc](lia-tools-misc) |
| `lia impact` | Auswirkungsanalyse | [lia-tools-misc](lia-tools-misc) |

### Wissen & Lernen

| Befehl | Aufgabe | Details |
|---|---|---|
| `lia kennen` | System kennenlernen | [lia-kennen](lia-kennen) |
| `lia learn` | Aus Analyse lernen | [lia-tools-misc](lia-tools-misc) |
| `lia query` | HA-API abfragen | [lia-tools-misc](lia-tools-misc) |
| `lia memory learn` | Erkenntnis sichern | [lia-memory](lia-memory) |
| `lia memory search` | Wissen durchsuchen | [lia-memory](lia-memory) |
| `lia memory export` | Wissen exportieren | [lia-memory](lia-memory) |
| `lia memory import` | Wissen importieren | [lia-memory](lia-memory) |
| `lia memory status` | Speicher-Status | [lia-memory](lia-memory) |
| `lia memory delete` | Eintrag loeschen | [lia-memory](lia-memory) |
| `lia sensor-lookup` | Sensor-Suche | [lia-tools-misc](lia-tools-misc) |

### FSM (Automationen)

| Befehl | Aufgabe | Details |
|---|---|---|
| `lia fsm status` | FSM-Ueberblick | [lia-fsm](lia-fsm) |
| `lia fsm gather` | Raum-Daten sammeln | [lia-fsm](lia-fsm) |
| `lia fsm list` | Aktive FSMs anzeigen | [lia-fsm](lia-fsm) |
| `lia fsm scan` | Anti-Pattern-Scan | [lia-fsm](lia-fsm) |
| `lia fsm classify` | Level bestimmen | [lia-fsm](lia-fsm) |
| `lia fsm validate` | YAML validieren | [lia-fsm](lia-fsm) |
| `lia fsm scaffold` | FSM aus Template | [lia-fsm](lia-fsm) |
| `lia fsm smoke-test` | API-Test | [lia-fsm](lia-fsm) |
| `lia fsm review` | 6-Phasen-Analyse | [lia-fsm](lia-fsm) |
| `lia fsm kb` | Wissensdatenbank | [lia-fsm](lia-fsm) |
| `lia fsm kb status` | KB-Status anzeigen | [lia-fsm](lia-fsm) |
| `lia fsm kb check` | KB gegen System pruefen | [lia-fsm](lia-fsm) |
| `lia fsm kb diff` | KB-Aenderungen anzeigen | [lia-fsm](lia-fsm) |
| `lia fsm audit` | Portfolio-Audit | [lia-fsm](lia-fsm) |
| `lia fsm area-model` | Area-Modell | [lia-fsm](lia-fsm) |

### HmIP (HomeMatic IP)

| Befehl | Aufgabe | Details |
|---|---|---|
| `lia hmip doctor` | Integration pruefen | [lia-hmip](lia-hmip) |
| `lia hmip buttons` | Taster-Onboarding | [lia-hmip](lia-hmip) |
| `lia hmip rf-health` | Funk-Gesundheit | [lia-hmip](lia-hmip) |
| `lia hmip heating` | Heizungs-Hinweise | [lia-hmip](lia-hmip) |
| `lia hmip card` | Schedule-Card | [lia-hmip](lia-hmip) |

### Heizung

| Befehl | Aufgabe | Details |
|---|---|---|
| `lia heating card setup` | Card-Setup komplett | [lia-heating](lia-heating) |
| `lia heating card update` | Card aktualisieren | [lia-heating](lia-heating) |
| `lia heating card scan` | Heizgruppen scannen | [lia-heating](lia-heating) |
| `lia heating control` | *(geplant, noch nicht implementiert)* | — |

### CCU-Migration

| Befehl | Aufgabe | Details |
|---|---|---|
| `lia ccu setup` | Integration einrichten | [lia-ccu](lia-ccu) |
| `lia ccu teardown` | Integration entfernen | [lia-ccu](lia-ccu) |
| `lia ccu scan` | Programme analysieren | [lia-ccu](lia-ccu) |
| `lia ccu preflight` | Voraussetzungen pruefen | [lia-ccu](lia-ccu) |
| `lia ccu migrate` | Gefuehrte Migration | [lia-ccu](lia-ccu) |
| `lia ccu latest` | Letzter Report | [lia-ccu](lia-ccu) |
| `lia ccu program` | Programm dekomponieren | [lia-ccu](lia-ccu) |
| `lia ccu orphans` | Verwaiste Programme | [lia-ccu](lia-ccu) |

### Cleanup

| Befehl | Aufgabe | Details |
|---|---|---|
| `lia cleanup scan` | Kandidaten finden | [lia-cleanup](lia-cleanup) |
| `lia cleanup all` | Alle Checks | [lia-cleanup](lia-cleanup) |
| `lia cleanup apply` | Bereinigen | [lia-cleanup](lia-cleanup) |
| `lia cleanup trash` | Papierkorb | [lia-cleanup](lia-cleanup) |
| `lia cleanup gather` | Daten sammeln | [lia-cleanup](lia-cleanup) |
| `lia cleanup registry` | Registry bereinigen | [lia-cleanup](lia-cleanup) |
| `lia cleanup db` | Datenbank bereinigen | [lia-cleanup](lia-cleanup) |
| `lia cleanup yaml` | YAML bereinigen | [lia-cleanup](lia-cleanup) |
| `lia cleanup subsystems` | Subsysteme pruefen | [lia-cleanup](lia-cleanup) |

### Sonstiges

| Befehl | Aufgabe | Details |
|---|---|---|
| `lia yaml-write` | YAML schreiben | [lia-yaml-write](lia-yaml-write) |
| `lia template` | Template lernen | [lia-template](lia-template) |
| `lia token` | Token-Zaehler | [lia-tools-misc](lia-tools-misc) |
| `lia energy-check` | Energie-Check | [lia-tools-misc](lia-tools-misc) |
| `lia hacs-audit` | HACS-Audit | [lia-tools-misc](lia-tools-misc) |
| `lia syntax-upgrade` | Syntax aktualisieren | [lia-tools-misc](lia-tools-misc) |
| `lia migrate` | Konfig-Migration | [lia-tools-misc](lia-tools-misc) |
| `lia setup` | Ersteinrichtung | [lia-tools-misc](lia-tools-misc) |

---

## Deutsche Aliasse

Alle Befehle haben deutsche Aliasse:

| Deutsch | Englisch |
|---|---|
| `lia status` | `lia health` |
| `lia diagnose` | `lia diagnose` |
| `lia inventar` / `lia sammeln` | `lia inventory` / `lia collect` |
| `lia batterie` | `lia battery` |
| `lia aktualisierung` | `lia update` |
| `lia updatecheck` | `lia update-check` |
| `lia raumscan` | `lia scan` |
| `lia pruefung` | `lia audit` |
| `lia bewertung` | `lia review` |
| `lia pruefen` | `lia validate` |
| `lia schreibbar` | `lia can-edit` |
| `lia referenzen` | `lia refcheck` |
| `lia auswirkung` | `lia impact` |
| `lia erkunden` | `lia kennen` |
| `lia merken` | `lia learn` |
| `lia abfrage` | `lia query` |
| `lia sensor` | `lia sensor-lookup` |
| `lia zustand` | `lia fsm` |
| `lia homematic` | `lia hmip` |
| `lia heizung` | `lia heating` |
| `lia migration` | `lia ccu` |
| `lia wartung` | `lia cleanup` |
| `lia einrichten` | `lia setup` |
| `lia strukturdiff` | `lia migrate` |
| `lia energie` | `lia energy-check` |
| `lia kosten` | `lia token` |
| `lia hacs-pruefen` | `lia hacs-audit` |
| `lia kontext` | `lia context` |
| `lia hilfe` | `lia help` |
| `lia vorlage` | `lia template` |
| `lia tschuess` | `lia bye` |
| `lia ccu scannen` | `lia ccu scan` |
| `lia ccu letzter` | `lia ccu latest` |
| `lia ccu programm` | `lia ccu program` |
| `lia ccu verwaist` | `lia ccu orphans` |

---

## Breaking Changes v0.7.3

| Alt | Neu |
|---|---|
| `lia heating setup` | `lia heating card setup` |
| Kein Migrations-Workflow | `lia ccu migrate` (NEU) |

---

*lily-agent · smarthomelily · GPL v3*
