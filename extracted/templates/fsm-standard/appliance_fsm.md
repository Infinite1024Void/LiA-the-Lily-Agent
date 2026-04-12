# FSM Domain K.3 — Appliance/Geraete

> Normative Erweiterung des HA-FSM Engineering Standard v0.9.2
> Domain: Haushaltsgeraete (Waschmaschine, Trockner, Spuelmaschine, Backofen)

## Zustandsmodell

```
States: UNPLUGGED, IDLE, RUNNING, PAUSED, FINISHING, DONE
Safe State: IDLE (nicht UNPLUGGED — IDLE ist der Normalzustand)
```

```mermaid
stateDiagram-v2
    [*] --> IDLE
    IDLE --> RUNNING : power > start_threshold (for 2min)
    IDLE --> UNPLUGGED : sensor unavailable
    RUNNING --> PAUSED : power < pause_threshold
    RUNNING --> UNPLUGGED : sensor unavailable
    PAUSED --> RUNNING : power > start_threshold
    PAUSED --> FINISHING : power < idle_threshold
    FINISHING --> DONE : finish_timer expired
    FINISHING --> RUNNING : power > start_threshold (Geraet startet Schleudergang)
    DONE --> IDLE : power < idle_threshold (for 30min) OR manual reset
    UNPLUGGED --> IDLE : sensor available + power < idle_threshold
```

## Uebergangstabelle

| Zustand \ Event | power > start | power < pause | power < idle | timer_expired | unavailable | available |
|-----------------|---------------|---------------|-------------|---------------|-------------|-----------|
| **IDLE** | RUNNING | — | — | — | UNPLUGGED | — |
| **RUNNING** | — | PAUSED | — | — | UNPLUGGED | — |
| **PAUSED** | RUNNING | — | FINISHING | — | UNPLUGGED | — |
| **FINISHING** | RUNNING | — | — | DONE | UNPLUGGED | — |
| **DONE** | RUNNING* | — | IDLE** | — | UNPLUGGED | — |
| **UNPLUGGED** | — | — | — | — | — | IDLE |

```
*  DONE → RUNNING: Neuer Waschgang gestartet ohne Reset
** DONE → IDLE: Automatischer Reset nach 30min idle power
```

## Power-Thresholds (Referenzwerte)

| Geraet | Start (W) | Pause (W) | Idle (W) | Typische Laufzeit |
|--------|-----------|-----------|----------|-------------------|
| Waschmaschine | 10-50 | 3-8 | 0-3 | 30-120 min |
| Trockner | 100-500 | 10-30 | 0-5 | 45-120 min |
| Spuelmaschine | 10-30 | 3-8 | 0-2 | 60-180 min |
| Backofen | 500-2000 | 50-200 | 0-10 | 30-240 min |

**WICHTIG:** Thresholds muessen pro Geraet kalibriert werden.
Der PAUSE-State ist besonders wichtig bei Waschmaschinen
(Pause zwischen Waschgang und Schleudern = 1-5 Minuten bei 2-8W).

## Reconciliation-Matrix (HA-Restart)

| FSM-State | Power nach Restart | Aktion |
|-----------|-------------------|--------|
| RUNNING | > start_threshold | OK — bleiben in RUNNING |
| RUNNING | < idle_threshold | → FINISHING + timer.start |
| PAUSED | > start_threshold | → RUNNING |
| PAUSED | < idle_threshold | → FINISHING + timer.start |
| FINISHING | < idle_threshold | timer.start (mit voller Duration, Restzeit verloren) |
| FINISHING | > start_threshold | → RUNNING |
| DONE | beliebig | OK — bleiben in DONE |

## Helper-Set

```yaml
input_select:
  lia_XX_DEVICE_state:
    options: [idle, running, paused, finishing, done, unplugged]

timer:
  lia_XX_DEVICE_finish_delay:
    duration: "00:05:00"  # 3-15 min je nach Geraet
    restore: true

input_boolean:
  lia_XX_DEVICE_notified:
    name: "Benachrichtigt"
```

## Domain-spezifische Anti-Patterns

| AP | Name | Severity | Beschreibung |
|----|------|----------|-------------|
| AP-A01 | wait_for_trigger statt Timer | HOCH | HA-Restart bricht wait ab → FINISHING nie erreicht |
| AP-A02 | Keine Pause-Erkennung | MITTEL | Waschmaschine "fertig" nach Waschgang, vor Schleudern |
| AP-A03 | Feste Thresholds fuer alle Geraete | MITTEL | 10W Start passt fuer Waschmaschine, nicht fuer Backofen |
| AP-A04 | Kein Notification-Tracking | LOW | Wiederholte "fertig" Meldungen bei jedem State-Check |

## FIL-Level-Empfehlung

| Szenario | Level |
|----------|-------|
| Einfache Fertig-Meldung (Power < threshold) | L0 |
| State Machine mit Pause + Done | L1 |
| Multi-Geraete mit Dashboard + Kosten | L1-L2 |

## Degraded-Verhalten (FSM v1.1)

| Ausgefallener Sensor | Fallback | Aktion |
|---------------------|----------|--------|
| Power-Sensor | Kein Monitoring | → IDLE (kein blindes Schalten) |
| Power-Sensor waehrend RUNNING | Kein Finish-Detection | → FINISHING + Notification |

## Referenz-Muster

→ `geraete_l1_appliance_fsm.yaml` in Tools/templates/geraete/
