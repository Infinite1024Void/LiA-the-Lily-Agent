# LIA — Lüftung & Entfeuchtung Referenz
<!-- Tiered Loading: wird geladen bei Lüftungs-/Feuchte-/Schimmel-Aufgaben -->
<!-- Standalone: Jinja2 Template-Sensoren + FSM. Keine HACS-Dependencies. -->
<!-- Quellen: thermal_comfort Quellcode, HA Community, simon42 Community, -->
<!-- homematic-forum.de (paul53 CUxD), haustechnikdialog.de, Schwille/AKE Profi-Geräte -->

## Physik-Grundlagen

**Relative Feuchte (rH%):** Anteil der aktuellen Feuchte am Maximum bei gegebener Temperatur.
Warme Luft kann mehr Wasser aufnehmen — 20°C/50% und 10°C/50% enthalten unterschiedlich viel Wasser.
**Relative Feuchte allein ist KEINE Entscheidungsgröße für Lüftung.**
Bei 0°C und 90% rH außen kann man problemlos lüften wenn innen 20°C und 60% rH herrschen —
die absolute Wassermenge draußen ist trotzdem viel geringer.

**Absolute Feuchte (g/m³):** Tatsächliche Wassermenge in der Luft, temperaturunabhängig.
Berechnung (Magnus-Formel):
```jinja2
{{ (6.112 * e**((17.67 * T) / (243.5 + T)) * rH * 2.1674 / (T + 273.15)) | round(2) }}
```

**Taupunkt (°C):** Temperatur bei der Luft gesättigt ist und Wasser kondensiert.
```jinja2
{% set a = 17.271 %}
{% set b = 237.7 %}
{% set gamma = (a * T / (b + T)) + log(rH / 100) %}
{{ (b * gamma / (a - gamma)) | round(2) }}
```

**Taupunkt vs. Absolute Feuchte:** Für die Lüftungsentscheidung gleichwertig.
Taupunkt-Differenz > 0 ⟺ Absolute Feuchte innen > außen. Entscheidung fällt identisch.
Taupunkt hat den Vorteil, dass er direkt mit Wandtemperaturen verglichen werden kann.

## Die Entscheidungslogik

**Drei Pflicht-Guards + optionale Erweiterungen:**

| Priorität | Guard | Bedingung für Lüftung | Funktion |
|-----------|-------|----------------------|----------|
| 1 (primär) | Taupunktdifferenz | TP_innen > TP_außen + Schwelle_AN | Physikalisch korrekte Entscheidung |
| 2 (Safety) | Temperatur-Guard | T_innen > T_außen | Verhindert Kondensation an kalten Innenwänden |
| 3 (Trigger) | Feuchte-Trigger | rH_innen > Schwelle (55–65%) | Auslöser: ab wann überhaupt gehandelt werden muss |
| 4 (Safety) | Frostschutz | T_innen > 5°C | Keine Lüftung bei Frostgefahr |
| 5 (Safety) | Trockenschutz | rH_innen > 30% | Bausubstanz braucht Mindestfeuchte |
| 6 (optional) | Wandtemperatur | TP_außen < T_wand | Verhindert Kondensation an Kellerwand |
| 7 (optional) | Regen-Guard | Kein Regen aktiv | Regen kann Lüftung wirkungslos machen |

**Hysterese mit zwei Schwellen (paul53-Pattern):**
```
Lüfter AN:  TP_innen - TP_außen > 1.5K  UND  rH > 60%  UND  T_innen > 5°C
Lüfter AUS: TP_innen - TP_außen < 0.5K  ODER rH < 55%  ODER T_innen < 3°C
```
AN-Schwelle ≠ AUS-Schwelle verhindert Flattern besser als einfache Hysterese.

## Vier Lüftungsziele (vor jeder Analyse klären)

| Ziel | Entscheidungsgröße | Wann |
|------|-------------------|------|
| **Frischluft** (CO2/Geruch) | abs. Feuchte ≈ gleich reicht | Immer sinnvoll |
| **Entfeuchtung** | abs. Feuchte außen **deutlich** unter innen | Hauptziel bei Keller/Bad |
| **Heizkosten sparen** | Temperatur-Differenz mitbeachten | Winteroptimierung |
| **Kondensation verhindern** | Taupunkt vs. Wandtemperatur | Schimmelprävention |

**Schritt 0 der Anlagenanalyse: "Was ist das Ziel?" bestimmt die Gewichtung.**

## Sommerfalle Keller — KRITISCH

**Das Problem:** Im Sommer ist Außenluft warm UND feucht. Kellerwände sind 12–16°C kühl.
Warme feuchte Luft strömt ein → kondensiert an kühlen Kellerwänden → Schimmel.

**Praxis-Erfahrung:** Taupunktlüftung funktioniert 8–10 Monate/Jahr zuverlässig.
Im Hochsommer (Juli/August) reicht sie oft nicht → Entfeuchter als Ergänzung nötig.

**Schutz:** Temperatur-Guard ist PFLICHT. FSM-Zustand BLOCKED wenn verletzt.
Im Zweifelsfall: Entfeuchter statt Lüfter.

**Mauerwerk trocknet langsam:** 1m³ Ziegel kann bis zu 1000L Wasser speichern.
Kellertrocknung dauert Wochen bis Monate, nicht Stunden.
Taupunktlüftung ist Dauerbetrieb — Geduld erforderlich.

## Architektur: Package + FSM

**Keine externen Abhängigkeiten.** Alles als HA-Bordmittel:
- Template-Sensoren (Jinja2) für Physik → im Package
- `input_select` als FSM-State → im Package
- `timer.*` für Nachlauf/Mindestlaufzeit/Cooldown/Zyklen → im Package
- `input_number` für konfigurierbare Schwellwerte → im Package
- `counter.*` für Zyklusbegrenzung → im Package
- Automationen als FSM-Übergänge → in automations.yaml

Passt in `lia fsm scan`, `lia fsm validate`, `lia fsm review`.

**Bekannte Alternativen (nur zur Info, nicht empfohlen):**
- HACS `thermal_comfort` — liefert Taupunkt/abs. Feuchte fertig, externe Abhängigkeit
- HA-native `mold_indicator` — anderer Use-Case (Schimmelfrüherkennung an Wärmebrücken, Kalibrierungsfaktor schwankt von 2–15 je nach thermischer Trägheit — Community-bestätigt unzuverlässig)

## Template-Sensoren (im Package)

### Absolute Feuchte

```yaml
template:
  - sensor:
      - name: "XX_Raum Absolute Feuchte"
        unique_id: fsm_vent_XX_raum_abs_humidity
        unit_of_measurement: "g/m³"
        state_class: measurement
        icon: mdi:water-percent
        state: >
          {% set t = states('sensor.XX_RAUM_TEMPERATUR') | float(none) %}
          {% set h = states('sensor.XX_RAUM_FEUCHTE') | float(none) %}
          {% if t is not none and h is not none %}
            {{ (6.112 * e**((17.67 * t) / (243.5 + t)) * h * 2.1674 / (t + 273.15)) | round(2) }}
          {% else %}
            unavailable
          {% endif %}

      - name: "Aussen Absolute Feuchte"
        unique_id: fsm_vent_aussen_abs_humidity
        unit_of_measurement: "g/m³"
        state_class: measurement
        icon: mdi:water-percent
        state: >
          {% set t = state_attr('weather.home', 'temperature') | float(none) %}
          {% set h = state_attr('weather.home', 'humidity') | float(none) %}
          {% if t is not none and h is not none %}
            {{ (6.112 * e**((17.67 * t) / (243.5 + t)) * h * 2.1674 / (t + 273.15)) | round(2) }}
          {% else %}
            unavailable
          {% endif %}
```

### Taupunkt

```yaml
      - name: "XX_Raum Taupunkt"
        unique_id: fsm_vent_XX_raum_dewpoint
        unit_of_measurement: "°C"
        device_class: temperature
        state_class: measurement
        icon: mdi:thermometer-water
        state: >
          {% set t = states('sensor.XX_RAUM_TEMPERATUR') | float(none) %}
          {% set h = states('sensor.XX_RAUM_FEUCHTE') | float(none) %}
          {% if t is not none and h is not none and h > 0 %}
            {% set a = 17.271 %}
            {% set b = 237.7 %}
            {% set gamma = (a * t / (b + t)) + log(h / 100) %}
            {{ (b * gamma / (a - gamma)) | round(2) }}
          {% else %}
            unavailable
          {% endif %}

      - name: "Aussen Taupunkt"
        unique_id: fsm_vent_aussen_dewpoint
        unit_of_measurement: "°C"
        device_class: temperature
        state_class: measurement
        icon: mdi:thermometer-water
        state: >
          {% set t = state_attr('weather.home', 'temperature') | float(none) %}
          {% set h = state_attr('weather.home', 'humidity') | float(none) %}
          {% if t is not none and h is not none and h > 0 %}
            {% set a = 17.271 %}
            {% set b = 237.7 %}
            {% set gamma = (a * t / (b + t)) + log(h / 100) %}
            {{ (b * gamma / (a - gamma)) | round(2) }}
          {% else %}
            unavailable
          {% endif %}
```

### Lüftungsentscheidung (binary_sensor, Dual-Schwelle)

```yaml
  - binary_sensor:
      - name: "XX_Raum Lueftung sinnvoll"
        unique_id: fsm_vent_XX_raum_ventilation_useful
        icon: mdi:weather-windy
        state: >
          {% set tp_in = states('sensor.XX_raum_taupunkt') | float(none) %}
          {% set tp_out = states('sensor.aussen_taupunkt') | float(none) %}
          {% set t_in = states('sensor.XX_RAUM_TEMPERATUR') | float(none) %}
          {% set t_out = state_attr('weather.home', 'temperature') | float(none) %}
          {% set rh_in = states('sensor.XX_RAUM_FEUCHTE') | float(none) %}
          {% set thr_on = states('input_number.fsm_vent_XX_raum_dewpoint_thr_on') | float(1.5) %}
          {% set thr_off = states('input_number.fsm_vent_XX_raum_dewpoint_thr_off') | float(0.5) %}
          {% set rh_on = states('input_number.fsm_vent_XX_raum_rh_trigger_on') | float(60) %}
          {% set prev = this.state | default('off') %}
          {% if tp_in is not none and tp_out is not none
             and t_in is not none and t_out is not none
             and rh_in is not none %}
            {% set delta = tp_in - tp_out %}
            {% if prev == 'off' %}
              {{ delta > thr_on and rh_in > rh_on and t_in > t_out and t_in > 5 }}
            {% else %}
              {{ delta > thr_off and rh_in > 30 and t_in > 3 }}
            {% endif %}
          {% else %}
            {{ prev == 'on' }}
          {% endif %}
```
Hinweis: Dual-Schwelle via `this.state` — AN bei Δ>1.5K/rH>60%, AUS erst bei Δ<0.5K oder rH<30% oder T<3°C.
Frostschutz (5°C AN / 3°C AUS) und Trockenschutz (30%) integriert.

### Feuchte-Spike Erkennung (Bad)

**Variante A: EMA-Baseline (kein zusätzlicher Sensor nötig)**
```yaml
      - name: "XX_Bad Feuchte Spike"
        unique_id: fsm_vent_XX_bad_humidity_spike
        icon: mdi:water-alert
        state: >
          {% set current = states('sensor.XX_BAD_FEUCHTE') | float(none) %}
          {% set baseline = states('sensor.fsm_vent_XX_bad_rh_baseline') | float(none) %}
          {% if current is not none and baseline is not none %}
            {{ (current - baseline) > states('input_number.fsm_vent_XX_bad_spike_delta') | float(10) }}
          {% else %}
            false
          {% endif %}

      - name: "XX_Bad Feuchte Baseline"
        unique_id: fsm_vent_XX_bad_rh_baseline
        unit_of_measurement: "%"
        state_class: measurement
        state: >
          {% set h = states('sensor.XX_BAD_FEUCHTE') | float(none) %}
          {% set prev = states('sensor.fsm_vent_XX_bad_rh_baseline') | float(none) %}
          {% if h is not none and prev is not none %}
            {{ (prev * 0.95 + h * 0.05) | round(1) }}
          {% elif h is not none %}
            {{ h }}
          {% else %}
            unavailable
          {% endif %}
```
EMA (α=0.05), ≈20min Halbwertszeit. Kein `statistics`-Sensor nötig.

**Variante B: HA-native Derivative-Sensor**
```yaml
sensor:
  - platform: derivative
    source: sensor.XX_BAD_FEUCHTE
    name: "XX_Bad Feuchte Anstieg"
    unit_time: min
    time_window: "00:05:00"
```
Vorteil: HA-Bordmittel. Nachteil: Nach HA-Restart wird State `unknown` →
kann Automation fälschlich triggern. `not_from: [unavailable, unknown]` ist PFLICHT.

## FSM-Zustandsmodelle

### UC-1: Bad-Ablüfter — L2 FSM

```
Zustände: OFF | ACTIVE | COOLDOWN | MANUAL_ON | MANUAL_OFF

OFF ──[Spike erkannt]──→ ACTIVE
ACTIVE ──[Spike vorbei]──→ COOLDOWN (timer: Nachlauf)
COOLDOWN ──[timer abgelaufen]──→ OFF
COOLDOWN ──[Spike erneut]──→ ACTIVE (timer cancel + restart)
* ──[Dashboard MANUAL_ON]──→ MANUAL_ON (timer: max Laufzeit)
* ──[Dashboard MANUAL_OFF]──→ MANUAL_OFF
MANUAL_ON ──[timer abgelaufen]──→ OFF
MANUAL_OFF ──[Dashboard Auto]──→ OFF
```

**Aktor:** OFF / MANUAL_OFF → Lüfter AUS. Alle anderen → Lüfter AN.

### UC-3: Taupunkt-Kellerlüftung — L2 FSM (mit Zyklen)

```
Zustände: IDLE | VENTILATING | PAUSE | COOLDOWN | BLOCKED | MANUAL_ON | MANUAL_OFF

IDLE ──[Lüftung sinnvoll ON]──→ VENTILATING (counter increment)
VENTILATING ──[timer Laufzeit abgelaufen]──→ PAUSE (Lüfter AUS, timer Pause)
VENTILATING ──[Lüftung sinnvoll OFF]──→ COOLDOWN
VENTILATING ──[Guard verletzt]──→ BLOCKED
PAUSE ──[timer Pause abgelaufen + Lüftung sinnvoll + counter < max]──→ VENTILATING
PAUSE ──[timer Pause abgelaufen + Lüftung NICHT sinnvoll]──→ IDLE
PAUSE ──[counter >= max]──→ IDLE (Tageslimit erreicht)
COOLDOWN ──[timer abgelaufen]──→ IDLE
BLOCKED ──[Guards OK + Lüftung sinnvoll]──→ VENTILATING
BLOCKED ──[rH < Trigger]──→ IDLE
* ──[Dashboard MANUAL_ON]──→ MANUAL_ON (timer: max Laufzeit)
* ──[Dashboard MANUAL_OFF]──→ MANUAL_OFF
MANUAL_ON ──[timer abgelaufen]──→ IDLE
MANUAL_OFF ──[Dashboard Auto]──→ IDLE
```

**Zyklusbetrieb (Schwille/swa72-Pattern):**
45min Lüften → 30min Pause → 45min Lüften → ... max 5 Zyklen/Tag.
In der Pause kann die Kellerluft Feuchtigkeit aus Wänden aufnehmen.
Counter wird täglich um 12:00 zurückgesetzt (timer oder `time_pattern`).

**BLOCKED-Bedingungen:**
- Temperatur-Guard verletzt (T_innen ≤ T_außen, Sommerfalle)
- Frostschutz (T_innen < 5°C)
- Trockenschutz (rH_innen < 30%)

**Package Helpers:**
```yaml
input_select:
  fsm_vent_XX_keller_state:
    options:
      - IDLE
      - VENTILATING
      - PAUSE
      - COOLDOWN
      - BLOCKED
      - MANUAL_ON
      - MANUAL_OFF

timer:
  fsm_vent_XX_keller_run:
    restore: true
  fsm_vent_XX_keller_pause:
    restore: true
  fsm_vent_XX_keller_cooldown:
    restore: true
  fsm_vent_XX_keller_manual_timeout:
    restore: true

counter:
  fsm_vent_XX_keller_cycles:
    initial: 0
    step: 1
    minimum: 0
    maximum: 10
    icon: mdi:counter

input_number:
  fsm_vent_XX_raum_dewpoint_thr_on:
    min: 0.5
    max: 5
    step: 0.5
    unit_of_measurement: K
    icon: mdi:thermometer-chevron-up
  fsm_vent_XX_raum_dewpoint_thr_off:
    min: 0
    max: 3
    step: 0.5
    unit_of_measurement: K
    icon: mdi:thermometer-chevron-down
  fsm_vent_XX_raum_rh_trigger_on:
    min: 45
    max: 75
    step: 5
    unit_of_measurement: "%"
    icon: mdi:water-percent
  fsm_vent_XX_keller_run_minutes:
    min: 15
    max: 90
    step: 15
    unit_of_measurement: min
    icon: mdi:fan
  fsm_vent_XX_keller_pause_minutes:
    min: 15
    max: 60
    step: 15
    unit_of_measurement: min
    icon: mdi:pause-circle-outline
  fsm_vent_XX_keller_max_cycles:
    min: 1
    max: 10
    step: 1
    icon: mdi:counter
  fsm_vent_XX_keller_manual_minutes:
    min: 30
    max: 480
    step: 30
    unit_of_measurement: min
```

**Aktor:** IDLE / PAUSE / COOLDOWN / BLOCKED / MANUAL_OFF → Lüfter AUS.
VENTILATING / MANUAL_ON → Lüfter AN.

### UC-4: Entfeuchter-Steuerung — L2 FSM

```
Zustände: IDLE | DEHUMIDIFYING | COOLDOWN | WINDOW_OPEN | MANUAL_ON | MANUAL_OFF

IDLE ──[rH > Schwelle UND Lüftung NICHT sinnvoll UND Fenster zu]──→ DEHUMIDIFYING
DEHUMIDIFYING ──[rH < Schwelle - Hysterese]──→ COOLDOWN (timer: Kompressorschutz 10min)
DEHUMIDIFYING ──[Fenster auf]──→ WINDOW_OPEN (Aktor sofort AUS)
COOLDOWN ──[timer abgelaufen]──→ IDLE
WINDOW_OPEN ──[Fenster zu]──→ IDLE (Re-Evaluation)
* ──[Dashboard MANUAL_ON]──→ MANUAL_ON
* ──[Dashboard MANUAL_OFF]──→ MANUAL_OFF
MANUAL_ON ──[Fenster auf]──→ WINDOW_OPEN (Safety override)
```

**Kompressorschutz:** Timer COOLDOWN 10min Default. Schnelles An/Aus beschädigt Kompressor.

**Koordination UC-3 + UC-4:**
Entfeuchter NUR wenn Lüftung NICHT sinnvoll (BLOCKED oder Differenz zu gering).
Nie gleichzeitig: trockene Luft vom Entfeuchter wird sonst rausgeblasen (AP-V03).

### UC-2: Lüftungsempfehlung (nur Sensor, keine FSM)

Kein FSM nötig — `binary_sensor.XX_raum_lueftung_sinnvoll` + Notification (L0):
```yaml
trigger:
  - trigger: state
    entity_id: binary_sensor.XX_raum_lueftung_sinnvoll
    to: "on"
    for: "00:05:00"
    not_from:
      - unavailable
      - unknown
action:
  - action: notify.notify
    data:
      title: "Lüften empfohlen"
      message: "{{ state_attr('binary_sensor.XX_raum_lueftung_sinnvoll', 'friendly_name') }}: Fenster öffnen senkt Feuchtigkeit."
```

## Anti-Patterns

**AP-V01: Nur relative Feuchte als Trigger.**
Fix: Taupunktdifferenz via binary_sensor.

**AP-V02: Keller-Lüftung ohne Temperatur-Guard.**
Fix: FSM-Zustand BLOCKED. `T_innen > T_aussen` als PFLICHT.

**AP-V03: Entfeuchter + Lüfter gleichzeitig.**
Fix: Entfeuchter nur wenn Lüftung NICHT sinnvoll. Fensterkontakt-Interlock.

**AP-V04: `float()` ohne Fallback.**
Fix: `| float(none)` + `{% if t is not none %}`.

**AP-V05: `states()` statt `state_attr()` für Wetter-Entitäten.**
Fix: `state_attr('weather.home', 'temperature')`.

**AP-V06: Nachlauf mit `delay:` statt `timer.*`.**
Fix: timer Entity. Identisch zu FSM-Regel.

**AP-V07: Feuchte-Spike ohne Baseline.**
Fix: EMA-Baseline oder Derivative-Sensor.

**AP-V08: Simon42 Formel-Bug.**
Original nutzt Feuchte-Entity auch für Temperatur. Templates hier korrekt.

**AP-V09: Kein Kompressorschutz bei Entfeuchter.**
Fix: FSM COOLDOWN 10min.

**AP-V10: State-Trigger ohne `not_from: [unavailable, unknown]`.**
Besonders kritisch: Derivative-Sensor wird `unknown` nach HA-Restart.

**AP-V11: mold_indicator Kalibrierungsfaktor unzuverlässig.**
Community-Messung: Faktor schwankt 2–15 je nach thermischer Trägheit.
Besser: DS18B20 direkt an Kältepunkt (Fensterrahmen/Kellerwand).

**AP-V12: Nur Abluft ohne Zuluft.**
Nur-Abluft-Lüfter erzeugt Unterdruck → zieht warme feuchte Luft aus dem EG nach unten.
Fix: Zwei gegenläufige Lüfter (Zuluft + Abluft) oder Zuluftöffnung sicherstellen.

**AP-V13: Einfache Hysterese statt Dual-Schwelle.**
Einfache Hysterese (±1K um Schwelle) flattert bei grenzwertigen Bedingungen.
Fix: AN-Schwelle ≠ AUS-Schwelle (paul53-Pattern: AN bei Δ1.5K, AUS bei Δ0.5K).

**AP-V14: Kein Frostschutz / Trockenschutz.**
Kommerzielle Geräte (AKE 100/150) schalten ab bei T<5°C UND bei rH<30%.
Fix: Beide Guards in FSM BLOCKED-Bedingungen.

**AP-V15: Dauerbetrieb statt Zyklus.**
Dauerlüften ist weniger effektiv als zyklisch (45min AN / 30min Pause).
In der Pause nimmt Kellerluft erneut Feuchtigkeit aus Wänden auf.
Fix: VENTILATING→PAUSE→VENTILATING mit Counter.

## Anlagenanalyse

**Schritt 0: Was ist das Ziel?** (Frischluft / Entfeuchtung / Heizkosten / Schimmelprävention)

| Schritt | Frage | Beispiel |
|---------|-------|----------|
| A — Raumtyp | Keller/Bad/Wohnraum? | Keller = Sommerfalle + Zyklen |
| B — Sensorik | Innen T+rH? Außen T+rH? Wand-T? | SNZB-02 innen, eigener Außensensor |
| C — Aktorik | Lüfter/Entfeuchter? Zuluft+Abluft? | Shelly Plug S, 2 Lüfter gegenläufig |
| D — Außen-Referenz | **Eigener Sensor** oder Wetterdienst? | Eigener = Pflicht für Keller |
| E — Fensterkontakte | Interlock vorhanden? | SNZB-04 am Kellerfenster |
| F — Bestandsautomationen | Konflikte? Zeitsteuerung? | Bestehende Lüfter-Zeitschaltuhr? |

**Erst Analyse, dann Vorschlag. Nie blind UC-3 deployen wenn UC-2 reicht.**

**Level-Empfehlung:**
| Situation | Level | Use-Case |
|-----------|-------|----------|
| "Sag mir wann ich lüften soll" | L0 | UC-2 (Notification) |
| Bad-Lüfter nach dem Duschen | L2 | UC-1 (Spike-FSM) |
| Keller trocken halten | L2 | UC-3 (Taupunkt-FSM + Zyklen) |
| Entfeuchter automatisch | L2 | UC-4 (Entfeuchter-FSM) |
| Keller + Entfeuchter kombiniert | L3 | UC-3 + UC-4 (Koordination) |

## Hardware-Referenz

### Temperatur/Feuchte-Sensoren

| Modell | Protokoll | Besonderheit |
|--------|-----------|-------------|
| SONOFF SNZB-02D | Zigbee | Display, günstig, gut |
| Aqara WSDCGQ11LM | Zigbee | Bewährt, kompakt |
| Xiaomi LYWSD03MMC | BLE | Sehr günstig, Custom FW (ATC) nötig, ESP32 BLE-Proxy |
| SHT4x (ESPHome) | WLAN/I2C | Hohe Präzision, DIY |
| BME280 (ESPHome) | WLAN/I2C | Temp+Feuchte+Druck, DIY |
| HmIP-STHO | HmIP 868MHz | Außensensor, bewährt |

**Außensensor:** Eigener Sensor ist PFLICHT für Keller-Lüftung.
Wetterdienst (weather.home) ist Fallback — nächste Station kann km entfernt sein, Mikroklima weicht ab.
Wetterdienst akzeptabel nur für UC-2 (Notification).

**Wandtemperatur (optional, fortgeschritten):**
DS18B20 an Kellerwand = Kondensations-Guard. Taupunkt der Zuluft muss unter Wandtemperatur bleiben.
Sinnvoll bei problematischen Kellern mit bekannten Kältepunkten.

### Aktoren

| Modell | Typ | Use-Case |
|--------|-----|----------|
| Shelly Plug S/Plus | Schaltaktor | Lüfter, Entfeuchter |
| Shelly 1/Plus | Unterputz-Relais | Fest verdrahteter Lüfter |
| SONOFF ZBMINI | Zigbee Relais | Fest verdrahtet, kompakt |
| HmIP-FSM/PSM | HmIP Schaltaktor | Homematic-Ökosystem |

### Lüfter-Installation (Keller)

- **Zwei Lüfter:** Einer Zuluft, einer Abluft. Gegenüberliegend für Durchströmung.
- **Nicht** beide als Abluft (erzeugt Unterdruck → zieht feuchte Luft aus EG).
- Entfeuchter-Position: Zwischen den Lüftern (nicht am Auslass, AP-V03).
- Rückstauklappe empfohlen (verhindert Rückströmung bei Lüfter-Stillstand).
- Lärmarme Modelle wählen — Nachtbetrieb.

### Kommerzielle Referenzgeräte (nicht empfohlen, nur Benchmark)

Schwille Typ 100-600/720, Maico AKE 100/150, inVENTer Connect + Smart+ Sylt.
Features: Taupunktsteuerung, Frostschutz, Trockenschutz, Intervallbetrieb, Wandtemperatursensor.
Kosten: 300–700€. LIA repliziert die Logik mit HA-Bordmitteln.

### Autonome ESPHome-Lösung (Variante)

ESP32 + BME280 (innen) + BME280 (außen) + Relais. Taupunkt-Berechnung + Hysterese + Guards komplett auf dem ESP.
HA ist nur Dashboard/Override, kein Single Point of Failure.
Community-Projekte: DewAir (Codeberg), jwmw ESPHome-YAML (HA Community).
Sinnvoll wenn HA-Ausfallsicherheit kritisch ist (z.B. Ferienwohnung).

## Startup-Recovery (D-07)

```yaml
trigger:
  - trigger: homeassistant
    event: start
action:
  - delay: "00:00:30"
  - choose:
      - conditions:
          - condition: state
            entity_id: input_select.fsm_vent_XX_state
            state: VENTILATING
        sequence:
          - if:
              - condition: state
                entity_id: binary_sensor.XX_raum_lueftung_sinnvoll
                state: "on"
            then:
              - action: switch.turn_on
                target:
                  entity_id: switch.XX_LUEFTER
              - action: timer.start
                target:
                  entity_id: timer.fsm_vent_XX_keller_run
                data:
                  duration: "{{ states('input_number.fsm_vent_XX_keller_run_minutes') | int(45) * 60 }}"
            else:
              - action: input_select.select_option
                target:
                  entity_id: input_select.fsm_vent_XX_state
                data:
                  option: IDLE
              - action: switch.turn_off
                target:
                  entity_id: switch.XX_LUEFTER
      - conditions:
          - condition: state
            entity_id: input_select.fsm_vent_XX_state
            state: MANUAL_ON
        sequence:
          - action: timer.start
            target:
              entity_id: timer.fsm_vent_XX_keller_manual_timeout
            data:
              duration: "{{ states('input_number.fsm_vent_XX_keller_manual_minutes') | int(60) * 60 }}"
          - action: switch.turn_on
            target:
              entity_id: switch.XX_LUEFTER
      - conditions:
          - condition: state
            entity_id: input_select.fsm_vent_XX_state
            state: DEHUMIDIFYING
        sequence:
          # Entfeuchter: Re-evaluate, Fenster-Check
          - if:
              - condition: state
                entity_id: binary_sensor.XX_fenster
                state: "off"
            then:
              - action: switch.turn_on
                target:
                  entity_id: switch.XX_ENTFEUCHTER
            else:
              - action: input_select.select_option
                target:
                  entity_id: input_select.fsm_vent_XX_state
                data:
                  option: WINDOW_OPEN
```

## Dashboard-Card Vorlage

```yaml
type: vertical-stack
title: "XX_Raum Raumklima"
cards:
  - type: horizontal-stack
    cards:
      - type: entity
        entity: sensor.XX_RAUM_TEMPERATUR
        name: Temperatur
      - type: entity
        entity: sensor.XX_RAUM_FEUCHTE
        name: Feuchte
  - type: horizontal-stack
    cards:
      - type: entity
        entity: sensor.XX_raum_taupunkt
        name: Taupunkt
      - type: entity
        entity: sensor.XX_raum_absolute_feuchte
        name: Abs. Feuchte
  - type: entity
    entity: binary_sensor.XX_raum_lueftung_sinnvoll
    name: Lüftung sinnvoll
    state_color: true
  - type: entity
    entity: input_select.fsm_vent_XX_state
    name: FSM-Status
  - type: conditional
    conditions:
      - condition: state
        entity: input_select.fsm_vent_XX_state
        state: BLOCKED
    card:
      type: markdown
      content: "⚠️ Lüften kontraproduktiv — Entfeuchter empfohlen"
  - type: conditional
    conditions:
      - condition: state
        entity: input_select.fsm_vent_XX_state
        state_not: IDLE
    card:
      type: horizontal-stack
      cards:
        - type: entity
          entity: timer.fsm_vent_XX_keller_run
          name: Laufzeit
        - type: entity
          entity: counter.fsm_vent_XX_keller_cycles
          name: Zyklen
```

## Checkliste vor jedem Deployment

```
□ Schritt 0: Lüftungsziel geklärt (Frischluft/Entfeuchtung/Heizkosten/Schimmel)
□ Anlagenanalyse A–F durchgeführt
□ Level gewählt (UC-2 Notification reicht? Oder FSM nötig?)
□ Eigener Außensensor für Keller-Lüftung (nicht Wetterdienst)
□ Temperatur-Guard aktiv (Sommerfalle, AP-V02)
□ Frostschutz T<5°C → BLOCKED (AP-V14)
□ Trockenschutz rH<30% → BLOCKED (AP-V14)
□ Dual-Schwelle Hysterese (AN ≠ AUS, AP-V13)
□ Zyklisches Lüften mit Pause + Counter (Keller, AP-V15)
□ Zuluft + Abluft, nicht nur Abluft (AP-V12)
□ Entfeuchter-Koordination: nie gleichzeitig mit Lüfter (AP-V03)
□ Kompressorschutz-Timer bei Entfeuchter (AP-V09)
□ Fensterkontakt-Interlock für Entfeuchter (AP-V03)
□ Alle Template-Sensoren mit float(none) Fallback (AP-V04)
□ state_attr() für Wetter-Attribute (AP-V05)
□ Timer statt delay: für >2s (AP-V06)
□ not_from: [unavailable, unknown] an allen State-Triggern (AP-V10)
□ Startup-Recovery (D-07) für alle FSM-Zustände
□ "OFF" in input_select.options in Anführungszeichen
□ lia validate vor Write
□ ha core check nach Write
```


## HA 2026.4 — door.opened/door.closed für Fensterkontakte

```yaml
trigger:
  - trigger: door
    event: opened
    entity_id: binary_sensor.fenster_bad
action:
  - action: fan.turn_off
    target:
      entity_id: fan.lueftung_bad
```
