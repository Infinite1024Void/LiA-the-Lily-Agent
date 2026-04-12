# FSM Domain K.4 — Alarm/Sicherheit

> Normative Erweiterung des HA-FSM Engineering Standard v0.9.2
> Domain: Einbruch-/Perimeterschutz
> FDIR-kritisch: Kein Silent-Fail erlaubt.

## Zustandsmodell

```
States: DISARMED, ARMING, ARMED_HOME, ARMED_AWAY, PENDING, TRIGGERED
Safe State: DISARMED
```

```mermaid
stateDiagram-v2
    [*] --> DISARMED
    DISARMED --> ARMING : arm_command
    ARMING --> ARMED_AWAY : exit_timer expired
    ARMING --> ARMED_HOME : arm_home_command
    ARMING --> DISARMED : disarm_command
    ARMED_HOME --> PENDING : entry_sensor_triggered
    ARMED_HOME --> TRIGGERED : perimeter_sensor_triggered
    ARMED_HOME --> DISARMED : disarm_command
    ARMED_AWAY --> PENDING : entry_sensor_triggered
    ARMED_AWAY --> TRIGGERED : perimeter_sensor_triggered
    ARMED_AWAY --> DISARMED : person_arrives_home
    PENDING --> TRIGGERED : entry_timer expired
    PENDING --> DISARMED : disarm_command OR person_arrives
    TRIGGERED --> DISARMED : disarm_command (manual only)
```

## Uebergangstabelle

| Zustand \ Event | arm_away | arm_home | disarm | exit_expired | entry_sensor | perimeter_sensor | entry_expired | person_home |
|-----------------|----------|----------|--------|-------------|-------------|-----------------|---------------|-------------|
| **DISARMED** | ARMING | ARMED_HOME | — | — | — | — | — | — |
| **ARMING** | — | ARMED_HOME | DISARMED | ARMED_AWAY | — | — | — | DISARMED |
| **ARMED_HOME** | ARMED_AWAY | — | DISARMED | — | PENDING | TRIGGERED | — | — |
| **ARMED_AWAY** | — | ARMED_HOME | DISARMED | — | PENDING | TRIGGERED | — | DISARMED |
| **PENDING** | — | — | DISARMED | — | — | TRIGGERED | TRIGGERED | DISARMED |
| **TRIGGERED** | — | — | DISARMED | — | — | — | — | — |

## Sensor-Klassifikation

| Klasse | Beispiele | Verhalten bei ARMED |
|--------|-----------|-------------------|
| **Entry** (delayed) | Haustuer, Flurtuer | → PENDING (Entry-Delay startet) |
| **Perimeter** (immediate) | Fenster, Kellertuer | → TRIGGERED (sofort!) |
| **Always-on** | Rauchmelder, Wasserleck | Immer aktiv, auch DISARMED |
| **Bypass** | Sensoren die ignoriert werden | Kein Trigger |

## Timing

```
Exit-Delay (ARMING → ARMED):   30-120s  (Zeit das Haus zu verlassen)
Entry-Delay (PENDING → TRIGGERED): 15-60s  (Zeit zum Entschaerfen)
Sirene-Dauer (TRIGGERED):        5-30min  (dann auto-aus)
```

## Sicherheitsregeln (normativ)

1. **Kein `mode: restart`** — Events duerfen nicht verloren gehen
2. **Kein `continue_on_error: true`** — Fehler muessen zum Abbruch fuehren
3. **TRIGGERED → DISARMED nur manuell** — kein Auto-Reset
4. **Perimeter-Sensoren: SOFORT** — kein Delay
5. **Exit-Delay: Mindestens 30s** — Nutzer muss rausgehen koennen
6. **Kein Silent-Fail** — wenn Sirene nicht schaltet → Notification + Fallback

## Reconciliation-Matrix (HA-Restart)

| FSM-State | Aktion |
|-----------|--------|
| DISARMED | OK — bleiben |
| ARMING | → DISARMED (Exit-Delay verloren, Sicherheit > Komfort) |
| ARMED_HOME | Bleiben + alle Sensoren pruefen |
| ARMED_AWAY | Bleiben + alle Sensoren pruefen, person check |
| PENDING | → TRIGGERED (Entry-Delay verloren, Sicherheit > Komfort) |
| TRIGGERED | Bleiben + Sirene neu starten |

## Helper-Set

```yaml
input_select:
  lia_alarm_state:
    options: [disarmed, arming, armed_home, armed_away, pending, triggered]

timer:
  lia_alarm_exit_delay:
    duration: "00:01:00"
    restore: true

  lia_alarm_entry_delay:
    duration: "00:00:30"
    restore: true

input_boolean:
  lia_alarm_siren:
    name: "Sirene"
```

## Domain-spezifische Anti-Patterns

| AP | Name | Severity | Beschreibung |
|----|------|----------|-------------|
| AP-S01 | mode: restart bei Alarm | KRITISCH | Events gehen verloren → Einbruch unerkannt |
| AP-S02 | Auto-Disarm nach Timeout | HOCH | TRIGGERED → DISARMED automatisch → Einbrecher wartet einfach |
| AP-S03 | Entry-Delay auf Perimeter | HOCH | Fensterbruch gibt 30s zum Fliehen → sinnlos |
| AP-S04 | Kein Fallback bei Sirene-Fehler | HOCH | Sirene kaputt → keine Warnung |
| AP-S05 | person.home als einziger Disarm | MITTEL | GPS-Drift → Fehlalarm/Auto-Disarm |

## FIL-Level-Empfehlung

| Szenario | Level |
|----------|-------|
| Einfache Notification bei Sensor-Ausloesung | L0 |
| State Machine mit Entry/Exit Delay | L1 |
| Multi-Sensor mit Zonen + Dashboard | L1-L2 |
| Voller Alarm mit 3-Schichten | L4 |
| Parallel: Armed-Mode + Panic-Override | L5 |

## L5-Potential (Harel Statechart)

```
Superstate ARMED:
  ├── ARMED_HOME (Nachtmodus: Perimeter scharf, Interior deaktiviert)
  ├── ARMED_AWAY (Alles scharf)
  └── ARMED_NIGHT (wie HOME, aber mit extra Sensoren)

Parallele Region: PANIC
  ├── NORMAL
  └── PANIC_ACTIVE (Override, unabhaengig von ARMED-State)

History-Junction:
  Nach PENDING → DISARMED: Zurueck zum vorherigen ARMED-Substate
```

## Degraded-Verhalten (FSM v1.1)

| Ausgefallener Sensor | Fallback | Aktion |
|---------------------|----------|--------|
| Entry-Sensor (Haustuer) | Fail-Closed | Sensor als triggered behandeln (Safety!) |
| Perimeter-Sensor (Fenster) | Fail-Closed | Warnung + Sensor als triggered (Safety!) |
| Sirene | Fallback-Notification | Mobile Push + persistent_notification |
| Person-Tracker (GPS) | Kein Auto-Disarm | Nur manuelles Disarm |

**Sicherheits-Domains sind IMMER Fail-Closed.**
Lieber Fehlalarm als uebersehener Einbruch.

## Referenz-Muster

→ `sicherheit_l1_alarm_fsm.yaml` in Tools/templates/sicherheit/
