# HA-FSM Engineering Standard — Release Notes v1.1

> Erweiterung zu v1.0. Fokus: Resilience & Graceful Degradation.
> Basierend auf: Edge-Case-Analyse, Community Failure Reports,
> Zigbee/Z-Wave Recovery-Verhalten, Cross-Domain-Konflikte.

## Was ist neu in v1.1

### DEGRADED State (alle 7 Domains)

Jede Domain-FSM definiert jetzt explizit was passiert wenn ein Sensor ausfaellt:
- **Safety-Domains (Alarm):** Fail-Closed (Sensor tot = Sensor ausgeloest)
- **Comfort-Domains (Heizung, Licht):** Fail-Conservative (ECO, Schedule-only)
- **Energy-Domains (PV):** Fail-Off (kein blindes Schalten)

Implementiert als `binary_sensor.lia_*_fsm_degraded` Overlay (kein eigener FSM-State).

### Cross-Domain Priority Matrix

Globale Konfliktaufloesung wenn zwei FSMs sich widersprechen:
```
P0: SAFETY > P1: SECURITY > P2: PROTECTION > P3: HEALTH > P4: COMFORT > P5: ENERGY
```

Implementiert als Template-Binary-Sensoren + condition-Bloecke in jeder FSM.

### External Input Standard

App, Alexa, Google Home, physischer Taster — alle erkannt via `context.user_id`.
Override-Timer (Default 2h) respektiert manuelle Aenderungen bevor FSM uebernimmt.

### Button/Remote Mapping

Normalisierungstabelle: ZHA, Z2M, HmIP, deCONZ → einheitliche Aktionen.
State-abhaengige Aktionen (AP-31): Button-Verhalten haengt vom aktuellen FSM-State ab.

### Sensor-Redundanz

Multi-Source-Template mit Median-Berechnung und Fallback-Kette.
Last-Known-Value mit zeitbasiertem Decay (< 1h: brauchbar, 1-4h: konservativ, > 4h: unavailable).

### Watchdog Pattern

Cross-Cutting Health-Sensor: `sensor.lia_system_health` (healthy/warning/critical).
Post-Restart Health Check nach 5 Minuten.

### Graceful Degradation

Sensor-Fallback-Formeln pro Domain. Saisonaler Default als letzter Ausweg.
Aussen-Temperatur: Sensor → Wetterstation → weather.home → Saison-Default.

### Migration Detection

Heuristik: 3+ Automationen auf gleiche Entity → FSM-Upgrade empfehlen.
Integrated in lia scan Workflow.

### 5 neue Anti-Patterns (AP-27 — AP-31)

| AP | Severity | Name |
|----|----------|------|
| AP-27 | HOCH | Fehlender DEGRADED-State |
| AP-28 | HOCH | Unbehandelte externe Eingabe |
| AP-29 | MITTEL | Single-Sensor-Dependency |
| AP-30 | HOCH | Cross-Domain-Konflikt ohne Aufloesung |
| AP-31 | MITTEL | Button ohne State-Kontext |

### 3 neue Platform Limits (D-11 — D-13)

| D | Name |
|---|------|
| D-11 | state_attr() auf unavailable → None (nicht "unavailable") |
| D-12 | Voice Assistant setzt climate direkt ohne FSM-Kenntnis |
| D-13 | Zigbee-Recovery meldet alten State |

### 9 neue Resilience-Muster

| Muster | Funktion |
|--------|----------|
| system_l0_sensor_watchdog | Multi-Sensor Offline-Erkennung |
| system_l0_zigbee_mesh_monitor | Zigbee-Mesh Health + D-13 Recovery |
| system_l0_internet_monitor | Internet-/Cloud-Ausfall + Degraded Hints |
| system_l0_battery_death_detector | Battery Low/Critical/Probable-Death |
| system_l0_ha_update_breakage | Pre/Post-Update Health Check |
| helper_sensor_redundancy | Multi-Source Median + Fallback-Kette |
| helper_external_override | App/Voice Override → Timer → Schedule |
| helper_button_bridge | ZHA/Z2M/HmIP/deCONZ Normalisierer |
| helper_cross_domain_priority | Safety>Security>Comfort Priority Matrix |

## Kompatibilitaet

- Vollstaendig rueckwaertskompatibel zu v1.0
- DEGRADED optional fuer L0, empfohlen ab L1, Pflicht ab L2
- Cross-Domain optional bei Single-Domain
- External-Input optional fuer L0, empfohlen ab L1
- Alle v1.0 Regeln bleiben gueltig

## Dateistruktur (zusaetzlich zu v1.0)

```
FSM-Standard-v1.0/
├── FSM_STANDARD_PATCH_v1.1.md    (NEU: v1.1 Spec)
├── RELEASE_NOTES_v1.1.md         (NEU: diese Datei)
└── domains/
    ├── heating_fsm.md             (AKTUALISIERT: +Degraded)
    ├── cover_fsm.md               (AKTUALISIERT: +Degraded)
    ├── appliance_fsm.md           (AKTUALISIERT: +Degraded)
    ├── alarm_fsm.md               (AKTUALISIERT: +Degraded)
    ├── occupancy_fsm.md           (AKTUALISIERT: +Degraded)
    ├── ventilation_fsm.md         (AKTUALISIERT: +Degraded)
    └── energy_fsm.md              (AKTUALISIERT: +Degraded)
```
