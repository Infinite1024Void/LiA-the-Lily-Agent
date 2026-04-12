# FSM Engineering Standard — Patch v1.1

> Erweiterung zu v1.0. Fokus: Resilience, Degraded Operation,
> Cross-Domain Coordination, External Input Integration.
> Basierend auf: Edge-Case-Analyse realer Installationen,
> Community Failure Reports, Zigbee/Z-Wave Recovery-Verhalten.

---

## 1. DEGRADED STATE (alle Domains)

### Konzept

Jede Domain-FSM erhaelt einen impliziten DEGRADED-Modus.
DEGRADED ist KEIN eigener State in input_select, sondern ein
**Overlay** das parallel zum aktuellen State existiert.

**Warum kein eigener State?**
Ein eigener DEGRADED-State wuerde alle Uebergangstabellen verdoppeln
(jede Transition muesste auch von/nach DEGRADED definiert werden).
Stattdessen: binary_sensor als Degraded-Flag + angepasstes Verhalten
im aktuellen State.

### Implementation

```yaml
# Pro FSM-Instanz: Degraded-Tracking
template:
  - binary_sensor:
      - name: "lia_XX_RAUM_fsm_degraded"
        state: >-
          {% set sensors = [
            'sensor.XX_RAUM_temperature',
            'binary_sensor.XX_RAUM_window'
          ] %}
          {% set unavail = sensors | select('is_state', 'unavailable')
                                   | list | count %}
          {% set unknown = sensors | select('is_state', 'unknown')
                                   | list | count %}
          {{ (unavail + unknown) > 0 }}
        attributes:
          failed_sensors: >-
            {% set sensors = [
              'sensor.XX_RAUM_temperature',
              'binary_sensor.XX_RAUM_window'
            ] %}
            {{ sensors | select('is_state', 'unavailable')
                       | list + sensors | select('is_state', 'unknown')
                       | list }}
          degraded_since: >-
            {% if this.state == 'on' and this.attributes.get('degraded_since', '') | length > 0 %}
              {{ this.attributes.degraded_since }}
            {% elif this.state == 'on' %}
              {{ now().isoformat() }}
            {% else %}
              {{ '' }}
            {% endif %}
            {# CG-Fix: Leerer String statt 'none' — vermeidet Truthiness-Problem #}
```

### Degraded-Verhalten pro Domain

| Domain | Sensor ausgefallen | Fallback-Verhalten |
|--------|-------------------|-------------------|
| K.1 Heizung | Raumtemp-Sensor | Letzter bekannter Wert + nach 1h → ECO |
| K.1 Heizung | Fenstersensor | CG-Fix: → ECO nach 30min, BOOST sperren. Manueller Override zeitlich begrenzt (2h). Kein unbegrenztes Heizen bei moeglicherweise offenem Fenster. |
| K.1 Heizung | Aussensensor | `weather.home` als Fallback |
| K.2 Cover | Windsensor | → WIND_PROTECT (Safety first) |
| K.2 Cover | Sonnensensor | Schedule-only (kein Shading) |
| K.3 Appliance | Power-Sensor | → IDLE (kein Monitoring moeglich) |
| K.4 Alarm | Entry-Sensor | Sensor als always-triggered behandeln (Safety) |
| K.4 Alarm | Perimeter-Sensor | Warnung + Sensor als triggered (Safety) |
| K.5 Occupancy | Motion-Sensor | MAYBE_OCCUPIED → nach 30min EMPTY |
| K.5 Occupancy | Tuer-Sensor | Fallback auf Motion-only (Stufe 1) |
| K.6 Lueftung | Innen-Feuchte | → IDLE (nicht blind lueften) |
| K.6 Lueftung | Aussen-Feuchte | → IDLE (kein Vergleich moeglich) |
| K.7 Energie | Grid-Sensor | → NO_EXCESS (kein blindes Schalten) |

### Degraded-Notification

```yaml
# Nach 30 Minuten Degraded: Warnung
automation:
  - id: lia_XX_RAUM_degraded_warning
    alias: "XX_RAUM — Sensor degraded"
    mode: single
    triggers:
      - trigger: state
        entity_id: binary_sensor.lia_XX_RAUM_fsm_degraded
        to: "on"
        for: "00:30:00"
        not_from:
          - unavailable
          - unknown
    actions:
      - action: persistent_notification.create
        data:
          title: "⚠️ {{ state_attr('binary_sensor.lia_XX_RAUM_fsm_degraded',
                    'failed_sensors') | count }} Sensor(en) ausgefallen"
          message: >-
            Raum: XX_RAUM
            Ausgefallen: {{ state_attr('binary_sensor.lia_XX_RAUM_fsm_degraded',
                           'failed_sensors') | join(', ') }}
            FSM laeuft im Degraded-Modus (eingeschraenkte Funktion).
          notification_id: "lia_degraded_XX_RAUM"
```

### Normatives Consume-Pattern (wie jede FSM DEGRADED nutzt)

Jede FSM MUSS als ersten choose-Block den Degraded-Guard pruefen:

```yaml
# PFLICHT ab L2, empfohlen ab L1:
actions:
  - choose:
      # ═══════ DEGRADED-GUARD (immer erster Block) ═══════
      - conditions:
          - condition: state
            entity_id: binary_sensor.lia_XX_RAUM_fsm_degraded
            state: "on"
        sequence:
          # Domain-spezifischer Fallback (siehe Degraded-Tabelle)
          - choose:
              # Safety-Domain: Fail-Closed
              - conditions: "{{ 'alarm' in states('input_select.lia_XX_RAUM_*_state') }}"
                sequence:
                  - action: persistent_notification.create
                    data:
                      title: "FSM DEGRADED — Safety Fallback aktiv"
                      message: "Sensor ausgefallen. Fail-Closed aktiv."
              # Comfort-Domain: Fail-Conservative
              - conditions: "{{ 'heating' in trigger.entity_id }}"
                sequence:
                  - action: input_select.select_option
                    target:
                      entity_id: input_select.lia_XX_RAUM_heating_state
                    data:
                      option: eco
            default:
              # Standard: Notification + aktuellen State beibehalten
              - action: persistent_notification.create
                data:
                  title: "FSM {{ state_attr('binary_sensor.lia_XX_RAUM_fsm_degraded', 'failed_sensors') | default([], true) | count }} Sensor(en) degraded"
                  message: "FSM laeuft eingeschraenkt."
                  notification_id: "lia_degraded_XX_RAUM"

      # ═══════ NORMALE FSM-LOGIK (nur wenn nicht degraded) ═══════
      # ... restliche choose-Bloecke hier ...
```

### Degraded-Prinzipien (normativ)

1. **Safety-Domains (Alarm, Flood, Smoke): Fail-Closed**
   Sensor ausgefallen = Sensor ausgeloest. Lieber Fehlalarm als uebersehen.

2. **Comfort-Domains (Heizung, Licht, Cover): Fail-Conservative**
   Sensor ausgefallen = Reduktion auf sicheren Betrieb (ECO, Schedule-only).

3. **Energy-Domains (PV, Tarif): Fail-Off**
   Sensor ausgefallen = Keine automatische Schaltung (Netzbezug sicher, Ueberschuss nicht).

4. **Kein stiller Ausfall**
   Jeder Degraded-Eintritt MUSS sichtbar sein (Notification nach 30min,
   Dashboard-Indikator sofort).

---

## 2. CROSS-DOMAIN PRIORITY MATRIX

### Problem

Zwei FSMs widersprechen sich:
- Heizung sagt BOOST (Fenster zu, aufheizen)
- Lueftung sagt VENTILATING (Fenster auf, lueften)
- Alarm sagt ARMED_AWAY (alles aus)

### Loesung: Globale Prioritaetskette

```
Priority 0: SAFETY     (Rauch, Wasser, Gas)
Priority 1: SECURITY   (Alarm, Perimeter)
Priority 2: PROTECTION (Wind, Frost, Hagel)
Priority 3: HEALTH     (Schimmel, CO2, Luftqualitaet)
Priority 4: COMFORT    (Heizung, Licht, Beschattung)
Priority 5: ENERGY     (PV-Optimierung, Tarif)
Priority 6: CONVENIENCE (Medien, Szenen, Routinen)
```

### Konfliktaufloesung

```yaml
# Beispiel: Heizung vs. Lueftung
# Lueftung (Priority 3: HEALTH) schlaegt Heizung (Priority 4: COMFORT)
# → Heizung geht in WINDOW_OPEN waehrend Lueftung aktiv

# Beispiel: Alarm ARMED_AWAY vs. alles andere
# Alarm (Priority 1) schlaegt Heizung, Licht, Cover
# → Heizung → AWAY, Licht → AUS, Cover → CLOSED (nicht SHADING)

# CG-Fix: Conditions gegen ALLE hoeher priorisierten Domains, nicht nur Safety
# Jede FSM muss die Domains mit hoeherer Prioritaet pruefen.
# Beispiel: Heizungs-FSM (P4: COMFORT) muss P0-P3 pruefen:
conditions:
  - alias: "Higher-priority override check"
    condition: not
    conditions:
      - condition: or
        conditions:
          - condition: state
            entity_id: binary_sensor.lia_safety_active
            state: "on"
          - condition: state
            entity_id: binary_sensor.lia_security_active
            state: "on"
          - condition: state
            entity_id: binary_sensor.lia_protection_active
            state: "on"
          # P3: HEALTH — nur bei Inter-Domain-Konflikten (Heizung vs. Lueftung)
          # - condition: state
          #   entity_id: binary_sensor.lia_health_alert_active
          #   state: "on"
```

### Inter-FSM-Communication

```yaml
# Jede Domain publiziert ihren Status als binary_sensor:
template:
  - binary_sensor:
      - name: "lia_safety_active"
        state: >-
          {{ is_state('alarm_control_panel.lia_alarm', 'triggered')
             or is_state('binary_sensor.smoke_detected', 'on')
             or is_state('binary_sensor.water_leak', 'on') }}

      - name: "lia_security_active"
        state: >-
          {{ states('alarm_control_panel.lia_alarm')
             in ['armed_home', 'armed_away', 'armed_night', 'pending', 'triggered'] }}

      - name: "lia_ventilation_active"
        state: >-
          {{ is_state('input_select.lia_keller_ventilation_state', 'ventilating') }}
```

### Domain-Interaktions-Matrix

| Wenn aktiv ↓ \ betrifft → | Heizung | Cover | Licht | Lueftung | Energie |
|---------------------------|---------|-------|-------|----------|---------|
| **Safety (Rauch/Wasser)** | → OFF | → OPEN (Fluchtweg) | → MAX (Fluchtweg) | → OFF (Rauch!) | → OFF |
| **Security (Alarm)** | → AWAY/ECO | → CLOSED | → Simulation/AUS | → IDLE | → Normal |
| **Protection (Wind)** | Normal | → WIND_PROTECT | Normal | → IDLE (Fenster zu!) | Normal |
| **Health (Lueftung)** | → WINDOW_OPEN | Normal | Normal | — | Normal |
| **Comfort (Heizung)** | — | Normal | Normal | Pause wenn Konflikt | Normal |
| **Energy (PV)** | Optimierung | Normal | Normal | Normal | — |

---

## 3. EXTERNAL INPUT STANDARD

### Problem

User aendert Temperatur per App, Alexa, Google Home, oder physischem Taster.
FSM weiss nichts davon → ueberschreibt beim naechsten Trigger.

### Loesung: External Input als vollwertiger FSM-Trigger

```yaml
# Pattern: Listener fuer externe Aenderungen
triggers:
  # Normaler FSM-Trigger
  - trigger: state
    entity_id: schedule.XX_RAUM_heating
    id: schedule_change
    not_from: [unavailable, unknown]

  # EXTERNE Aenderung erkennen (App, Voice, Physical)
  - trigger: state
    entity_id: climate.XX_RAUM_thermostat
    attribute: temperature
    id: external_temp_change
    not_from: [unavailable, unknown]

actions:
  - choose:
      # Externe Temperatur-Aenderung
      - conditions:
          - condition: trigger
            id: external_temp_change
          # Nur wenn NICHT von unserer eigenen FSM geaendert
          # CG-Fix: context.user_id allein reicht nicht (physische Eingriffe
          # und manche Integrationen kommen mit user_id=None).
          # Loesung: Eigene FSM-Aktionen per Helper ausschliessen.
          - condition: state
            entity_id: input_boolean.lia_XX_RAUM_fsm_writing
            state: "off"
            # INFO: FSM setzt lia_XX_RAUM_fsm_writing auf "on" bevor sie
            # climate.set_temperature aufruft, und auf "off" danach.
            # So wird jede Aenderung die NICHT von der FSM kommt als extern erkannt.
        sequence:
          # Temporaerer Override: Komfort-Temp anpassen
          - action: input_number.set_value
            target:
              entity_id: input_number.lia_XX_RAUM_temp_comfort
            data:
              value: "{{ trigger.to_state.attributes.temperature }}"
          # Override-Timer starten (zurueck zum Schedule nach X Stunden)
          - action: timer.cancel
            target:
              entity_id: timer.lia_XX_RAUM_override
          - action: timer.start
            target:
              entity_id: timer.lia_XX_RAUM_override
            data:
              duration: "02:00:00"  # DEPLOY: Override-Dauer

      # Override-Timer abgelaufen → zurueck zum Schedule
      - conditions:
          - condition: trigger
            id: override_expired
        sequence:
          - action: input_number.set_value
            target:
              entity_id: input_number.lia_XX_RAUM_temp_comfort
            data:
              value: "{{ states('input_number.lia_XX_RAUM_temp_comfort_default') }}"
```

### Context-ID Pattern (Loop Prevention)

```yaml
# Erkennung ob Aenderung von der eigenen FSM kommt:
# CG-Fix: context.user_id ist NICHT zuverlaessig fuer alle Quellen.
# Physische Eingaben, manche Integrationen und Z2M kommen mit user_id=None.
# Zuverlaessige Loesung: FSM setzt ein Flag bevor sie schreibt.
- condition: state
  entity_id: input_boolean.lia_XX_RAUM_fsm_writing
  state: "off"
  # INFO: Wenn FSM gerade NICHT schreibt → externe Quelle
```

### Override-Timer pro Domain

| Domain | Override-Dauer | Verhalten nach Ablauf |
|--------|---------------|----------------------|
| Heizung | 2h (einstellbar) | Zurueck zum Schedule |
| Licht | Bis naechster Motion-Trigger | Zurueck zur Automatik |
| Cover | Bis naechster Sonnenstand-Event | Zurueck zur Automatik |
| Medien | Kein Override (manuell = gewollt) | Bleibt |

---

## 4. BUTTON/REMOTE MAPPING STANDARD

### Problem

Verschiedene Taster/Remotes liefern verschiedene Events.
Kein Standard fuer "was macht ein kurzer Druck im aktuellen State?"

### Button-Action-Matrix (normativ)

| Aktion | Licht-FSM | Heizung-FSM | Cover-FSM | Alarm-FSM |
|--------|-----------|-------------|-----------|-----------|
| **short_press** (toggle) | Toggle ON/OFF | Toggle COMFORT/ECO | Toggle OPEN/CLOSED | Toggle ARM/DISARM |
| **long_press** (force off) | OFF (force) | FROST_PROTECT | OPEN (force) | DISARM (force) |
| **double_press** (scene/boost) | Putzlicht/100% | BOOST (30min) | Shading-Position | ARM_AWAY |
| **triple_press** (special) | Nachtlicht | — | WIND_PROTECT | PANIC |
| **hold** (continuous) | Dimmen | Temp +/- | Position fahren | — |

### Implementation: Event-to-FSM Bridge

```yaml
automation:
  - id: lia_XX_RAUM_button_bridge
    alias: "XX_RAUM — Button to FSM"
    mode: queued
    max: 5
    triggers:
      # ZHA Button Events
      - trigger: event
        event_type: zha_event
        event_data:
          device_ieee: "XX:XX:XX:XX:XX:XX:XX:XX"  # DEPLOY
        id: zha_button

      # Z2M Button Events
      - trigger: state
        entity_id: sensor.XX_RAUM_taster_action  # DEPLOY
        not_from: [unavailable, unknown]
        id: z2m_button

      # HmIP Key Events
      - trigger: event
        event_type: homematic.keypress
        event_data:
          name: "XX_RAUM Taster"  # DEPLOY
        id: hmip_button

    actions:
      - variables:
          # Normalize action across protocols
          action: >-
            {% if trigger.id == 'zha_button' %}
              {% set cmd = trigger.event.data.command %}
              {% if cmd == 'toggle' %}short_press
              {% elif cmd == 'move_with_on_off' %}hold
              {% elif cmd == 'step' %}double_press
              {% else %}{{ cmd }}{% endif %}
            {% elif trigger.id == 'z2m_button' %}
              {{ trigger.to_state.state }}
            {% elif trigger.id == 'hmip_button' %}
              {% set p = trigger.event.data.param %}
              {% if p == 'PRESS_SHORT' %}short_press
              {% elif p == 'PRESS_LONG' %}long_press
              {% elif p == 'PRESS_LONG_RELEASE' %}hold_release
              {% else %}{{ p | lower }}{% endif %}
            {% endif %}

      - choose:
          - conditions: "{{ action == 'short_press' }}"
            sequence:
              # Toggle: Wenn Licht an → aus, wenn aus → an
              - action: light.toggle
                target:
                  entity_id: light.XX_RAUM  # DEPLOY

          - conditions: "{{ action == 'long_press' }}"
            sequence:
              - action: light.turn_off
                target:
                  entity_id: light.XX_RAUM  # DEPLOY

          - conditions: "{{ action == 'double_press' }}"
            sequence:
              # Putzlicht: 100%, 5500K
              - action: light.turn_on
                target:
                  entity_id: light.XX_RAUM  # DEPLOY
                data:
                  brightness_pct: 100
                  color_temp_kelvin: 5500
```

### Taster-Normalisierung

Verschiedene Protokolle liefern verschiedene Event-Namen:

| Aktion | ZHA | Z2M | HmIP | deCONZ |
|--------|-----|-----|------|--------|
| Kurz | toggle | single | PRESS_SHORT | 1002 |
| Lang | move_with_on_off | hold | PRESS_LONG | 1001 |
| Doppel | step | double | — | 1004 |
| Dreifach | — | triple | — | 1005 |
| Loslassen | stop | release | PRESS_LONG_RELEASE | 1003 |

→ Button-Bridge normalisiert auf einheitliche Aktionsnamen.

---

## 5. SENSOR-REDUNDANZ PATTERN

### Problem

Ein Sensor = Single Point of Failure.
Raumtemperatur-Sensor stirbt → Heizung blind.

### Multi-Source Template

```yaml
template:
  - sensor:
      - name: "lia_XX_RAUM_temperature_reliable"
        unit_of_measurement: "°C"
        device_class: temperature
        state_class: measurement
        state: >-
          {% set sources = [
            states('sensor.XX_RAUM_thermostat_temperature'),
            states('sensor.XX_RAUM_motion_temperature'),
            states('sensor.XX_RAUM_trv_temperature')
          ] %}
          {% set valid = sources
            | reject('in', ['unavailable', 'unknown', 'None'])
            | map('float', default=none)
            | reject('none')
            | list %}
          {% if valid | count >= 3 %}
            {# Median bei 3+ Sensoren (filtert Ausreisser) #}
            {% set sorted = valid | sort %}
            {{ sorted[sorted | count // 2] | round(1) }}
          {% elif valid | count == 2 %}
            {# CG-Fix: Bei 2 Sensoren Mittelwert (kein Warm-Bias) #}
            {{ ((valid[0] + valid[1]) / 2) | round(1) }}
          {% elif valid | count == 1 %}
            {{ valid[0] | round(1) }}
          {% else %}
            unavailable
          {% endif %}
        attributes:
          source_count: >-
            {% set sources = [
              states('sensor.XX_RAUM_thermostat_temperature'),
              states('sensor.XX_RAUM_motion_temperature'),
              states('sensor.XX_RAUM_trv_temperature')
            ] %}
            {{ sources
              | reject('in', ['unavailable', 'unknown', 'None'])
              | list | count }}
          last_valid: >-
            {% if this.state not in ['unavailable', 'unknown'] %}
              {{ this.state }}
            {% elif this.attributes.get('last_valid') %}
              {{ this.attributes.last_valid }}
            {% else %}none{% endif %}
```

### Fallback-Kette (normativ)

| Prioritaet | Quelle | Genauigkeit | Verfuegbarkeit |
|-----------|--------|------------|----------------|
| 1 | Dedizierter Raumsensor | ±0.3°C | Hoch (eigenes Geraet) |
| 2 | Wandthermostat (climate.temperature) | ±0.5°C | Hoch (kabelgebunden) |
| 3 | Motion-Sensor (Hue, Aqara P1) | ±0.5-1°C | Mittel (Batterie) |
| 4 | TRV-intern (am Heizkoerper!) | ±2-5°C | Hoch (misst Rohrwaerme) |
| 5 | weather.home (Aussen!) | — | Hoch (Cloud) |

**TRV-intern ist KEIN Raumtemperatur-Sensor.**
TRV misst 24°C am heissen Rohr waehrend der Raum 19°C hat.
NUR als absoluter Fallback, NUR mit dokumentierter Einschraenkung.

### Sensor-Health-Check

```yaml
automation:
  - id: lia_XX_RAUM_sensor_health
    alias: "XX_RAUM — Sensor Health Monitor"
    mode: single
    triggers:
      - trigger: state
        entity_id:
          - sensor.XX_RAUM_thermostat_temperature
          - sensor.XX_RAUM_motion_temperature
          - binary_sensor.XX_RAUM_window
          - binary_sensor.XX_RAUM_motion
        to: unavailable
        not_from: [unavailable]
    conditions:
      - condition: template
        value_template: >-
          {# Nur warnen wenn > 5 Minuten unavailable (nicht bei kurzen Spikes) #}
          {{ true }}
    actions:
      - delay: "00:05:00"
      - condition: state
        entity_id: "{{ trigger.entity_id }}"
        state: unavailable
      - action: persistent_notification.create
        data:
          title: "🔴 Sensor offline: {{ trigger.to_state.attributes.friendly_name }}"
          message: >-
            {{ trigger.entity_id }} ist seit 5 Minuten offline.
            Raum: XX_RAUM
            Betroffene FSMs pruefen!
          notification_id: "lia_sensor_offline_{{ trigger.entity_id | replace('.', '_') }}"
```

---

## 6. WATCHDOG PATTERN (Cross-Cutting)

### Health Watchdog FSM

```
States: HEALTHY, WARNING, CRITICAL
```

| Bedingung | State |
|-----------|-------|
| Alle Sensoren online, alle FSMs konsistent | HEALTHY |
| 1-2 Sensoren offline ODER 1 FSM degraded | WARNING |
| 3+ Sensoren offline ODER Safety-Sensor offline ODER HA-Uptime < 5min | CRITICAL |

### Implementation

```yaml
template:
  - sensor:
      - name: "lia_system_health"
        state: >-
          {% set degraded_fsms = states.binary_sensor
            | selectattr('entity_id', 'match', 'binary_sensor.lia_.*_fsm_degraded')
            | selectattr('state', 'eq', 'on')
            | list | count %}
          {% set offline_sensors = states.sensor
            | selectattr('entity_id', 'match', 'sensor.lia_.*')
            | selectattr('state', 'in', ['unavailable', 'unknown'])
            | list | count %}
          {% set uptime_ok = as_timestamp(now()) - as_timestamp(
              states('sensor.uptime') | default(now())) > 300 %}
          {% if offline_sensors >= 3 or not uptime_ok
                or degraded_fsms >= 2 %}
            critical
          {% elif offline_sensors >= 1 or degraded_fsms >= 1 %}
            warning
          {% else %}
            healthy
          {% endif %}
        attributes:
          degraded_count: >-
            {{ states.binary_sensor
              | selectattr('entity_id', 'match', 'binary_sensor.lia_.*_fsm_degraded')
              | selectattr('state', 'eq', 'on')
              | list | count }}
          offline_count: >-
            {{ states.sensor
              | selectattr('entity_id', 'match', 'sensor.lia_.*')
              | selectattr('state', 'in', ['unavailable', 'unknown'])
              | list | count }}
```

### Watchdog-Automation

```yaml
automation:
  - id: lia_system_watchdog
    alias: "LIA — System Watchdog"
    mode: single
    triggers:
      - trigger: state
        entity_id: sensor.lia_system_health
        to: critical
        not_from: [unavailable, unknown]
    actions:
      - action: persistent_notification.create
        data:
          title: "🚨 LIA System: CRITICAL"
          message: >-
            {{ state_attr('sensor.lia_system_health', 'offline_count') }} Sensor(en) offline,
            {{ state_attr('sensor.lia_system_health', 'degraded_count') }} FSM(s) degraded.
            Bitte pruefen: Einstellungen → Geraete → Batterie / Zigbee-Mesh
          notification_id: "lia_system_critical"
      # OPTIONAL: Mobile Push
      # - action: notify.mobile_app  # DEPLOY
      #   data:
      #     title: "🚨 Smart Home: System-Problem"
      #     message: "Mehrere Sensoren offline. Bitte pruefen."
```

---

## 7. GRACEFUL DEGRADATION

### Sensor-Fallback-Formeln

| Ausgefallener Sensor | Fallback-Quelle | Formel/Methode | Decay |
|---------------------|-----------------|----------------|-------|
| Aussen-Temperatur | weather.home | `states('weather.home')` attr temperature | Kein Decay (Cloud-basiert) |
| Raum-Temperatur | Letzter Wert | `last_valid` Attribut aus Redundanz-Template | Nach 1h → ECO, nach 4h → FROST |
| Fenster-Sensor | Temperatur-Drop | Raum-Temp faellt > 0.5°C/5min → Fenster vermutlich offen | Heuristik, nicht zuverlaessig |
| Wind-Sensor | weather.home | `state_attr('weather.home', 'wind_speed')` | Kein Decay |
| Power-Sensor | — | Kein Fallback moeglich → IDLE | Sofort |
| Feuchte-Sensor | — | Kein Fallback moeglich → IDLE | Sofort |

### Last-Known-Value mit Decay

```yaml
# Pattern: Letzter bekannter Wert mit zeitbasiertem Verfall
template:
  - sensor:
      - name: "lia_XX_RAUM_temp_with_fallback"
        unit_of_measurement: "°C"
        state: >-
          {% set live = states('sensor.XX_RAUM_temperature') %}
          {% if live not in ['unavailable', 'unknown'] %}
            {{ live }}
          {% else %}
            {# Fallback: Letzter guter Wert (gespeichert in input_text) #}
            {% set last = states('input_text.lia_XX_RAUM_last_temp') | float(0) %}
            {% set age_h = (as_timestamp(now()) -
                as_timestamp(states.input_text.lia_XX_RAUM_last_temp.last_changed))
                / 3600 %}
            {% if age_h < 1 %}
              {{ last }}  {# < 1h: Wert noch brauchbar #}
            {% elif age_h < 4 %}
              {{ [last - 1, 16] | max }}  {# 1-4h: konservativ kuehler #}
            {% else %}
              unavailable  {# > 4h: Zu alt, nicht mehr vertrauenswuerdig #}
            {% endif %}
          {% endif %}
```

### Aussen-Temperatur Fallback-Kette

```
1. Dedizierter Aussen-Sensor (sensor.outdoor_temperature)
2. Wetterstation (sensor.netatmo_outdoor_temperature)
3. weather.home Entity (attr: temperature)
4. Letzter bekannter Wert (max 6h alt)
5. Saisonaler Default (Sommer: 20°C, Winter: 0°C, Uebergang: 10°C)
```

```yaml
template:
  - sensor:
      - name: "lia_outdoor_temp_reliable"
        unit_of_measurement: "°C"
        state: >-
          {% set sources = [
            states('sensor.outdoor_temperature'),
            states('sensor.netatmo_outdoor_temperature'),
            state_attr('weather.home', 'temperature') | string
          ] %}
          {% set valid = sources
            | reject('in', ['unavailable', 'unknown', 'None', 'none'])
            | map('float', default=none)
            | reject('none')
            | list %}
          {% if valid %}
            {{ valid[0] | round(1) }}
          {% else %}
            {# Saisonaler Fallback #}
            {% set month = now().month %}
            {% if month in [6, 7, 8] %}20
            {% elif month in [12, 1, 2] %}0
            {% else %}10{% endif %}
          {% endif %}
```

---

## 8. MIGRATION DETECTION

### Problem

User hat 4 einzelne Automationen fuer einen Raum:
1. Taster kurz → Licht an
2. Taster lang → Licht aus
3. Motion → Licht an
4. Timer → Licht aus

Diese 4 koennten 1 FSM sein (weniger Fehler, konsistenter).

### Detection-Heuristik

```
Migration-Kandidat WENN:
  - >= 3 Automationen im selben Raum/Area
  - Gleiche Target-Entity (z.B. light.flur)
  - Verschiedene Trigger (button, motion, timer, schedule)
  - Keine FSM vorhanden (kein input_select.fsm_*)

Empfehlung:
  "Raum 'Flur' hat 4 einzelne Licht-Automationen.
   LIA kann diese in 1 FSM zusammenfuehren:
   - Taster-Steuerung (kurz/lang/doppel)
   - Motion mit automatischem Timeout
   - Manuelle Uebersteuerung
   - Putzlicht-Szene
   Soll ich das Muster 'licht_l2_motion_light_fsm' anwenden?"
```

### lia scan Integration

```
# Pseudocode fuer lia scan room <raum>:
1. Alle Automationen finden die Entities in <raum> targeten
2. Gruppieren nach Target-Domain (light, climate, cover)
3. Wenn Gruppe >= 3 Automationen:
   a. Pruefen ob PATTERN_INDEX ein passendes FSM-Muster hat
   b. Wenn ja: Migration empfehlen
   c. Wenn nein: Manuell zusammenfassen empfehlen
4. Finden: Widersprueche (eine schaltet an, andere aus gleichzeitig)
5. Finden: Redundanzen (gleicher Trigger → gleiche Aktion in 2 Automationen)
```

---

## 9. NEUE ANTI-PATTERNS (AP-27 bis AP-31)

### AP-27: Fehlender DEGRADED-State (HOCH)

```
Problem: FSM ignoriert Sensor-Ausfall komplett. Sensor unavailable →
         FSM bleibt im letzten State, reagiert nicht auf Realitaet.
Severity: HOCH (KRITISCH bei Safety-Domains)
Fix: binary_sensor.lia_*_fsm_degraded + domain-spezifischer Fallback
     (siehe Abschnitt 1)
Erkennung: FSM ohne Degraded-Binary-Sensor. Kein Trigger auf unavailable
           der Eingangs-Sensoren.
```

### AP-28: Unbehandelte externe Eingabe (HOCH)

```
Problem: App/Voice/Physical aendert State (z.B. Temperatur per Alexa).
         FSM weiss nichts davon → ueberschreibt beim naechsten Schedule-Trigger.
Severity: HOCH
Fix: External-Input-Trigger mit context.user_id Check + Override-Timer
     (siehe Abschnitt 3)
Erkennung: FSM ohne Trigger auf die gesteuerte Entity (nur auf Sensoren).
```

### AP-29: Single-Sensor-Dependency (MITTEL)

```
Problem: Gesamte Automation haengt an einem einzelnen Sensor.
         Sensor stirbt → Automation blind.
Severity: MITTEL (HOCH bei Safety-kritischen Sensoren)
Ausnahme: Sensoren die per Design einzeln sind (z.B. ein Power-Sensor pro Geraet).
Fix: Multi-Source-Template mit Fallback-Kette (siehe Abschnitt 5)
Erkennung: Nur ein Sensor als Input fuer eine Entscheidung die
           auch andere Quellen nutzen koennte.
```

### AP-30: Cross-Domain-Konflikt ohne Aufloesung (HOCH)

```
Problem: Heizung sagt BOOST, Lueftung sagt VENTILATING, keine Prioritaet definiert.
         Ergebnis: Heizung heizt gegen offenes Fenster.
Severity: HOCH
Fix: Cross-Domain Priority Matrix + Inter-FSM binary_sensors
     (siehe Abschnitt 2)
Erkennung: Zwei Automationen verschiedener Domains steuern gleichen physischen
           Zustand (z.B. Fenster auf/zu) ohne condition-Check.
```

### AP-31: Button ohne State-Kontext (MITTEL)

```
Problem: Tastendruck fuehrt immer dieselbe Aktion aus, unabhaengig vom
         aktuellen FSM-State.
         Beispiel: Kurzer Druck = immer "Licht an", auch wenn Putzlicht aktiv.
Severity: MITTEL
Fix: Button-Action-Matrix die den aktuellen State beruecksichtigt
     (siehe Abschnitt 4)
Erkennung: Button-Automation ohne Abfrage des aktuellen FSM-State.
```

---

## 10. NEUE PLATTFORMGRENZEN (D-11 bis D-13)

### D-11: state_attr() auf unavailable Entity

```
state_attr('sensor.unavailable_entity', 'temperature') gibt None zurueck,
NICHT "unavailable". Ein Template das nur auf "unavailable" prueft,
bekommt None und behandelt es als gueltigen Wert.

Fix: Immer | default() verwenden:
  {{ state_attr('sensor.x', 'temperature') | default(0) | float(0) }}
  ODER vorher Verfuegbarkeit pruefen:
  {% if not is_state('sensor.x', 'unavailable') %}
```

### D-12: Voice Assistant setzt climate.set_temperature ohne FSM

```
Google Home / Alexa ruft climate.set_temperature direkt auf.
Kein Event, kein Trigger — nur ein State-Change auf dem climate-Entity.

Die FSM sieht diesen Change NICHT als Trigger (FSM triggert auf
input_select, nicht auf climate-Entity).

Fix: Zusaetzlicher state-Trigger auf climate-Entity attribute temperature
     mit context.user_id Check (siehe Abschnitt 3).
```

### D-13: Zigbee-Mesh-Recovery mit altem State

```
Zigbee-Geraet verliert Verbindung (Batterie leer, Mesh-Problem).
Nach Recovery meldet es den STATE VOM ZEITPUNKT DES AUSFALLS.

Beispiel: Fenster war offen bei Ausfall → Fenster wurde manuell
geschlossen → Sensor kommt zurueck → meldet "offen" (alter State).

Fix: Nach Verlassen von unavailable (Trigger: from: unavailable):
  1. 5s warten (Geraet aktualisiert internen State)
  2. Dann erst State verwenden
  3. Bei kritischen Sensoren: Plausibilitaetscheck
     (war letzte Aenderung > 24h her? → manuell pruefen lassen)

Referenz-Snippet:
  triggers:
    - trigger: state
      entity_id: binary_sensor.XX_fenster
      from: unavailable
      not_from: []  # Explizit: VON unavailable triggern
  actions:
    - delay:
        seconds: 5  # D-13: Geraet aktualisiert internen State
    - variables:
        offline_hours: >-
          {{ ((as_timestamp(now()) - as_timestamp(
               trigger.from_state.last_changed)) / 3600) | round(1) }}
    - choose:
        - conditions: "{{ offline_hours > 24 }}"
          sequence:
            - action: persistent_notification.create
              data:
                title: "Sensor zurueck — State pruefen"
                message: >-
                  {{ trigger.entity_id }} war {{ offline_hours }}h offline.
                  Aktueller State: {{ states(trigger.entity_id) }}
                  → Bitte manuell pruefen (D-13: State kann veraltet sein).
```

---

## 11. ERWEITERTE VALIDIERUNGS-CHECKLISTE (v1.1)

Zusaetzlich zu v1.0 Checkliste:

```
[ ] DEGRADED binary_sensor vorhanden (ab L1)
[ ] Fallback-Verhalten fuer jeden Input-Sensor definiert
[ ] Cross-Domain-Conditions wo relevant (Safety, Security Override)
[ ] External-Input-Trigger mit context.user_id Check (ab L1)
[ ] Override-Timer fuer manuelle Eingriffe
[ ] Button-Bridge mit normalisierter Aktion (wenn Taster vorhanden)
[ ] Sensor-Health-Automation fuer kritische Sensoren
[ ] Kein Single-Sensor-Dependency bei Safety-Entscheidungen
[ ] Zigbee-Recovery-Delay bei unavailable→available Transition
[ ] state_attr() immer mit | default() Fallback
```

---

## 12. HINWEIS ZU BEISPIELEN

Alle YAML-Snippets in diesem Patch sind **Fragmente**, keine vollstaendigen Muster.
Sie zeigen die LOGIK, nicht das komplette YAML-Package.

Fuer vollstaendige, deploybare Implementierungen → siehe die Muster in
`Tools/templates/` (z.B. `helper_external_override.yaml`, `helper_button_bridge.yaml`).

Die Fragmente MUESSEN im Kontext eines vollstaendigen Musters gelesen werden,
das alle v1.0-Pflichtregeln erfuellt (homeassistant_started ab L1, mode:, id:, etc.).

## 13. RUECKWAERTSKOMPATIBILITAET

- Alle v1.0 Regeln bleiben gueltig
- DEGRADED ist optional fuer L0, empfohlen ab L1, Pflicht ab L2
- Cross-Domain ist optional fuer Single-Domain, Pflicht bei Multi-Domain
- External-Input ist optional fuer L0, empfohlen ab L1
- Button-Mapping ist optional (nur wenn Taster vorhanden)
- Sensor-Redundanz ist optional fuer L0, empfohlen ab L1 fuer Safety
- Watchdog ist empfohlen, nicht Pflicht

**Neue Pflicht-Regeln (nicht optional):**
- AP-27 (DEGRADED): Ab L2 Pflicht
- AP-28 (External Input): Ab L1 Pflicht wenn climate/light Entity gesteuert
- D-11 (state_attr default): Immer Pflicht
- D-13 (Zigbee Recovery): Immer Pflicht bei Zigbee-Geraeten
