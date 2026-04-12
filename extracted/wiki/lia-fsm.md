# lia fsm — FSM-Toolbox

> **Hinweis:** Du tippst diese Befehle nicht selbst ein. Schreib Claude einfach was du willst — Claude nutzt diese Werkzeuge automatisch im Hintergrund. Diese Seite dokumentiert die technische Referenz.

`lia fsm` ist die Toolbox fuer Finite State Machine (FSM) Automationen in Home Assistant. Sie deckt den gesamten Lebenszyklus ab: Analyse, Erstellung, Validierung, Review und Portfolio-Audit.

---

## Voraussetzungen

- Home Assistant mit Template-Automationen
- Fuer `smoke-test`: SSH-Zugang zum HA-System
- Fuer `gather`/`status`/`list`: Python3 + `lia_fsm_gather.py` / `lia_fsm_status.py`

---

## Subcommands im Ueberblick

| Subcommand | DE-Alias | Aufgabe | Schreibt |
|---|---|---|---|
| `status` | `uebersicht` | FSM-Schnellblick (Tabelle) | Nein |
| `gather <raum>` | `sammlung` | Alles fuer Review in 1 Call | Nein |
| `list` | `liste` | Aktive FSMs + Live-States | Nein |
| `scan <datei>` | `scannen` | Anti-Pattern-Scan | Nein |
| `classify <datei>` | `einstufen` | FIL-Level bestimmen | Nein |
| `validate <datei>` | `pruefen` | Validator + ha core check | Nein |
| `scaffold --level L` | `anlegen` | FSM aus Template anlegen | Ja |
| `smoke-test --room R` | `testen` | Automatisierter API-Test | Nein |
| `review <datei>` | `analyse` | Vollstaendige 6-Phasen-Analyse | Nein |
| `kb` | - | Wissensdatenbank abfragen | Nein |
| `audit` | - | Portfolio-Audit (Area/Cluster/All) | Nein |
| `area-model` | - | Area-Modell verwalten | Ja |

---

## lia fsm status

Schneller Ueberblick aller FSMs als Tabelle: Name, aktueller State, Level, letzte Aenderung.

```bash
lia fsm status
```

---

## lia fsm gather

Sammelt ALLES fuer eine Room-Review in einem Call: Automationen, Input-Selects, States, Template-Sensoren.

```bash
lia fsm gather buero
lia fsm gather 01_flur
```

---

## lia fsm list

Zeigt aktive FSMs mit ihren Live-States aus Home Assistant.

```bash
lia fsm list
```

---

## lia fsm scan

Anti-Pattern-Scan auf eine YAML-Datei. Prueft gegen 31 bekannte Anti-Patterns (AP-01 bis AP-31) und Platform Limits (D-01 bis D-13).

```bash
lia fsm scan /config/automations.yaml
lia fsm scan automation_flur_licht.yaml
```

---

## lia fsm classify

Bestimmt das FIL-Level (Finite Integration Level) einer Automation:
- **L0**: Einfache Automation (1 Trigger, direkte Aktion)
- **L1**: Multi-Trigger oder Conditions
- **L2**: State Machine mit input_select
- **L3**: Recovery + Degraded States
- **L4**: Supervisory (ueberwacht andere FSMs)

```bash
lia fsm classify automation_heizung.yaml
```

---

## lia fsm validate

Validiert YAML-Syntax und prueft gegen HA Core (wenn verfuegbar).

```bash
lia fsm validate /config/automations.yaml
```

---

## lia fsm scaffold

Erstellt eine neue FSM aus einem Level-Template:

```bash
lia fsm scaffold --level L2 --room buero --domain licht
lia fsm scaffold --level L3 --room kueche --domain heizung
```

---

## lia fsm smoke-test

Automatisierter Test einer FSM ueber die HA-API: loest Trigger aus, prueft State-Uebergaenge.

```bash
lia fsm smoke-test --room 01_flur
```

---

## lia fsm review

Vollstaendige 6-Phasen-Analyse einer Automation:
1. Syntax + YAML-Validierung
2. Anti-Pattern-Scan
3. Level-Klassifizierung
4. State-Vollstaendigkeit
5. Trigger-Analyse
6. Empfehlung (Upgrade-Pfad)

```bash
lia fsm review automation_licht_flur.yaml
```

---

## lia fsm kb

Abfrage der FSM-Wissensdatenbank (Patterns, Anti-Patterns, Best Practices).

```bash
lia fsm kb
```

---

## lia fsm audit

Portfolio-Audit ueber alle FSMs. Drei Modi:

```bash
lia fsm audit --all                          # Alle Areas + Cluster
lia fsm audit --area 01_flur                 # Einzelne Area
lia fsm audit --area 01_flur --cluster licht # Cluster in Area
```

---

## lia fsm area-model

Verwaltet das Area-Modell (Raum-Zuordnungen, Cluster-Definitionen).

```bash
lia fsm area-model
```

---

## DE-Aliasse

Alle Subcommands haben deutsche Aliasse:

| EN | DE |
|---|---|
| `status` | `uebersicht` |
| `gather` | `sammlung` |
| `list` | `liste` |
| `scan` | `scannen` |
| `classify` | `einstufen` |
| `validate` | `pruefen` |
| `scaffold` | `anlegen` |
| `smoke-test` | `testen` |
| `review` | `analyse` |

---

*lily-agent · smarthomelily · GPL v3*
