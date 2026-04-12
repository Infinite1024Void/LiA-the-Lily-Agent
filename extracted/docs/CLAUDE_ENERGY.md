# LIA — Energy Domain · PV / Batterie / Wallbox / Kaskade
<!-- Tiered Loading: wird geladen bei Energie-Aufgaben, PV, Batterie, Wallbox, Energy-Dashboard -->
<!-- lily-agent · CLAUDE_ENERGY.md v3 · 2026-03-25 -->
<!-- Gap-Analyse: F-01..F-08 aus HA-Community-Recherche eingearbeitet -->

## Physik-Grundlagen

```
                    ┌──────────┐
        Sonne ────→ │    PV    │
                    └────┬─────┘
                         │ PV-Erzeugung (W)
                         ▼
              ┌──────────────────────┐
              │   Verteilerpunkt     │
              │   (Zaehler/Shelly)   │
              └──┬────┬────┬────┬───┘
                 │    │    │    │
                 ▼    ▼    ▼    ▼
              Haus  Batt  WB  Netz
              Last  lade  lade einsp.
```

**Schluesselgroessen:**

| Groesse | Einheit | HA device_class | state_class |
|---------|---------|-----------------|-------------|
| PV-Leistung | W | `power` | `measurement` |
| Hausverbrauch | W | `power` | `measurement` |
| Netzleistung | W | `power` | `measurement` |
| Batterie-SoC | % | `battery` | `measurement` |
| PV-Ertrag Tag | kWh | `energy` | `total_increasing` |
| PV-Ertrag Total | kWh | `energy` | `total_increasing` |
| Netzbezug Total | kWh | `energy` | `total_increasing` |
| Netzeinspeisung Total | kWh | `energy` | `total_increasing` |
| Eigenverbrauch | % | — | — |
| Autarkie | % | — | — |

**Eigenverbrauch** = (Erzeugung - Einspeisung) / Erzeugung × 100
**Autarkie** = (Verbrauch - Netzbezug) / Verbrauch × 100
Beide IMMER aus kumulierten kWh (Utility Meter Tageswerte) berechnen, NIE aus Momentanwerten (W).

### Vorzeichen-Konvention (PFLICHT bei Ersteinrichtung)

Hersteller nutzen verschiedene Vorzeichen. Bei Onboarding empirisch verifizieren:

| Test | Erwartung |
|------|-----------|
| Nachts bei Netzbezug | grid_power = positiv |
| Sonne + wenig Last | grid_power = negativ |
| Batterie lädt | battery_power Vorzeichen notieren |

Ergebnis in `system-info.md` dokumentieren. Bekannte Konventionen:

| Hersteller | Netz: Bezug=+ Einsp.=- | Batterie: Laden=+ Entl.=- |
|------------|:----------------------:|:-------------------------:|
| MTEC EnergyButler | ✅ | ✅ |
| SMA, Fronius, Huawei | ✅ | ✅ |
| Kostal | ✅ | ❌ (invertiert) |
| OpenDTU (nur PV) | immer + | — |

**Nie blind vertrauen — immer messen.**

---

## Entity-Klassen fuer Energy Dashboard

**Pflicht-Attribute damit Entity im Energy Dashboard sichtbar wird:**

| Attribut | Wert | Ohne = |
|----------|------|--------|
| `state_class` | `total_increasing` oder `total` | unsichtbar |
| `device_class` | `energy` | unsichtbar |
| `unit_of_measurement` | `kWh` | unsichtbar |

Power-Entities (W) sind KEINE Energy-Entities (kWh). Dashboard braucht kWh.

### Measurement vs. Total — Entscheidungsregel

| Typ | state_class | Nacht-Wrapper |
|-----|-------------|:-------------:|
| Momentanwert (W, A, V, Hz, °C) | `measurement` | ✅ Wrappen → 0 |
| Tagesertrag (kWh, reset@Mitternacht) | `total_increasing` | ✅ OHNE state_class wrappen |
| Gesamtertrag (kWh, nie reset) | `total_increasing` | ❌ NICHT wrappen |
| Zaehlerstand (kWh, kumulativ) | `total` | ❌ NICHT wrappen |

---

## Wechselrichter Nacht-Unavailable (L-SOL-01)

WR ohne Nachtbetrieb schaltet ab → Integration meldet `unavailable`.
Dashboard-Luecken, Automation-Conditions evaluieren zu false/Error.

### Template-Wrapper Pattern (Package)

```yaml
# packages/energy_templates.yaml
# Template-Wrapper fuer WR-Entities die nachts unavailable werden

template:
  - sensor:
      # ── Measurement: wrappen MIT state_class ──
      - name: "tpl_pv_power"
        unique_id: tpl_pv_power
        device_class: power
        unit_of_measurement: "W"
        state_class: measurement
        state: >-
          {% set v = states('sensor.WR_pv_power') %}
          {{ v if v not in ['unknown', 'unavailable'] else 0 }}
        availability: "{{ true }}"

      # Analog fuer: voltage, current, frequency, temperature, power_factor

      # ── yieldday: wrappen OHNE state_class ──
      # Visuell 0, kein Energy-Dashboard-Impact
      - name: "tpl_pv_yieldday"
        unique_id: tpl_pv_yieldday
        device_class: energy
        unit_of_measurement: "kWh"
        # KEIN state_class — bewusst (L-SOL-01)
        state: >-
          {% set v = states('sensor.WR_yieldday') %}
          {{ v if v not in ['unknown', 'unavailable'] else 0 }}
        availability: "{{ true }}"

      # ── yieldtotal: NICHT wrappen ──
      # Original-Entity direkt im Energy Dashboard verwenden
```

**Wrapping-Entscheidung:**

```
Momentan (W/A/V/Hz/°C) → wrappen MIT state_class: measurement
yieldday (kWh, daily)   → wrappen OHNE state_class
yieldtotal (kWh, kum.)  → NICHT wrappen
Zaehlerstand (kWh)      → NICHT wrappen
```

Dashboard-Cards und Automation-Conditions auf `tpl_*`-Entities umstellen.
Energy Dashboard Solar Production → Original yieldtotal (NICHT tpl_*).

**`availability: "{{ true }}"` ist Pflicht** — ohne das wird Template-Sensor
auch unavailable wenn Quell-Entity unavailable ist.

---

## Energy Dashboard Setup

```
Settings → Dashboards → Energy
├── Grid Consumption:  sensor.*_grid_import_total  (kWh, total_increasing)
├── Return to Grid:    sensor.*_grid_export_total  (kWh, total_increasing)
├── Solar Production:  sensor.*_yieldtotal         (kWh, total_increasing, ORIGINAL)
├── Battery In:        sensor.*_charge_total       (kWh, total_increasing)
├── Battery Out:       sensor.*_discharge_total    (kWh, total_increasing)
└── Individual Devices: sensor.*_wallbox_energy    (kWh, total_increasing)
```

### Utility Meter (Tages-/Monats-/Jahresauswertung)

```yaml
# packages/energy_utility_meters.yaml
utility_meter:
  energy_pv_daily:
    source: sensor.WR_yieldtotal
    name: "PV Ertrag Täglich"
    cycle: daily
  energy_pv_monthly:
    source: sensor.WR_yieldtotal
    name: "PV Ertrag Monatlich"
    cycle: monthly
  energy_grid_import_daily:
    source: sensor.ZAEHLER_grid_import_total
    name: "Netzbezug Täglich"
    cycle: daily
  energy_grid_export_daily:
    source: sensor.ZAEHLER_grid_export_total
    name: "Netzeinspeisung Täglich"
    cycle: daily
```

Utility Meter IMMER auf Original-Entity, NIE auf tpl_*-Wrapper (AP-EN-08).

### Eigenverbrauch + Autarkie Templates

```yaml
template:
  - sensor:
      - name: "Eigenverbrauchsquote"
        unique_id: tpl_eigenverbrauch_pct
        unit_of_measurement: "%"
        state: >-
          {% set erz = states('sensor.energy_pv_daily') | float(0) %}
          {% set exp = states('sensor.energy_grid_export_daily') | float(0) %}
          {{ (((erz - exp) / erz) * 100) | round(1) if erz > 0.01 else 0 }}

      - name: "Autarkiequote"
        unique_id: tpl_autarkie_pct
        unit_of_measurement: "%"
        state: >-
          {% set imp = states('sensor.energy_grid_import_daily') | float(0) %}
          {% set erz = states('sensor.energy_pv_daily') | float(0) %}
          {% set exp = states('sensor.energy_grid_export_daily') | float(0) %}
          {% set verb = imp + erz - exp %}
          {{ (((verb - imp) / verb) * 100) | round(1) if verb > 0.01 else 0 }}
```

---

## Kaskaden-FSM: PV-Ueberschuss-Verteilung

### Priorisierung

```
1. Hausverbrauch (immer, nicht steuerbar)
2. Batteriespeicher (bis SoC-Obergrenze)
3. Steuerbare Verbraucher nach Prioritaet (F-01):
   3a. Geraet Prio 1 (z.B. Waermepumpe SG-Ready)
   3b. Geraet Prio 2 (z.B. Heizstab)
   3c. Geraet Prio 3 (z.B. Pool-Pumpe)
4. Wallbox / EV (wenn angeschlossen + Freigabe)
5. Netzeinspeisung (Rest)
```

### State-Modell

```
GRID_IMPORT ←──────── kein PV / PV < Last
     │ PV > Last
     ▼
SELF_CONSUME ←──────── PV ≈ Last (±Hysterese)
     │ Ueberschuss > Schwelle
     ▼
BATTERY_CHARGE ←────── Ueberschuss → Batterie
     │ SoC voll
     ▼
DEVICE_CONSUME ←────── Ueberschuss → steuerbare Verbraucher (F-01)
     │ Alle Geraete versorgt / kein Geraet freigegeben
     ▼
EV_CHARGE ←─────────── Ueberschuss → Wallbox
     │ EV voll / getrennt / kein Ueberschuss
     ▼
EXPORT ←────────────── Rest → Netz
```

Jeder State kann zurueck auf GRID_IMPORT (PV=0) oder SELF_CONSUME (Ueberschuss sinkt).
DEVICE_CONSUME ist optional — ohne Geraete-Slots faellt die Kaskade auf Batterie→WB→Netz.

### Uebergangsbedingungen

| Von → Nach | Bedingung |
|------------|-----------|
| GRID_IMPORT → SELF_CONSUME | pv_avg > last fuer >30s |
| SELF_CONSUME → GRID_IMPORT | pv_avg < last fuer >30s |
| SELF_CONSUME → BATTERY_CHARGE | ueberschuss_avg > schwelle fuer >60s UND soc < soc_max |
| BATTERY_CHARGE → DEVICE_CONSUME | soc >= soc_max UND mind. 1 Geraet freigegeben |
| BATTERY_CHARGE → EV_CHARGE | soc >= soc_max UND kein Geraet UND ev_connected UND ev_freigabe |
| BATTERY_CHARGE → SELF_CONSUME | ueberschuss_avg < schwelle fuer >60s |
| DEVICE_CONSUME → EV_CHARGE | alle Geraete versorgt UND ev_connected UND ev_freigabe |
| DEVICE_CONSUME → EXPORT | alle Geraete versorgt UND kein EV |
| DEVICE_CONSUME → BATTERY_CHARGE | ueberschuss sinkt UND soc < soc_max |
| EV_CHARGE → EXPORT | ev_voll ODER NOT ev_connected |
| EV_CHARGE → BATTERY_CHARGE | NOT ev_freigabe UND soc < soc_max |
| EXPORT → BATTERY_CHARGE | soc < nachlade_schwelle UND ueberschuss_avg > schwelle |
| * → GRID_IMPORT | PV = 0 (Nacht, Wolken) |

**Alle Uebergaenge auf geglaettetem Ueberschuss** (`sensor.pv_uberschuss_avg_5min`),
nicht auf Momentanwert. Ausnahme: * → GRID_IMPORT (sofort bei PV=0).

### Hysterese-Regel (PFLICHT)

Nie auf exakte Schwellwerte triggern. Immer Hysterese:
- EIN-Schwelle: ueberschuss > 200W fuer 60s
- AUS-Schwelle: ueberschuss < 100W fuer 60s

Ohne Hysterese: Wolkendurchzug erzeugt Schalt-Ping-Pong (10×/min).
Alle Schwellwerte als `input_number` — nie hardcoded.

### Helpers (Package)

```yaml
# packages/energy_cascade_fsm.yaml
# Kaskaden-FSM PV-Ueberschuss | FIL-Level: L2
# Zugehoerige Automation: energy_cascade_fsm

input_select:
  energy_cascade_state:
    name: "Energie-Kaskade Zustand"
    options:
      - "GRID_IMPORT"
      - "SELF_CONSUME"
      - "BATTERY_CHARGE"
      - "DEVICE_CONSUME"
      - "EV_CHARGE"
      - "EXPORT"
    # KEIN initial:

input_number:
  energy_ueberschuss_schwelle:
    name: "Überschuss-Schwelle"
    min: 50
    max: 1000
    step: 50
    unit_of_measurement: "W"
    mode: slider
  energy_hysterese_ein:
    name: "Hysterese Ein"
    min: 50
    max: 500
    step: 25
    unit_of_measurement: "W"
    mode: slider
  energy_hysterese_aus:
    name: "Hysterese Aus"
    min: 25
    max: 250
    step: 25
    unit_of_measurement: "W"
    mode: slider
  energy_batterie_soc_max:
    name: "Batterie SoC Max"
    min: 80
    max: 100
    step: 5
    unit_of_measurement: "%"
    mode: slider
  energy_batterie_soc_nachlade:
    name: "Batterie SoC Nachlade-Schwelle"
    min: 20
    max: 80
    step: 5
    unit_of_measurement: "%"
    mode: slider

input_boolean:
  energy_ev_freigabe:
    name: "EV Laden Freigabe"
  energy_cascade_active:
    name: "Kaskade aktiv"

  # ── Geraete-Slots (F-01): 3 steuerbare Verbraucher ──
  # Slot 1-3: z.B. Heizstab, Pool-Pumpe, Waschmaschine
  # Platzhalter DEVICE_1..3 bei Deployment ersetzen
  energy_device_1_active:
    name: "Gerät 1 Freigabe"
  energy_device_2_active:
    name: "Gerät 2 Freigabe"
  energy_device_3_active:
    name: "Gerät 3 Freigabe"

  # ── Nur-Einschalten Flags (F-05) ──
  # on_only = Geraet wird bei Ueberschuss eingeschaltet, aber NICHT automatisch aus
  # Typisch: Waschmaschine, Spuelmaschine (Programm darf nicht unterbrochen werden)
  energy_device_1_on_only:
    name: "Gerät 1 Nur Einschalten"
  energy_device_2_on_only:
    name: "Gerät 2 Nur Einschalten"
  energy_device_3_on_only:
    name: "Gerät 3 Nur Einschalten"

input_number:
  # ── Geraete-Slots: Mindestleistung + Prioritaet + Mindestlaufzeit ──
  energy_device_1_min_power:
    name: "Gerät 1 Mindestleistung"
    min: 100
    max: 5000
    step: 100
    unit_of_measurement: "W"
    mode: slider
  energy_device_1_priority:
    name: "Gerät 1 Priorität"
    min: 1
    max: 10
    step: 1
    mode: slider
    # Niedrigere Zahl = hoehere Prioritaet (1 = zuerst ein, zuletzt aus)
  energy_device_1_min_runtime:
    name: "Gerät 1 Mindestlaufzeit"
    min: 0
    max: 120
    step: 5
    unit_of_measurement: "min"
    mode: slider
    # 0 = keine Mindestlaufzeit. >0 = Timer verhindert Abschaltung (F-05)

  energy_device_2_min_power:
    name: "Gerät 2 Mindestleistung"
    min: 100
    max: 5000
    step: 100
    unit_of_measurement: "W"
    mode: slider
  energy_device_2_priority:
    name: "Gerät 2 Priorität"
    min: 1
    max: 10
    step: 1
    mode: slider
  energy_device_2_min_runtime:
    name: "Gerät 2 Mindestlaufzeit"
    min: 0
    max: 120
    step: 5
    unit_of_measurement: "min"
    mode: slider

  energy_device_3_min_power:
    name: "Gerät 3 Mindestleistung"
    min: 100
    max: 5000
    step: 100
    unit_of_measurement: "W"
    mode: slider
  energy_device_3_priority:
    name: "Gerät 3 Priorität"
    min: 1
    max: 10
    step: 1
    mode: slider
  energy_device_3_min_runtime:
    name: "Gerät 3 Mindestlaufzeit"
    min: 0
    max: 120
    step: 5
    unit_of_measurement: "min"
    mode: slider

  # ── Einspeisebegrenzung (F-07) ──
  energy_max_export_power:
    name: "Max. Einspeiseleistung"
    min: 0
    max: 20000
    step: 100
    unit_of_measurement: "W"
    mode: slider
    # 0 = keine Begrenzung. Typisch: 70% der Anlagenleistung.
    # Bevorzugt WR-intern loesen. Nur nutzen wenn WR das nicht kann.

timer:
  # Mindestlaufzeit-Timer pro Geraete-Slot (F-05)
  energy_device_1_min_run:
    name: "Gerät 1 Mindestlaufzeit Timer"
  energy_device_2_min_run:
    name: "Gerät 2 Mindestlaufzeit Timer"
  energy_device_3_min_run:
    name: "Gerät 3 Mindestlaufzeit Timer"

template:
  - sensor:
      - name: "PV Überschuss"
        unique_id: tpl_pv_ueberschuss
        device_class: power
        unit_of_measurement: "W"
        state_class: measurement
        state: >-
          {% set pv = states('sensor.WR_pv_power') | float(0) %}
          {% set last = states('sensor.HAUS_verbrauch') | float(0) %}
          {{ [pv - last, 0] | max | round(0) }}

# ── Leistungsglaettung (F-02) ──
# Momentanwert schwankt bei Wolkendurchzug. Kaskade triggert auf geglaetteten Wert.
# statistics braucht ~5 Min Anlaufzeit nach Restart — bis dahin Momentanwert.
sensor:
  - platform: statistics
    name: "PV Überschuss Avg 5min"
    unique_id: tpl_pv_ueberschuss_avg
    entity_id: sensor.tpl_pv_ueberschuss
    state_characteristic: mean
    sampling_size: 60
    max_age:
      minutes: 5
```

### Automations-Hinweis

Kaskaden-FSM ist L2 — `for:` Conditions an Triggern statt timer.*, weil
Uebergaenge sensorgetrieben mit Hysterese sind (nicht timer-getrieben wie Praesenz).
`mode: queued` + `max: 10`. Trigger auf ueberschuss + soc + ev_connected + freigabe + master.
choose-Branches pro Uebergang (analog FSM-Playbook Sektion 5).

Wenn timer-basierte Uebergaenge noetig (z.B. EV-Mindestladedauer) → L3.

**Kaskade triggert auf geglaetteten Wert** (F-02):
`sensor.pv_uberschuss_avg_5min` statt `sensor.tpl_pv_ueberschuss` in allen
Trigger-Entities und numeric_state Conditions. Momentanwert nur fuer Dashboard.

---

## Geraete-Kaskade: Prioritaetsbasierte Verbraucher-Steuerung (F-01)

### Konzept

Zusaetzlich zur Kern-Kaskade (Batterie → WB → Netz) koennen bis zu 3
steuerbare Verbraucher priorisiert ein/ausgeschaltet werden.

```
Ueberschuss steigt:
  Prio 1 (niedrigster Wert) → zuerst einschalten
  Prio 2 → einschalten wenn noch Ueberschuss
  Prio 3 → einschalten wenn immer noch Ueberschuss

Ueberschuss sinkt:
  Prio 3 (hoechster Wert) → zuerst ausschalten
  Prio 2 → ausschalten wenn Ueberschuss noch zu niedrig
  Prio 1 → zuletzt ausschalten
```

### Einschalt-Logik (pro Geraete-Slot)

```yaml
# Beispiel choose-Branch fuer Geraet 1 (in energy_cascade_fsm Automation)
- conditions:
    # Geraet freigegeben
    - condition: state
      entity_id: input_boolean.energy_device_1_active
      state: "on"
    # Geraet aktuell aus
    - condition: state
      entity_id: switch.DEVICE_1
      state: "off"
    # Genug geglaetteter Ueberschuss fuer dieses Geraet
    - condition: numeric_state
      entity_id: sensor.pv_uberschuss_avg_5min
      above: input_number.energy_device_1_min_power
  sequence:
    - action: switch.turn_on
      target:
        entity_id: switch.DEVICE_1
    # Mindestlaufzeit-Timer starten (F-05)
    - action: timer.start
      target:
        entity_id: timer.energy_device_1_min_run
      data:
        duration:
          minutes: "{{ states('input_number.energy_device_1_min_runtime') | int(0) }}"
```

### Abschalt-Logik (pro Geraete-Slot)

```yaml
# Geraet ausschalten — NUR wenn:
# 1. Ueberschuss zu niedrig UND
# 2. Mindestlaufzeit-Timer abgelaufen (idle) UND
# 3. NICHT on_only
- conditions:
    - condition: state
      entity_id: switch.DEVICE_1
      state: "on"
    - condition: numeric_state
      entity_id: sensor.pv_uberschuss_avg_5min
      below: input_number.energy_device_1_min_power
    - condition: state
      entity_id: timer.energy_device_1_min_run
      state: "idle"
    - condition: state
      entity_id: input_boolean.energy_device_1_on_only
      state: "off"
  sequence:
    - action: switch.turn_off
      target:
        entity_id: switch.DEVICE_1
```

### Abschalt-Reihenfolge

Bei sinkendem Ueberschuss: Geraet mit **hoechstem** Prioritaets-Wert zuerst aus.
Realisierung: 3 separate choose-Branches, geordnet nach Prioritaet absteigend.
Oder: Template-Condition die Prioritaets-Werte vergleicht.

**Einfachste Variante (empfohlen):** Feste Reihenfolge der choose-Branches:
1. Geraet 3 pruefen (ausschalten wenn moeglich)
2. Geraet 2 pruefen
3. Geraet 1 pruefen (zuletzt)

Nutzer setzt Prioritaet ueber die Reihenfolge in der Automation, nicht ueber
dynamische Sortierung. Weniger elegant, aber debuggbar.

### on_only Geraete (F-05)

Waschmaschine/Spuelmaschine: Programm darf nicht unterbrochen werden.
- `energy_device_N_on_only: on` → Geraet wird bei Ueberschuss eingeschaltet
- Abschalt-Branch greift nicht (Condition `on_only: off` blockiert)
- Geraet laeuft bis Programmende (meldet sich selbst als `off`)
- Mindestlaufzeit-Timer ist bei on_only redundant, schadet aber nicht

### Mindestlaufzeit (F-05)

Waermepumpe/Kompressor: Mindestlaufzeit fuer Kompressor-Schutz.
- `energy_device_N_min_runtime: 15` → Timer 15 Min nach Einschalten
- Abschalt-Branch prueft `timer.energy_device_N_min_run: idle`
- Solange Timer laeuft: Geraet bleibt an, egal ob Ueberschuss sinkt

### Einspeisebegrenzung (F-07)

Wenn WR keine interne 70%-Begrenzung hat:
- `energy_max_export_power > 0` → bei Export > Limit naechsten Verbraucher einschalten
- Zusaetzliche Condition im Einschalt-Branch:
  `numeric_state: sensor.GRID_export_power above: input_number.energy_max_export_power`
- **Bevorzugt WR-intern loesen** — HA-seitig nur als Fallback

---

## Wallbox-Integration

### Lademodi

| Modus | Beschreibung |
|-------|--------------|
| Schnellladen | Max. Leistung, PV-unabhaengig |
| PV-Ueberschuss | Nur bei genuegend PV |
| Min+PV | Mindest-Ladestrom + PV-Aufstockung |

### EVCC-Koexistenz

Wenn **EVCC** installiert: WB-Steuerung NICHT in Kaskaden-FSM duplizieren.
EVCC steuert → HA monitort. Kopplung via MQTT.

```
MIT EVCC:  Kaskade ohne EV_CHARGE State. EVCC macht WB.
OHNE EVCC: Kaskade mit EV_CHARGE State. FSM steuert WB.
```

### WB-Steuerung ohne EVCC

Typische Entities: `switch.wallbox_charging` (ein/aus), `number.wallbox_current` (A),
`sensor.wallbox_power` (W), `binary_sensor.wallbox_connected`.

**Mindestladestrom:** Min. 6A einphasig (1.4 kW) / 6A dreiphasig (4.1 kW).
Unter Minimum: `switch.turn_off`, NICHT auf 0A regeln (AP-EN-03).

```yaml
# Soll-Strom Template mit 1p↔3p Fallback (F-06)
# Bei wenig Ueberschuss: 1-phasig laden (ab 1.4kW) statt komplett abschalten
# Bei viel Ueberschuss: 3-phasig laden (ab 4.1kW)
template:
  - sensor:
      - name: "Wallbox Soll-Strom"
        unique_id: tpl_wallbox_soll_strom
        unit_of_measurement: "A"
        state: >-
          {% set ue = states('sensor.pv_uberschuss_avg_5min') | float(0) %}
          {% set strom_3p = (ue / (3 * 230)) | round(0) %}
          {% set strom_1p = (ue / (1 * 230)) | round(0) %}
          {% if strom_3p >= 6 %}
            {{ [strom_3p, 16] | min }}
          {% elif strom_1p >= 6 %}
            {{ [strom_1p, 16] | min }}
          {% else %}
            0
          {% endif %}

      - name: "Wallbox Soll-Phasen"
        unique_id: tpl_wallbox_soll_phasen
        state: >-
          {% set ue = states('sensor.pv_uberschuss_avg_5min') | float(0) %}
          {% set strom_3p = (ue / (3 * 230)) | round(0) %}
          {{ 3 if strom_3p >= 6 else 1 }}
```

**Phasenumschaltung:** Nicht alle WB koennen per API umschalten.
Wenn WB `select.wallbox_phases` oder `number.wallbox_phases` hat:
Automation setzt Phasen nach `tpl_wallbox_soll_phasen`.
**Umschaltpause beachten** — manche WB brauchen 30s Pause (Schütz-Relais).
Wenn WB keine Phasenumschaltung hat: `tpl_wallbox_soll_phasen` ignorieren,
`tpl_wallbox_soll_strom` mit fester Phasen-Annahme nutzen.

---

## Batterie-Management

### SoC-Schutzgrenzen

```yaml
input_number:
  batterie_soc_min:
    name: "SoC Minimum (Notstrom-Reserve)"
    min: 0
    max: 50
    step: 5
    unit_of_measurement: "%"
    # Empfehlung: 10%
  batterie_soc_max:
    name: "SoC Maximum (Ladebegrenzung)"
    min: 80
    max: 100
    step: 5
    unit_of_measurement: "%"
    # Empfehlung: 95%
```

**BMS/WR steuert SoC-Grenzen intern.** HA-Grenzen sind zusaetzliche Sicherheit —
NIE als einzige Schutzschicht (AP-EN-09).

### Zyklus-Tracking

```yaml
template:
  - sensor:
      - name: "Batterie Zyklen heute"
        unique_id: tpl_batterie_zyklen_heute
        unit_of_measurement: "Zyklen"
        state: >-
          {% set geladen = states('sensor.energy_batterie_charge_daily') | float(0) %}
          {% set kap = 10.0 %}
          {{ (geladen / kap) | round(2) }}
```

Kapazitaet (kWh) als `input_number` konfigurierbar machen bei Deployment.

---

## Anti-Patterns (Energie-spezifisch)

| AP | Problem | Fix |
|----|---------|-----|
| AP-EN-01 | yieldtotal wrappen → Dashboard zeigt 0kWh-Tage | NICHT wrappen, Original verwenden |
| AP-EN-02 | Kaskade ohne Hysterese → Wolken-Ping-Pong | Hysterese Ein > Aus, min. 100W Differenz |
| AP-EN-03 | WB auf 0A regeln statt abschalten | Unter Min-Strom: switch.turn_off |
| AP-EN-04 | Power (W) als Energy-Dashboard-Quelle | Dashboard braucht kWh, nicht W |
| AP-EN-05 | Vorzeichen nicht geprueft → Eigenverbrauch >100% | Vorzeichen-Test bei Onboarding |
| AP-EN-06 | Template ohne `availability: "{{ true }}"` | WR unavailable → Template auch → Luecke |
| AP-EN-07 | `state_class: measurement` auf yieldday-Wrapper | Dashboard interpretiert falsch |
| AP-EN-08 | Utility Meter auf Wrapper-Entity | Auf Original-Entity, Wrapper nur fuer Cards |
| AP-EN-09 | Batterie-SoC nur via HA begrenzt | BMS ist primaer, HA sekundaer |
| AP-EN-10 | EVCC + HA-FSM beide steuern WB | Einer steuert, einer monitort |
| AP-EN-11 | `delay:` fuer Hysterese | `for:` am Trigger oder timer.* |
| AP-EN-12 | Eigenverbrauch aus Momentanwerten (W) | Aus kumulierten kWh (Utility Meter) |
| AP-EN-13 | Kaskade auf Momentan-Ueberschuss triggern | Geglaetteten 5-Min-Mittelwert nutzen (F-02) |
| AP-EN-14 | Waschmaschine/WP bei Wolke abschalten | on_only Flag ODER Mindestlaufzeit-Timer (F-05) |
| AP-EN-15 | WB bei 2kW Ueberschuss komplett aus (3p) | 1p-Fallback: ab 1.4kW einphasig laden (F-06) |
| AP-EN-16 | Kein Verbraucher bei Export > 70%-Grenze | Einspeisebegrenzung als Einschalt-Trigger (F-07) |

---

## Dashboard-Cards (PV-Status)

### Energy Distribution Card (HA built-in, F-08)

Animierter Power-Flow — **kein HACS, kein Custom Card noetig:**

```yaml
type: energy-distribution
link_dashboard: true
```

Zeigt Echtzeit-Fluss Solar → Haus → Batterie → Netz mit animierten Linien.
Voraussetzung: Energy Dashboard ist konfiguriert (Sektion 4).

**Optional (HACS):** `power-flow-card-plus` (flixlix) fuer mehr Anpassung:
Individual Devices, Farben, Icons. HACS → `power-flow-card-plus` suchen.
Kein Pflicht-Bestandteil — nur wenn Nutzer Custom Cards will.

### PV-Status Tile Card (Standard HA)

```yaml
type: grid
cards:
  - type: heading
    heading: "PV-Anlage"
    icon: mdi:solar-power-variant

  - type: tile
    entity: sensor.tpl_pv_power
    name: "PV Leistung"
    icon: mdi:solar-power
    grid_options: { columns: 6 }

  - type: tile
    entity: sensor.tpl_pv_ueberschuss
    name: "Überschuss"
    icon: mdi:flash
    grid_options: { columns: 6 }
    color: |
      {% set v = states('sensor.tpl_pv_ueberschuss') | float(0) %}
      {% if v > 500 %} green
      {% elif v > 100 %} yellow
      {% else %} grey {% endif %}

  - type: tile
    entity: sensor.BATTERIE_soc
    name: "Batterie"
    icon: mdi:battery
    grid_options: { columns: 6 }
    color: |
      {% set v = states('sensor.BATTERIE_soc') | float(0) %}
      {% if v > 80 %} green
      {% elif v > 30 %} yellow
      {% else %} red {% endif %}

  - type: tile
    entity: input_select.energy_cascade_state
    name: "Kaskade"
    icon: mdi:state-machine
    grid_options: { columns: 6 }
    color: |
      {% set s = states('input_select.energy_cascade_state') %}
      {% if s == 'SELF_CONSUME' %} green
      {% elif s == 'BATTERY_CHARGE' %} blue
      {% elif s == 'DEVICE_CONSUME' %} cyan
      {% elif s == 'EV_CHARGE' %} teal
      {% elif s == 'EXPORT' %} amber
      {% elif s == 'GRID_IMPORT' %} red
      {% else %} grey {% endif %}

  - type: heading
    heading: "Tageswerte"
    icon: mdi:counter
    heading_style: subtitle

  - type: tile
    entity: sensor.tpl_eigenverbrauch_pct
    name: "Eigenverbrauch"
    grid_options: { columns: 6 }
  - type: tile
    entity: sensor.tpl_autarkie_pct
    name: "Autarkie"
    grid_options: { columns: 6 }
  - type: tile
    entity: sensor.energy_pv_daily
    name: "PV heute"
    grid_options: { columns: 4 }
  - type: tile
    entity: sensor.energy_grid_import_daily
    name: "Bezug"
    grid_options: { columns: 4 }
  - type: tile
    entity: sensor.energy_grid_export_daily
    name: "Einspeisung"
    grid_options: { columns: 4 }
```

Kaskaden-Einstellungen (input_numbers, input_booleans) als separate Card
mit Slidern — analog FSM-Timeout-Card Pattern.

---

## WR-Offline Notification (Tageszeit-Guard)

```yaml
- id: energy_wr_offline_alert
  alias: "Energie: WR offline Warnung"
  trigger:
    - trigger: state
      entity_id: sensor.WR_pv_power
      to: "unavailable"
      for: { hours: 1 }
  condition:
    - condition: sun
      after: sunrise
      before: sunset
  action:
    - action: notify.telegram_bot
      data:
        title: "⚡ Wechselrichter offline"
        message: "WR seit 1h unavailable (Sonne scheint). Integration prüfen."
  mode: single
```

Nachts ist unavailable normal → Condition filtert.

---

## Onboarding-Checkliste

### Ersteinrichtung PV

```
□ Integration installiert (WR, Batterie, Grid-Meter, ggf. Wallbox)
□ Alle Entities verfuegbar? Developer Tools → States
□ Vorzeichen-Test (Sektion 1) — Ergebnis in system-info.md
□ Entity-Klassen pruefen: kWh-Entities haben state_class + device_class + unit?
□ Template-Wrapper deployen (Sektion 3)
□ ha core restart (neue Template-Entities)
□ Energy Dashboard konfigurieren (Sektion 4)
□ Utility Meter anlegen
□ Eigenverbrauch/Autarkie Templates
□ Dashboard-Cards (energy-distribution + Tiles)
□ Optional: Kaskaden-FSM (Sektion 5)
  □ Helpers → Package
  □ Statistics-Sensor fuer Glaettung (F-02)
  □ Automation → automations.yaml
  □ ha core restart → Startwerte setzen
□ Optional: Geraete-Kaskade (Sektion 5a)
  □ Geraete-Slots konfigurieren (switch.DEVICE_1..3)
  □ Prioritaeten + Mindestleistung setzen
  □ on_only / Mindestlaufzeit pro Geraet festlegen
  □ Abschalt-Reihenfolge der choose-Branches pruefen
□ Optional: Wallbox (Sektion 6)
  □ EVCC vorhanden? → EVCC steuert, HA monitort
  □ Kein EVCC? → Soll-Strom Template + 1p/3p Erkennung
  □ Phasenumschaltung: WB-API pruefen (select/number Entity?)
□ 24h Monitoring: Grafiken auf Luecken/Spruenge pruefen
□ Wolken-Test: Ueberschuss-Glaettung beobachten (Ping-Pong?)
```

### Nach HA-Restart

```
□ Kaskaden-FSM State korrekt? (.storage gewinnt — kein initial:)
□ Template-Sensoren zeigen Werte (nicht unknown)?
□ Utility Meter Zaehlerstand plausibel?
□ WR-Integration reconnected?
□ input_number Startwerte pruefen (0 = Kaskade inaktiv!)
```

---

## Erweiterte Patterns (Doku-only — kein LIA-Eigencode)

Folgende Features werden von Community-Loesungen (EMHASS, PV Excess Control, EVCC)
abgedeckt. LIA baut sie nicht nativ, kennt sie aber und kann beraten:

### Solcast Solar-Forecast (F-03)

HACS Integration `solcast_solar`. Liefert `sensor.solcast_forecast_remaining_today` (kWh).
Use-Case: "Reicht der PV-Ertrag heute um die Batterie bis Abend voll zu laden?"
Wenn ja → Ueberschuss sofort an Verbraucher. Wenn nein → Batterie priorisieren.
Template: `remaining_forecast - (soc_max - soc_current) * kapazitaet → surplus_budget`

### Dynamische Strompreise (F-04)

Tibber/aWATTar/EPEX via Core-Integration. Einfache Schwellen-Logik (kein LP-Solver):
- Netzladen wenn `sensor.strompreis < input_number.max_grid_charge_price`
- Einspeisung zurueckhalten wenn `Preis < Verguetung`

Fuer echte Optimierung → EMHASS (LP ueber 48h, eigener Addon-Prozess).

### Netz-Laden bei Niedrigtarif (F-09)

WR auf "Force Charge" setzen: `select.wr_working_mode → Grid Charge`.
Herstellerspezifisch — kein generisches Template moeglich.
Huawei: `select.battery_working_mode` via huawei_solar HACS.
MTEC: Modbus Register direkt. SMA: ennexOS API.

**LIA empfiehlt diese Features wenn passende HACS-Integrationen installiert sind.**
**LIA baut keine Abhaengigkeiten auf externe Integrationen in die Kaskaden-FSM.**

---

## Hardware-Kurzreferenz

**WR-Integrationen:**
MTEC EnergyButler (Modbus TCP, Custom), SMA (Core, Speedwire), Fronius (Core, SolarAPI),
Kostal (Core, Modbus — invertiertes Batterie-Vorzeichen!), Huawei (HACS, Modbus + Dongle),
OpenDTU (HACS, REST/MQTT — nur PV), Enphase (Core — Mikro-WR, kein Nacht-Off),
SolarEdge (Core, Modbus/Cloud).

**Grid-Meter:** Shelly Pro 3EM (3Ph, PoE, REST+MQTT), Shelly EM (2Ph, WLAN),
SMA Energy Meter (Speedwire), Powerfox/Tibber Pulse (optischer Lesekopf, Cloud).

**Wallboxen:** go-eCharger (REST/MQTT), openWB (MQTT), KEBA (UDP), Easee (Cloud).
Alle mit EVCC kompatibel.

**Alle WR mit Nacht-Off brauchen Template-Wrapper (Sektion 3).**


---

## Powercalc — Virtuelle Power-Sensoren (HACS, 750+ Stars)

### Wann empfehlen
Gerät hat keinen eigenen Powermeter und ist NICHT Shelly PM / Sonoff POW / Tasmota Energy.

### Strategy-Auswahl

| Gerätetyp | Strategy | Hinweis |
|-----------|----------|---------|
| Zigbee-Lampe (IKEA, Philips, Aqara) | `lut` | Modell in Library prüfen |
| Unbekannte Lampe | `fixed` | Watt aus Verpackung schätzen |
| Dimmer / Lüfter mit Stufen | `linear` | min/max Watt konfigurieren |
| WLED-LED-Streifen | `wled` | automatische Erkennung |
| Mehrere Entities (Herd, Anlage) | `composite` | Summe aus Untergeräten |

### Nicht empfehlen wenn
- Gerät hat eigenen Powermeter → Riemann-Sum auf sensor.*_power
- Better Thermostat aktiv → BT hat eigenes Energie-Tracking

`lia energy-check` gibt bei E-10 automatisch Powercalc-Konfigurationsvorschläge aus.
