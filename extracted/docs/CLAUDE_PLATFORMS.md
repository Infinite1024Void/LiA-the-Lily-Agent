# CLAUDE_PLATFORMS.md — Plattform-Referenz
<!-- lily-agent · Tiered Loading · laden bei Plattform-Aufgaben -->

## Zigbee2MQTT (Z2M)

### Entity-Naming
Entity-IDs aus `friendly_name` (Leerzeichen → Underscore).
→ Geräte in Z2M umbenennen BEVOR HA-Automationen erstellt werden.

### Pairing-Modi
- **Coordinator Pairing:** Z2M → Permit join (30–240s)
- **IKEA TRADFRI:** 4x Reset in 5s → Pairing-Mode
- **Aqara:** Button 5s gedrückt halten bis LED blinkt

### OTA-Updates
```yaml
action: mqtt.publish
data:
  topic: "zigbee2mqtt/bridge/request/device/ota_update/update"
  payload: '{"id": "<device_ieee>"}'
```
⚠️ Kritische Geräte (Rollladen, Heizung) nicht während Nutzungszeiten updaten.

### Bekannte Geräte-Eigenheiten
- **IKEA TRADFRI Rollladen:** 90s Hardware-Minimum Blind-Zeit (keine Software-Lösung)
- **Aqara FP2 mmWave:** Bleibt `on` während Anwesenheit — Grace auf `presence_off` setzen
- **SML003:** ~90s Totzeit — sensor_kb.json hat exakten Wert
- **SONOFF SNZB-02P:** Temperatur-Offset +2°C typisch

### Z2M vs ZHA
| Kriterium | Z2M | ZHA |
|-----------|-----|-----|
| Geräteunterstützung | breiter | schmaler |
| Konfiguration | mehr Optionen | einfacher |
| Empfehlung LIA | ✅ bevorzugt | für Einsteiger |

---

## Shelly

### Generationen
| Gen | Modelle | Update-Risiko |
|-----|---------|---------------|
| Gen1 | 1, 2.5, Plug, RGBW2 | ⚠️ Brick-Risiko bei manuellem OTA |
| Gen2 | Plus, Pro, PM | OK |
| Gen3 | 1G3, Mini | OK |

### Local Mode (empfohlen)
```
Shelly → Local Control: immer bevorzugen (kein Cloud-Zwang)
HA Integration: shelly (lokal, kein Account nötig)
```

### Shelly 2PM — Rollladensteuerung
```yaml
# Kalibrierung VOR erstem Einsatz (Shelly App → Rollladenmodus → Kalibrierung)
# Danach: cover.set_cover_position funktioniert korrekt
cover.<shelly_name>
# Attribute: current_position (0–100%), state (open/closed/opening/closing)
```

### Shelly Pro 3EM — Energiemessung
- 3-Phasen, 0.5% Genauigkeit
- Entity-IDs: `sensor.<n>_channel_<a/b/c>_<power/energy/current/voltage>`
- Bei Netzausfall kurz `unavailable` → `for: 30s` in Trigger verwenden

### Firmware-Update
- Gen1: NUR über Shelly App / Web-UI — niemals manuelles OTA
- Gen2/3: OTA über HA möglich (`button.<n>_ota_update`)

---

## ESPHome

### YAML-Grundstruktur
```yaml
esphome:
  name: mein-sensor
  friendly_name: "Mein Sensor"
esp32:
  board: esp32dev
api:
  encryption:
    key: !secret esphome_api_key
ota:
  platform: esphome
  password: !secret ota_password
wifi:
  ssid: !secret wifi_ssid
  password: !secret wifi_password
```

### Infrarot Platform (NEU in HA 2026.4)
```yaml
remote_transmitter:
  pin: GPIO32
  carrier_duty_percent: 50%
remote_receiver:
  pin: GPIO33
  dump: all
```

### Bekannte Sensor-Patterns
| Sensor | YAML-Komponente | Besonderheit |
|--------|----------------|--------------|
| SHT30 | `sensor: platform: sht3xd` | I2C 0x44 |
| BME280 | `sensor: platform: bme280_i2c` | Temp+Hum+Press |
| Apollo MSR-2 | `sensor: platform: ld2410` | mmWave, kein Blind |
| BH1750 | `sensor: platform: bh1750` | Lux-Sensor |

### native_api vs MQTT
| Szenario | Empfehlung |
|---------|------------|
| Standard | native_api |
| >50 Geräte | mqtt |
| Standalone ohne HA | mqtt |

### Häufigste Compilation-Fehler
- `Component X requires Y` — fehlende Plattform-Abhängigkeit
- `GPIO already used` — Pin-Konflikt prüfen
- `API version mismatch` — Add-on und Geräte-FW synchronisieren

---

## MQTT

### Broker-Konfiguration (Mosquitto Add-on)
```yaml
listener 1883
allow_anonymous false
password_file /mosquitto/config/pwfile
```

### HA MQTT Discovery
```
Topic:   homeassistant/<component>/<object_id>/config
Payload: JSON mit name, state_topic, unique_id, device
retain: true  ← PFLICHT (sonst nach Restart weg)
```

### Retain-Flag Entscheidung
| Typ | Retain | Grund |
|-----|--------|-------|
| Discovery-Config | ✅ immer | muss nach Restart vorhanden sein |
| Commands | ❌ nie | veralteter Command darf nicht ausgeführt werden |
| State-Updates | optional | bei flüchtigen Sensoren: nein |

### QoS-Levels
| QoS | Einsatz |
|-----|---------|
| 0 | Sensor-Updates |
| 1 | Aktoren |
| 2 | Kritische Commands |

### MQTT object_id — ENTFERNT in HA 2026.4
```yaml
# ALT (vor 2026.4 — nicht mehr unterstützt):
mqtt:
  sensor:
    object_id: mein_sensor   # ← entfernt

# NEU: unique_id verwenden
mqtt:
  sensor:
    unique_id: "mein_sensor_001"
    name: "Mein Sensor"
```

---

## Tuya

### Local Tuya vs Cloud
| Kriterium | Local Tuya | Tuya Cloud |
|-----------|------------|-----------|
| Latenz | ~50ms | 500–2000ms |
| Offline | ✅ funktioniert | ❌ tot |
| Empfehlung | ✅ bevorzugt | Fallback |

### Local Key Extraktion
```
1. Tuya Smart App → Gerät → Info → Virtual ID notieren
2. tinytuya wizard oder tuya-cloud-device-inspector
3. Key in HA: Einstellungen → Integrationen → Local Tuya → Gerät
```

### Bekannte Instabilitäten
- Firmware-Updates können Local Key ändern → erneute Extraktion
- Einige Geräte akzeptieren nur Cloud nach Werksreset

### Alternativen
- **CloudCutter:** Flash → ESPHome direkt
- **OpenBK7231T:** Alternative Firmware für BK7231T-Geräte

---

*CLAUDE_PLATFORMS.md · lily-agent · SmarthomeLily · GPL v3*
