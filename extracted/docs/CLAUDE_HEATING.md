# LIA — Heizung Domänen-Referenz
<!-- Tiered Loading: wird geladen bei Heizungs-Aufgaben -->
<!-- CLAUDE_HEATING.md v1.0 · lily-agent · 2026-03-25 -->

## Physik — was LIA wissen muss

**Fußbodenheizung (FBH):**
- Trägheit: Estrich = Wärmespeicher. Aufheizen/Abkühlen dauert 2–8h je nach Aufbau.
- Vorlauftemperatur (VL): 25–35°C bei Neubauten, max 45°C bei Altbau. WP optimal bei <35°C.
- Keine Nachtabsenkung bei WP+FBH: Wiederaufheizen kostet mehr als Durchlaufen (COP sinkt bei höherer VL).
- Rohrabstand: 5–7m/m² (modern, seit ~1990) → schnellere Reaktion als ältere Systeme.
- Estrichüberdeckung: max 2cm über Rohr → schnelle Wärmeabgabe. Bei >5cm: deutlich träger.
- ERR (Einzelraumregelung): GEG-Pflicht, aber bei WP+FBH mit hydraulischem Abgleich kontraproduktiv.
  ERR erzwingt Aufheizzyklen statt Durchlauf → WP taktet → COP sinkt.
  Forum-Konsens (Gerti, deimos): ERR bei WP+FBH auf Solltemp+0.3°C als Begrenzer nutzen, nicht als Regler.
  Ausnahme: Räume mit stark unterschiedlicher Nutzung (Gästezimmer, Hobbyraum) → ERR sinnvoll.

**Radiatoren (Heizkörper):**
- Schnelle Reaktionszeit: 5–15 Min bis spürbare Wärme.
- VL: 40–70°C je nach System. WP-Eignung nur bis ~55°C.
- TRV-Messfehler: TRV misst am Heizkörper, nicht im Raum. Delta 2–5°C üblich.
  → Externer Sensor + Kalibrierung (Better Thermostat, VTherm) löst das.
- Hydraulischer Abgleich: Pflicht. Ohne ihn: Heizkörper nah am Kessel zu heiß, entfernte zu kalt.

**Wärmepumpe (WP):**
- COP/JAZ: Verhältnis Wärmeoutput zu Strominput. Ziel: JAZ >3.5.
- Niedrige VL = hoher COP. Jedes Grad weniger VL ≈ 2.5% Effizienzgewinn.
- Sperrzeiten (EVU): WP wird stundenweise abgeschaltet → Puffer/FBH-Masse überbrückt.
- Kühlung: Viele WP können reversibel kühlen (passive Kühlung über FBH).
  ERR bei Kühlung sinnvoll (anders als bei Heizen).


## Entscheidungslogik — wann welcher Ansatz

```
Welcher Heizungstyp?
├── Nur Radiatoren
│   ├── TRV vorhanden? → Calibration (BT) oder Schedule (AHC Blueprint)
│   ├── Kein TRV? → Generic Thermostat + Relay/Switch
│   └── WP? → VL niedrig halten, TRV als Begrenzer
├── Nur FBH
│   ├── HmIP FAL/FALMOT? → DV als Failsafe, HA als Komfortschicht
│   ├── ON/OFF Stellantriebe? → Generic Thermostat oder VTherm over_switch
│   ├── Motorische Stellantriebe (FALMOT)? → Proportionale Regelung, kein PWM
│   └── WP? → ERR minimal, VL optimieren, keine Nachtabsenkung
└── Hybrid (FBH + Radiatoren)
    ├── Getrennte Kreise? → Separate Steuerung pro Kreis
    ├── Gemeinsamer Kreis? → VL für FBH bestimmt (niedrigster Wert gewinnt)
    └── Mischventil vorhanden? → FBH-Kreis eigene VL
```

**LIA-Entscheidungsregel:** Aus system-info.md, Entities und Memory ableiten. Nur nachfragen was nicht aus dem System ersichtlich ist:
1. Wärmeerzeuger (Gas/Öl/WP/Fernwärme/Pellets) — oft aus Integrationen erkennbar
2. Verteilung (FBH/Radiator/Hybrid) — aus Climate-Entities ableitbar
3. Ventil-Hardware (HmIP/Zigbee/Shelly/manuell) — aus Device-Registry
4. Hydraulischer Abgleich (kritisch für FBH) — nur wenn FBH erkannt
5. Vorlauftemperatur — nur wenn für die konkrete Aufgabe relevant


## HmIP Heizungs-Hardware

### Fußbodenheizungs-Aktoren

| Gerät | Typ | Kanäle | Regelung | Stellantrieb |
|-------|-----|--------|----------|--------------|
| HmIP-FAL230-C6 | PWM-Aktor | 6 | PWM (ein/aus) | 230V thermisch (NC/NO) |
| HmIP-FAL230-C10 | PWM-Aktor | 10 | PWM (ein/aus) | 230V thermisch (NC/NO) |
| HmIP-FAL24-C6 | PWM-Aktor | 6 | PWM (ein/aus) | 24V thermisch |
| HmIP-FALMOT-C12 | Motor-Aktor | 12 | Proportional (0–100%) | HmIP-VDMOT (Motor) |

**FAL vs FALMOT:**
- FAL = PWM: Ventil entweder ganz offen oder ganz zu, getaktet. Einfach, billig, laut bei Koppelrelais.
- FALMOT = Motor: Ventil stufenlos 0–100%. Leise, energiearm, benötigt HmIP-VDMOT Stellantriebe.
- FALMOT bei WP bevorzugen: Kein Takten, gleichmäßiger Durchfluss, besser für niedrige VL.

**Lastverteilung vs Lastsammlung (FAL P025):**
- Lastverteilung (Modus 2, Default): Alle Kanäle gleichzeitig getaktet → Stromspitzen.
- Lastsammlung (Modus 1): Kanäle nacheinander → geringere Spitzenlast.
- WP: Lastsammlung (Modus 1) bevorzugen — gleichmäßigerer Wärmebedarf, WP taktet weniger.
- Einstellung: `put_paramset` auf Kanal 0, MASTER, `P025_LOAD_COLLECTION`: 1

**FALMOT "Hydraulischer Abgleich":**
FALMOT misst Aufheizgradienten, NICHT Volumenstrom. Das ist kein hydraulischer Abgleich.
Mehrere Heizkreise pro Raum mit einem Thermostat → FALMOT kann Unterschiede NICHT kompensieren.
Begrenzungsventile am Verteiler MÜSSEN vorher manuell abgeglichen sein.
Manuellen Abgleich NIE weglassen weil FALMOT "das schon macht".

**Wärmebedarfskanal (FAL/FALMOT Kanal 13/14):**
- Kanal 13: Wärmebedarf (Signal an Heizung/Pumpe)
- Kanal 14: Pumpensteuerung (DV zu HmIP-FSM/FSM16 für Umwälzpumpe)
- DV zwischen Wärmebedarfskanal und Schaltaktor → Pumpe läuft nur bei Bedarf.

### Wandthermostate

| Gerät | Display | Feuchte | Steuerausgang | Besonderheit |
|-------|---------|---------|---------------|--------------|
| HmIP-WTH-2 | Ja | Ja | Nein (nur DV zu FAL/FALMOT) | Standard-Referenz |
| HmIP-BWTH | Ja | Ja | Ja (Relais, 24V/230V) | Ersetzt FAL für einzelne Kreise |
| HmIP-BWTH2 | Ja | Ja | Ja | Nachfolger BWTH |
| HmIP-STH | Nein | Ja | Nein | Reiner Sensor, kein Display |
| HmIP-STHD | Ja | Ja | Nein | Sensor mit Display, kein Ausgang |

**BWTH als FAL-Alternative:**
- Spart FAL + Unterputz-Netzteil pro Raum.
- BWTH schaltet Stellantrieb direkt (Relais im Thermostat).
- "Niedrigenergie"-Modus = PWM → bei WP+FBH kontraproduktiv (siehe AP-HmIP-PWM-FBH).
- "Aktiver Konvektor"-Modus = Relais schaltet bei Soll+0.3°C ab → WP-kompatibel.
- Nachteil: PWM bei Koppelrelais hörbar (Klicken alle paar Minuten).

### TRV (Heizkörperthermostate)

| Gerät | Protokoll | Ventilhub | Display | Besonderheit |
|-------|-----------|-----------|---------|--------------|
| HmIP-eTRV-2 | HmIP-RF | 4mm | Ja | Standard, häufig verbaut |
| HmIP-eTRV-B | HmIP-RF | 4mm | Ja | Kompaktversion |
| HmIP-eTRV-C / C-2 | HmIP-RF | 4mm | Ja | Slim-Design |
| HmIP-eTRV-E | HmIP-RF | 4mm | Nein | Eco, kein Display |
| HmIP-HEATING (Group) | Virtual | — | — | CCU-Gruppe: Thermostat + TRV/FAL |

**Stellantriebe — Ventiladapter beachten:**
- VA80: Standard Heimeier (M30x1.5)
- VA83H: Danfoss-Klick (RA)
- VA90: Oventrop (M30x1.0)
- Vor Kauf: Schließmaß prüfen! Falscher Adapter = Ventil schließt nicht.

### Zigbee / Shelly TRV-Alternativen

| Gerät | Protokoll | Ext. Sensor | Kalibrierung | Preis |
|-------|-----------|-------------|--------------|-------|
| Sonoff TRVZB | Zigbee 3.0 | Ja (Z2M/ZHA) | Offset-basiert | ~25€ |
| Aqara E1 | Zigbee 3.0 | Nein | Eingeschränkt | ~35€ |
| Shelly TRV | WiFi | Ja (REST) | Ja | ~45€ |
| Tado SRT | Thread/BT | Ja (Bridge) | Nein (Cloud) | ~60€ |

**LIA-Empfehlung Zigbee-TRV:** Sonoff TRVZB (günstig, lokaler Ext.-Sensor, gute Z2M-Unterstützung).
Kombination mit Better Thermostat für Offset-Kalibrierung über externen Raumsensor.


## Anti-Patterns (Heizung)

### AP-HmIP-FAL-LV — FAL Lastverteilung bei WP
**Problem:** FAL Default Lastverteilung (P025=2) → alle Kanäle gleichzeitig PWM → WP sieht plötzlichen Wärmebedarf-Spike → taktet.
**Fix:** `put_paramset` Kanal 0, MASTER, `P025_LOAD_COLLECTION: 1` (Lastsammlung).
**Nur relevant bei:** WP + FAL. Bei Gasthermen unkritisch.

### AP-HmIP-FALMOT-HA — FALMOT "Hydraulischer Abgleich" vertrauen
**Problem:** FALMOT Abgleich basiert auf Aufheizgradienten, nicht Volumenstrom. Ersetzt keinen echten Abgleich.
**Fix:** Manuellen Abgleich am Heizkreisverteiler IMMER durchführen. FALMOT-Abgleich als Feintuning obendrauf.
**Risiko bei Missachtung:** Ungleichmäßige Raumtemperaturen, einzelne Kreise dominant, WP-Effizienz sinkt.

### AP-HmIP-ERR-WP — ERR bei WP+FBH als Regler
**Problem:** ERR bei gut abgeglichener WP+FBH → Heizkreise werden abgeschaltet → Estrich kühlt aus → WP muss mit höherer VL nachheizen → COP sinkt.
**Fix:** ERR auf Soll+0.3°C als Begrenzer konfigurieren (BWTH: "Aktiver Konvektor").
Oder: Alle Thermostate in Heizperiode auf ON, Regelung komplett über Heizkurve.
**Ausnahme:** Räume mit sehr unterschiedlicher Nutzung (Gäste, Hobby) → ERR sinnvoll.
**Ausnahme 2:** Kühlung → ERR aktiv sinnvoll (verschiedene Räume wollen verschiedene Kühlgrade).

### AP-HmIP-PWM-FBH — PWM bei FBH mit niedriger VL
**Problem:** FAL/BWTH im PWM/"Niedrigenergie"-Modus bei VL <35°C → Ventil ist zu kurz offen → Raum wird nicht warm genug.
**Fix:** BWTH auf "Aktiver Konvektor" umstellen. Oder FALMOT (Motor, kein PWM).
**Warum:** PWM wurde für Radiatoren mit hoher VL entwickelt. FBH mit niedriger VL braucht proportionale Regelung oder lange ON-Phasen.

### AP-HmIP-HZGRUPPE-HA — Heizungsgruppen in HA auflösen
**Problem:** CCU-Heizungsgruppen (HmIP-HEATING VirtualDevice) in HA als einzelne climate-Entity → Nutzer versucht über HA die Gruppe zu steuern → Konflikte mit CCU-interner Regelung.
**Regel:** Heizungsgruppen BLEIBEN in CCU. Nicht in HA nachbauen.
CCU regelt Thermostat↔FAL/FALMOT↔Stellantrieb intern (DV-Kette).
HA setzt nur Soll-Temperatur und liest Ist-Werte.
**Erkennung:** Entity-Domain `climate.*` + HmIP-Heating Group in Device Registry.

### AP-HmIP-DV-REIHENFOLGE — Direktverknüpfung Reihenfolge
**Problem:** DV zwischen Thermostat und FAL/FALMOT wird NACH HA-Automations aufgesetzt → HA-Automation steuert Ventil direkt → DV überschreibt HA-Befehl → Chaos.
**Regel:** DV = Failsafe-Schicht (läuft im Funk-Stack, unabhängig von CCU/HA).
HA-Automation = Komfortschicht DARÜBER (Soll-Temperatur setzen, Presets, Zeitpläne).
**Architektur:**
```
Funk-Stack:  DV Thermostat → FAL/FALMOT → Stellantrieb   ← Failsafe (immer da)
CCU:         Heizungsgruppe koordiniert DV-Kette           ← Regelung
HA:          Soll-Temp setzen, Schedule, Presence          ← Komfort
```

### AP-HEAT-DELAY — delay: statt timer bei Heizungs-Automations
**Problem:** `delay:` in Heizungs-Automation → nach HA-Restart läuft Heizung endlos weiter (delay geht verloren, Zustand bleibt "heizen").
**Fix:** IMMER `timer.*` Entity statt `delay:` für zeitgesteuerte Heizung. Timer überlebt Restart als Entity mit State.
**Schwere:** KRITISCH — Estrich-Überhitzung, Energieverschwendung, Bauteilschäden möglich.


## Heizungs-Steuerung in HA — Architekturmuster

### Muster 1: DV + HA Komfort (HmIP, empfohlen)

```
CCU Heizungsgruppe (DV-Kette):
  WTH-2 ──DV──→ FAL/FALMOT ──→ Stellantrieb
  │
  └── HA liest: Ist-Temp, Soll-Temp, Ventilstellung
      HA schreibt: Soll-Temp (climate.set_temperature)

HA Komfort-Automations:
  - Zeitplan (schedule helper → Soll-Temp setzen)
  - Presence (away → Eco-Temp, home → Comfort-Temp)
  - Fenster (binary_sensor.window → Frost-Temp)
  - Urlaub (PARTY_MODE_SUBMIT → WTH)
```

**Vorteile:** DV funktioniert auch bei CCU-Ausfall und HA-Ausfall. HA-Restart = kein Heizungsausfall.
**LIA-Regel:** NIE die DV-Kette durch HA-Automations ersetzen. Nur Soll-Temp von oben setzen.

### Muster 2: Generic Thermostat (kein HmIP)

```yaml
climate:
  - platform: generic_thermostat
    name: "Wohnzimmer Heizung"
    heater: switch.wohnzimmer_heizung     # Relais/Schaltaktor
    target_sensor: sensor.wohnzimmer_temp  # Externer Raumsensor
    min_temp: 16
    max_temp: 25
    target_temp: 21
    cold_tolerance: 0.3
    hot_tolerance: 0.3
    initial_hvac_mode: "heat"
    # FBH: ac_mode: false, min_cycle_duration: 5 Min
```

**FBH-spezifisch:** `min_cycle_duration: "00:05:00"` verhindern zu häufiges Schalten.

### Muster 3: VTherm / Better Thermostat (HACS)

| Feature | VTherm | Better Thermostat | Dual Smart |
|---------|--------|-------------------|------------|
| Typ | Universell | TRV-Kalibrierung | Generic-Ersatz |
| Window-Detect (sensorlos) | ✅ (Temp-Gradient) | ✅ | ✅ |
| TRV-Kalibrierung | Nein | ✅ (Offset) | Nein |
| Floor Temp Limit | Nein | Nein | ✅ (min/max) |
| Load Shedding | ✅ | Nein | Nein |
| Stuck Valve | ✅ | Nein | Nein |
| TRV-Gruppierung | Nein | ✅ | Nein |
| Algorithmen | TPI, auto-TPI | MPC, PID, TPI, AI | Bang-Bang |
| HmIP-Kompatibilität | ⚠️ Problematisch | ⚠️ (Child-Lock an) | ✅ |
| Two-Stage (WP+Backup) | Nein | Nein | ✅ |

**LIA-Entscheidung:** HACS-Dependency → empfehlen, nicht nachbauen.
- VTherm: Für Systeme mit Switches/Relais (over_switch) oder Shelly-Ventile (over_valve).
- Better Thermostat: Für Zigbee-TRV Kalibrierung (Sonoff, Aqara, Moes).
- Dual Smart: Für FBH mit Estrich-Überhitzungsschutz (min_floor_temp).
- Keins davon für HmIP mit CCU-Heizungsgruppen (DV-Architektur bleibt).


## Ventilstellung → Therme/Pumpe (Template-Pattern)

**Use-Case:** Wenn alle TRV-Ventile geschlossen → Therme/Pumpe ausschalten (Energiesparen).

```yaml
# Template-Sensor: maximale Ventilstellung aller TRVs
template:
  - sensor:
      - name: "Max Ventilstellung"
        unique_id: tpl_max_valve_position
        unit_of_measurement: "%"
        state: >-
          {% set valves = [
            states('sensor.wohnzimmer_trv_valve'),
            states('sensor.schlafzimmer_trv_valve'),
            states('sensor.bad_trv_valve')
          ] | reject('in', ['unavailable', 'unknown']) | map('float', 0) | list %}
          {{ valves | max | default(0) }}
```

```yaml
# Automation: Therme aus wenn alle Ventile <5%
- alias: "Heizung Therme aus bei kein Bedarf"
  id: heating_boiler_off_no_demand
  mode: single
  trigger:
    - trigger: numeric_state
      entity_id: sensor.max_ventilstellung
      below: 5
      for: "00:10:00"    # 10 Min Hysterese
  action:
    - action: switch.turn_off
      target:
        entity_id: switch.therme_brenner
```

**Warnung:** Dieses Pattern NUR bei Systemen OHNE CCU-Wärmebedarfskanal.
Bei HmIP FAL/FALMOT übernimmt Kanal 13/14 diese Funktion per DV.


## Fenstererkennung per Temperaturabfall (sensorlos)

```yaml
# Template: Temperaturabfall-Gradient
template:
  - binary_sensor:
      - name: "Wohnzimmer Fenster offen (geschätzt)"
        unique_id: tpl_wohnzimmer_window_open_estimate
        device_class: window
        delay_on: "00:01:00"
        state: >-
          {% set current = states('sensor.wohnzimmer_temperatur') | float(0) %}
          {% set history = state_attr('sensor.wohnzimmer_temperatur', 'last_changed') %}
          {% set slope = current - (states('input_number.wohnzimmer_temp_5min_ago') | float(0)) %}
          {{ slope < -0.5 }}
        # Gradient: >0.5°C Abfall in 5 Min → wahrscheinlich Fenster offen
```

**Hinweis:** VTherm und Dual Smart Thermostat haben das eingebaut.
Nur als Template bauen wenn keine HACS-Integration gewünscht.
Fehlalarm bei: Lüftungsanlage, Sonnenweggang, Tür zu kaltem Raum.


## FSM-Templates (Heizung)

### heating-radiator (L1, einfach)

```
States: OFF → COMFORT → ECO → FROST → BOOST
Trigger: Schedule, Presence, Window, Button

OFF ──schedule_start──→ COMFORT
COMFORT ──nobody_home──→ ECO
COMFORT ──window_open──→ FROST
COMFORT ──boost_button──→ BOOST (30 Min Timer)
ECO ──somebody_home──→ COMFORT
FROST ──window_closed──→ {vorheriger State}
BOOST ──timer_done──→ COMFORT
* ──schedule_end──→ OFF
```

**Helpers:**
```yaml
input_select:
  heating_wohnzimmer_state:
    name: "Heizung Wohnzimmer State"
    options:
      - "OFF"
      - COMFORT
      - ECO
      - FROST
      - BOOST

input_number:
  heating_wohnzimmer_comfort:
    name: "Wohnzimmer Komfort-Temp"
    min: 16
    max: 25
    step: 0.5
    unit_of_measurement: "°C"
  heating_wohnzimmer_eco:
    name: "Wohnzimmer Eco-Temp"
    min: 14
    max: 22
    step: 0.5
    unit_of_measurement: "°C"
  heating_wohnzimmer_frost:
    name: "Wohnzimmer Frost-Temp"
    min: 5
    max: 16
    step: 0.5
    unit_of_measurement: "°C"

timer:
  heating_wohnzimmer_boost:
    name: "Wohnzimmer Boost Timer"
    duration: "00:30:00"
```

### heating-fbh (L1, WP-optimiert)

```
States: NORMAL → REDUCED → FROST → BOOST
Keine Nachtabsenkung! WP+FBH = Durchheizen effizienter.

NORMAL ──long_absence──→ REDUCED (>24h Abwesenheit)
NORMAL ──window_open_long──→ FROST (>10 Min offen)
NORMAL ──boost_button──→ BOOST (60 Min Timer, VL+3°C)
REDUCED ──return_home──→ NORMAL
FROST ──window_closed──→ NORMAL
BOOST ──timer_done──→ NORMAL
```

**Unterschied zu Radiator:** Kein ECO/Absenkung bei kurzer Abwesenheit.
FBH-Trägheit macht kurze Absenkung (<4h) sinnlos.
Boost = längerer Timer (60 Min vs 30 Min) wegen Trägheit.

**FBH Estrich-Überhitzungsschutz (Dual Smart Thermostat Pattern):**
```yaml
# floor_sensor = Temperatursensor im/unter Estrich
# max_floor_temp: 28°C — Estrich-Grenze
# min_floor_temp: 20°C — Mindesttemperatur Frostschutz
```
Wenn `floor_temp > max_floor_temp`: Heizung AUS unabhängig von Raumtemperatur.
Schützt Estrich + Bodenbelag (besonders Parkett, max 27°C empfohlen).


## HmIP Heizplan-Verwaltung (Wochenprogramme)

**Bis zu 6 Profile (P1–P6) pro Heizgruppe/TRV.** Alle gleichberechtigt, Default P1.

```yaml
# Wochentag schreiben (ab homematicip_local v2.3.0)
action: homematicip_local.set_schedule_weekday
data:
  device_id: "abc..."
  profile: "P1"
  weekday: "MONDAY"
  base_temperature: 17.0
  simple_weekday_list:
    - starttime: "06:00"
      endtime: "09:00"
      temperature: 21.0
    - starttime: "17:00"
      endtime: "22:00"
      temperature: 21.0

# Aktives Profil wechseln
action: climate.set_preset_mode
data:
  entity_id: climate.heizgruppe_xyz
  preset_mode: "week_program_1"   # week_program_1 bis week_program_6

# Profil lesen
action: homematicip_local.get_schedule_profile
data:
  device_id: "abc..."
  profile: "P1"
```

**Hinweise:**
- `set_schedule_weekday` ist der korrekte Name ab v2.3.0 (alter Name: `set_schedule_simple_weekday`)
- Alle Services nutzen `device_id` oder `device_address`, NICHT `entity_id`
- Diff-Check vor jedem Write — nur bei echten Änderungen funken (Dutycycle schonen)
- EEPROM hat ~100.000 Schreibzyklen — sparsam schreiben

**Urlaubsmodus:**
```yaml
action: homematicip_local.enable_away_mode_by_duration
data:
  device_id: "abc..."
  away_temperature: 16.0
  hours: 168           # 7 Tage
  minutes: 0
```

**PARTY_MODE (Boost-Modus, TRV-spezifisch):**
4 Parameter gleichzeitig per `put_paramset` auf VALUES:
`PARTY_MODE_SUBMIT` = Zieltemperatur, `SET_POINT_MODE` = 1 (Boost)

**Alle Schedule-Services:** `device_id` / `device_address` — NICHT `entity_id`.
Siehe CLAUDE_HMIP.md Zeile 97–99, 147.


## Known Limitation: HmIPW-SCTHD + FALMOT (kein Heizgruppen-Support)

**AUSNAHME:** Dies ist kein normaler Heizgruppen-Workflow. Im Regelfall ist die Heizgruppe (HmIP-HEATING)
die Source of Truth. Der SCTHD+FALMOT-Fall weicht davon ab — hier wird das Einzelgerät direkt genutzt.

**Problem:** Der HmIPW-SCTHD (Wired CO2-Sensor mit Display) kann **keine Heizgruppen** bilden.
Laut beobachtetem Verhalten und OpenCCU Issue #2542 (Dez 2023, seitdem keine Bewegung) fehlt
Kanal 1 (Heizungsthermostat-Sender) bei Direktverknüpfungen und Heizgruppen-Auswahl.
eQ-3 vermarktet den SCTHD primär als CO2-Sensor, die Thermostat-Funktion wird im Handbuch nur erwähnt:
"In Verbindung mit einer Fußbodenanschlussleiste kann das Gerät somit auch als Wandthermostat genutzt werden."
Ein Firmware-Fix ist laut eQ-3 "zur Prüfung weitergegeben" — Stand April 2026 keine Umsetzung bekannt.

**Workaround — Direktverknüpfung K7→FALMOT:**
Der SCTHD hat Kanal 7 (Fußbodenheizungs-Verknüpfungspartner). Dieser kann direkt mit einem
HmIPW-FALMOT-C12 verknüpft werden. Die Temperaturregelung funktioniert dann über diese
Direktverknüpfung — ohne Heizgruppe. Der SCTHD übernimmt die Rolle des Wandthermostats.

**Auswirkung auf lily-hmip-schedule-card:**
Ohne Heizgruppe fehlt möglicherweise `schedule_data` in der climate Entity.
Ohne `schedule_data` kann die lily-hmip-schedule-card **nicht** gebaut werden.
Muss auf dem Live-System verifiziert werden.

**LIA Setup-Flow für SCTHD (Entscheidungsbaum):**
```
SCTHD erkannt (device_model)
├── Hat climate Entity mit schedule_data?
│   └── JA → Card bauen, SCTHD als Entity nutzen (wie normale Heizgruppe)
├── Hat climate Entity OHNE schedule_data?
│   ├── Direktverknüpfung zu FALMOT vorhanden?
│   │   ├── JA → Hinweis: "Wochenprogramm nicht verfügbar. SCTHD regelt per DV,
│   │   │         aber schedule_data fehlt. Wochenprogramm nur über CCU-WebUI möglich."
│   │   └── NEIN → User fragen: "HmIPW-SCTHD kann als Wandthermostat genutzt werden
│   │               wenn mit FALMOT direkt verknüpft. Einrichten?"
│   │               Bei JA: Anleitung zur DV-Einrichtung anzeigen
│   │               Bei NEIN: nichts tun
│   └── Keine climate Entity?
│       └── Hinweis: "SCTHD wird nur als CO2-Sensor erkannt.
│           Für Thermostat-Funktion: DV zu FALMOT auf CCU einrichten."
```

**Kanalstruktur HmIPW-SCTHD:**
- Kanal 1: Heizungsthermostat (Sender, manuell) — NICHT verfügbar für DV/Heizgruppe (Bug)
- Kanal 2: CO2-Entscheidungswert
- Kanal 3: Feuchtigkeits-Entscheidungswert
- Kanal 4: Tür-/Fensterkontakt
- Kanal 5: Temperatur-Entscheidungswert
- Kanal 6: Taster
- Kanal 7: Fußbodenheizungs-Verknüpfung — WORKAROUND: direkt mit FALMOT verknüpfen
- Kanal 9: Heizungsthermostat (Empfänger, manuell)

**Quellen:**
- OpenCCU Issue #2542: https://github.com/OpenCCU/OpenCCU/issues/2542
- HomeMatic-Forum: https://homematic-forum.de/forum/viewtopic.php?t=80865
- Handbuch HmIPW-SCTHD (eQ-3, V1.0, 05/2023)


## Use-Cases

### LIA Heating Setup — Vollständiger Workflow

Wenn LIA Heizungs-Entities mit `schedule_data` erkennt (Heizgruppe, SCTHD oder WTH):

```
1. Wochenprogramm-Dashboard
   ├── Existiert? → Schedule-Card für neuen Raum einfügen (Einzel-Card)
   └── Existiert nicht? → Dashboard anlegen + alle Schedule-Cards

2. Raumübersicht-View (im Heizungs-Dashboard)
   └── Heizungskarte pro Raum (Thermostat + Sensoren + Link)

3. Raum-Dashboard (pro Raum)
   ├── Dashboard existiert? → Heizungskarte einfügen
   └── Dashboard existiert nicht?
       └── Raum-Dashboard anlegen nach Vorbild bestehender Räume
           (Struktur, Layout, Icons übernehmen)
       └── Heizungskarte einfügen

Template: card_room_heating.yaml
Heizungskarte enthält:
  - Heading mit Raum-Name + Icon (hue:room-*)
  - Thermostat-Card (volle Breite)
  - Luftfeuchtigkeit (nur wenn Sensor existiert)
  - Taupunkt (nur wenn Sensor existiert)
  - Ventil-Öffnungsgrad (nur wenn Sensor existiert)
  - Button-Link zum Wochenprogramm-Dashboard
```

### UC-1: Radiator einfach (HmIP-eTRV-2 + Fenster-DV)

**Hardware:** eTRV-2, HmIP-SWDO (Fensterkontakt), WTH-2 (optional)
**Architektur:** DV zwischen SWDO und eTRV → Fenster offen = Absenkung im Funk-Stack.
HA setzt Zeitplan + Presence.
**LIA baut:** Schedule-Automation (HA) + Presence-Automation (HA). DV bleibt in CCU.
**Level:** L0 (Split AN/AUS) für Zeitplan, L1 für Presence-Logik.

### UC-2: FBH + WP (HmIP-FALMOT + WTH-2)

**Hardware:** FALMOT-C12, WTH-2 pro Raum, WP mit Modbus/SG-Ready
**Architektur:** DV WTH-2→FALMOT in CCU (Heizungsgruppe). HA setzt Solltemp.
**LIA baut:** Komfort-Automation (Presence, Urlaub). FALMOT-Abgleich NIE überschreiben.
**Level:** L1 (Zeitplan + Presence). Keine FSM nötig — CCU regelt intern.
**Warnung:** ERR als Begrenzer, nicht als Regler (AP-HmIP-ERR-WP).

### UC-3: Hybrid (FBH EG + Radiatoren OG)

**Hardware:** FALMOT (EG-FBH), eTRV-2 (OG-Radiatoren), gemeinsame WP
**Problem:** VL muss für FBH niedrig sein (<35°C), Radiatoren brauchen >40°C.
**Lösung:** Mischventil am FBH-Kreis ODER separate Heizkurven in WP.
**LIA baut:** Getrennte Steuerung: FBH-Automation (UCe-2), Radiator-Automation (UC-1).
**Level:** L1 pro Kreis, unabhängig.


## Blueprints & HACS Referenz

### Blueprints (kein HACS nötig)

| Blueprint | Autor | Features | Link |
|-----------|-------|----------|------|
| Advanced Heating Control | panhans | Schedule, Presence, Window, Calibration, Frost, Geofencing | [community.home-assistant.io](https://community.home-assistant.io/t/advanced-heating-control/469873) |
| Simple Smart Heating | — | Window-off, Away, Eco, Comfort Presets | [community.home-assistant.io](https://community.home-assistant.io/t/simple-smart-heating-automation-for-your-thermostats/515367) |
| Smarter Thermostat | — | Window-aware + Weather + Schedule | [community.home-assistant.io](https://community.home-assistant.io/t/smarter-thermostat/793618) |

### HACS Integrations

| Integration | Autor | Fokus | HmIP | Status |
|-------------|-------|-------|------|--------|
| Versatile Thermostat | jmcollin78 | Universell, over_switch/valve/climate | ⚠️ | Aktiv (v8+, HA 2025.12+) |
| Better Thermostat | KartoffelToby | TRV-Kalibrierung, Offset | ⚠️ | Aktiv (v1.7+, HA 2024.12+) |
| Dual Smart Thermostat | swingerman | Generic-Ersatz, Floor-Limit | ✅ | Aktiv |

**LIA empfiehlt:** Bei HmIP mit CCU → Blueprints (kein HACS nötig, DV bleibt).
Bei Zigbee-TRV → Better Thermostat. Bei Shelly/Switch-Ventilen → VTherm.
Dual Smart nur wenn Estrich-Temperaturbegrenzung zwingend gebraucht wird.


## ESPHome Heating

**PID Climate Controller:** Auto-Tuning, Deadband, direkt in ESPHome.
Einsatz: ESPHome-basiertes Thermostat mit lokalem Sensor → PID regelt Relais/Ventil.

**OpenTherm:** ESPHome als Thermostat-Ersatz. PID→Vorlauftemperatur direkt an Kessel.
Kein physischer Thermostat mehr nötig — ESPHome-Board + OT-Adapter steuert Kessel direkt.
Vorteil: Modulationsteuerung (nicht nur ein/aus), HA-Integration über native climate-Entity.


## HACS-Alternativen zu manuellen LiA-Templates

### Better Thermostat (3.000+ GitHub Stars)
Wenn Better Thermostat aktiv ist, übernimmt es Window-Detection,
Presence-basierte Setpoints und TRV-Kalibrierung vollständig.
LiA-Konsequenz: Keine eigenen Window/Presence-Heating-Templates nötig wenn BT aktiv.

Was BT kann (nicht in LiA replizieren):
- Lokale TRV-Kalibrierung (local_temperature_calibration)
- MPC mit 30min Vorausschau + Outdoor-Temperatur
- Gerätespezifische Quirks (TS0601, SPZB0001, TRVZB etc.)
- Virtuelle Temperatur (Sensor-Lag-Kompensation)

### Dashboard: Wochenprogramme-View bauen

**Template:** `templates/heating-card/dashboard_hmip_wochenprogramme.yaml`

**Pflicht-Regeln:**
1. Native HA-Cards: `markdown`, `thermostat`, `heading`, `grid` + eigene lily-agent Cards (`custom:lily-hmip-schedule-card`)
2. KEIN Mushroom, KEIN HACS-Frontend, KEINE fremden `custom:*` Cards
3. NICHT direkt in `.storage/lovelace*` schreiben — NUR via HA Websocket API
4. Vor API-Write: Backup des Dashboards
5. Climate-Entities mit `schedule_data` Attribut aus System lesen (`lia query search climate`)
6. Wandthermostate als Raumcontroller identifizieren (haben `schedule_data` + `current_schedule_profile`)
7. ROOMS-Liste im Template mit echten Entity-IDs befuellen
8. Thermostat-Grid mit echten Entity-IDs befuellen

**Workflow wenn User "Wochenprogramme Dashboard" will:**
1. `lia query search climate` — alle Climate-Entities holen
2. Filtern: nur Entities mit `schedule_data` Attribut (= Wandthermostate/Raumcontroller)
3. Template laden aus `templates/heating-card/dashboard_hmip_wochenprogramme.yaml`
4. ROOMS-Liste und Thermostat-Grid mit echten Entity-IDs befuellen
5. Aktuelles Dashboard per API lesen (`GET /api/config/lovelace/config`)
6. Backup in pre-change/
7. Neue View einfuegen und per API schreiben (`POST /api/config/lovelace/config`)
8. Sofort sichtbar — kein Restart, kein manuelles Einfuegen durch den User

### Scheduler Component (HACS)
Wochenprogramm-Verwaltung als Card + Service-API.
Bei HmIP: homematicip_local Services sind präziser (CCU-native Wochenprogramme).

### panhans Advanced Heating Control (Blueprint)
Presence + Schedule + Window + Frost + Party + Guest + TRV in einem Blueprint.
Wenn installiert: kein eigenes L2+ Heizungs-Template nötig.

---

## Checkliste — Heizungs-Automation anlegen

```
□ 1. Wärmeerzeuger + Verteilung + Hardware identifiziert
□ 2. Hydraulischer Abgleich vorhanden/gemacht? (FBH: PFLICHT)
□ 3. DV-Kette in CCU vorhanden? → NICHT durch HA ersetzen
□ 4. Vorlauftemperatur bekannt + passend für WP? (<35°C FBH, <55°C Radiator)
□ 5. ERR-Strategie definiert (Begrenzer vs. Regler, AP-HmIP-ERR-WP)
□ 6. Fensterkontakte vorhanden? → DV-basierte Absenkung bevorzugen
□ 7. Externer Raumsensor vorhanden? → Kalibrierung möglich (BT/VTherm)
□ 8. Zeitplan definiert? (schedule helper oder HmIP-Profil)
□ 9. Presence-Quelle definiert? (device_tracker, person, binary_sensor)
□ 10. KEIN delay: in Heizungs-Automations (AP-HEAT-DELAY, KRITISCH)
□ 11. timer.* Entity für alle zeitgesteuerten Übergänge
□ 12. Estrich-Überhitzungsschutz bei FBH? (max 28°C, Parkett 27°C)
□ 13. system-info.md aktualisiert nach Deploy
```


## HA 2026.4 — climate.is_hvac_mode Condition

```yaml
# ALT:
condition:
  - condition: state
    entity_id: climate.wohnzimmer
    attribute: hvac_action
    state: "heating"

# NEU (2026.4+):
condition:
  - condition: climate
    type: is_hvac_mode
    entity_id: climate.wohnzimmer
    hvac_mode: heat
```


---

## Erweiterte Patterns aus Community-Blueprints

<!-- Destilliert aus Advanced Heating Control (panhans, 3.953 LOC, echter Quellcode)
     Stand: 2026-03-31 -->

### Persons-Home-Detection mit Hysterese

Standard `is_state(person, 'home')` erzeugt False-Positives wenn Person kurz aus
Zone herausfällt (GPS-Drift, Handy-Neustart). Panhans löst es mit `last_changed`:

```yaml
# Nur Personen die schon eine Weile zuhause sind (last_changed <= on_time_delta)
# Verhindert False-Negatives durch GPS-Drift oder kurze Zone-Ausfälle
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
```

**on_time_delta** = `now() - timedelta(minutes=5)` → Person muss mind. 5 Min in Zone sein.

### Proximity-aware Heizung

Heizung startet bereits wenn Person auf dem Weg nach Hause ist:

```yaml
# Kombiniert Anwesenheit + Proximity-Integration
is_anybody_home_or_proximity: >
  {{ is_anybody_home
     or state_proximity_way_home
     or state_proximity_arrived }}

# state_proximity_way_home: proximity.home Sensor (Entfernung sinkt)
# state_proximity_arrived:  Entfernung < 500m
```

**Voraussetzung:** [Proximity Integration](https://www.home-assistant.io/integrations/proximity/)
eingerichtet mit `zone: zone.home`.

**LiA-Regel:** Nur vorschlagen wenn Proximity-Integration in system-info.md erkannt.

### Liming Protection (TRV-Entkalkung)

TRV-Ventile setzen sich fest wenn sie über Wochen nicht bewegt werden (Kalkablagerung
im Ventilsitz). Symptom: Ventil lässt sich nicht mehr schließen → Raum überhitzt.

**Lösung:** Ventil regelmäßig kurz öffnen und wieder schließen:

```yaml
# Trigger: z.B. wöchentlich oder bei HA-Start
trigger:
  - trigger: time
    at: "10:00:00"
    id: liming_protection

action:
  - if:
      - "{{ trigger.id == 'liming_protection' and now().weekday() == 6 }}"  # Sonntag
    then:
      # Ventil kurz öffnen (+2°C für 30 Sekunden)
      - action: climate.set_temperature
        data:
          entity_id: climate.RAUM_heizung
          temperature: "{{ state_attr('climate.RAUM_heizung', 'temperature') | float(20) + 2 }}"
      - delay: "00:00:30"
      # Zurück auf Solltemperatur
      - action: climate.set_temperature
        data:
          entity_id: climate.RAUM_heizung
          temperature: "{{ state_attr('climate.RAUM_heizung', 'temperature') | float(20) - 2 }}"
```

**Wann vorschlagen:** Wenn TRV in Ferienwohnung, Gästezimmer oder selten genutztem
Raum — oder wenn User von klemmenden Ventilen berichtet.

### Custom Event statt delay (queued mode)

Bei `mode: queued` blockiert `delay:` die Automation — neue Trigger stauen sich.
Panhans AHC löst es mit eigenem HA-Event:

```yaml
# Statt delay: eigenes Event feuern → Automation endet, neuer Trigger startet sie
trigger:
  - trigger: event
    event_type: lia_heating_delay_event
    id: delayed_temperature_change
    event_data:
      automation: "{{ this.entity_id }}"

action:
  # Statt: - delay: "00:00:30"
  - event: lia_heating_delay_event
    event_data:
      automation: "{{ this.entity_id }}"
```

**Wann verwenden:** Heizungs-Automationen mit vielen parallelen Triggern (Fenster,
Anwesenheit, Schedule) → `mode: queued` + Custom Event statt `mode: single` + `delay`.

### Thermostat-Kalibrierung (Better Thermostat / Aqara / Danfoss)

TRV misst am Heizkörper, nicht im Raum → Delta 2–5°C üblich. Korrekturfaktor:

```yaml
# Externer Sensor - TRV Messung = Kalibrierungswert
variables:
  calibration_offset: >
    {% set room_temp = states('sensor.RAUM_temperatur_extern') | float(20) %}
    {% set trv_temp = state_attr('climate.RAUM_heizung', 'current_temperature') | float(20) %}
    {{ (room_temp - trv_temp) | round(1) }}

action:
  - action: number.set_value
    target:
      entity_id: number.RAUM_heizung_local_temperature_calibration
    data:
      value: "{{ calibration_offset }}"
```

**Unterstützte Entities** (keyword 'calibration' oder 'offset' oder 'external' in entity_id):
- Better Thermostat: `number.*_local_temperature_calibration`
- Aqara: `number.*_temperature_calibration`
- Danfoss/Popp: `number.*_external_measured_room_sensor`
- Tado: eigene API, kein direktes Kalibrierungs-Entity

---

## Dimm-Prioritätskaskade (Licht + Tagesabschnitt)

Wenn mehrere Kontexte den Dimmlevel beeinflussen, immer mit expliziter Prioritätsreihenfolge arbeiten:

```yaml
# Priorität: 1. Nacht  2. Kontext-Override (TV, Anwesenheit)  3. Berechneter Wert
variables:
  dimmverlauf: "{{ states('input_number.dimmlauf_wohnzimmer') | float(50) }}"
  minimalwert: 10
  berechneter_wert: "{{ minimalwert + (dimmverlauf / 100 * (100 - minimalwert)) }}"
  ist_nacht: "{{ states('input_select.tagesabschnitt') | lower == 'nacht' }}"
  tv_aktiv: "{{ is_state('media_player.wohnzimmer_tv', 'playing') }}"
  finaler_wert: >
    {% if ist_nacht %}10
    {% elif tv_aktiv %}40
    {% else %}{{ berechneter_wert }}
    {% endif %}
```

**Regel:** Nacht hat immer Vorrang. Dann kontextabhängige Overrides. Dann der berechnete Wert.
`lia audit` erkennt fehlende Prioritätskaskaden in Dimm-Automationen (CHECK: MISSING_PRIORITY_CASCADE).

## Cover-Position FSM (Rollladensteuerung)

Standardmuster für Rollläden mit mehreren Betriebsmodi:

**Helper:**
- `input_select`: `offen | geschlossen | Sonnenschutz | Hitzeschutz | fertig`
- `input_number` Positionsspeicher (Sentinel 101 = "war offen, kein Rücksprung nötig")
- `input_number` Sonnenschutz-Position (systemweit)
- `input_number` Hitzeschutz-Position (systemweit)

**"fertig"-Quittierungsmuster:** Nach jeder Positionsänderung `fertig` in den input_select schreiben.
Das verhindert Re-Trigger wenn der Cover-State sich durch den Fahrvorgang ändert.

**Positionsspeicher-Sentinel:** Wert 101 bedeutet "war auf 100% offen" — beim Zurückfahren
dann 100% ansteuern, nicht den gespeicherten Wert. Werte 0–100 sind echte Rücksprung-Positionen.

LiA-Template: `templates/cover/cover_l1_window_position_fsm.yaml`

```bash
# Template anzeigen
cat /usr/local/bin/lily-agent.d/templates/cover/cover_l1_window_position_fsm.yaml
```

