# L0 Template-Bibliothek

Stand: 2026-03-27 · lily-agent

## Templates

| Nr | Use Case | Pattern | Autos | Datei |
|----|----------|---------|:-----:|-------|
| 01 | Licht bei Bewegung | Split AN/AUS | 2 | l0_motion_light.yaml |
| 01b | Licht Bewegung Tag/Nacht | Split AN/AUS + choose(2) | 2 | l0_motion_light_daynight.yaml |
| 02 | Licht bei Daemmerung | Split AN/AUS | 2 | l0_dusk_light.yaml |
| 03 | Rolladen nach Zeit | Split AUF/ZU | 2 | l0_cover_schedule.yaml |
| 03b | Rolladen Sonne+Guard | Split AUF/ZU | 2 | l0_cover_sun_guarded.yaml |
| 03c | Rolladen Werktag/WE | Split AUF/ZU | 3 | l0_cover_schedule_workday.yaml |
| 04 | Heizung Eco/Comfort | Split COMFORT/ECO | 2 | l0_heating_schedule.yaml |
| 05a | Fenster → Heizung aus | Split AUF/ZU | 2 | l0_window_heating_control.yaml |
| 05b | Fenster → Notification | Single Alert | 1 | l0_window_heating_alert.yaml |
| 06 | Bewegungslicht (L1) | wait_for_trigger | 1 | l1_motion_light_single.yaml |
| 07 | Geraet fertig (L1) | State Machine | 6 | l1_appliance_monitor.yaml |
| 08 | Batterie-Scan | Jinja2 Discovery | 1 | l0_battery_scheduled_scan.yaml |
| 09 | Actionable Notification | Mobile Actions | 1 | l0_actionable_notification.yaml |

## L0-Regeln

- Split AN/AUS — eine Automation pro Richtung
- Keine timer.* Entities, kein input_select, kein input_boolean
- Kein choose: mit >2 Branches
- not_from: [unavailable, unknown] an allen State-Triggern (AP-03)
- trigger: / action: Syntax (AP-04)
- for: auf Trigger = Debounce/Grace (akzeptiert bei L0)
- mode: restart auf AUS nur wo for: Grace braucht
- entity_id akzeptiert Listen: [entity.a, entity.b]

## Hardware-Referenz — Bewegungssensoren

### PIR-Sensoren (Totzeit = Sensor meldet "off", bleibt dann blind)

| Sensor | Protokoll | Totzeit | Lux | grace_sec |
|--------|-----------|:-------:|:---:|:---------:|
| Aqara P1 (RTCGQ14LM) | Zigbee 3.0 | 1-200s (Default 30) | ja | 90 |
| Aqara P2 | Matter/Thread | ~60s fest | ja | 120 |
| Hue SML003/SML004 | Zigbee (Hue) | ~10s | ja | 70 |
| SONOFF SNZB-03(P) | Zigbee | 60s fest | nein | 120 |
| IKEA TRADFRI E1745 | Zigbee | 90s HW-Minimum! | nein | 150 |
| HmIP-SMI55/SPI | HmIP (CCU) | ~240s | ja | 300 |
| Shelly Motion | WiFi | konfigurierbar | ja | 120 |
| Tuya/Moes PIR | Zigbee | 30-60s | teilw. | 120 |

### mmWave-Sensoren (durchgehend "on" bei Anwesenheit)

| Sensor | Protokoll | Totzeit | Lux | grace_sec |
|--------|-----------|:-------:|:---:|:---------:|
| Aqara FP2 (RTCZCGQ12LM) | WiFi | durchgehend on | ja | 120 |
| Aqara FP1 | Zigbee | durchgehend on | nein | 120 |
| SONOFF SNZB-06P | Zigbee | konfigurierbar | ja | 90 |
| Everything Presence One/Pro | ESPHome/WiFi | durchgehend on | ja | 90 |
| Apollo MTR-1/MSR-2 | ESPHome/WiFi | durchgehend on | ja | 90 |
| LD2410/LD2450 (DIY) | ESPHome | durchgehend on | nein | 90 |

WICHTIG mmWave: Sensor bleibt "on" solange Person im Raum sitzt.
for: grace_sec zaehlt erst ab dem tatsaechlichen "off"-Event.
Grace kann bei mmWave kuerzer sein als bei PIR.

WICHTIG IKEA TRADFRI: 90s Hardware-Blindzeit nach "off"!
Sensor ignoriert Bewegung fuer 90s, egal was konfiguriert.
Grace unter 150s → "Licht geht aus obwohl Person im Raum".

## Hardware-Referenz — Fensterkontakte

| Sensor | Protokoll | Entity-Pattern |
|--------|-----------|----------------|
| Aqara MCCGQ11LM | Zigbee | binary_sensor.*_contact |
| SONOFF SNZB-04(P) | Zigbee | binary_sensor.*_contact |
| IKEA PARASOLL | Zigbee | binary_sensor.*_contact |
| HmIP-SWDO/SWDM | HmIP | binary_sensor.*_state |
| Shelly Door/Window | WiFi | binary_sensor.* |
| Tuya/Moes Contact | Zigbee | binary_sensor.*_contact |

## Hardware-Referenz — Thermostate

| Geraet | Protokoll | Besonderheiten |
|--------|-----------|----------------|
| tado TRV | WiFi/Cloud | hvac_mode: auto/heat/off |
| Aqara E1 TRV | Zigbee | Preset: away/comfort/eco |
| SONOFF TRVZB | Zigbee | hvac_mode: heat/off |
| Fritz DECT 301/302 | DECT | hvac_mode: heat/off, Eco via Preset |
| HmIP-eTRV-2 | HmIP | hvac_mode: auto/heat/off |
| Eurotronic Spirit | Zigbee | Preset: comfort/eco/boost |
| Bosch SHC TRV | WiFi | hvac_mode: auto/heat/off |

## Hardware-Referenz — Rolladen-Aktoren

| Geraet | Protokoll | Besonderheiten |
|--------|-----------|----------------|
| Shelly 2.5/Plus 2PM | WiFi | cover.open/close/set_position |
| IKEA FYRTUR/KADRILJ | Zigbee | 90s HW-Blindzeit zwischen Befehlen! |
| HmIP-BROLL/FROLL | HmIP | cover.open/close/set_position |
| Tuya Zigbee Curtain | Zigbee | Kalibrierung oft noetig |
| Aqara Roller Shade E1 | Zigbee | cover.open/close/set_position |

## Entity-Naming nach Integration

| Integration | Motion/Presence | Contact | Climate | Cover |
|-------------|-----------------|---------|---------|-------|
| Z2M | *_occupancy | *_contact | climate.* | cover.* |
| ZHA | *_occupancy / *_iaszone | *_opening | climate.* | cover.* |
| Hue | *_motion | — | — | — |
| HmIP Local | *_motion | *_state | climate.* | cover.* |
| ESPHome | *_occupancy (konfig.) | *_contact | climate.* | cover.* |
| Shelly | *_motion | binary_sensor.* | — | cover.* |
| Matter | *_occupancy | *_contact | climate.* | cover.* |

## Platzhalter-Konvention (konsistent mit L2+)

Entity:  <sensor_entity>, <light_entity>, <cover_entity>,
         <climate_entity>, <window_entity>, <notify_service>,
         <lux_entity>
Raum:    XX (Kuerzel), RAUM (Name)
Werte:   grace_sec, lux_threshold, delay_min, delay_open_sec,
         delay_close_sec, temp_comfort, temp_eco, brightness_day,
         brightness_night, time_*, offset_*, min_*, max_*,
         open_time*, close_time*, sunrise_offset, sunset_offset

## Nutzung durch LIA

LIA liest Template → ersetzt XX/RAUM + Platzhalter → automations.yaml → ha automation reload.
Kein Package. Kein ha core restart. Keine neuen Entities.

## Kein Scaffold

L0 wird NICHT von lia fsm scaffold verarbeitet.
Scaffold ist fuer L2+ (Package + Helpers + ha core check).

## Migration L0 → L2

1. lia fsm scaffold --level L2 --room XX_Raum
2. L0-Automationen deaktivieren (nicht loeschen)
3. L2-FSM deployen + testen
4. 48h stabiler Betrieb → L0 loeschen

Upgrade-Trigger: Taster-Override gebraucht, Dashboard-State gewuenscht,
Grace soll cancel-bar sein, Dim-before-off gewuenscht.

## Neue Templates

Aus Blueprint-Analyse (Community Top-Patterns):
- `l1_motion_light_single.yaml` — L1 Single-Automation mit wait_for_trigger + mode:restart (565K Views Pattern)
- `l1_appliance_monitor.yaml` — L1 Restart-safe State Machine mit input_select + timer(restore:true) (471K Views)
- `l0_battery_scheduled_scan.yaml` — L0 Automatische Discovery aller Batterien + taeglicher Scan (500K Views)
- `l0_actionable_notification.yaml` — L0 Mobile Notification mit Aktions-Buttons (146K Views)

Bestehend:
- `l0_water_leak_alarm.yaml`
- `l0_appliance_finished.yaml` (einfach) + `l1_appliance_monitor.yaml` (restart-safe)
- `l0_all_away_secure.yaml`
- `l0_battery_low_alert.yaml` (manuell) + `l0_battery_scheduled_scan.yaml` (auto-discovery)
- `l0_window_open_heater_warn.yaml`
- `l0_room_occupancy_witb.yaml`
- `l0_cover_rain_wind_protection.yaml`
- `l0_presence_simulation.yaml`
- `l0_window_climate_restore.yaml`
