# FSM Domain K.2 — Cover/Beschattung

> Normative Erweiterung des HA-FSM Engineering Standard v0.9.2
> Domain: Rollladen, Jalousien, Markisen, Sonnensegel

## Zustandsmodell

```
States: IDLE, OPEN, SHADING, CLOSED, NIGHT, WIND_PROTECT, FROST_PROTECT
Safe State: IDLE
```

```mermaid
stateDiagram-v2
    [*] --> IDLE
    IDLE --> OPEN : morning + elevation > threshold
    IDLE --> CLOSED : evening + elevation < threshold
    OPEN --> SHADING : sun_in_window + temp > threshold
    OPEN --> WIND_PROTECT : wind > threshold
    OPEN --> CLOSED : evening
    SHADING --> OPEN : sun_leaves_window
    SHADING --> WIND_PROTECT : wind > threshold
    SHADING --> CLOSED : evening
    CLOSED --> OPEN : morning
    CLOSED --> NIGHT : time > bedtime
    NIGHT --> OPEN : morning
    WIND_PROTECT --> OPEN : wind < recovery_threshold + sun_not_in_window
    WIND_PROTECT --> SHADING : wind < recovery_threshold + sun_in_window
    FROST_PROTECT --> OPEN : temp > frost_recovery
```

## Uebergangstabelle

| Zustand \ Event | morning | evening | sun_enters_window | sun_leaves_window | wind_high | wind_low | frost | bedtime |
|-----------------|---------|---------|-------------------|-------------------|-----------|----------|-------|---------|
| **IDLE** | OPEN | CLOSED | — | — | — | — | — | — |
| **OPEN** | — | CLOSED | SHADING | — | WIND_PROTECT | — | FROST_PROTECT | — |
| **SHADING** | — | CLOSED | — | OPEN | WIND_PROTECT | — | — | — |
| **CLOSED** | OPEN | — | — | — | — | — | — | NIGHT |
| **NIGHT** | OPEN | — | — | — | — | — | — | — |
| **WIND_PROTECT** | — | — | — | — | — | OPEN/SHADING* | — | — |
| **FROST_PROTECT** | — | — | — | — | — | — | — | — |

```
* wind_low: SHADING wenn sun_in_window, sonst OPEN
```

## Prioritaetskette

```
WIND_PROTECT > FROST_PROTECT > SHADING > Schedule (OPEN/CLOSED/NIGHT)
```

## Sonnenstand-Berechnung

```
sun_in_window = (azimuth >= azimuth_min) AND (azimuth <= azimuth_max)
               AND (elevation >= elevation_min)

Typische Azimut-Bereiche:
  Nord:      340-20°   (selten Blendung)
  Nordost:   20-70°
  Ost:       70-110°
  Suedost:   110-160°
  Sued:      160-200°
  Suedwest:  200-250°  (staerkste Blendung nachmittags)
  West:      250-290°
  Nordwest:  290-340°

Elevation-Minimum:
  Sommer: 15-20° (Sonne steht hoch)
  Winter: 5-10° (Sonne steht tief, blendet frueher)
```

## Reconciliation-Matrix (HA-Restart)

| FSM-State | Cover-Position | Sonnenstand | Wind | Aktion |
|-----------|---------------|-------------|------|--------|
| OPEN | 100% | beliebig | < threshold | OK |
| OPEN | < 100% | beliebig | < threshold | cover.set_position(100) |
| SHADING | shading_pos | sun_in_window | < threshold | OK |
| SHADING | != shading_pos | sun_in_window | < threshold | cover.set_position(shading_pos) |
| CLOSED | 0% | beliebig | beliebig | OK |
| WIND_PROTECT | 100% (offen) | beliebig | > threshold | OK |
| WIND_PROTECT | < 100% | beliebig | > threshold | cover.set_position(100) |

## Helper-Set

```yaml
input_select:
  fsm_XX_RAUM_cover_state:
    options: [idle, open, shading, closed, night, wind_protect, frost_protect]

input_number:
  lia_XX_RAUM_shading_position:
    min: 0
    max: 100
    step: 5
    initial: 40
    unit_of_measurement: "%"
```

## Domain-spezifische Anti-Patterns

| AP | Name | Severity | Beschreibung |
|----|------|----------|-------------|
| AP-C01 | Keine Prioritaetskette | HOCH | Wind und Shading gleichzeitig aktiv → undeterministisch |
| AP-C02 | Azimut ohne Elevation | MITTEL | Beschattung bei tiefer Sonne (Morgen) obwohl nicht noetig |
| AP-C03 | Keine Hysterese auf Temp/Lux | MITTEL | Cover faehrt bei 24.9°C/25.1°C staendig hoch/runter |
| AP-C04 | Manual Override nicht erkannt | MITTEL | Nutzer stellt manuell → Automation ueberschreibt sofort |
| AP-C05 | Markise bei Wind nicht eingefahren | KRITISCH | Sturmschaden an Markise |

## FIL-Level-Empfehlung

| Szenario | Level |
|----------|-------|
| Feste Zeiten (morgens auf, abends zu) | L0 |
| Sonnenstand-basiert mit Zeitguards | L0 |
| Beschattung nach Azimut + Wind-Guard | L1 |
| Multi-Cover mit zentraler Logik | L2 |
| 3-Schichten (Sensor → FSM → Cover) | L4 |

## Degraded-Verhalten (FSM v1.1)

| Ausgefallener Sensor | Fallback | Aktion |
|---------------------|----------|--------|
| Wind-Sensor | Safety first | → WIND_PROTECT (lieber Cover schuetzen) |
| Sonnen-Sensor | Kein Shading | Schedule-only (OPEN/CLOSED/NIGHT) |
| Aussen-Temperatur | weather.home | Beschattung nutzt Forecast-Temp |
| Lux-Sensor | Kein Lux-Gate | Zeitbasiert statt Lux-basiert |

## Referenz-Muster

→ `cover_l1_shading_fsm.yaml` in Tools/templates/cover/
