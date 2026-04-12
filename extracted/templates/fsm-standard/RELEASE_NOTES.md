# HA-FSM Engineering Standard — Release Notes v1.0

> Basierend auf v0.9.2. Erweitert durch: Analyse von 950+ Community Blueprints,
> Dekompilierung der Top 3 (Sensor Light, Advanced Heating, CCA Cover),
> 73 versteckte Schaetze aus Foren/GitHub, CG-reviewed.

## Was ist neu in v1.0

### Domain-FSM-Katalog (K.1 — K.7)

Der Standard normiert nicht mehr nur Motion-Light, sondern **7 Domains**:

| Domain | States | Dokument |
|--------|--------|----------|
| K.1 Heizung | 7 (OFF, COMFORT, ECO, BOOST, FROST_PROTECT, AWAY, WINDOW_OPEN) | domains/heating_fsm.md |
| K.2 Cover/Beschattung | 7 (IDLE, OPEN, SHADING, CLOSED, NIGHT, WIND_PROTECT, FROST_PROTECT) | domains/cover_fsm.md |
| K.3 Appliance/Geraete | 6 (UNPLUGGED, IDLE, RUNNING, PAUSED, FINISHING, DONE) | domains/appliance_fsm.md |
| K.4 Alarm/Sicherheit | 6 (DISARMED, ARMING, ARMED_HOME, ARMED_AWAY, PENDING, TRIGGERED) | domains/alarm_fsm.md |
| K.5 Occupancy | 3 (EMPTY, OCCUPIED, MAYBE_OCCUPIED) | domains/occupancy_fsm.md |
| K.6 Lueftung | 4 (IDLE, VENTILATING, MAX_RUNTIME, NIGHT_PAUSE) | domains/ventilation_fsm.md |
| K.7 Energie/PV | 4 (NO_EXCESS, LOW_EXCESS, MED_EXCESS, HIGH_EXCESS) | domains/energy_fsm.md |

Jede Domain hat: Zustandsdiagramm, Uebergangstabelle, Reconciliation-Matrix,
Helper-Set, Domain-spezifische Anti-Patterns, FIL-Level-Empfehlung.

### 10 neue Anti-Patterns (AP-17 — AP-26)

| AP | Severity | Name |
|----|----------|------|
| AP-17 | MITTEL | Hardcodierte Schwellwerte |
| AP-18 | HOCH | Fehlende Hysterese |
| AP-19 | MITTEL | Sonnenstand ohne Elevation-Guard |
| AP-20 | HOCH | Template-Sensor als FSM-Ersatz |
| AP-21 | HOCH | Polling statt Event |
| AP-22 | MITTEL | Fehlende Prioritaetskette |
| AP-23 | KRITISCH | Zirkulaere Trigger |
| AP-24 | MITTEL | Fehlende Kalibrierung bei Power-Monitoring |
| AP-25 | MITTEL | Globale statt Instanz-Variablen |
| AP-26 | MITTEL | Float-Vergleich ohne Toleranz |

### 3 verschaerfte bestehende Regeln

- **AP-03:** not_from ist PFLICHT an JEDEM state-Trigger (nicht nur RF/WLAN)
- **AP-09:** timer.cancel PFLICHT direkt vor JEDEM timer.start
- **AP-10:** Gilt jetzt auch fuer input_number und input_datetime

### 3 neue Plattformgrenzen

- **D-08:** input_number initial: ueberschreibt User-Wert
- **D-09:** Duplicate YAML Keys in Mappings
- **D-10:** wait_for_trigger ueberlebt HA-Restart NICHT

### L5-Referenz-Implementation

Alarm-FSM als erstes vollstaendiges L5-YAML mit allen 3 Harel-Patterns:
- **Hierarchie:** ARMED als Superstate mit 3 Substates (HOME/AWAY/NIGHT)
- **Orthogonalitaet:** Alarm-Region + Panic-Region parallel
- **History-Junction:** Letzter ARMED-Substate wird nach Disarm wiederhergestellt

### Physik-Referenz

Normative Formeln fuer physikalisch korrekte Automationen:
- Magnus-Formel (Taupunkt, Saettigungsdampfdruck)
- Absolute Feuchte
- Schimmelrisiko
- Lueftungsentscheidung
- TPI-Regelung (Proportional + Compensation)
- Taupunkt-Komfortzonen

### Sensor-Totzeit-Datenbank

Erweitert von 6 auf 11+ Sensortypen:
HmIP-SMI55, HmIP-SPI, HmIPW-SPI, Aqara FP2, Aqara P1, IKEA Vallhorn,
Hue SML003, Sonoff SNZB-03, Apollo MSR-2, LD2410, LD2450, Shelly Motion

### 81 Referenz-Mustere

Vollstaendige YAML-Templates fuer 19 Kategorien, CG-reviewed, AP-konform.
Pattern-Index mit 74 deterministischen Matching-Regeln.

## Dateistruktur

```
FSM-Standard-v1.0/
├── RELEASE_NOTES.md          (diese Datei)
├── FSM_STANDARD_PATCH_v1.0.md (Diff zu v0.9.2)
├── domains/
│   ├── heating_fsm.md
│   ├── cover_fsm.md
│   ├── appliance_fsm.md
│   ├── alarm_fsm.md
│   ├── occupancy_fsm.md
│   ├── ventilation_fsm.md
│   └── energy_fsm.md
├── examples/
│   ├── l5_alarm_reference.yaml
│   └── (weitere Referenz-YAMLs)
├── sensor-db/
│   └── sensor_deadtimes.yaml
└── physics/
    └── formulas.md
```

## Kompatibilitaet

- Vollstaendig rueckwaertskompatibel zu v0.9.2
- Alle bestehenden Regeln bleiben gueltig
- Neue Regeln sind ERGAENZUNGEN, keine Aenderungen
- FIL-Level-Kriterien L0-L4 unveraendert
- L5-Kriterien praezisiert (erstes YAML-Beispiel)
