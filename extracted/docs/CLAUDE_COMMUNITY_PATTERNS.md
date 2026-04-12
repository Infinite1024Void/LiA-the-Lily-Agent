# LiA — Community Blueprint Patterns (Echter Code)
<!-- Quellcode aus 17 Top-Community-Blueprints gelesen und analysiert.
     Stand: 2026-03-31 · lily-agent
     Autoren: Blackshome, sbyx, panhans, hvorragend (CCA), mdegat01,
              storeman, niemyjski, Mr-Groch -->

---

## Quellen (17 Blueprints, echter Quellcode)

| # | Blueprint | Autor | LOC |
|---|-----------|-------|-----|
| 01 | Sensor Light v8.5 | Blackshome | 10.033 |
| 02 | Low Battery Notifications & Actions | Blackshome | 2.187 |
| 03 | Low Battery Detection | sbyx | 76 |
| 04 | Advanced Heating Control | panhans | 3.953 |
| 05 | Cover Control Automation (CCA) | hvorragend | 6.089 |
| 06 | Appliance Notifications | Blackshome | 2.234 |
| 07 | Bathroom Humidity Fan | Blackshome | 3.869 |
| 08 | Wake-up Light Sunrise | sbyx | 178 |
| 09 | Sensor Light Add-On (Media Player) | Blackshome | 2.369 |
| 10 | Smart Light | Blackshome | 8.019 |
| 11 | Manual Light Control | Blackshome | 2.358 |
| 12 | Appliance Finished | sbyx | 89 |
| 13 | Holiday Away Lighting | Blackshome | 2.881 |
| 14 | Motion + Illuminance | storeman | 181 |
| 15 | Update Notifications | mdegat01 | 427 |
| 16 | Z2M Offline Detection | Mr-Groch | ~70 |
| 17 | Camera Snapshot on Motion | niemyjski | ~50 |

---

## PATTERN 1: `triggers:` (Plural) — neue HA-Syntax ab 2024.10

Smart Light, Manual Light und Holiday Lighting nutzen alle neue Syntax:

```yaml
# ALT (noch gültig):
trigger:
  - platform: state
    ...

# NEU (ab HA 2024.10 — Blackshome Standard):
triggers:
  - trigger: state
    id: "t0"
    entity_id: !input entity_input
    from: "off"
    to: "on"
  - trigger: numeric_state
    id: "t2"
    entity_id: sun.sun
    attribute: elevation
    below: !input sun_elevation
```

**LiA-Konsequenz:** Neue LiA-Templates auf `triggers:` / `trigger:` (statt `platform:`) umstellen. Alte Syntax funktioniert noch, wird aber deprecated.

---

## PATTERN 2: Trigger-ID Bypass (Blackshome-Standard)

Alle Blackshome-Blueprints nutzen dedizierte Trigger-IDs für Bypass — kein `context.parent_id`:

```yaml
triggers:
  - trigger: state
    id: "t5_on"
    entity_id: !input bypass_lights_on
    from: "off"
    to: "on"
  - trigger: state
    id: "t5_off"
    entity_id: !input bypass_lights_off
    from: "off"
    to: "on"
  - trigger: state
    id: "t5_stop"
    entity_id: !input bypass_lights_stop
    from: "off"
    to: "on"

action:
  - choose:
      - conditions:
          - condition: trigger
            id: t5_on
        sequence:
          - action: light.turn_on
            target: !input light_switch
```

**LiA-Regel:** L0/L1 Blueprint → Trigger-ID. L2+ FSM → `context.parent_id` + MANUAL_ON/MANUAL_OFF.

---

## PATTERN 3: Sun Elevation — Rising vs. Falling Schwellen

**Referenz-Pattern aus Community. Nutzbar als Vorlage fuer Shading-Templates:**

```yaml
# Quelle: Sensor Light v8.5 + Smart Light (Blackshome)
# Gleicher Code in beiden — Standard-Pattern

trigger_options_on: >
  {% set result = true %}
  {% if 'sun_falling' in include_sun and 'sun_rising' in include_sun %}
    {% set sun_falling_condition = is_state_attr('sun.sun', 'rising', false)
       and state_attr('sun.sun', 'elevation') <= sun_elevation | float(90) %}
    {% set sun_rising_condition = is_state_attr('sun.sun', 'rising', true)
       and state_attr('sun.sun', 'elevation') <= sun_elevation_rising | float(90) %}
    {% set result = result and (sun_falling_condition or sun_rising_condition) %}
  {% endif %}
  {{ result }}
```

Als Trigger: `numeric_state` auf `sun.sun` Attribut `elevation` — aber mit zwei getrennten Schwellen:

```yaml
triggers:
  # Sonne geht unter (falling) → unter sun_elevation
  - trigger: numeric_state
    id: "t2"
    entity_id: sun.sun
    attribute: elevation
    below: !input sun_elevation
  # Sonne geht auf (rising) → über sun_elevation_rising (höherer Wert)
  - trigger: numeric_state
    id: "t3"
    entity_id: sun.sun
    attribute: elevation
    above: !input sun_elevation_rising
```

---

## PATTERN 4: Dynamic Lighting — LUX → Brightness (lineare Interpolation)

**Smart Light (Blackshome) — vollständiger Algorithmus:**

```yaml
dynamic_brightness_pct: >
  {% set lux = states(dynamic_lighting_lux_sensor) | float %}
  # Lineare Interpolation: slope = Δbrightness / Δlux
  {% set slope = (dynamic_lighting_min_brightness - dynamic_lighting_max_brightness)
                 / (dynamic_lighting_max_lux - dynamic_lighting_min_lux) %}
  {% set ak = ((slope * dynamic_lighting_min_lux) * -1) + dynamic_lighting_max_brightness %}
  # Aktuelle Helligkeit aller Lichter (Durchschnitt)
  {% set lp = (expand(light_entities)
               | map(attribute='attributes.brightness')
               | reject('equalto', None)
               | sum | float(default=255) / 255 * 100
               / (expand(light_entities) | list | length)) | round(0) %}
  # Ziel-Helligkeit aus LUX berechnen
  {% if lux <= dynamic_lighting_min_lux %}
    {% set bv = dynamic_lighting_max_brightness %}
  {% elif lux >= dynamic_lighting_max_lux %}
    {% set bv = dynamic_lighting_min_brightness %}
  {% else %}
    {% set bv = ((slope * lux) + ak) | round(1) %}
  {% endif %}
  # Dead Zone: keine Änderung wenn Differenz zu klein (Anti-Flapping)
  {% if (bv > lp) and (bv - lp) <= dynamic_lighting_dead_zone %}
    {% set bv = lp %}
  {% elif (lp > bv) and (lp - bv) <= dynamic_lighting_dead_zone %}
    {% set bv = lp %}
  # Step Value: nicht springen, sondern schrittweise anpassen
  {% elif bv > (lp + dynamic_lighting_step_value) %}
    {% set bv = lp + dynamic_lighting_step_value %}
  {% elif bv < (lp - dynamic_lighting_step_value) %}
    {% set bv = lp - dynamic_lighting_step_value %}
  {% endif %}
  {{ bv | round(0) }}
```

**3 Anti-Flapping-Mechanismen:** Dead Zone + Step Value + Repeat-Loop mit `until: light off`.

---

## PATTERN 5: Dim Before Off — Exakter Code

```yaml
variables:
  dim_before_off_factor: "{{ 1 - (dim_before_off_pct | float(50) / 100) }}"

action:
  - action: light.turn_on
    target: !input light_switch
    data:
      brightness_pct: >
        {{ (state_attr(light, 'brightness') | int(255)
            * dim_before_off_factor / 2.55) | int }}
      transition: 2

  - wait_for_trigger:
      - trigger: state
        entity_id: !input motion_trigger
        to: "on"
    timeout:
      seconds: !input dim_before_off_time_delay

  - if:
      - "{{ wait.trigger is none }}"
    then:
      - action: light.turn_off
        target: !input light_switch
        data:
          transition: !input light_transition_off
    else:
      - action: light.turn_on
        target: !input light_switch
        data:
          brightness_pct: !input light_brightness
```

---

## PATTERN 6: Timer Helper als Grace Period (Manual Light)

Manual Light nutzt `timer.*` Entity als Grace Period — **korrekte Verwendung ohne AP-15-Problem:**

```yaml
# timer.cancel immer VOR timer.start — kein phantom active→idle Event
action:
  - choose:
      - alias: "Cancel grace period if bypass pressed during countdown"
        conditions:
          - condition: state
            entity_id: !input grace_period_timer_helper
            state: 'active'
        sequence:
          - action: timer.cancel
            entity_id: !input grace_period_timer_helper

  # Timer starten
  - action: timer.start
    entity_id: !input timer_helper
    data:
      duration:
        minutes: !input bypass_auto_off_delay

  # Auf timer.finished Event warten (NICHT auf state idle)
  - wait_for_trigger:
      - trigger: event
        event_type: timer.finished
        event_data:
          entity_id: !input timer_helper
```

**AP-15-Kompatibilität:** `wait_for_trigger` auf `timer.finished` Event — nicht auf `state: idle`. Verhindert Phantom-Events durch `timer.cancel`.

---

## PATTERN 7: Persons-Home mit Hysterese (panhans AHC)

```yaml
somebody_is_home: >
  {% set persons_home = state_attr('zone.home','persons')
                        | select('in', input_persons) | list %}
  {% set devices_home = input_persons
                        | select('is_state','home') | expand
                        | selectattr('domain', 'eq', 'device_tracker') | list %}
  {{ (persons_home + devices_home)
     | expand
     | selectattr('last_changed', '<=', on_time_delta)
     | list | count > 0 }}

# Proximity-aware: Heizt bevor Person zuhause ist
is_anybody_home_or_proximity: >
  {{ is_anybody_home or state_proximity_way_home or state_proximity_arrived }}
```

---

## PATTERN 8: Custom Event statt delay — queued mode (panhans AHC)

```yaml
trigger:
  - trigger: event
    event_type: ahc_delay_event
    id: delayed_call_temperature_change
    event_data:
      automation: "{{ this.entity_id }}"

# Statt delay: feuert eigenes Event → Automation endet, neu-Trigger startet sie
action:
  - event: ahc_delay_event
    event_data:
      automation: "{{ this.entity_id }}"
```

---

## PATTERN 9: Liming Protection TRV (panhans AHC)

```yaml
# TRV-Ventil regelmäßig bewegen gegen Kalk-Festsetzen
action:
  - if:
      - "{{ trigger.id == 'temperature_change_liming_protection_on' }}"
    then:
      - action: climate.set_temperature
        data:
          entity_id: "{{ thermostat }}"
          temperature: "{{ target_temp + 2 }}"
      - delay: "00:00:30"
      - action: climate.set_temperature
        data:
          entity_id: "{{ thermostat }}"
          temperature: "{{ target_temp }}"
```

---

## PATTERN 10: input_text als JSON-State-Store (CCA)

```yaml
# input_text Helper: 254 Zeichen (manuell anlegen)
variables:
  helper_json: >
    {% if states(cover_status_helper) not in ['unknown', 'unavailable', ''] %}
      {{ states(cover_status_helper) | from_json }}
    {% else %}
      {{
        {
          'open':    {'a': false, 't': 0},
          'close':   {'a': false, 't': 0},
          'shading': {'a': false, 't': 0, 'p': 0},
          'manual':  {'a': false, 't': 0},
          'v': 5,
          't': as_timestamp(now()) | round(0)
        } | tojson | from_json
      }}
    {% endif %}

  helper_status:
    open:    "{{ helper_json.open.a | default(false) | bool }}"
    shading: "{{ helper_json.shading.a | default(false) | bool }}"

# Speichern:
action:
  - action: input_text.set_value
    data:
      entity_id: !input cover_status_helper
      value: >
        {{ dict(helper_json,
             open={'a': true, 't': as_timestamp(now()) | round(0)},
             close={'a': false, 't': 0}
           ) | tojson }}
```

**LiA-Konsequenz:** Für L2+ mit >5 States oder Timestamp-Metadaten `input_text+JSON` statt `input_select`.

---

## PATTERN 11: Awning-Inversion (CCA)

```yaml
is_awning: "{{ cover_type == 'awning' }}"
position_comparisons:
  current_above_open: >
    {{ current_position < open_position if is_awning
       else current_position > open_position }}
  current_above_shading: >
    {{ current_position < shading_position if is_awning
       else current_position > shading_position }}
```

---

## PATTERN 12: Appliance Power Tracking (Blackshome — Appliance Notifications)

Vollständiges Tracking: Laufzeit + kWh + Kosten + Zyklen + Service-Erinnerung:

```yaml
variables:
  # Startzeit als Unix-Timestamp in Variable speichern
  start_time: "{{ now().timestamp() }}"

# Nach Fertigstellung:
action:
  # Laufzeit berechnen
  - variables:
      run_time: "{{ (now().timestamp() - start_time) | int }}"
      hh: "{{ (run_time // 3600) | int }}"
      mm: "{{ ((run_time % 3600) // 60) | int }}"
      ss: "{{ (run_time % 60) | int }}"
      total_run_time: "{{ '%02d:%02d:%02d' | format(hh, mm, ss) }}"

  # Laufzeit in input_text persistieren
  - action: input_text.set_value
    target:
      entity_id: !input runtime_tracking_helper
    data:
      value: "{{ total_run_time }}"

  # Zyklenzähler erhöhen
  - action: counter.increment
    target:
      entity_id: !input cycle_counter_helper

  # Service-Erinnerung wenn Zyklenzahl erreicht
  - choose:
      - conditions:
          - "{{ states(service_reminder_counter_helper) | int >= service_reminder_cycles | int }}"
        sequence:
          - action: notify.mobile_app_device
            data:
              title: "🔧 Service fällig"
              message: "{{ service_reminder_end_message }}"
```

---

## PATTERN 13: Watchdog für hängende Automationen (Blackshome)

```yaml
# Appliance Notifications: Watchdog verhindert endlos laufende Automationen
include_watchdog: !input include_watchdog
watchdog_timeframe: !input watchdog_timeframe

# Im wait_for_trigger:
- wait_for_trigger:
    - trigger: numeric_state
      entity_id: !input power_sensor
      below: !input finishing_threshold
  timeout:
    hours: !input watchdog_timeframe
  continue_on_timeout: true  # Läuft durch auch ohne Trigger

# Nach Wait:
- if:
    - "{{ wait.trigger is none }}"  # Timeout abgelaufen
  then:
    - action: notify.mobile_app_device
      data:
        message: "⚠️ Watchdog: Automation hat nicht wie erwartet geendet"
```

---

## PATTERN 14: List Shuffle in Jinja2 (Holiday Lighting)

Fisher-Yates Shuffle komplett in Jinja2 — kein Python:

```yaml
entities_shuffled: >
  {% set shuffled_list = namespace(x = entities) %}
  {% for current_index in range(shuffled_list.x | length - 1, 0, -1) %}
    {% set swap_index = range(0, current_index + 1) | random %}
    {% if swap_index != current_index %}
      {% set shuffled_list.x = shuffled_list.x[:swap_index]
                                + [shuffled_list.x[current_index]]
                                + shuffled_list.x[swap_index + 1:current_index]
                                + [shuffled_list.x[swap_index]]
                                + shuffled_list.x[current_index + 1:] %}
    {% endif %}
  {% endfor %}
  {{ shuffled_list.x }}
```

**Random Delay zwischen Lights:**
```yaml
- delay: >
    {% if random_on_delay > 0 %}
      {{ range(1, random_on_delay + 1) | random }}
    {% else %}
      0
    {% endif %}
```

---

## PATTERN 15: Z2M Offline Detection — last_seen Iterator

```yaml
# Quelle: Mr-Groch (z2m_offline.yaml)
variables:
  sensors: >-
    {% set result = namespace(sensors=[]) %}
    {% for state in states.sensor
       | rejectattr('attributes.device_class', 'undefined')
       | selectattr('attributes.device_class', '==', 'timestamp') %}
      {% if 'last_seen' in state.entity_id
         and not state.entity_id in exclude.entity_id
         and (states(state.entity_id) == 'unavailable'
              or (as_timestamp(now()) - as_timestamp(states(state.entity_id)))
                 > ((hours | int) * 60 * 60)) %}
        {% set result.sensors = result.sensors
           + [state.name | regex_replace(find=' last seen', replace='')
              ~ ' (' ~ relative_time(strptime(states(state.entity_id),
                '%Y-%m-%dT%H:%M:%S%z', 'unavailable')) ~ ')'] %}
      {% endif %}
    {% endfor %}
    {{ result.sensors | join(', ') }}

trigger:
  - trigger: time
    at: !input time
condition:
  - "{{ sensors != '' and (day | int == 0 or day | int == now().isoweekday()) }}"
action:
  - choose: []
    default: !input actions
```

**Key:** `regex_replace` für Sensor-Namen-Bereinigung + `relative_time(strptime(...))` für human-readable Zeitangabe.

---

## PATTERN 16: Camera Snapshot — Dual-Write (aktuell + Archiv)

```yaml
# Immer zwei Snapshots: current (überschrieben) + archiv (timestamped)
variables:
  archive_file: !input archive_file
  # Default: '/media/CAM/archive/motion_{{ now().strftime("%Y%m%d-%H%M%S") }}.jpg'

action:
  - delay: '{{ delay }}'  # Optional warten (Kamera braucht Zeit zum Fokussieren)
  - service: camera.snapshot
    data:
      filename: !input file         # Überschreibt immer: last_motion.jpg
  - service: camera.snapshot
    data:
      filename: !input archive_file  # Archiv mit Timestamp
```

**LiA-Konsequenz:** `lia review` kann auf fehlende Archivstrategie bei camera.snapshot hinweisen.

---

## PATTERN 17: Actionable Notification + todo.add_item (Low Battery Actions)

```yaml
# Notification mit Aktions-Buttons senden
- action: notify.mobile_app_device
  data:
    title: "🪫 Low Battery"
    message: "{{ sensors }}"
    data:
      actions:
        - action: "ADD_TODO"
          title: "Zur To-Do Liste"
        - action: "CANCEL"
          title: "Abbrechen"

# Auf Button-Klick warten
- wait_for_trigger:
    - trigger: event
      event_type: mobile_app_notification_action
      event_data:
        action: "ADD_TODO"
  timeout: "01:00:00"
  continue_on_timeout: false

# Todo-Eintrag anlegen
- if:
    - "{{ wait.trigger.event.data.action == 'ADD_TODO' }}"
  then:
    - action: todo.add_item
      data:
        item: "{{ notify_title }}"
        description: "{{ sensors }}"
      target:
        entity_id: !input to_do_list
```

---

## PATTERN 18: choose:[]/default: für optionale Actions (sbyx)

Standard in allen sbyx Blueprints — eleganteste Lösung für optionale Actions:

```yaml
# Leeres choose: fällt immer in default: → optional Actions ohne if-Bedingung
action:
  - choose: []
    default: !input pre_actions      # Läuft nur wenn User etwas eingegeben hat

  - wait_for_trigger:
      - trigger: numeric_state
        entity_id: !input power_sensor
        below: !input finishing_threshold
        for:
          minutes: !input finishing_hysteresis

  - choose: []
    default: !input actions          # Fertig-Aktion
```

---

## PATTERN 19: Tick-Loop Sunrise — sbyx Wake-up Light

```yaml
variables:
  seconds: "{{ float(sunrise_duration) * 60 }}"
  range_brightness: "{{ float(end_brightness) - float(start_brightness) }}"
  tick_time: "{{ float(seconds) / float(range_brightness) }}"  # Wartezeit pro Stufe
  start_mired: "{{ state_attr(light_entity, 'max_mireds') }}"   # Warmweiß
  end_mired: "{{ [state_attr(light_entity, 'min_mireds') | int(0), min_mired | int(0)] | max }}"

action:
  - repeat:
      while:
        - "{{ 0 < time_to_alarm <= float(seconds) }}"
      sequence:
        - delay: "{{ tick_time }}"
        - action: light.turn_on
          data:
            brightness: >
              {{ (float(end_brightness)
                  - float(range_brightness) * time_remaining / float(seconds))
                 | int(0) }}
            color_temp: >
              {{ (float(end_mired)
                  + (float(start_mired) - float(end_mired)) * time_remaining / float(seconds))
                 | int(0) }}
          entity_id: !input light_entity
```

---

## PATTERN 20: Notification Data Builder (dict-Akkumulation)

Low Battery Actions baut Notification-Data schrittweise per `dict()`:

```yaml
variables:
  message_data: >
    {% set message = namespace(data={}) %}
    {% set message.data = dict(message.data, title=notify_title, message=notify_message) %}
    {% if notify_id != [] %}
      {% set message.data = dict(message.data, **{'notification_id': notify_id}) %}
    {% endif %}
    {% if notify_channel != [] %}
      {% set message.data = dict(message.data, **{'channel': notify_channel}) %}
    {% endif %}
    {% if actions | length > 0 %}
      {% set message.data = dict(message.data, **{'actions': actions}) %}
    {% endif %}
    {{ message.data }}

action:
  - action: !input notify_device
    data: "{{ message_data }}"
```

---

## LiA-Konsequenzen Gesamt

| Pattern | Quelle | LiA-Update |
|---------|--------|-----------|
| `triggers:` Plural-Syntax | Blackshome alle | Alle neuen Templates |
| Trigger-ID Bypass | Blackshome | L0 Blueprint-Standard |
| Sun Rising/Falling Schwellen | Blackshome | `cover_l2_shading_fsm.yaml` + `CLAUDE_FSM.md` |
| LUX→Brightness linear | Smart Light | `lia review` Gap-Hint |
| Dead Zone + Step Value | Smart Light | Anti-Flapping Pattern |
| Dim Before Off | Sensor Light | `CLAUDE_FSM.md` |
| Timer als Grace Period | Manual Light | `CLAUDE_FSM.md` AP-15-safe |
| `timer.finished` Event | Manual Light | AP-15 Fix |
| Persons-Home Hysterese | panhans AHC | `CLAUDE_HEATING.md` |
| Custom Event statt delay | panhans AHC | `CLAUDE_HEATING.md` queued |
| Liming Protection | panhans AHC | `CLAUDE_HEATING.md` TRV |
| input_text JSON-Store | CCA | Neue Arch-Option L2+ |
| Awning-Inversion | CCA | `cover_l2_shading_fsm.yaml` |
| Power Tracking komplett | Appliance Notifications | `CLAUDE_APPLIANCE.md` |
| Watchdog für Timeouts | Appliance Notifications | `CLAUDE_APPLIANCE.md` |
| Fisher-Yates Shuffle | Holiday Lighting | Jinja2-Pattern |
| Random Delay | Holiday Lighting | Presence Simulation |
| Z2M last_seen Iterator | Mr-Groch | `lia diagnose` Erweiterung |
| Camera Dual-Write | niemyjski | `lia review` Hinweis |
| Actionable + todo.add_item | Low Battery Actions | `l0_notify_multi_channel.yaml` |
| choose:[]/default: | sbyx | Alle LiA Blueprint-Templates |
| Tick-Loop Sunrise | sbyx | Wake-up Template |
| Dict-Akkumulation Notify | Low Battery Actions | Notification-Builder Pattern |

---

*lily-agent — Echter Code aus 17 Top-Community-Blueprints*
*SmarthomeLily — GPL v3*
