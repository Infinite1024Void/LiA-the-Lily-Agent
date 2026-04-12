# FSM Domain K.6 — Lueftung/Ventilation

> Normative Erweiterung des HA-FSM Engineering Standard v0.9.2
> Domain: Lueftung (Taupunkt, Bad-Entfeuchtung, Kellerklima)

## Zustandsmodell

```
States: IDLE, VENTILATING, MAX_RUNTIME, NIGHT_PAUSE
Safe State: IDLE
```

## Entscheidungslogik (physikalisch normativ)

### Taupunkt-Lueftung (Keller, Waschkueche)

```
Lueften sinnvoll WENN ALLE erfuellt:
  1. AH_innen > AH_aussen + Hysterese
  2. T_aussen > T_min (Frostschutz, typ. 3°C)
  3. T_aussen < T_innen (Sommerfalle vermeiden)
  4. Nicht in Nachtruhe

Lueften STOPPEN WENN mindestens eines:
  1. AH_aussen >= AH_innen (Luft draussen feuchter)
  2. T_aussen > T_innen (warme Luft kondensiert im Keller)
  3. Max-Laufzeit erreicht (typ. 2h)
  4. Nachtruhe beginnt
```

### Bad-Entfeuchtung

```
Pattern A — Derivative (Blacky-Pattern):
  Luefter AN: dRH/dt > rising_threshold (typ. 1.5 %/min)
  Luefter AUS: dRH/dt < falling_threshold (typ. 0.0 %/min) + Nachlauf

Pattern B — Differenz (Referenz-Pattern):
  Luefter AN: RH_bad - RH_referenz > on_threshold (typ. 8%)
  Luefter AUS: RH_bad - RH_referenz < off_threshold (typ. 3%) + Nachlauf
```

## Physik-Referenz

### Magnus-Formel (Saettigungsdampfdruck)
```
Es(T) = 6.112 * exp((17.67 * T) / (243.5 + T))   [hPa]
Koeffizienten: a=17.625, b=243.04 (Magnus-Tetens, ±0.35°C)
```

### Absolute Feuchte
```
AH = (2.1674 * Es(T) * RH) / (T + 273.15)   [g/m³]
2.1674 = Mw/R = 18.016/8.314
```

### Taupunkt
```
γ(T,RH) = ln(RH/100) + (17.625 * T) / (243.04 + T)
Td = (243.04 * γ) / (17.625 - γ)   [°C]
```

### Schimmelrisiko
```
Kritisch: Td_Raumluft > T_Wandoberflaeche
Faustregel: RH > 80% an kalter Oberfläche → Schimmelgefahr
Mold Indicator: humidity_at_coldest_surface = RH * Es(T_room) / Es(T_outdoor)
  Wenn > 70%: Warnung
  Wenn > 80%: Kritisch
```

### Anti-Jojo-Regel (OpenHAB-Erkenntnis)
```
Mindest-Laufzeit pro Lueftungsstufe: 15 Minuten
Verhindert: AN-AUS-AN-AUS bei schwankenden Messwerten
Implementierung: Timer nach Einschalten, Ausschalten erst nach Timer-Ablauf
```

## Uebergangstabelle

| Zustand \ Event | ventilation_useful | ventilation_not_useful | max_runtime | night_start | night_end |
|-----------------|-------------------|----------------------|-------------|-------------|-----------|
| **IDLE** | VENTILATING | — | — | — | — |
| **VENTILATING** | — | IDLE | MAX_RUNTIME | NIGHT_PAUSE | — |
| **MAX_RUNTIME** | — | IDLE | — | — | — |
| **NIGHT_PAUSE** | — | — | — | — | IDLE* |

```
* night_end: Wenn ventilation_useful → VENTILATING, sonst IDLE
```

## Reconciliation-Matrix

| FSM-State | Luefter | Bedingung | Aktion |
|-----------|---------|-----------|--------|
| IDLE | aus | — | OK |
| IDLE | an | — | Luefter aus (FSM sagt IDLE) |
| VENTILATING | an | useful | OK |
| VENTILATING | an | not useful | → IDLE + Luefter aus |
| VENTILATING | aus | useful | Luefter an (wurde waehrend Restart aus) |
| MAX_RUNTIME | aus | — | OK (Sicherheitsabschaltung war aktiv) |
| NIGHT_PAUSE | aus | — | OK |

## Helper-Set

```yaml
# Fuer einfache Variante (L0): kein input_select noetig
# Fuer FSM-Variante (L1):
input_select:
  lia_keller_ventilation_state:
    options: [idle, ventilating, max_runtime, night_pause]

# Template-Sensoren (IMMER noetig):
# → helper_template_absolute_humidity.yaml (innen + aussen)
# → helper_template_dewpoint.yaml (innen + aussen)
```

## Domain-spezifische Anti-Patterns

| AP | Name | Severity | Beschreibung |
|----|------|----------|-------------|
| AP-V01 | Relative statt absolute Feuchte | HOCH | RH ist temperaturabhaengig → falscher Vergleich |
| AP-V02 | Kein Sommerfalle-Guard | HOCH | Warme Aussenluft kondensiert im kuehlen Keller |
| AP-V03 | Kein Max-Runtime | MITTEL | Luefter laeuft endlos bei dauerhaft feuchter Aussenluft |
| AP-V04 | Jojo-Effekt (kein Mindestlauf) | MITTEL | Staendiges AN/AUS bei Grenzwerten |
| AP-V05 | Nachtruhe ignoriert | MITTEL | Luefter stoert nachts den Schlaf |
| AP-V06 | thermal_comfort als harte Dependency | LOW | HACS-Abhaengigkeit statt Template-Sensor |

## FIL-Level-Empfehlung

| Szenario | Level |
|----------|-------|
| Bad-Luefter per Derivative | L0 |
| Keller-Lueftung per Taupunkt | L0 |
| Multi-Raum mit zentraler Logik | L1 |
| Lueftung + Heizung gekoppelt | L2 (Inter-FSM) |

## Degraded-Verhalten (FSM v1.1)

| Ausgefallener Sensor | Fallback | Aktion |
|---------------------|----------|--------|
| Innen-Feuchte | Kein Vergleich | → IDLE (nicht blind lueften) |
| Aussen-Feuchte | Kein Vergleich | → IDLE (kein AH-Delta berechenbar) |
| Innen-Temperatur | Kein Sommerfalle-Guard | → IDLE (Safety) |
| Aussen-Temperatur | weather.home | Frostschutz via Forecast |

## Referenz-Mustere

→ `lueftung_l0_basement_dewpoint.yaml`
→ `lueftung_l0_bathroom_humidity_fan.yaml`
→ `lueftung_l0_humidity_diff_fan.yaml`
→ `helper_template_absolute_humidity.yaml`
→ `helper_template_dewpoint.yaml`
→ `helper_template_comfort_zone.yaml`
