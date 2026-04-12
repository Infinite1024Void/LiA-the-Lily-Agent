# FSM Domain K.1 — Heizung

> Normative Erweiterung des HA-FSM Engineering Standard v0.9.2
> Domain: Heizungssteuerung (Radiator, Fussbodenheizung, Klimaanlage)

## Zustandsmodell

```
States: OFF, COMFORT, ECO, BOOST, FROST_PROTECT, AWAY, WINDOW_OPEN
Safe State: OFF (erster Wert in input_select)
```

```mermaid
stateDiagram-v2
    [*] --> OFF
    OFF --> COMFORT : schedule_on + person_home
    OFF --> ECO : schedule_off + person_home
    OFF --> AWAY : person_away
    COMFORT --> ECO : schedule_off
    COMFORT --> BOOST : boost_trigger
    COMFORT --> WINDOW_OPEN : window_open
    COMFORT --> AWAY : person_away
    COMFORT --> FROST_PROTECT : outdoor_temp < frost_threshold
    ECO --> COMFORT : schedule_on + person_home
    ECO --> BOOST : boost_trigger
    ECO --> WINDOW_OPEN : window_open
    ECO --> AWAY : person_away
    BOOST --> COMFORT : boost_timer_expired + schedule_on
    BOOST --> ECO : boost_timer_expired + schedule_off
    BOOST --> WINDOW_OPEN : window_open
    WINDOW_OPEN --> COMFORT : window_closed + schedule_on + person_home
    WINDOW_OPEN --> ECO : window_closed + schedule_off
    WINDOW_OPEN --> AWAY : window_closed + person_away
    AWAY --> COMFORT : person_home + schedule_on
    AWAY --> ECO : person_home + schedule_off
    FROST_PROTECT --> COMFORT : outdoor_temp > frost_threshold + schedule_on
    FROST_PROTECT --> ECO : outdoor_temp > frost_threshold + schedule_off
```

## Uebergangstabelle

| Zustand \ Event | schedule_on | schedule_off | person_home | person_away | window_open | window_closed | boost_trigger | boost_expired | frost_threshold_crossed |
|-----------------|-------------|-------------|-------------|-------------|-------------|---------------|---------------|---------------|------------------------|
| **OFF** | COMFORT (wenn home) | ECO (wenn home) | — | — | — | — | — | — | — |
| **COMFORT** | — | ECO | — | AWAY | WINDOW_OPEN | — | BOOST | — | FROST_PROTECT |
| **ECO** | COMFORT (wenn home) | — | — | AWAY | WINDOW_OPEN | — | BOOST | — | FROST_PROTECT |
| **BOOST** | — | — | — | AWAY | WINDOW_OPEN | — | — | COMFORT/ECO* | — |
| **FROST_PROTECT** | — | — | — | — | — | — | — | — | COMFORT/ECO** |
| **AWAY** | — | — | COMFORT/ECO*** | — | — | — | — | — | — |
| **WINDOW_OPEN** | — | — | — | — | — | COMFORT/ECO/AWAY**** | — | — | — |

```
*   boost_expired: COMFORT wenn schedule_on, sonst ECO
**  frost_recovery: COMFORT wenn schedule_on + home, ECO wenn schedule_off + home, AWAY wenn !home
*** person_home: COMFORT wenn schedule_on, ECO wenn schedule_off
**** window_closed: COMFORT wenn schedule_on + home, ECO wenn schedule_off + home, AWAY wenn !home
```

## Prioritaetskette

```
WINDOW_OPEN > FROST_PROTECT > BOOST > COMFORT/ECO > AWAY > OFF
```

Wenn Fenster offen: IMMER WINDOW_OPEN, egal was vorher war.
Wenn Frost: FROST_PROTECT, ausser Fenster offen (dann WINDOW_OPEN).

## Reconciliation-Matrix (HA-Restart, L3)

| FSM-State vor Restart | Heizung Ist-Zustand | Fenster | Person | Aktion |
|----------------------|--------------------|---------|---------|----|
| COMFORT | heating | zu | home | OK — bleiben |
| COMFORT | off | zu | home | climate.set_temperature(comfort) |
| ECO | heating | zu | home | climate.set_temperature(eco) |
| BOOST | heating | zu | home | timer.start(restzeit), bleiben |
| WINDOW_OPEN | off | offen | * | OK — bleiben |
| WINDOW_OPEN | heating | offen | * | climate.set_temperature(frost) |
| WINDOW_OPEN | * | zu | * | → COMFORT/ECO (Fenster wurde waehrend Restart geschlossen) |
| AWAY | off/eco | * | away | OK — bleiben |
| AWAY | * | * | home | → COMFORT/ECO (Person kam waehrend Restart) |
| FROST_PROTECT | off/frost | * | * | OK — bleiben |
| OFF | off | * | * | OK |
| OFF | heating | * | * | climate.turn_off() (Heizung laeuft ohne FSM-Erlaubnis) |

## Helper-Set (pro Raum)

```yaml
input_select:
  fsm_XX_RAUM_heating_state:
    options: [off, comfort, eco, boost, frost_protect, away, window_open]
    # KEIN initial: (AP-10)

timer:
  lia_XX_RAUM_boost_timer:
    duration: "00:30:00"
    restore: true  # Boost-Rest nach Restart erhalten

input_number:
  lia_XX_RAUM_temp_comfort:
    min: 15
    max: 28
    step: 0.5
    unit_of_measurement: "°C"

  lia_XX_RAUM_temp_eco:
    min: 10
    max: 22
    step: 0.5
    unit_of_measurement: "°C"
```

## Domain-spezifische Anti-Patterns

| AP | Name | Severity | Beschreibung |
|----|------|----------|-------------|
| AP-H01 | Direkte Temp ohne State | HOCH | `climate.set_temperature` ohne input_select State-Tracking → Drift nach Restart |
| AP-H02 | Kein Window-Guard | HOCH | Heizung ignoriert offene Fenster → Energieverschwendung |
| AP-H03 | Feste Boost-Temp | MITTEL | Boost auf feste 25°C statt Comfort+Offset → unangenehm in Uebergangszeit |
| AP-H04 | Schedule als einziger Trigger | MITTEL | Kein Presence-Input → heizt leeres Haus |
| AP-H05 | Kein Frost-Guard bei Kaelte | HOCH | Aussentemp < 0°C + Heizung aus → Frostgefahr |
| AP-H06 | FALMOT per set_temperature | MITTEL | HmIP FALMOT braucht put_paramset, nicht set_temperature |

## FIL-Level-Empfehlung

| Szenario | Empfohlenes Level |
|----------|-------------------|
| Ein Thermostat, fester Zeitplan, kein Fenster | L0 |
| Thermostat + Fenster + Presence | L1 (input_select) |
| Mehrere Thermostate, Zones, Recovery | L2 |
| HmIP FALMOT + Schedule + Boost + Recovery | L2-L3 |
| Multi-Zone mit zentraler Steuerung | L4 (3-Schichten) |

## Degraded-Verhalten (FSM v1.1)

| Ausgefallener Sensor | Fallback | Aktion |
|---------------------|----------|--------|
| Raum-Temperatur | Letzter Wert (max 1h) | Nach 1h → ECO, nach 4h → FROST_PROTECT |
| Fenster-Sensor | Safe-Degrade | → ECO nach 30min, BOOST sperren (CG-Fix: kein unbegrenztes Heizen bei evtl. offenem Fenster) |
| Aussen-Temperatur | weather.home | Heizkurve nutzt Forecast-Temp |
| Schedule | Bleibt in aktuellem Mode | Kein Wechsel COMFORT↔ECO |
| Presence | Bleibt in aktuellem Mode | Kein AWAY-Trigger |

Degraded-Binary-Sensor: `binary_sensor.lia_XX_RAUM_fsm_degraded`
Notification nach 30min Degraded-Betrieb.

## Referenz-Muster

→ `heizung_l1_radiator_fsm.yaml` in Tools/templates/heizung/
