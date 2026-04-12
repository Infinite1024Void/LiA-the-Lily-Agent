# FSM Domain K.5 — Occupancy/Raumbelegung

> Normative Erweiterung des HA-FSM Engineering Standard v0.9.2
> Domain: Raumbelegung (Wasp-in-a-Box, Bayesian, Multi-Sensor)

## Zustandsmodell

```
States: EMPTY, OCCUPIED, MAYBE_OCCUPIED
Safe State: EMPTY
```

## Erkennungs-Patterns (3 Stufen)

### Stufe 1: Motion-Only (Default, kein Tuer-Sensor)
```
EMPTY → OCCUPIED: motion_on
OCCUPIED → EMPTY: motion_off for X minutes
```
**Problem:** Ruhig sitzende Person → nach X Min als EMPTY erkannt.
**Empfehlung:** X = sensor_dead_time * 3 (min. 10min)

### Stufe 2: Wasp-in-a-Box (Motion + Tuer)
```
EMPTY → OCCUPIED: motion_on
OCCUPIED → OCCUPIED: Tuer zu, kein Motion → bleibt OCCUPIED ("Wespe im Glas")
OCCUPIED → MAYBE_OCCUPIED: Tuer oeffnet (Person koennte rausgehen)
MAYBE_OCCUPIED → EMPTY: kein Motion for X minutes (Person ist raus)
MAYBE_OCCUPIED → OCCUPIED: motion_on (Person ist noch da)
```
**Vorteil:** Ruhig sitzende Person wird korrekt als OCCUPIED erkannt.
**Kernlogik:** Einziger Weg von OCCUPIED nach EMPTY fuehrt ueber offene Tuer.

### Stufe 3: Bayesian (Multi-Sensor Fusion)
```
Inputs: Motion, Tuer, Mediengeraete, Licht-Status, Appliance-Power, BLE-Beacon
Confidence: 0.0 (sicher leer) bis 1.0 (sicher besetzt)
EMPTY: confidence < 0.3
MAYBE_OCCUPIED: 0.3 <= confidence < 0.7
OCCUPIED: confidence >= 0.7
```

## Uebergangstabelle (Stufe 2: Wasp-in-a-Box)

| Zustand \ Event | motion_on | motion_off_timeout | door_open | door_close | door_left_open_timeout |
|-----------------|-----------|-------------------|-----------|------------|----------------------|
| **EMPTY** | OCCUPIED | — | — | — | — |
| **OCCUPIED** | (timestamp update) | — | MAYBE_OCCUPIED | — | — |
| **MAYBE_OCCUPIED** | OCCUPIED | EMPTY | — | — | EMPTY |

## Reconciliation-Matrix (HA-Restart)

| FSM-State | Motion | Tuer | Aktion |
|-----------|--------|------|--------|
| OCCUPIED | on | zu | OK — Person ist da |
| OCCUPIED | off | zu | OK — Person sitzt ruhig ("Wespe") |
| OCCUPIED | off | offen | → MAYBE_OCCUPIED (Tuer offen = unklar) |
| MAYBE_OCCUPIED | on | offen | → OCCUPIED |
| MAYBE_OCCUPIED | off | offen | Timeout starten |
| MAYBE_OCCUPIED | off | zu | → EMPTY (Tuer geschlossen, kein Motion) |
| EMPTY | on | beliebig | → OCCUPIED |
| EMPTY | off | beliebig | OK |

## Helper-Set

```yaml
input_select:  # Nur bei Stufe 2+
  lia_XX_RAUM_occupancy_state:
    options: [empty, occupied, maybe_occupied]

input_boolean:  # Einfacher Output fuer andere Automationen
  lia_XX_RAUM_occupied:
    name: "Raum besetzt"
    icon: mdi:account-check

input_datetime:  # Timestamp letzte Bewegung
  lia_XX_RAUM_last_motion:
    has_date: true
    has_time: true
```

## Domain-spezifische Anti-Patterns

| AP | Name | Severity | Beschreibung |
|----|------|----------|-------------|
| AP-O01 | Nur Motion ohne Tuer-Kontext | MITTEL | Ruhig sitzende Person als "weg" erkannt |
| AP-O02 | Fester Timeout ohne Sensor-Anpassung | MITTEL | 3min Timeout bei PIR mit 4min Totzeit → flackert |
| AP-O03 | Occupancy als Licht-Trigger UND Licht-Controller | HOCH | Zirkulaer: Licht an → Person "da" → Licht bleibt an |
| AP-O04 | BLE-Beacon als einzige Quelle | MITTEL | Beacon vergessen → "leer", Beacon im Rucksack → immer "da" |

## FIL-Level-Empfehlung

| Szenario | Level |
|----------|-------|
| Einfacher Motion-Timer | L0 (kein FSM noetig) |
| Wasp-in-a-Box (Motion + Tuer) | L0-L1 |
| Bayesian Multi-Sensor | L1 |
| Raum-Occupancy steuert Licht+Heizung+Medien | L2 (Occupancy als separater Layer) |

## Degraded-Verhalten (FSM v1.1)

| Ausgefallener Sensor | Fallback | Aktion |
|---------------------|----------|--------|
| Motion-Sensor | MAYBE_OCCUPIED 30min | Dann → EMPTY (kein endloses OCCUPIED) |
| Tuer-Sensor | Stufe 1 (Motion-only) | Kein Wasp-in-a-Box ohne Tuersensor |
| BLE-Beacon | Motion als primaere Quelle | Beacon-Wegfall kein Occupancy-Verlust |

## Referenz-Muster

→ `anwesenheit_l0_room_occupancy.yaml` in Tools/templates/anwesenheit/
