# LIA — Anwesenheit & Zonen Domänen-Referenz
<!-- Tiered Loading: wird geladen bei Anwesenheits-/Geofencing-/Personen-Aufgaben -->
<!-- CLAUDE_PRESENCE.md v1.0 · lily-agent · 2026-03-30 -->

## Grundprinzip

**Person ≠ Device.** HA `person.*` aggregiert mehrere Tracker (GPS, WiFi, BLE, Router).
Nie direkt `device_tracker.*` als Trigger — immer über `person.*`.

**Drei Anwesenheits-Ebenen:**

| Ebene | Methode | Genauigkeit | Latenz |
|-------|---------|-------------|--------|
| **Haus-Ebene** | GPS + WiFi + Router | Haus ja/nein | 1–10 Min |
| **Raum-Ebene** | mmWave + PIR | Raum + Zone | Echtzeit |
| **Aktivitäts-Ebene** | Sensor-Kombination | Schlafen/Wach/Kochen | Minuten |

LIA nutzt primär Haus-Ebene (Geofencing) und Raum-Ebene (FSM-Trigger).
Aktivitäts-Ebene ist Kür, nicht Pflicht.

## Tracking-Methoden

### GPS (HA Companion App)

Genauigkeit: 50–200m (städtisch), bis 500m (indoor).
Latenz: 1–5 Min (battery-optimized), 10–30s (high accuracy).
Batterie: Hoch bei high accuracy.

**Konfiguration HA Companion App:**
- Location Tracking: ON
- High Accuracy Mode: NUR in Zonen aktivieren
- Hintergrund-Aktualisierung: ON
- Signifikante Standortänderung: ON

**Anti-Pattern AP-P01: GPS als einzige Quelle.**
GPS ist ungenau und langsam. Immer mit zweiter Quelle kombinieren.

### WiFi / Router-basiert

Genauigkeit: Haus ja/nein (100%).
Latenz: 30s–5 Min (abhängig von Router-Scan).
Batterie: Keine (passiv).

| Integration | Router | Besonderheiten |
|-------------|--------|----------------|
| Fritz!Box | AVM | `device_tracker.fritz_*`, nmap nicht nötig |
| UniFi | Ubiquiti | Sehr schnell, SSID-basiert |
| nmap Tracker | Alle | Langsam (60s+), nur als Fallback |
| Ping | Alle | Unzuverlässig (Geräte im Sleep) |

**Anti-Pattern AP-P02: Ping/nmap als primärer Tracker.**
Smartphones gehen in Deep Sleep — Ping schlägt fehl → fälschlich `not_home`.

### BLE (Bluetooth Low Energy)

Genauigkeit: Raum-Level (mit mehreren Proxies).
Latenz: 1–10s.

ESPHome BLE Proxy oder HA Bluetooth-Proxy auf ESP32.
Gut für Raum-Erkennung wenn mmWave keine Option.

### Person-Entity konfigurieren

Mehrere Tracker über UI: Einstellungen → Personen → Person bearbeiten → Tracker hinzufügen.

**Priorisierung:** HA verwendet den Tracker der zuletzt `home` gemeldet hat.
Wenn GPS `not_home` meldet aber Router noch `home` sieht → Person bleibt `home`.

## Anwesenheits-Patterns

### Pattern P1: Einfache Home/Away-Erkennung (L0)

```yaml
alias: "Willkommen zu Hause"
trigger:
  - trigger: state
    entity_id: person.bewohner
    to: "home"
    not_from:
      - unavailable
      - unknown
action:
  # ⚠️ WARNUNG: Lichter schalten sich physisch an.
  - action: light.turn_on
    target:
      area_id: flur
    data:
      brightness_pct: >
        {% if now().hour >= 18 or now().hour < 7 %}100{% else %}50{% endif %}
```

### Pattern P2: Letzter geht — alles aus (L0)

```yaml
alias: "Alle weg — Haus sichern"
trigger:
  - trigger: template
    value_template: >
      {{ states.person
         | selectattr('state', 'eq', 'home')
         | list | count == 0 }}
    for: "00:05:00"
action:
  # ⚠️ WARNUNG: Alle Lichter und Geräte im Haus schalten sich aus.
  - parallel:
      - action: light.turn_off
        target:
          entity_id: all
      - action: climate.set_preset_mode
        target:
          entity_id: all
        data:
          preset_mode: away
      - action: media_player.turn_off
        target:
          entity_id: all
```

**Anti-Pattern AP-P03: Sofort auf `not_home` reagieren.**
GPS-Jitter + kurze Abwesenheit (Müll rausbringen) → Fehlauslösung.
Fix: IMMER `for: "00:05:00"` oder mehr.

### Pattern P3: Erster kommt — Haus aufwecken (L0)

```yaml
alias: "Erster kommt nach Hause"
trigger:
  - trigger: template
    value_template: >
      {{ states.person
         | selectattr('state', 'eq', 'home')
         | list | count == 1 }}
condition:
  - condition: template
    value_template: >
      {{ trigger.from_state is not none }}
action:
  - action: climate.set_preset_mode
    target:
      entity_id: all
    data:
      preset_mode: home
```

### Pattern P4: Nacht-Erkennung (L0)

Kein zuverlässiger Sensor für "alle schlafen". Best Practice: expliziter Trigger.

**Variante A: Manuell via Dashboard/NFC/Taster**
```yaml
input_boolean:
  nacht_modus:
    name: "Nacht-Modus"
    icon: mdi:weather-night
```

**Variante B: Zeit + Bewegungslosigkeit (unzuverlässig)**
```yaml
trigger:
  - trigger: time
    at: "23:30:00"
condition:
  - condition: state
    entity_id: binary_sensor.wohnzimmer_motion
    state: "off"
    for: "00:30:00"
  - condition: template
    value_template: >
      {{ states.person
         | selectattr('state', 'eq', 'home')
         | list | count > 0 }}
```

**Anti-Pattern AP-P04: Nacht-Modus rein zeitbasiert.**
Fix: Zeit + Bewegung + Anwesenheit kombinieren. Oder expliziten Trigger.

### Pattern P5: Gäste-Handling

**Problem:** Gäste haben keine Companion App → kein `person.*` Tracking.

**Lösung A: Gast-Modus (manuell)**
```yaml
input_boolean:
  gaeste_modus:
    name: "Gäste da"
    icon: mdi:account-group
```
In "alle weg" Automation als Condition:
```yaml
condition:
  - condition: state
    entity_id: input_boolean.gaeste_modus
    state: "off"
```

**Lösung B: Raum-Sensor-basiert**
mmWave in Gästezimmer → `binary_sensor.gaestezimmer_presence` → Gäste-Override.
Zuverlässigste Variante wenn Gästezimmer existiert.

## Zonen

### HA-Zonen konfigurieren

UI: Einstellungen → Bereiche & Zonen → Zonen → Zone hinzufügen.

**Radius:** 100m Minimum (GPS-Ungenauigkeit). 200m für Gebäude-Komplexe.

### Zonen-basierte Automationen

```yaml
alias: "Bewohner verlässt Arbeit"
trigger:
  - trigger: zone
    entity_id: person.bewohner
    zone: zone.arbeit
    event: leave
action:
  - action: climate.set_temperature
    target:
      entity_id: climate.wohnzimmer
    data:
      temperature: 21
```

**Anti-Pattern AP-P05: Zu kleiner Zonen-Radius.**
GPS im Gebäude: ±100m. Radius < 100m → flattert zwischen in/out.

## Anwesenheits-FSM — L2 (für komplexe Setups)

```
Zustände: HOME | AWAY | EXTENDED_AWAY | NIGHT | VACATION

HOME ──[alle weg + 5min]──→ AWAY
AWAY ──[jemand home]──→ HOME
AWAY ──[>24h]──→ EXTENDED_AWAY
EXTENDED_AWAY ──[jemand home]──→ HOME
HOME ──[Nacht-Trigger]──→ NIGHT
NIGHT ──[Bewegung + Morgen]──→ HOME
* ──[Urlaub-Kalender start]──→ VACATION
VACATION ──[Urlaub-Kalender end]──→ AWAY
```

**Helpers:**
```yaml
input_select:
  haus_anwesenheit:
    options:
      - HOME
      - AWAY
      - EXTENDED_AWAY
      - NIGHT
      - VACATION
    icon: mdi:home-account

timer:
  haus_away_extended:
    duration: "24:00:00"
    restore: true
```

**Aktor-Mapping:**

| State | Heizung | Licht | Alarm | Rolladen |
|-------|---------|-------|-------|----------|
| HOME | Comfort | Normal | Disarmed | Normal |
| AWAY | Eco/Away | Aus | Armed Away | Geschlossen |
| EXTENDED_AWAY | Frost | Aus | Armed Away | Geschlossen |
| NIGHT | Eco | Nachtlicht | Armed Night | Geschlossen |
| VACATION | Frost | Simulation | Armed Away | Zeitgesteuert |

## Integration mit anderen Domänen

### Heizung × Anwesenheit
Away → Eco. Extended_Away → Frostschutz. Vacation → Frostschutz.
Siehe CLAUDE_HEATING.md.

### Alarm × Anwesenheit
Auto Arm/Disarm via Anwesenheits-State.
Siehe CLAUDE_SECURITY.md UC-S03.

### Lüftung × Anwesenheit
Taupunktlüftung: Unabhängig von Anwesenheit — Physik kennt keinen Urlaub.
Entfeuchter-FSM: Auch bei Abwesenheit aktiv.

### Beschattung × Anwesenheit
AWAY/VACATION → Rollladen geschlossen (Einbruchschutz + Wärmeschutz).
Ausnahme: Sonnenschutz-Automatik hat Vorrang.

## Anwesenheitssimulation (Urlaub)

```yaml
alias: "Urlaubssimulation — Zufälliges Licht"
trigger:
  - trigger: time_pattern
    minutes: "/15"
condition:
  - condition: state
    entity_id: input_select.haus_anwesenheit
    state: VACATION
  - condition: sun
    after: sunset
    before: sunrise
  - condition: template
    value_template: "{{ range(0, 100) | random < 30 }}"
action:
  # ⚠️ WARNUNG: Lichter schalten sich physisch an/aus.
  - action: light.toggle
    target:
      entity_id: >
        {{ ['light.wohnzimmer', 'light.schlafzimmer', 'light.kueche']
           | random }}
```

**Anti-Pattern AP-P06: Feste Zeiten bei Urlaubssimulation.**
Fix: Random-Trigger + Zeitfenster.

## Anti-Pattern-Katalog Anwesenheit

| ID | Anti-Pattern | Fix |
|----|-------------|-----|
| AP-P01 | GPS als einzige Tracking-Quelle | GPS + Router/WiFi kombinieren |
| AP-P02 | Ping/nmap als primärer Tracker | Router-Integration (Fritz!Box, UniFi) |
| AP-P03 | Sofort auf `not_home` reagieren | `for: "00:05:00"` gegen GPS-Jitter |
| AP-P04 | Nacht-Modus rein zeitbasiert | Zeit + Bewegung + Anwesenheit |
| AP-P05 | Zonen-Radius < 100m | Minimum 100m, besser 200m |
| AP-P06 | Feste Zeiten bei Urlaubssimulation | Random + Zeitfenster |
| AP-P07 | `device_tracker.*` direkt als Trigger | `person.*` verwenden |
| AP-P08 | Kein Gäste-Handling in "alle weg" | `input_boolean.gaeste_modus` als Guard |
| AP-P09 | Multi-Person ohne "letzter geht" Check | Template mit `selectattr` |
| AP-P10 | Anwesenheit ohne Startup-Recovery | Nach HA-Restart State lesen |

## Anlagenanalyse Anwesenheit

| Schritt | Frage | Beispiel |
|---------|-------|----------|
| A — Personen | Wie viele? Companion App? | 2 Erwachsene, 2 Kinder ohne App |
| B — Tracking | GPS? Router? BLE? | Fritz!Box + Companion App |
| C — Zonen | Welche Orte relevant? | Home, Arbeit, Schule |
| D — Gäste | Gäste häufig? Gästezimmer? | Ja → Gast-Modus nötig |
| E — Verknüpfungen | Heizung? Alarm? Licht? | Alles |
| F — Bestandsautomationen | Konflikte? Timer? | Bestehende Zeitsteuerung |

## Checkliste vor Deployment

```
□ Anlagenanalyse A–F durchgeführt
□ Person-Entity mit ≥2 Trackern konfiguriert (AP-P01)
□ Router-Integration aktiv (nicht Ping/nmap, AP-P02)
□ Vakanz-Timer auf "alle weg" (AP-P03, min 5min)
□ Gäste-Handling implementiert (AP-P08)
□ Multi-Person "letzter geht" korrekt (AP-P09)
□ Zonen-Radius ≥ 100m (AP-P05)
□ Urlaubssimulation mit Random (AP-P06)
□ person.* statt device_tracker.* (AP-P07)
□ Startup-Recovery für Anwesenheits-State (AP-P10)
□ not_from: [unavailable, unknown] an allen Triggern
□ Verknüpfungen mit Heizung/Alarm/Licht dokumentiert
□ lia validate vor Write
□ ha core check nach Write
```

*CLAUDE_PRESENCE.md · lily-agent · SmarthomeLily · GPL v3*
