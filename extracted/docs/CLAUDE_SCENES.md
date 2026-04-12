# CLAUDE_SCENES.md — Szenen & Routinen
<!-- lily-agent · Tiered Loading · laden bei Szenen/Routinen/Anwesenheit -->

## Coming/Leaving Home

### Person-Trigger (HA 2026.x purpose-specific)
```yaml
trigger:
  - trigger: person
    event: enters_home
    entity_id: person.bewohner
  - trigger: person
    event: leaves_home
    entity_id: person.bewohner
```

### Vakanz-Timer (Briefkasten-Problem)
⚠️ **Anti-Pattern:** Sofort auf `not_home` reagieren.
```yaml
# Korrekt: 5 Minuten Verzögerung
trigger:
  - trigger: state
    entity_id: person.bewohner
    to: "not_home"
    for: "00:05:00"
```

### Mehrere Personen — letzter geht aus
```yaml
condition:
  - condition: template
    value_template: >
      {{ states.person | selectattr('state', 'eq', 'home') | list | count == 0 }}
```

---

## Gute-Nacht / Aufsteh-Routine

### input_boolean als Nacht-Modus
```yaml
input_boolean:
  nacht_modus:
    name: "Nacht-Modus aktiv"
    icon: mdi:weather-night
```

### Wecker → Licht langsam hell
```yaml
trigger:
  - trigger: state
    entity_id: sensor.phone_next_alarm
    to: "off"
action:
  - action: light.turn_on
    target:
      area_id: schlafzimmer
    data:
      brightness_pct: 1
      transition: 0
  - delay: "00:01:00"
  - action: light.turn_on
    target:
      area_id: schlafzimmer
    data:
      brightness_pct: 100
      transition: 300
```

---

## Multi-Device-Szenen

### Scene vs Script vs Automation
| Typ | Wann | Einschränkungen |
|-----|------|-----------------|
| `scene` | Licht-Stimmungen | kein if/else, kein Timer |
| `script` | Wiederverwendbare Abläufe | kein Trigger |
| `automation` | Event-gesteuert | komplexer |

### Szene erstellen
```yaml
# /config/scenes.yaml
- name: "Wohnzimmer Film"
  entities:
    light.wohnzimmer:
      state: on
      brightness: 50
      color_temp: 370
```

### Szene aufrufen mit Transition
```yaml
action: scene.turn_on
target:
  entity_id: scene.wohnzimmer_film
data:
  transition: 2
```

⚠️ **Anti-Pattern:** Szene überschreibt manuelle Einstellungen.

---

## Urlaub & Anwesenheitssimulation

### Random-Timer-Pattern
```yaml
trigger:
  - trigger: time_pattern
    minutes: "/15"
condition:
  - condition: state
    entity_id: input_boolean.urlaub_modus
    state: "on"
  - condition: template
    value_template: "{{ range(0, 100) | random < 30 }}"
action:
  - action: light.toggle
    target:
      area_id: wohnzimmer
```

### Kalender-Integration
```yaml
trigger:
  - trigger: calendar
    event: start
    entity_id: calendar.urlaub
action:
  - action: input_boolean.turn_on
    target:
      entity_id: input_boolean.urlaub_modus
```

---

## Tages-Routinen

### Workday-Sensor + Time-Trigger
```yaml
trigger:
  - trigger: time
    at: "07:00:00"
condition:
  - condition: state
    entity_id: binary_sensor.workday_sensor
    state: "on"
```

### Wochentag-Filter
```yaml
condition:
  - condition: time
    weekday: [mon, tue, wed, thu, fri]
```

⚠️ **Anti-Pattern:** Starre Uhrzeiten ohne Kontext-Check.
Lösung: immer `workday_sensor` oder `input_boolean.wochenmodus` als Condition.

---

*CLAUDE_SCENES.md · lily-agent · SmarthomeLily · GPL v3*
