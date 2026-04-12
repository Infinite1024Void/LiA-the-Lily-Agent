# LIA — Alarm & Sicherheit Domänen-Referenz
<!-- Tiered Loading: wird geladen bei Alarm-/Sicherheits-/Wasserleck-/Rauch-Aufgaben -->
<!-- CLAUDE_SECURITY.md v1.0 · lily-agent · 2026-03-30 -->
<!-- Quellen: HA Community, Reddit r/homeassistant, simon42 Community, homematic-forum.de -->

## Drei Sicherheits-Kategorien

| Kategorie | Beispiele | Reaktionszeit | Aktor-Typ |
|-----------|-----------|---------------|-----------|
| **Lebensschutz** | Rauch, CO, Gas | sofort (Sekunden) | Sirene + Critical Notification |
| **Wasserschutz** | Leck, Überschwemmung | schnell (Sekunden) | Absperrventil + Notification |
| **Einbruchschutz** | Tür, Fenster, Bewegung | kontextabhängig (Modus) | Sirene + Kamera + Notification |

**Grundregel:** Lebensschutz ist IMMER aktiv — unabhängig von Alarm-Modus.
Wasserschutz ist IMMER aktiv — Wasser kennt keinen Urlaub.
Einbruchschutz ist MODUS-abhängig (HOME/AWAY/NIGHT/DISARMED).

## UC-S01: Wasserleck-Alarm (L0 — kein FSM nötig)

**Das meistgewünschte Alarm-Feature in allen Foren.**

### Sensor-Hardware

| Sensor | Protokoll | Besonderheiten |
|--------|-----------|----------------|
| Aqara Water Leak (SJCGQ11LM) | Zigbee | Günstig, zuverlässig, kleine Bauform |
| SONOFF SNZB-02P + externer Probe | Zigbee | Temperatur+Feuchte+Leck kombiniert |
| Shelly Flood | WiFi | Temperatur-Sensor integriert |
| Govee H5054 | 433MHz (rtl_433) | Günstigste Bulk-Option, braucht SDR-Dongle |
| HmIP-SWD | HmIP 868MHz | Homematic-Ökosystem |

**Placement:** Unter Waschmaschine, Spülmaschine, Waschtisch, WC-Anschluss,
Warmwasserspeicher, Heizungsanlage. Bodenkontakt erforderlich.

### Automation — Multi-Sensor mit Critical Notification

```yaml
alias: "Wasserleck Alarm"
description: "Sofort-Notification bei Wasserleck"
mode: parallel
max: 10
trigger:
  - trigger: state
    entity_id:
      - binary_sensor.waschmaschine_water_leak
      - binary_sensor.spuelmaschine_water_leak
      - binary_sensor.bad_water_leak
      - binary_sensor.heizraum_water_leak
    to: "on"
    not_from:
      - unavailable
      - unknown
action:
  - action: notify.notify
    data:
      title: "⚠️ WASSERLECK ERKANNT"
      message: >
        {{ trigger.to_state.attributes.friendly_name }}
        um {{ now().strftime('%H:%M') }}.
        Sofort prüfen!
      data:
        push:
          sound:
            name: default
            critical: 1
            volume: 1.0
        tag: "water_leak_{{ trigger.entity_id }}"
```

### Anti-Pattern AP-S01: Kein `critical: 1` auf iOS

iOS unterdrückt Notifications im Stumm-/Fokus-Modus.
`critical: 1` umgeht das — **Pflicht für Lebensschutz und Wasserschutz.**

### Eskalation: Wiederholung bis Sensor trocken

```yaml
alias: "Wasserleck Eskalation"
description: "Wiederholte Notification alle 5 Minuten bis Sensor trocken"
mode: single
trigger:
  - trigger: state
    entity_id:
      - binary_sensor.waschmaschine_water_leak
      - binary_sensor.spuelmaschine_water_leak
    to: "on"
    not_from:
      - unavailable
      - unknown
action:
  - repeat:
      while:
        - condition: state
          entity_id: "{{ trigger.entity_id }}"
          state: "on"
      sequence:
        - action: notify.notify
          data:
            title: "⚠️ WASSERLECK AKTIV"
            message: >
              {{ state_attr(trigger.entity_id, 'friendly_name') }}
              — seit {{ relative_time(trigger.to_state.last_changed) }}.
            data:
              push:
                sound:
                  name: default
                  critical: 1
                  volume: 1.0
              tag: "water_leak_escalation"
        - delay: "00:05:00"
  - action: notify.notify
    data:
      title: "✅ Wasserleck beendet"
      message: >
        {{ state_attr(trigger.entity_id, 'friendly_name') }} wieder trocken.
      data:
        tag: "water_leak_escalation"
```

### Optional: Absperrventil

```yaml
# ⚠️ WARNUNG: Dieser Aktor steuert ein physisches Wasserventil.
# Bei Fehlauslösung kein Wasser im Haus. Nur mit manueller Override-Möglichkeit.
action:
  - action: valve.close
    target:
      entity_id: valve.hauptwasser
```

Absperrventile (z.B. Grohe Sense Guard, HmIP-FSA) kosten 200–400€.
Nur sinnvoll wenn die Konsequenz eines Lecks teurer ist (Parkett, Keller, Urlaub).

## UC-S02: Rauch-/CO-Alarm (L0 — immer aktiv)

### Sensor-Hardware

| Sensor | Protokoll | Besonderheiten |
|--------|-----------|----------------|
| HmIP-SWSD | HmIP 868MHz | Sirene integriert, vernetzbar |
| Heiman HS3SA | Zigbee | Günstig, Sirene integriert |
| Aqara Smoke Alarm (JY-GZ-03AQ) | Zigbee | Display, Temperatur |
| Nest Protect | WiFi (Cloud) | Cloud-Abhängigkeit — nicht empfohlen |

**Grundregel:** Der physische Rauchmelder meldet IMMER lokal.
HA-Automation ist ZUSÄTZLICH — nie als Ersatz für die eingebaute Sirene.

### Automation — Rauchmelder-Kette

```yaml
alias: "Rauchmelder Alarm"
description: "Notification + Fluchtweg-Beleuchtung bei Raucherkennung"
mode: parallel
max: 10
trigger:
  - trigger: state
    entity_id:
      - binary_sensor.rauchmelder_flur_smoke
      - binary_sensor.rauchmelder_kueche_smoke
      - binary_sensor.rauchmelder_schlafzimmer_smoke
    to: "on"
    not_from:
      - unavailable
      - unknown
action:
  - parallel:
      - action: notify.notify
        data:
          title: "🔥 RAUCH ERKANNT"
          message: >
            {{ trigger.to_state.attributes.friendly_name }}
            um {{ now().strftime('%H:%M') }}.
            SOFORT PRÜFEN — Fluchtweg sichern!
          data:
            push:
              sound:
                name: default
                critical: 1
                volume: 1.0
      # ⚠️ WARNUNG: Lichter im Haus schalten sich physisch an.
      - action: light.turn_on
        target:
          area_id:
            - flur
            - treppenhaus
            - eingang
        data:
          brightness_pct: 100
```

### CO-Melder — Hinweis

CO (Kohlenmonoxid) ist geruchlos und tödlich.
CO-Melder als separate Entities behandeln — nicht mit Rauch-Alarm mischen.
CO-Alarm → Fenster-Öffnungs-Empfehlung in Notification, NICHT automatisch Fenster öffnen
(Nutzer könnte bewusstlos sein, nur Notification hat Wert für Mitbewohner/Nachbarn).

## UC-S03: Einbruch-Alarm — L2 FSM

### Alarm-Modi (HA-native alarm_control_panel)

```
Zustände: DISARMED | ARMED_HOME | ARMED_AWAY | ARMED_NIGHT |
          ARMING | PENDING | TRIGGERED

DISARMED ──[arm_home]──→ ARMING ──[timer]──→ ARMED_HOME
DISARMED ──[arm_away]──→ ARMING ──[timer]──→ ARMED_AWAY
DISARMED ──[arm_night]──→ ARMING ──[timer]──→ ARMED_NIGHT
ARMED_* ──[Sensor triggert]──→ PENDING ──[timer]──→ TRIGGERED
PENDING ──[disarm Code]──→ DISARMED
TRIGGERED ──[disarm Code]──→ DISARMED
```

### HA-native alarm_control_panel (manual)

```yaml
alarm_control_panel:
  - platform: manual
    name: "Haus Alarm"
    arming_time: 30
    delay_time: 30
    trigger_time: 300
    disarm_after_trigger: false
    code: !secret alarm_code
    code_arm_required: false
```

### Sensor-Zuordnung nach Modus

| Sensor-Typ | ARMED_HOME | ARMED_AWAY | ARMED_NIGHT |
|------------|:----------:|:----------:|:-----------:|
| Haustür | ✅ | ✅ | ✅ |
| Fenster EG | — | ✅ | ✅ |
| Fenster OG | — | ✅ | — |
| Bewegung Innen | — | ✅ | — |
| Bewegung Außen | optional | ✅ | ✅ |
| Garagentor | — | ✅ | ✅ |

### Automation — Alarm-Trigger (ARMED_AWAY)

```yaml
alias: "Alarm Trigger — ARMED_AWAY"
trigger:
  - trigger: state
    entity_id:
      - binary_sensor.haustuer_contact
      - binary_sensor.fenster_eg_wohnzimmer_contact
      - binary_sensor.fenster_eg_kueche_contact
      - binary_sensor.flur_eg_motion
    to: "on"
    not_from:
      - unavailable
      - unknown
condition:
  - condition: state
    entity_id: alarm_control_panel.haus_alarm
    state: armed_away
action:
  - action: alarm_control_panel.alarm_trigger
    target:
      entity_id: alarm_control_panel.haus_alarm
```

### Automation — TRIGGERED Reaktion

```yaml
alias: "Alarm Aktion — TRIGGERED"
trigger:
  - trigger: state
    entity_id: alarm_control_panel.haus_alarm
    to: triggered
action:
  - parallel:
      - action: notify.notify
        data:
          title: "🚨 ALARM AUSGELÖST"
          message: >
            Einbruchalarm um {{ now().strftime('%H:%M') }}.
            Letzte Änderung: {{ states.binary_sensor
              | selectattr('state', 'eq', 'on')
              | selectattr('attributes.device_class', 'defined')
              | sort(attribute='last_changed', reverse=true)
              | map(attribute='attributes.friendly_name')
              | first | default('unbekannt') }}
          data:
            push:
              sound:
                name: default
                critical: 1
                volume: 1.0
      # ⚠️ WARNUNG: Alle Lichter im Haus schalten sich physisch an.
      - action: light.turn_on
        target:
          entity_id: all
        data:
          brightness_pct: 100
```

### Auto Arm/Disarm (mit Anwesenheit)

```yaml
alias: "Alarm — Auto Arm Away"
trigger:
  - trigger: template
    value_template: >
      {{ states.person | selectattr('state', 'eq', 'home') | list | count == 0 }}
    for: "00:10:00"
condition:
  - condition: state
    entity_id: alarm_control_panel.haus_alarm
    state: disarmed
action:
  - action: alarm_control_panel.alarm_arm_away
    target:
      entity_id: alarm_control_panel.haus_alarm
```

## UC-S04: Tür/Fenster offen vergessen (L0)

```yaml
alias: "Fenster offen Warnung"
mode: parallel
max: 10
trigger:
  - trigger: state
    entity_id:
      - binary_sensor.fenster_bad_contact
      - binary_sensor.fenster_schlafzimmer_contact
      - binary_sensor.fenster_kueche_contact
    to: "on"
    for: "00:15:00"
    not_from:
      - unavailable
      - unknown
action:
  - action: notify.notify
    data:
      title: "🪟 Fenster offen"
      message: >
        {{ trigger.to_state.attributes.friendly_name }}
        seit {{ relative_time(trigger.to_state.last_changed) }} offen.
```

**Variante Winter:** Nur warnen wenn kalt genug.
```yaml
condition:
  - condition: numeric_state
    entity_id: sensor.aussentemperatur
    below: 15
```

## UC-S05: Batterie-Monitoring (L0)

```yaml
alias: "Sensor Batterie niedrig"
trigger:
  - trigger: numeric_state
    entity_id:
      - sensor.rauchmelder_flur_battery
      - sensor.wasserleck_kueche_battery
      - sensor.haustuer_battery
    below: 15
action:
  - action: notify.notify
    data:
      title: "🔋 Batterie niedrig"
      message: >
        {{ trigger.to_state.attributes.friendly_name }}:
        {{ trigger.to_state.state }}% — Batterie wechseln!
```

## UC-S06: Garagentor / Haustür offen vergessen (L0, Actionable)

```yaml
alias: "Garagentor offen Warnung"
trigger:
  - trigger: state
    entity_id: cover.garagentor
    to: "open"
    for: "00:30:00"
action:
  - action: notify.notify
    data:
      title: "🏠 Garagentor offen"
      message: >
        Garagentor seit {{ relative_time(trigger.to_state.last_changed) }} offen.
      data:
        actions:
          - action: CLOSE_GARAGE
            title: "Tor schließen"
```

Actionable-Notification-Handler:
```yaml
alias: "Garagentor schließen via Notification"
trigger:
  - trigger: event
    event_type: mobile_app_notification_action
    event_data:
      action: CLOSE_GARAGE
action:
  # ⚠️ WARNUNG: Garagentor schließt sich physisch.
  - action: cover.close_cover
    target:
      entity_id: cover.garagentor
```

## Anti-Pattern-Katalog Sicherheit

| ID | Anti-Pattern | Fix |
|----|-------------|-----|
| AP-S01 | Notification ohne `critical: 1` auf iOS | Push-Config mit critical + volume |
| AP-S02 | Rauchmelder-Entities aus Recorder excluded | Nicht excluden — History wertvoll |
| AP-S03 | Alle Sensoren in allen Alarm-Modi aktiv | Sensor-Gruppen pro Modus |
| AP-S04 | Alarm arm ohne Vakanz-Timer | 10min `for:` auf Anwesenheits-Trigger |
| AP-S05 | Batterie-Entities aus Recorder excluded | Lebensdauer braucht History |
| AP-S06 | Alarm-Code im YAML-Klartext | `!secret alarm_code` |
| AP-S07 | Sirene ohne Auto-Timeout | `trigger_time: 300` — max 5min |
| AP-S08 | Kamera-Snapshot ohne Timestamp | Dateiname mit `{{ now().strftime(...) }}` |
| AP-S09 | `delay:` statt `timer.*` für Eskalation | Timer für abbruchfähige Verzögerung |
| AP-S10 | Alarm nur auf einem Gerät notifizieren | `notify.notify` (broadcast) oder Gruppen |

## Anlagenanalyse Sicherheit

| Schritt | Frage | Beispiel |
|---------|-------|----------|
| A — Schutzziel | Lebensschutz/Wasser/Einbruch? | Keller: Wasser + Rauch |
| B — Sensorik | Welche Kontakte/Melder vorhanden? | 3x Fenster, 2x Rauch, 1x Leck |
| C — Aktorik | Sirene? Absperrventil? Kamera? | Shelly Plug S an Sirene |
| D — Notification-Ziele | Wer wird benachrichtigt? Wie? | Push + TTS auf Alexa |
| E — Modi | Welche Alarm-Modi nötig? | AWAY + NIGHT reicht |
| F — Bestandsautomationen | Konflikte mit bestehenden? | Nachtlicht vs. Alarm-Licht |

## Dashboard-Card Vorlage

```yaml
type: vertical-stack
title: "Sicherheit"
cards:
  - type: alarm-panel
    entity: alarm_control_panel.haus_alarm
    states:
      - arm_home
      - arm_away
      - arm_night
  - type: horizontal-stack
    cards:
      - type: entity
        entity: binary_sensor.haustuer_contact
        name: Haustür
        state_color: true
      - type: entity
        entity: binary_sensor.fenster_eg_wohnzimmer_contact
        name: WZ Fenster
        state_color: true
  - type: conditional
    conditions:
      - condition: state
        entity: alarm_control_panel.haus_alarm
        state: triggered
    card:
      type: markdown
      content: "🚨 **ALARM AUSGELÖST** — Sofort prüfen!"
```

## Checkliste vor Deployment

```
□ Schutzziel geklärt (Lebensschutz/Wasser/Einbruch)
□ Anlagenanalyse A–F durchgeführt
□ Lebensschutz + Wasserschutz: IMMER aktiv, modus-unabhängig
□ Critical Notification konfiguriert (AP-S01)
□ Alarm-Code in secrets.yaml (AP-S06)
□ Vakanz-Timer auf Anwesenheits-Trigger (AP-S04)
□ Sirene mit Auto-Timeout (AP-S07)
□ Batterie-Monitoring für alle Sicherheitssensoren
□ not_from: [unavailable, unknown] an allen Triggern
□ Sensor-Gruppen pro Alarm-Modus definiert (AP-S03)
□ Eskalation: Wiederholte Notification bei aktivem Alarm
□ Startup-Recovery: Alarm-Status nach HA-Restart prüfen
□ lia validate vor Write
□ ha core check nach Write
```

*CLAUDE_SECURITY.md · lily-agent · SmarthomeLily · GPL v3*
