# LIA Template-Konvention v1.0

> Verbindlich fuer ALLE Mustere in diesem Ordner.
> Claude nutzt diese Konvention beim Deployment.

## Platzhalter-System

### Regel 1: EIN Stil, keine Mischung

```yaml
# RICHTIG — Kommentar-Platzhalter mit Default
entity_id: sensor.wohnzimmer_temperatur  # PLACEHOLDER: indoor temperature sensor

# RICHTIG — Jinja2 Variable mit Default
duration: "{{ grace_sec | default(30) }}"

# FALSCH — Angle Brackets (HA kann das nicht parsen)
entity_id: <sensor_entity>

# FALSCH — Bare Word (wird als String interpretiert)
duration: grace_sec

# FALSCH — Gemischt
entity_id: sensor.XX_RAUM_temperatur
```

### Regel 2: Drei Platzhalter-Typen

**Typ A — Raum-Prefix (automatisch von lia fsm pattern):**
```yaml
# XX_ wird durch Raumnummer ersetzt, RAUM durch Raumnamen
# Beispiel: XX=05, RAUM=bad → 05_bad
input_select:
  fsm_XX_RAUM_motion_state:
    name: "FSM XX RAUM Motion State"
    options: [OFF, ACTIVE, COOLDOWN, MANUAL_ON, MANUAL_OFF]
```

**Typ B — Entity-Referenz (Claude setzt ein basierend auf lia scan):**
```yaml
# Konkreter Default + Kommentar was geaendert werden muss
trigger:
  - trigger: state
    entity_id: binary_sensor.flur_bewegung  # DEPLOY: motion sensor for this room
    to: "on"
    not_from:
      - unavailable
      - unknown
```

**Typ C — Numerischer Parameter (Jinja2 Variable mit Default):**
```yaml
# Default-Wert im Template, Claude passt an basierend auf Sensor-KB
variables:
  grace_sec: 30           # DEPLOY: sensor dead time (see lia sensor-lookup)
  cooldown_sec: 120       # DEPLOY: cooldown after last motion
  lux_threshold_on: 40    # DEPLOY: lux below which light turns on
  lux_threshold_off: 60   # DEPLOY: lux above which light stays off (hysteresis)
```

### Regel 3: Jedes Muster ist SOFORT deploybar mit Defaults

- Defaults muessen SINNVOLL sein (nicht 0, nicht 999)
- Claude passt Defaults an den Raum an (via lia scan, lia sensor-lookup)
- Wenn ein Muster NICHT mit Defaults funktioniert, ist es kaputt

### Regel 4: Kommentar-Tags fuer Claude

```yaml
# DEPLOY: — Claude MUSS diesen Wert anpassen
# OPTIONAL: — Claude KANN diesen Wert anpassen
# INFO: — Erklaerung, nicht aendern
# PREREQUISITE: — Muss vorher existieren (Helper, Integration, etc.)
```

### Regel 5: Dateistruktur

```yaml
# Jedes Muster ist ein PACKAGE (nicht automations.yaml Fragment)
# Packages koennen direkt nach /config/packages/ deployed werden

# Header mit Metadaten
# INFO: LIA Template — Motion Light L0
# INFO: Domain: licht
# INFO: Level: L0
# INFO: Prerequisite: binary_sensor mit device_class: motion
# INFO: Community-Equivalent: Sensor Light (Blacky, 566k Views)

# Package-Struktur
input_boolean:
  # Helper-Definitionen

timer:
  # Timer-Definitionen

automation:
  - id: lia_XX_RAUM_motion_light
    alias: "XX RAUM — Bewegungslicht"
    # ...
```

### Regel 6: Keine auskommentierten Automationen

- Wenn eine Automation zum Muster gehoert, ist sie AKTIV
- Wenn sie optional ist, kommt sie in ein separates OPTIONAL-File
- Auskommentierter Code = toter Code = gehoert nicht ins Muster

### Regel 7: id-Feld Pflicht

Jede Automation MUSS ein `id:` Feld haben:
```yaml
automation:
  - id: lia_05_bad_motion_light
    alias: "05 Bad — Bewegungslicht"
```

Format: `lia_XX_RAUM_purpose`

### Regel 8: AP-Konformitaet (nicht verhandelbar)

- AP-01: Timer statt delay (ausser delay < 5s)
- AP-03: not_from: [unavailable, unknown] an JEDEM State-Trigger
- AP-09: timer.cancel VOR timer.start
- AP-10: KEIN initial: bei input_select
- AP-12: mode: queued bei FSM-Automationen
- AP-TI: Timer-Trigger als from: active (nicht timer.finished Event)

### Regel 9: HA-Restart-Recovery

- L0: Kein Recovery noetig (stateless)
- L1+: homeassistant_started Trigger mit Reconciliation
- Timer mit `restore: true` wo moeglich

### Regel 10: Naming-Konvention

```
Dateiname: {domain}_{level}_{purpose}.yaml
Beispiel:  licht_l0_motion_light.yaml
           heizung_l1_radiator_fsm.yaml
           cover_l0_schedule_workday.yaml
           lueftung_l0_basement_dewpoint.yaml
```

Entity-IDs im Muster:
```
input_select.fsm_XX_RAUM_{purpose}_state
timer.lia_XX_RAUM_{purpose}_{function}
input_boolean.lia_XX_RAUM_{purpose}_{flag}
input_number.lia_XX_RAUM_{purpose}_{param}
```
