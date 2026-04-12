# CLAUDE_SHADING.md — Domänen-Referenz Rollladen & Beschattung
<!-- v1.1 · 2026-03-25 · LIA Domain Reference · lily-agent -->

## Zweck

Referenzdokument für LIA bei Rollladen-/Beschattungsautomation.
Physik, Entscheidungslogik, FSM-Template, Hardware, Anti-Patterns.

---

## 1. PHYSIK: SONNENSTAND

### 1.1 Sonnenposition

**Azimut** (0°–360°): Horizontalwinkel. 0°=N, 90°=O, 180°=S, 270°=W.
In HA: `state_attr('sun.sun', 'azimuth')`.

**Elevation** (-90°–90°): Vertikalwinkel über Horizont.
In HA: `state_attr('sun.sun', 'elevation')`.

### 1.2 Fassaden-Geometrie

Jedes Fenster hat **Fassaden-Azimut** (Normalenrichtung) und **FoV** (Field of View).
Sonne trifft Fenster wenn Azimut-Differenz < FoV/2 UND Elevation > Schwelle.

```jinja2
{% set win_az = 180 %}  {# Südfenster #}
{% set fov = 90 %}
{% set sun_az = state_attr('sun.sun', 'azimuth') | float(0) %}
{% set az_diff = ((sun_az - win_az + 180) % 360) - 180 %}
{{ az_diff | abs < (fov / 2) and state_attr('sun.sun', 'elevation') | float(0) > 5 }}
```

### 1.3 Schattenwurf-Berechnung

Einfallstiefe bei Fensterhöhe `h` und Elevation `e`:
`shadow_depth = h / tan(e)`. Daraus Rollladenposition:

```jinja2
{% set el = state_attr('sun.sun', 'elevation') | float(0) %}
{% set h = 2.0 %}  {# Fensterhöhe m #}
{% set d = 3.0 %}  {# Schreibtisch-Abstand m #}
{% if el > 0 %}
  {% set shadow = h / tan(el * pi / 180) %}
  {{ [0, [((1 - d / shadow) * 100) | round(0), 100] | min] | max }}
{% else %}
  0
{% endif %}
```

### 1.4 g-Wert und Temperaturschwellen

g-Wert (Gesamtenergiedurchlass): 0.5–0.6 (3-fach), 0.6–0.7 (2-fach).
Rollladen senkt auf 0.02–0.10.

| Parameter | Typisch | Funktion |
|-----------|---------|----------|
| `shading_temp_min` | 20°C | Darunter: offen (Solargewinne) |
| `shading_temp_max` | 24°C | Darüber: beschatten |
| Hysterese | 1°C | Gegen Flattern |

---

## 2. ENTSCHEIDUNGSLOGIK

### 2.1 Beschattung aktivieren wenn ALLE zutreffen:

1. Sonne im Fenster-FoV (Azimut + Elevation)
2. Außentemperatur > Schwelle ODER Innentemperatur > Schwelle
3. Bewölkungs-Filter: Wetter = sunny/partlycloudy (nicht bei Regen/Wolken)
4. Zeitfenster: nach `frühestens` und vor `spätestens`
5. Kein Override aktiv (manuell, Sturm)
6. Fensterkontakt: Fenster/Tür NICHT offen (Aussperrschutz)
7. Climate Mode ≠ WINTER (sonst Gewinne nutzen)

### 2.2 Bewölkungs-Filter

```jinja2
{% set dominated_by_sun = states('weather.home') in
   ['sunny', 'partlycloudy', 'windy'] %}
```
Ohne Filter: Beschattung auch bei Bewölkung — sinnlos, verdunkelt nur.
HmIP-SWO-PR Alternative: Helligkeit > 40.000 Lux = direkte Sonne.

### 2.3 Zeitfenster (frühestens / spätestens)

Verhindert Rollladen-Bewegung zu Unzeiten (5 Uhr morgens, 23 Uhr abends).
```yaml
input_datetime:
  shading_earliest:
    name: "Beschattung frühestens"
    has_time: true
    has_date: false    # Default 07:00
  shading_latest:
    name: "Beschattung spätestens"
    has_time: true
    has_date: false    # Default 21:00
```
Guard in Automation: `now() >= today_at(states('input_datetime.shading_earliest'))`.

### 2.4 Temperatur: Innen + Außen Kombination

Nur Außentemperatur reicht nicht — im Winter kann es 20°C außen haben und
trotzdem solare Gewinne sinnvoll sein. Kombination:

| Bedingung | Ergebnis |
|-----------|----------|
| Außen > 22°C UND Innen > 23°C | Beschatten (Hitzeschutz) |
| Außen > 22°C UND Innen < 23°C | Offen (noch kühl genug) |
| Außen < 10°C | Offen (Winter, Gewinne) |
| Dazwischen | Nur bei direkter Sonne + Innen > Schwelle |

```yaml
input_number:
  shading_XX_raum_temp_outdoor:
    name: "Außentemp-Schwelle Beschattung"
    min: 15
    max: 35
    step: 1
    unit_of_measurement: "°C"   # Default: 22
  shading_XX_raum_temp_indoor:
    name: "Innentemp-Schwelle Beschattung"
    min: 18
    max: 30
    step: 0.5
    unit_of_measurement: "°C"   # Default: 23
```

### 2.5 Fensterkontakt / Aussperrschutz

Bei offenem Fenster/Tür: Cover NICHT automatisch schließen.
Schützt vor Aussperren (Balkontür) und Beschädigung (Kippfenster).
```jinja2
{% set window_closed = is_state('binary_sensor.XX_raum_fenster', 'off') %}
```
Als Guard-Condition in SHADING- und DUSK_CLOSE-Transitions.
Bei Fenster-auf während SHADING → in DAY wechseln (Cover öffnen).

### 2.6 Beschattungs-Level (2 Stufen)

Nicht komplett geschlossen — Tageslicht-Spalt lassen (WAF-Faktor!).
HM-Forum Konsens: "Komplett dicht = dunkle Höhle = Beschwerden."

| Level | Position | Anwendung |
|-------|----------|-----------|
| Sonnenschutz | 25% offen (75% zu) | Normal-Beschattung |
| Hitzeschutz | 5% offen (95% zu) | Forecast > 30°C oder Innen > 26°C |

```yaml
input_number:
  shading_XX_raum_level_sun:
    name: "Sonnenschutz-Position"
    min: 0
    max: 50
    step: 5
    unit_of_measurement: "%"    # Default: 25 (= 75% geschlossen)
  shading_XX_raum_level_heat:
    name: "Hitzeschutz-Position"
    min: 0
    max: 20
    step: 5
    unit_of_measurement: "%"    # Default: 5 (= 95% geschlossen)
```

### 2.7 Nacht-Privacy (Sichtschutz)

Abends Rollladen runter für Sichtschutz — unabhängig von Beschattung.
Getrennt von DUSK_CLOSE: Privacy kann zeitgesteuert sein (z.B. 20:30),
Beschattung ist sonnenstandsabhängig.

Nachts KEINE Bewegung: `shading_night_silence_start` / `_end`.
Rollladen der um 23 Uhr fährt weckt Bewohner.

### 2.8 Anwesenheits-Abhängigkeit

Ohne Anwesenheit: Default-Position (z.B. 50% für Einbruchssimulation)
oder komplett beschatten (Energiesparen, WAF irrelevant).
```jinja2
{% set home = is_state('input_boolean.shading_presence_active', 'on') %}
```
Optional: `person.*` oder `group.family` statt input_boolean.

### 2.9 Sturmschutz (P0 — höchste Priorität)

| Prio | Force | Trigger | Aktion |
|------|-------|---------|--------|
| P0 | Sturm | Wind > 50 km/h | Rollladen HOCH / Markise EINFAHREN |
| P1 | Regen | Regen + Dachfenster/Markise | Cover schützen |
| P2 | Frost | Temp < -5°C | Nicht bewegen |
| P3 | Beschattung | Sonnenstand + Temp | Normal |

**Hysterese:** Einfahren >50 km/h, ausfahren erst <35 km/h.

### 2.10 Climate Mode

| Modus | Bedingung | Verhalten |
|-------|-----------|-----------|
| Winter | Außen < 10°C | Offen bei Sonne (passive Heizung) |
| Sommer | Außen > 22°C | Beschatten ab niedrigerer Elevation |
| Intermediate | Dazwischen | Nur bei Temp > shading_temp_max |

### 2.11 Manual Override Detection

Bevorzugt: Context-Check
```jinja2
{{ trigger.to_state.context.user_id is not none
   or trigger.to_state.context.parent_id is none }}
```
Fallback: Positions-Abweichung > 5% von FSM-Erwartung.
Dauer: 60 Min default (Timer), dann Re-Evaluate.

---

## 3. FSM-TEMPLATE: ROLLLADEN

### 3.1 States

```
OFF → DAWN_OPEN → DAY ⇄ SHADING → PRIVACY → DUSK_CLOSE → NIGHT
                    ↕        ↕
              STORM_PROTECT (P0, übersteuert alles)
                    ↕        ↕
              MANUAL (Override, Timer)
                    ↕
              WINDOW_OPEN (Aussperrschutz)
```

| State | Cover | Übergang raus |
|-------|-------|---------------|
| OFF | — (Safe State) | ha_start → Reconciliation |
| DAWN_OPEN | Hoch | → DAY (sofort) |
| DAY | Offen | Sun-in-FoV + warm + bewölkt=nein → SHADING |
| SHADING | Level (Sonnenschutz/Hitzeschutz) | Sun-out oder kalt → DAY |
| STORM_PROTECT | Hoch (Rollladen) / Ein (Markise) | Wind < Hysterese → re-eval |
| MANUAL | Unverändert | Timer → re-eval |
| WINDOW_OPEN | Offen | Fenster zu → re-eval (zurück in vorigen State) |
| PRIVACY | Geschlossen (Sichtschutz) | → NIGHT oder sunrise |
| DUSK_CLOSE | Geschlossen | → NIGHT |
| NIGHT | Geschlossen | sunrise → DAWN_OPEN |

### 3.2 Package (Helpers)

```yaml
# packages/shading_XX_raum.yaml
input_select:
  fsm_XX_raum_shading:
    name: "XX Raum Beschattung"
    options:
      - "OFF"
      - DAWN_OPEN
      - DAY
      - SHADING
      - STORM_PROTECT
      - MANUAL
      - WINDOW_OPEN
      - PRIVACY
      - DUSK_CLOSE
      - NIGHT

input_number:
  shading_XX_raum_azimuth:
    name: "Fassaden-Azimut"
    min: 0
    max: 360
    step: 1
    unit_of_measurement: "°"
  shading_XX_raum_fov:
    name: "Field of View"
    min: 30
    max: 180
    step: 5
    unit_of_measurement: "°"
  shading_XX_raum_elevation_min:
    name: "Min Elevation"
    min: 0
    max: 45
    step: 1
    unit_of_measurement: "°"
  shading_XX_raum_temp_outdoor:
    name: "Außentemp-Schwelle"
    min: 15
    max: 35
    step: 1
    unit_of_measurement: "°C"
  shading_XX_raum_temp_indoor:
    name: "Innentemp-Schwelle"
    min: 18
    max: 30
    step: 0.5
    unit_of_measurement: "°C"
  shading_XX_raum_wind_limit:
    name: "Sturmschutz Wind"
    min: 20
    max: 100
    step: 5
    unit_of_measurement: "km/h"
  shading_XX_raum_level_sun:
    name: "Sonnenschutz-Position"
    min: 0
    max: 50
    step: 5
    unit_of_measurement: "%"
  shading_XX_raum_level_heat:
    name: "Hitzeschutz-Position"
    min: 0
    max: 20
    step: 5
    unit_of_measurement: "%"

input_datetime:
  shading_XX_raum_earliest:
    name: "Frühestens"
    has_time: true
    has_date: false
  shading_XX_raum_latest:
    name: "Spätestens"
    has_time: true
    has_date: false

timer:
  shading_XX_raum_manual:
    name: "Manual Override"
    duration: "01:00:00"

template:
  - binary_sensor:
      - name: "XX Raum Sun In Window"
        unique_id: tpl_XX_raum_sun_in_window
        state: >
          {% set az = state_attr('sun.sun', 'azimuth') | float(0) %}
          {% set el = state_attr('sun.sun', 'elevation') | float(0) %}
          {% set win_az = states('input_number.shading_XX_raum_azimuth') | float(180) %}
          {% set fov = states('input_number.shading_XX_raum_fov') | float(90) %}
          {% set el_min = states('input_number.shading_XX_raum_elevation_min') | float(5) %}
          {% set az_diff = ((az - win_az + 180) % 360) - 180 %}
          {{ az_diff | abs < (fov / 2) and el > el_min }}
      - name: "XX Raum Shading Needed"
        unique_id: tpl_XX_raum_shading_needed
        state: >
          {% set sun_in = is_state('binary_sensor.XX_raum_sun_in_window', 'on') %}
          {% set t_out = states('sensor.outside_temperature') | float(15) %}
          {% set t_in = states('sensor.XX_raum_temperature') | float(20) %}
          {% set t_out_thr = states('input_number.shading_XX_raum_temp_outdoor') | float(22) %}
          {% set t_in_thr = states('input_number.shading_XX_raum_temp_indoor') | float(23) %}
          {% set sunny = states('weather.home') in ['sunny','partlycloudy','windy'] %}
          {% set in_window = now() >= today_at(states('input_datetime.shading_XX_raum_earliest'))
                         and now() <= today_at(states('input_datetime.shading_XX_raum_latest')) %}
          {{ sun_in and sunny and in_window and (t_out > t_out_thr or t_in > t_in_thr) }}
```

### 3.3 Automation (Kern-Transitions)

Single FSM-Writer Automation. `mode: queued`, `max: 10`.
Trigger-IDs: `sunrise`, `sunset`, `shading_needed`, `storm_on`, `storm_off`,
`manual_timeout`, `cover_change`, `ha_start`, `window_open`, `window_close`,
`privacy_time`.

**Schlüssel-Transitions:**

Storm P0 (immer, egal welcher State):
```yaml
- conditions: [trigger: storm_on]
  sequence:
    - action: input_select.select_option → STORM_PROTECT
    - action: cover.open_cover  # Rollladen! Markise: close!
```

Storm clear:
```yaml
- conditions: [trigger: storm_off, state: STORM_PROTECT]
  sequence:
    - action: input_select.select_option → re-eval (DAY/SHADING/NIGHT)
```

Fensterkontakt auf (Aussperrschutz, P1):
```yaml
- conditions: [trigger: window_open, state ≠ STORM/MANUAL]
  sequence:
    - action: input_select.select_option → WINDOW_OPEN
    - action: cover.open_cover
```

Fensterkontakt zu:
```yaml
- conditions: [trigger: window_close, state: WINDOW_OPEN]
  sequence:
    - action: input_select.select_option → re-eval
```

Manual Override (Context-Check, nicht bei STORM):
```yaml
- conditions: [trigger: cover_change, context.user_id != none, state ≠ STORM]
  sequence:
    - timer.cancel → timer.start
    - action: input_select.select_option → MANUAL
```

Shading ein (DAY → SHADING, mit Bewölkungs-Filter + Level):
```yaml
- conditions: [shading_needed=on, state: DAY, window_closed]
  sequence:
    - action: input_select.select_option → SHADING
    - action: cover.set_cover_position
      data:
        position: >
          {% if states('sensor.outside_temperature') | float(20) > 30
             or states('sensor.XX_raum_temperature') | float(20) > 26 %}
            {{ states('input_number.shading_XX_raum_level_heat') | int(5) }}
          {% else %}
            {{ states('input_number.shading_XX_raum_level_sun') | int(25) }}
          {% endif %}
```

Shading aus (SHADING → DAY):
```yaml
- conditions: [shading_needed=off, state: SHADING]
  sequence:
    - action: input_select.select_option → DAY
    - action: cover.open_cover
```

Privacy (zeitgesteuert, abends):
```yaml
- conditions: [trigger: privacy_time, state: DAY/SHADING]
  sequence:
    - action: input_select.select_option → PRIVACY
    - action: cover.close_cover
```

Startup Recovery (ha_start):
```yaml
- delay: 30s
- re-eval: Wind→STORM / Fenster-auf→WINDOW_OPEN / below_horizon→NIGHT /
           shading_needed→SHADING / else→DAY
```

### 3.4 Azimut-Trigger (HA-Einschränkung)

HA hat nur Elevation-Trigger nativ, KEIN Azimut-Trigger.
Lösung: `binary_sensor.XX_raum_sun_in_window` als State-Trigger.
Template-Sensor aktualisiert bei jeder Azimut-Änderung von `sun.sun`.

---

## 4. LAMELLEN / TILT (HmIP-BBL/FBL/DRBLI4)

Nur relevant bei Jalousie-Aktoren mit Lamellen-Steuerung.
Rollläden (BROLL/FROLL) haben kein Tilt — Sektion überspringen.

### 4.1 Lamellen-Winkel Berechnung

Ziel: Direktes Sonnenlicht blockieren, diffuses Tageslicht durchlassen.
Optimaler Winkel abhängig von Sonnen-Elevation:

```jinja2
{% set el = state_attr('sun.sun', 'elevation') | float(0) %}
{% if el <= 0 %}
  100  {# offen, keine Sonne #}
{% elif el > 60 %}
  45   {# fast horizontal, Sonne sehr steil #}
{% else %}
  {{ (90 - el) | round(0) }}  {# Lamelle rechtwinklig zur Sonne #}
{% endif %}
```

### 4.2 Tilt-Services

```yaml
# Lamellen-Position (0=geschlossen, 100=offen)
action: cover.set_cover_tilt_position
target:
  entity_id: cover.XX_raum_jalousie
data:
  tilt_position: 50

# Im FSM: Position + Tilt separat setzen
# Erst Position (Höhe), dann Tilt (Lamellen)
```

### 4.3 Einschränkungen

- Adaptive Cover (HACS) ist aktuell die einzige Lösung mit voller Lamellen-Mathematik
- LIA-Ansatz: Einfache Elevation-basierte Formel (4.1) reicht für 90% der Fälle
- Blendschutz am Arbeitsplatz → Schattenwurf-Berechnung (Sektion 1.3) zusätzlich nötig

---

## 5. FASSADEN-PARAMETER CHECKLISTE

```
□ Fassaden-Azimut (°) — Bauplan, OpenStreetMap Compass
□ Field of View (°) — 90° Standard, enger bei tiefer Laibung
□ Min-Elevation (°) — ab wann Sonne nennenswert trifft (5° default)
□ Cover-Typ — Rollladen (vertikal) / Jalousie (Lamellen) / Markise (horizontal)
□ Lamellen? — BBL/FBL/DRBLI4 → Tilt-Steuerung (Sektion 4)
□ Motor-Laufzeit (s) — für Positionsberechnung bei unkalibriertem HmIP
□ Sturmschutz-Grenze (km/h) — Herstellerangabe, typisch 50–80
□ Fensterkontakt vorhanden? — Entity-ID für Aussperrschutz
□ Innentemperatur-Sensor vorhanden? — Entity-ID für Temp-Kombination
□ Wetterstation/Wind-Sensor verfügbar?
□ weather.* Entity konfiguriert? — für Bewölkungs-Filter
□ Frühestens/Spätestens Zeiten festgelegt?
□ Beschattungs-Level definiert? (Sonnenschutz / Hitzeschutz)
□ Privacy-Zeit gewünscht? — abends Sichtschutz unabhängig von Sonne
□ Anwesenheits-Entity? — person.*/input_boolean für Abwesenheits-Logik
```

---

## 6. ANTI-PATTERNS

```
AP-S01 [KRITISCH]  Sturmschutz nicht P0
                   Fix: STORM_PROTECT übersteuert alles. Sofort.

AP-S02 [HOCH]      Keine Sturm-Hysterese
                   Fix: Einfahren >50, Ausfahren erst <35 km/h.

AP-S03 [HOCH]      Nur Azimut als Trigger (ohne Elevation + Temp)
                   Fix: Alle drei prüfen. Sonst Beschattung bei Bewölkung.

AP-S04 [MITTEL]    Nur binär auf/zu statt Position
                   Fix: cover.set_cover_position mit Level (Sonnenschutz/Hitzeschutz).

AP-S05 [HOCH]      Keine Manual Override Detection
                   Fix: Context-Check. Ohne: Automation vs. User.

AP-S06 [MITTEL]    Beschattung im Winter
                   Fix: Climate Mode. Winter = offen (Solargewinne).

AP-S07 [KRITISCH]  cover.open_cover bei Sturm auf MARKISE
                   Fix: Markise EINFAHREN (close), Rollladen HOCHFAHREN (open).
                   Verwechslung = Markise kaputt.

AP-S08 [HOCH]      Keine Startup Recovery
                   Fix: homeassistant_started + 30s delay + re-eval.

AP-S09 [MITTEL]    HmIP Position invertiert
                   Fix: HA-Konvention (0=closed, 100=open) prüfen.
                   homematicip_local kann invertiert sein.

AP-S10 [HOCH]      delay: statt timer.* für Override
                   Fix: timer.* (restart-sicher). delay >2s = AP-01.

AP-S11 [MITTEL]    time_pattern Polling für Sonnenstand
                   Fix: state-Trigger auf Template binary_sensor.

AP-S12 [HOCH]      Fensterkontakt ignoriert
                   Fix: Offenes Fenster → WINDOW_OPEN State.
                   Aussperrschutz + Beschädigung bei Kipp.

AP-S13 [HOCH]      Kein Bewölkungs-Filter
                   Fix: weather.* State prüfen. Beschattung bei Regen = sinnlos.
                   HM-Forum: "dunkle Bude bei bewölktem Himmel nervt alle."

AP-S14 [MITTEL]    Komplett geschlossen statt Tageslicht-Spalt
                   Fix: Beschattungs-Level (25% Sonnenschutz, 5% Hitzeschutz).
                   WAF-Killer: "Warum ist es hier immer so dunkel?"

AP-S15 [MITTEL]    Kein Zeitfenster (frühestens/spätestens)
                   Fix: input_datetime Guards. Rollladen um 5 Uhr = Ärger.

AP-S16 [HOCH]      Nur Außentemperatur als Schwelle
                   Fix: Innen + Außen kombinieren.
                   20°C außen im Frühling ≠ Beschattungsbedarf.
                   Nur wenn Innen AUCH über Schwelle.

AP-S17 [MITTEL]    Keine Nacht-Ruhe (night silence)
                   Fix: Zwischen 22-07 Uhr keine Bewegung.
                   Rollladenmotor nachts = WAF-Zerstörer.
```

---

## 7. PLATTFORM-REFERENZ

Pro Plattform: Position-Mapping, Kalibrierung, Tilt, Feedback, bekannte Fallen.

### 7.1 Homematic IP (CCU3 / homematicip_local)

| Modell | Typ | Mount | Tilt | Positions-Feedback |
|--------|-----|-------|------|--------------------|
| HmIP-BROLL/-2 | Rollladen | Markenschalter | ❌ | ✅ bidirektional |
| HmIP-FROLL | Rollladen | Unterputz | ❌ | ✅ bidirektional |
| HmIP-BBL | Jalousie | Markenschalter | ✅ | ✅ bidirektional |
| HmIP-FBL | Jalousie | Unterputz | ✅ | ✅ bidirektional |
| HmIP-DRBLI4 | Jalousie | Hutschiene (4×) | ✅ | ✅ bidirektional |
| HmIP-HDM1 | Hunter Douglas | Modul | ✅ | ✅ bidirektional |

**Position-Mapping:** HA 0%=closed, 100%=open.
- homematicip_cloud: korrekt abgebildet.
- homematicip_local (CCU3): kann invertiert sein → AP-S09 prüfen.
  BROLL Channel 3 = Position, Channel 4 = falsch (HA-Bug-History).

**Kalibrierung:** Einmal vollständig auf+ab fahren lassen. Ohne Kalibrierung:
Positionen ungenau, Stop-Befehle landen an falscher Stelle.

**Bekannte Fallen:**
- CCU3-Bus Latenz 300–800ms → bei Sequenzen `delay: 1` zwischen Befehlen
- Position-Update erst nach Fahrende, nicht während Fahrt
- BROLL-2 braucht homematicip_local >= 1.x (alte core-Integration deprecated)

**Wetterstation HmIP-SWO-PR:**
Wind (km/h), Windrichtung (°), Regen (mm), Helligkeit (Lux, 3 Richtungen),
Temperatur (°C), Luftfeuchtigkeit (%).
Für Beschattung: Wind (Sturm), Helligkeit (Wolken-Filter >40kLux = Sonne).

### 7.2 Shelly (WiFi / Zigbee)

| Modell | Protokoll | Kanäle | Leistungsmessung | Tilt |
|--------|-----------|--------|------------------|------|
| Shelly 2.5 | WiFi | 1 | ✅ W | ❌ |
| Shelly Plus 2PM | WiFi | 1 | ✅ W | ❌ |
| Shelly Pro 2PM | WiFi (DIN) | 1 | ✅ W | ❌ |
| Shelly 2PM Gen4 | WiFi oder Zigbee | 1 | ✅ W | ❌ |

**Position-Mapping:** 0%=closed, 100%=open (HA-konform nach Kalibrierung).

**Kalibrierung:** PFLICHT. Ohne Kalibrierungsfahrt keine Positionssteuerung.
Web-UI → Settings → Cover → Calibrate. Danach HA neustarten.

**Bekannte Fallen:**
- Gen4 Zigbee-FW: Cover-Entity zeigt teilweise falsche UI-Darstellung
  (simon42 Forum: Buttons fehlen). Fix: Z2M OTA-Update + HA Restart.
- WiFi vs. Zigbee FW: Nicht umschaltbar ohne Flash. Entscheidung vor Kauf.
- Stop-Timing: Shelly braucht ~500ms bis Stop wirkt — Position kann 1-2%
  vom Sollwert abweichen. Für Beschattungs-Level (Sektion 2.6) akzeptabel.
- Kein Mesh: Bei weitem Rollokasten → WiFi-Repeater oder Zigbee bevorzugen.
- Obstacle Detection: Nur über Strom-basierte Erkennung, nicht zuverlässig
  bei leichten Rollläden.

**Integration:** Shelly (nativ in HA, auto-discovery). Kein HACS nötig.

### 7.3 IKEA (FYRTUR / KADRILJ / PRAKTLYSING)

| Modell | Protokoll | Tilt | Batterie | Position |
|--------|-----------|------|----------|----------|
| FYRTUR | Zigbee | ❌ | Akku (USB-C Laden) | ✅ 0-100 |
| KADRILJ | Zigbee | ❌ | Akku (USB-C Laden) | ✅ 0-100 |
| PRAKTLYSING | Zigbee | ❌ | Akku | ✅ 0-100 |

**Position-Mapping:** 0%=closed, 100%=open.
ACHTUNG: Ältere Firmware-Versionen invertiert (100=closed). Z2M prüfen.

**Kalibrierung:** Werkseitig, Endpunkte per Fernbedienung anpassbar.

**Bekannte Fallen:**
- 90-Sekunden Hardware-Blindzeit: Nach Fahrbefehl ignoriert FYRTUR
  weitere Befehle für ~90s. Nicht per Software umgehbar.
  → In FSM berücksichtigen: keine schnellen Hin-und-Her-Befehle.
- Batterie-Variante: Kein dauerhaftes Polling. Sensor-Updates nur bei
  Zustandsänderung. Position nach manuellem Zug am Rollo erst nach
  Stopp-Signal aktualisiert.
- Metall-Rollokasten: Zigbee-Signal gedämpft. Repeater nötig.
- Z2M Pairing: Fernbedienung zuerst pairen, dann Rollo über Fernbedienung.
- Kein Tilt, kein Lamellen-Support — nur vertikale Rollbewegung.

**Integration:** Zigbee2MQTT (empfohlen) oder ZHA.

### 7.4 Tuya Cover Motor (WiFi / Zigbee)

| Variante | Protokoll | Position | Tilt |
|----------|-----------|----------|------|
| Tuya Curtain Motor | WiFi | ✅ | variabel |
| Tuya Roller Motor (z.B. Zemismart) | WiFi/Zigbee | ✅ | ❌ |
| Moes Zigbee Cover | Zigbee | ✅ | ❌ |

**Position-Mapping:** VARIIERT je nach Gerät und Firmware.
Tuya-Cloud: oft 0=open, 100=closed (invertiert zu HA!).
Local Tuya: `invert_position: true` in Config setzen.

**Kalibrierung:** Über Tuya/SmartLife App, nicht direkt in HA.

**Bekannte Fallen:**
- `local_tuya` vs. `tuya` Cloud: Local Tuya hat nach HA 2025.12.0
  Probleme auf mehreren Anlagen (simon42). Cloud-Fallback prüfen.
- Datapoint-IDs müssen manuell ermittelt werden (DP 2 = Position ist
  häufig, aber nicht garantiert). Tuya IoT Platform → Device Debug.
- Position-Feedback bei billigen Motoren: Nur Laufzeit-basiert,
  keine echte Endlagenerkennung. Drift nach Wochen.
- Firmware-Updates über OTA können Datapoint-IDs ändern.
- Kein Positions-Feedback während Fahrt (erst am Ende).

**Integration:** Tuya (Cloud, nativ) oder Local Tuya (HACS, lokal).
LIA-Empfehlung: Local Tuya wenn stabil, sonst Cloud als Fallback.

### 7.5 Somfy (RTS / io-homecontrol)

| Protokoll | Richtung | Position | Tilt | Bridge nötig |
|-----------|----------|----------|------|-------------|
| RTS | Unidirektional | ❌ | ❌ | Somfy Connexoon/TaHoma |
| io-homecontrol | Bidirektional | ✅ | ✅ (bei io-Jalousien) | Somfy TaHoma |

**Position-Mapping:** io-homecontrol: 0%=closed, 100%=open (HA-konform).
RTS: KEIN Positions-Feedback → nur open/close/stop möglich.

**Bekannte Fallen:**
- RTS ist Einweg-Funk: HA weiß NIE wo der Rollladen steht.
  → `cover.set_cover_position` funktioniert nicht. Nur open/close/stop.
  → Für FSM: Position-Tracking muss per Timer-Schätzung erfolgen
    oder ganz auf binär (auf/zu) beschränkt werden.
- TaHoma Bridge = Cloud-Abhängigkeit. Somfy Local API (Developer Mode)
  als Alternative, aber nicht offiziell supported.
- io-homecontrol: TaHoma HACS Integration (`ha-tahoma`) für lokale Steuerung.
- Mischbetrieb RTS + io auf einer TaHoma: Möglich, aber RTS-Geräte
  bleiben ohne Feedback.

**Integration:** ha-tahoma (HACS) für lokale API, Somfy (Cloud) nativ.
LIA-Empfehlung: io-homecontrol bevorzugen. RTS = L0 maximum (kein FSM sinnvoll).

### 7.6 Aqara

| Modell | Protokoll | Position | Tilt |
|--------|-----------|----------|------|
| Aqara Roller Shade Driver E1 | Zigbee | ✅ | ❌ |
| Aqara Curtain Driver E1 | Zigbee | ✅ | ❌ |

**Position-Mapping:** 0%=closed, 100%=open (HA-konform).

**Bekannte Fallen:**
- Pairing nur über Aqara Hub oder Z2M (nicht ZHA bei allen Modellen).
- Curtain Driver: Laufrichtung in Aqara App konfigurieren vor Z2M-Pairing.
- Batterie-Betrieb: Gleiche Einschränkungen wie IKEA (kein Dauer-Polling).

**Integration:** Zigbee2MQTT (empfohlen) oder Aqara Hub + HomeKit Controller.

### 7.7 Bosch Smart Home (SHC II)

| Modell | Protokoll | Position | Tilt |
|--------|-----------|----------|------|
| Licht-/Rollladensteuerung II | Zigbee (proprietär) | ✅ | ❌ |

**Bekannte Fallen:**
- HA Core-Integration (`bosch_shc`) erkennt Rollladensteuerung II und
  Thermostat II NICHT (nur Fensterkontakte + Steckdosen). Stand 2026.
- Workaround: HACS Custom Component `bosch_shc` oder HomeKit Pairing.
- Bosch-proprietäres Zigbee: Nicht mit Z2M/ZHA kompatibel.

**Integration:** bosch_shc (HACS Custom Component, erweitert).

### 7.8 KNX

**Position-Mapping:** Zwei separate Gruppenadessen:
- GA1: Move (Auf/Ab/Stop)
- GA2: Position (0-100%, Feedback)
- GA3: Tilt (optional, für Jalousien)
Position-Feedback ist asynchron — kann um 1-2s verzögert sein.

**Bekannte Fallen:**
- Jede Aktion braucht eigene GA → Planung im ETS vor HA-Integration.
- Position-Feedback: Status-GA muss separat konfiguriert sein (nicht auto).
- Mischbetrieb mit Loxone/anderen Controllern: Single-Writer prüfen!

**Integration:** KNX (nativ in HA). Professionelle Installation vorausgesetzt.

### 7.9 Plattform-Schnellreferenz

| Plattform | Position | Tilt | Feedback | Kalibrierung | Fallen |
|-----------|:--------:|:----:|:--------:|:------------:|--------|
| HmIP-BROLL | ✅ | ❌ | ✅ bidi | Auto nach Fahrt | Invertiert bei Local |
| HmIP-BBL | ✅ | ✅ | ✅ bidi | Auto nach Fahrt | Invertiert bei Local |
| Shelly 2PM | ✅ | ❌ | ✅ bidi | Web-UI Pflicht | Gen4 Zigbee UI-Bug |
| IKEA FYRTUR | ✅ | ❌ | ✅ bidi | Werkseitig | 90s Blindzeit! |
| Tuya Motor | ✅ | ⚠️ | ⚠️ Laufzeit | Tuya App | DP-IDs manuell, invertiert |
| Somfy RTS | ❌ | ❌ | ❌ | — | Kein Feedback! Nur L0 |
| Somfy io | ✅ | ✅ | ✅ bidi | TaHoma | Cloud/Bridge nötig |
| Aqara E1 | ✅ | ❌ | ✅ bidi | Aqara App | Batterie, Z2M bevorzugt |
| Bosch SHC II | ✅ | ❌ | ✅ bidi | Bosch App | Core-Integration unvollständig |
| KNX | ✅ | ✅ | ✅ bidi | ETS | 3 GAs pro Kanal |

---

## 8. BLUEPRINT / HACS ALTERNATIVEN

### 8.1 CCA Blueprint (Herr.Vorragend, v2026.01.23)

Community Blueprint, 2.500+ Posts. Kein HACS nötig.
Sunrise/Sunset + Offset, Elevation + Azimut, Temperatur, Wettervorhersage,
Kalender, Force-Funktionen, Manual Override, Helligkeits-Trigger.
**LIA-Empfehlung:** Schneller Weg L0/L1. Kein FSM-State, kein Debugging.

### 8.2 Adaptive Cover (basbruss, HACS)

3 Cover-Typen: Vertikal, Horizontal, Venetian (Lamellen).
Setup: Fenster-Azimut, FoV, Blind Spot, Fensterhöhe.
Auto-Entities: Position-Sensor, Sun-in-Front, Start/End-Time, Manual Override.
Climate Mode: Winter (öffnen)/Sommer (schließen)/Intermediate.
**LIA-Empfehlung:** Beste Lösung für Lamellen-Jalousien. Für einfache
Rollläden reicht Template-Sensor (Sektion 1.3). Geometrie-Vollversion = Overkill.

### 8.3 Entscheidungshilfe

| Kriterium | CCA Blueprint | Adaptive Cover | FSM (LIA) |
|-----------|--------------|----------------|-----------|
| Komplexität | Niedrig | Mittel | Hoch |
| Lamellen | ❌ | ✅ | ✅ (Sektion 4) |
| Climate Mode | ✅ | ✅ | ✅ |
| Bewölkungs-Filter | ✅ | ✅ | ✅ |
| Innen+Außen Temp | ✅ | ✅ | ✅ |
| Zeitfenster | ✅ | ✅ | ✅ |
| Fensterkontakt | ❌ | ❌ | ✅ (WINDOW_OPEN) |
| Beschattungs-Level | ❌ | ❌ | ✅ (2 Stufen) |
| Sturmschutz | ✅ (Force) | Über Wetter | ✅ (P0 + Hysterese) |
| Nacht-Privacy | ❌ | ❌ | ✅ |
| Anwesenheit | ❌ | ✅ | ✅ |
| FSM-State sichtbar | ❌ | ❌ | ✅ |
| Startup Recovery | ❌ | ❌ | ✅ |
| LIA FIL-Level | L0/L1 | L1 | L2/L3 |

---

## 9. HA COVER SERVICES

```yaml
cover.open_cover           # Hoch / Offen
cover.close_cover          # Runter / Geschlossen
cover.stop_cover           # Stopp
cover.set_cover_position   # 0=closed, 100=open
  data: { position: 30 }
cover.set_cover_tilt_position  # Lamellen (nur BBL/FBL/DRBLI4)
  data: { tilt_position: 50 }
```

Attribute: `current_position`, `current_tilt_position`, `is_opening`, `is_closing`.

---

## 10. GLOSSAR

| Begriff | Bedeutung |
|---------|-----------|
| Azimut | Horizontaler Sonnenwinkel (0°=N, 180°=S) |
| Elevation | Vertikaler Sonnenwinkel über Horizont |
| FoV | Field of View — Winkelbereich des Fensters |
| g-Wert | Gesamtenergiedurchlassgrad der Verglasung |
| Climate Mode | Betriebsmodus nach Jahreszeit/Temperatur |
| Manual Override | Manuelle Bedienung unterbricht Automatik |
| Force Function | Prioritäts-Override (Sturm, Regen, Frost) |
| Venetian | Jalousie mit drehbaren Lamellen |
| Tilt | Lamellen-Neigungswinkel (0=zu, 100=offen) |
| Aussperrschutz | Cover nicht schließen wenn Tür/Fenster offen |
| Privacy | Sichtschutz abends, unabhängig von Beschattung |
| Night Silence | Keine Bewegung nachts (WAF) |
| Bewölkungs-Filter | Beschattung nur bei tatsächlicher Sonne |
| Beschattungs-Level | Sonnenschutz (75% zu) vs. Hitzeschutz (95% zu) |
| CCA | Cover Control Automation (Blueprint von Herr.Vorragend) |

---

## HA 2026.4 — door.opened/door.closed Trigger

```yaml
# Saubererer Fensterkontakt-Trigger:
trigger:
  - trigger: door
    event: opened
    entity_id: binary_sensor.fenster_kueche
```

## HA 2026.4 — is_closed Attribut

```yaml
# cover Entity hat jetzt is_closed Attribut:
condition:
  - condition: template
    value_template: "{{ state_attr('cover.rollo_kueche', 'is_closed') }}"
```

---

*CLAUDE_SHADING.md v1.1 · Domänen-Referenz Rollladen & Beschattung*
*SmarthomeLily · lily-agent · GPL v3*
