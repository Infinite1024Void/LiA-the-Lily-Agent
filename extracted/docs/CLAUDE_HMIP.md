# LIA — HomeMatic IP Referenz & CCU-Migration
<!-- CLAUDE_HMIP v3.0 · 2026-03-25 · lily-agent -->
<!-- Tiered Loading: wird geladen bei HmIP-Geräten, CCU-Migration, Heizung/FBH mit HmIP -->
<!-- Standalone: Kein HACS nötig. custom_homematic (homematicip_local) als Integration. -->
<!-- Quellen: homematic-forum.de (Gerti/eQ-3, Black/SDV, deimos/piVCCU), eq-3/occu, -->
<!-- OpenCCU/jmaus, AskSinPP, eQ-3 Produktdoku, custom_homematic Wiki, -->
<!-- sukramj.github.io/aiohomematic (offizielle Actions-Referenz) -->

## CCU-Architektur — Die drei Schnittstellen

Die CCU (egal ob Original, OpenCCU, piVCCU, debmatic) bietet drei API-Schnittstellen.
HA nutzt primär XML-RPC über die custom_homematic Integration (HACS: homematicip_local).

```
Home Assistant
  ↓ custom_homematic (homematicip_local)
  ↓ XML-RPC
CCU / OpenCCU
  ├── RFD        Port 2001  →  BidCos-RF Geräte (HM-Classic)
  ├── HMIPServer Port 2010  →  HmIP Geräte
  ├── HS485D     Port 2000  →  HomeMatic Wired
  └── ReGa HSS   Port 8181  →  Programme, Systemvariablen, Räume, Gewerke
      JSON-RPC   Port 80/443 → WebUI, externe Tools (SDV)
```

## Actions-Referenz (homematicip_local)

Vollständige Referenz: https://sukramj.github.io/aiohomematic/user/features/homeassistant_actions/

### Gerätewerte

| Action | Funktion |
|---|---|
| `homematicip_local.get_device_value` | Datenpunkt lesen (XML-RPC getValue) |
| `homematicip_local.set_device_value` | Datenpunkt setzen (XML-RPC setValue) |

### Paramset-Operationen

| Action | Funktion |
|---|---|
| `homematicip_local.get_paramset` | Paramset lesen (getParamset) |
| `homematicip_local.put_paramset` | Paramset schreiben (putParamset). ⚠️ AP-HmIP-MASTER-WRITE |
| `homematicip_local.get_link_paramset` | DV-Paramset lesen |
| `homematicip_local.put_link_paramset` | DV-Paramset schreiben |

`paramset_key`: `MASTER` (Geräte-Konfiguration) oder `VALUES` (Laufzeitwerte).
`rx_mode`: nur bei BidCos-RF — `BURST` (sofort, Batterie) oder `WAKEUP` (verzögert, ~3min, schonend).

### Direktverknüpfungen (Links)

| Action | Funktion |
|---|---|
| `homematicip_local.add_link` | Direkte Gerät-zu-Gerät Verknüpfung erstellen (≙ CCU Interface.addLink) |
| `homematicip_local.remove_link` | Direktverknüpfung entfernen |
| `homematicip_local.get_link_peers` | Link-Partner abfragen |
| `homematicip_local.create_central_links` | Link Gerät→Backend erstellen (für Button-Events in HA) |
| `homematicip_local.remove_central_links` | Central-Link entfernen |

**Wichtig:** `add_link` = Gerät↔Gerät (DV). `create_central_links` = Gerät→Backend (Events).

### Schedule-Operationen (Wochenprogramme)

Alle Schedule-Services sind **device-basiert** (`device_id` oder `device_address`, nicht entity_id).

| Action | Funktion |
|---|---|
| `homematicip_local.get_schedule` | Komplettes Wochenprogramm lesen |
| `homematicip_local.set_schedule` | Komplettes Wochenprogramm schreiben |
| `homematicip_local.get_schedule_profile` | Einzelnes Profil lesen (vereinfachtes Format mit base_temperature) |
| `homematicip_local.set_schedule_profile` | Profil schreiben (vereinfacht: base_temperature + periods) |
| `homematicip_local.get_schedule_weekday` | Einzelnen Wochentag eines Profils lesen |
| `homematicip_local.set_schedule_weekday` | Einzelnen Wochentag schreiben |
| `homematicip_local.copy_schedule` | Komplettes Schedule von Gerät A → Gerät B kopieren |
| `homematicip_local.copy_schedule_profile` | Einzelnes Profil kopieren (auch innerhalb eines Geräts) |

**Profilwechsel (bevorzugter Weg):**
```yaml
action: homematicip_local.set_schedule_profile
data:
  device_id: "DEVICE_ID"
  profile: P2
  simple_profile_data:
    MONDAY:
      base_temperature: 16.0
      periods:
        - starttime: "06:00"
          endtime: "08:00"
          temperature: 21.0
        - starttime: "17:00"
          endtime: "22:00"
          temperature: 21.0
```
Lücken zwischen Periods werden automatisch mit `base_temperature` gefüllt.

### Away-Mode (Urlaubsmodus)

Nur HmIP-Geräte. Ersetzt den alten `PARTY_MODE_SUBMIT` via PutParamset.

| Action | Funktion |
|---|---|
| `homematicip_local.enable_away_mode_by_calendar` | Away-Mode mit Start+Enddatum |
| `homematicip_local.enable_away_mode_by_duration` | Away-Mode sofort, Dauer in Stunden |
| `homematicip_local.disable_away_mode` | Away-Mode beenden |

### Systemvariablen

| Action | Funktion |
|---|---|
| `homematicip_local.get_variable_value` | CCU-Systemvariable lesen |
| `homematicip_local.set_variable_value` | CCU-Systemvariable schreiben |
| `homematicip_local.fetch_system_variables` | Alle Sysvars sofort abrufen (unabhängig vom 30s-Zyklus) |

### Siren & Sound (HmIP-ASIR, HmIP-MP3P)

| Action | Funktion |
|---|---|
| `homematicip_local.turn_on_siren` | Sirene einschalten |
| `homematicip_local.play_sound` | Sound abspielen (MP3P: SOUNDFILE_001..SOUNDFILE_252) |
| `homematicip_local.stop_sound` | Sound stoppen |
| `homematicip_local.set_sound_led` | LED-Farbe/Helligkeit (MP3P) |

### Cover / Jalousie

| Action | Funktion |
|---|---|
| `homematicip_local.set_cover_combined_position` | Position + Lamellen gleichzeitig setzen (HmIP-BBL) |

### On-Time (Hardware-Timer)

| Action | Funktion |
|---|---|
| `homematicip_local.light_set_on_time` | Einschaltdauer Licht setzen (danach light.turn_on) |
| `homematicip_local.switch_set_on_time` | Einschaltdauer Schalter setzen |
| `homematicip_local.valve_set_on_time` | Einschaltdauer Ventil setzen |

### Text-Display (HmIP-WRCD)

| Action | Funktion |
|---|---|
| `homematicip_local.send_text_display` | Text + Icon + Sound an Display senden |
| `homematicip_local.clear_text_display` | Display leeren |

### Geräteverwaltung

| Action | Funktion |
|---|---|
| `homematicip_local.export_device_definition` | Geräte-Definition als ZIP exportieren (für pydevccu) |
| `homematicip_local.reload_device_config` | Gerätekonfiguration von CCU neu laden |
| `homematicip_local.reload_channel_config` | Einzelnen Kanal neu laden |
| `homematicip_local.force_device_availability` | Gerät in HA wieder verfügbar machen (nur Status, keine Kommunikation) |
| `homematicip_local.confirm_all_delayed_devices` | Alle verzögerten Geräte bestätigen (CCU Inbox) |

### System

| Action | Funktion |
|---|---|
| `homematicip_local.clear_cache` | Cache leeren (Restart nötig) |
| `homematicip_local.record_session` | Debug-Session aufzeichnen (max 10min) |
| `homematicip_local.create_ccu_backup` | CCU-Backup erstellen. ⚠️ **NUR OpenCCU** — nicht CCU2/CCU3/piVCCU/debmatic |
| `homematicip_local.update_device_firmware_data` | Firmware-Daten aller Geräte aktualisieren |

### HA Built-in

| Action | Funktion |
|---|---|
| `homeassistant.update_entity` | Entity-Wert aktualisieren. Rate-Limit: max 1x/60s. ⚠️ AP-HmIP-POLL |

## CCU-Varianten — Erkennung

| CCU-Typ | Erkennung | Version (aktuell) | Maintainer |
|---|---|---|---|
| Original CCU3 | Hardware-Serial, keine Patches | 3.83.6+ | eQ-3 (bis Ende 2026) |
| OpenCCU (ex RaspberryMatic) | Version 3.8x+, STS/LTS | 3.85.7.20260131 | jmaus + eQ-3 |
| piVCCU | `pivccu-info` vorhanden, LXC | 3.65.8+ | Alexander Reinert |
| debmatic | `debmatic-info` vorhanden | 3.65.8+ | Alexander Reinert |
| OpenCCU HA Add-on | Supervisor Add-on erkennbar | 3.85.7 | jmaus |

**Implikation für LIA:**
- Original CCU3 → `create_ccu_backup` NICHT verfügbar, Backup nur über CCU-WebUI
- OpenCCU → Aktuellste ReGa, alle Fixes, beste Basis für Migration, Backup via Action
- piVCCU/debmatic → CCU als VM/Container neben HA, Migration-Phase 1 bereits erreicht
- OpenCCU HA Add-on → Direkteste Integration, empfohlener Pfad

## Funk-Hardware-Pfade

| Funkmodul | Anschluss | HM-RF | HmIP | Quelle |
|---|---|---|---|---|
| HM-MOD-RPI-PCB | GPIO (nur RPi) | ✅ | ✅ | eQ-3 (abgekündigt) |
| RPI-RF-MOD | GPIO (nur RPi) | ✅ | ✅ | eQ-3 |
| HmIP-RFUSB | USB | ✅ | ✅ | eQ-3/ELV |
| HB-RF-USB-2 | USB-B | ✅ | ✅ | deimos (Community) |
| HB-RF-ETH | LAN (Ethernet) | ✅ | ✅ | deimos (Community) |
| HM-LGW-O-TW-W-EU | LAN Gateway | ✅ | ❌ | eQ-3 |

**Bei Funk-Problemen:** Erster Diagnoseschritt ist IMMER "Welches Funkmodul? Welche Firmware?"
HmIP-RFUSB Firmware 4.4.8 hat bekannte Bugs — 4.2.14 ist stabiler (deimos-Erkenntnis).

## CCU-Konzept → HA-Äquivalent Mapping

| CCU-Konzept | HA-Äquivalent | Anmerkung |
|---|---|---|
| Programm | Automation | 1 CCU-Programm = 1..N HA-Automationen |
| Systemvariable (Bool) | `input_boolean` | |
| Systemvariable (Zahl) | `input_number` | |
| Systemvariable (Text/Werteliste) | `input_text` / `input_select` | |
| Direktverknüpfung (DV) | Bleibt auf CCU (Failsafe) ODER `homematicip_local.add_link` | DVs sind Hardware-Failsafe |
| Gewerk | Area + Label | |
| Raum | Area | |
| Favorit | Dashboard / Lovelace View | |
| Zeitmodul (Astro) | `sun` Trigger + Template-Conditions | |
| Zeitmodul (zyklisch) | `time_pattern` Trigger | |
| CUxD-Gerät (virtuell) | Template-Sensor / REST-Sensor | |
| Heizungsgruppe | Separate Automationen pro Gerät | AP-HmIP-HZGRUPPE-HA |
| Wochenprogramm (3 Profile) | `homematicip_local.set_schedule_profile` | Vereinfachtes Format |
| Urlaubsmodus | `homematicip_local.enable_away_mode_by_duration` | Nicht mehr via PutParamset |
| dom.GetObject() | `states('entity_id')` | |
| DPByHssDP('X').Value() | `state_attr('entity_id', 'X')` | |
| system.Exec() | `shell_command` / `command_line` | |
| PutParamset | `homematicip_local.put_paramset` | |

## Anti-Patterns

### Funk & Kommunikation

**AP-HmIP-POLL (bestehend, erweitert):**
HmIP-Batteriegeräte werden nur bei Statuswechsel gemeldet (Burst-Wakeup, ~800ms).
`homeassistant.update_entity` hat ein Rate-Limit von **max 1x pro 60 Sekunden**.
Bei Batteriegeräten: Werte kommen aus Backend-Cache. Bei Netzgeräten: Werte vom Gerät (DC-Impact).
Fix: NICHT für HmIP-Geräte verwenden. Events kommen automatisch.

**AP-HmIP-DC:**
DutyCycle-Limit 1% pro Stunde (868MHz Regulierung).
Bei >100 Geräten und vielen gleichzeitigen Befehlen (z.B. alle Rollläden gleichzeitig) → DC-Limit erreicht.
Fix: Befehle zeitlich staffeln (`delay: 2` zwischen Gerätegruppen), oder LAN-Gateway für HM-RF nutzen.

**AP-HmIP-MASTER-WRITE:**
Zu häufige Schreibzugriffe auf das MASTER-Paramset können den Gerätespeicher beschädigen.
Betrifft: `homematicip_local.put_paramset` mit `paramset_key: MASTER`.
Fix: MASTER-Writes nur bei echten Konfigurationsänderungen (Profilwechsel, Kindersicherung).
Nie in Automations-Schleifen oder zyklischen Triggern. Für Profilwechsel Schedule-Services bevorzugen.

### Heizung / Fußbodenheizung

**AP-HmIP-FAL-LV:**
FAL auf Lastverteilung (Standard) bei Wärmepumpe → Räume werden nicht warm.
Lastverteilung öffnet Kanäle abwechselnd → bei WP mit niedrigem Vorlauf reicht ein Kanal nicht.
Fix: Parameter P025 auf Lastsammlung umstellen (alle Kanäle gleichzeitig offen wenn Bedarf).
Quelle: Gerti, homematic-forum.de, Thread HmIP-FAL230-C6

**AP-HmIP-FALMOT-HA:**
FALMOT hydraulischer Abgleich bei WP aktiv → Überregulierung, Räume nicht warm.
Fix: Hydraulischen Abgleich in FALMOT deaktivieren. WP-Steuerung regelt selbst.
Quelle: Gerti, Thread Luftwärmepumpe & FALMOT

**AP-HmIP-DV-REIHENFOLGE:**
Stellantriebe und Wandthermostate VOR dem Anlernen an CCU/HA direkt gekoppelt
→ CCU kann Direktverknüpfung nicht setzen.
Fix: Geräte zuerst an CCU/HA anlernen, DANN DVs setzen.
Quelle: Gerti, Thread Anlernen von Wandthermostaten

**AP-HmIP-ERR-WP:**
Einzelraumregelung bei gut gedämmtem Haus + WP → verschlechtert WP-Effizienz.
Ventile schließen → weniger Heizfläche → höhere Vorlauftemperatur nötig → schlechtere JAZ.
Warnung wenn `lia scan` WP-Entity + ERR-Aktoren erkennt.
Ausnahme: ERR sinnvoll bei WP-Kühlung im Sommer, bei stark unterschiedlicher Raumnutzung.
Quelle: Gerti + deimos, Thread Luftwärmepumpe & FALMOT

**AP-HmIP-HZGRUPPE-HA:**
Heizungsgruppen 1:1 nach HA migrieren → Verhalten weicht ab.
custom_homematic bildet Gruppen als virtuelle Geräte ab, aber Firmware-abhängig instabil.
Fix: DVs explizit als separate HA-Automationen pro Thermostat+Stellantrieb-Paar nachbauen.
Quelle: Black, Thread Heizung Direktverknüpfung oder Gruppe

**AP-HmIP-PWM-FBH:**
FAL/BWTH PWM-Steuerung bei FBH erzeugt ständiges Auf/Zu der Stellantriebe.
Stellantriebe brauchen >6min Spannung zum Öffnen → bei kurzen PWM-Zyklen nie ganz offen.
Fix: 2-Punkt-Regelung statt PWM (FAL Startmodus), oder FALMOT mit motorischen Stellantrieben.
Quelle: Black + Community, Thread HmIP-FAL die PWM nervt

### Gerätetausch & Migration

**AP-HmIP-TAUSCH (bestehend, erweitert):**
Reihenfolge beim Taster-Tausch:
1. CCU-Name prüfen
2. HW-Adresse aus CCU lesen (JSON-RPC)
3. Central Links per `homematicip_local.create_central_links` (nur bei online Device)
4. Integration reload
5. Echte Entity-IDs prüfen (nicht raten!)
6. Erst dann Automations anpassen
7. `device_id` aus Device Registry lesen
8. Test
9. Alte Entities aufräumen
`create_central_links` Check unzuverlässig (idempotent, einfach ausführen).

**AP-HmIP-PUTPARAM-HA:**
CCU-Script `xmlrpc.PutParamset()` → HA `homematicip_local.put_paramset`.
Mapping: `MASTER` bleibt `MASTER`, `VALUES` bleibt `VALUES`.
Aber: In HA muss `paramset_key` explizit angegeben werden.
Für BUTTON_LOCK (Kindersicherung):
```yaml
action: homematicip_local.put_paramset
data:
  device_id: "DEVICE_ID_AUS_REGISTRY"
  paramset_key: "MASTER"
  paramset:
    BUTTON_LOCK: true
```
⚠️ AP-HmIP-MASTER-WRITE: nur einmalig, nicht in Schleifen.
Quelle: Black, Thread Lokale Bediensperre

### System & Architektur

**AP-HmIP-SHELLY-CUXD:**
CCU-Migration: Shellys über CUxD curl-Aufrufe angebunden → in HA nativ integriert.
Kein CUxD, kein curl, kein JSON-String-Parsing nötig.
Größter Vereinfachungs-Gewinn bei Migration.

**AP-HmIP-CUXD-TAUPUNKT:**
CCU: 5 CUxD-Geräte nur für Taupunkt/absolute Feuchte Berechnung.
HA: Template-Sensor mit Magnus-Formel (2 Zeilen YAML).
Verweis auf CLAUDE_VENTILATION.md für fertige Templates.
Quelle: Black, Thread Lohnt sich NEO-Plugin

## FBH-Steuerung mit HmIP — Zwei Modi

### Modus A: FBH mit FAL/FALMOT

**Geräte-Kombination:**
- HmIP-FAL230-C6/C10 (FAL, thermische Stellantriebe, 230V/24V)
- ODER HmIP-FALMOT-C12 (FALMOT, motorische Stellantriebe, proportional)
- HmIP-WTH-2 oder HmIP-BWTH (Wandthermostat, je 1 pro Regelzone)
- Optional: HmIP-SWDO (Fensterkontakt für Heizungs-Absenkung)

**Direktverknüpfung ist Failsafe:**
DV zwischen Wandthermostat und FAL/FALMOT läuft ohne CCU, ohne HA, ohne Internet.
FSM/Automation ist KOMFORTSCHICHT darüber (Urlaubsmodus, Szenen, Fensterkontakt-Override).

**Parameter-Entscheidung bei WP:**

| Situation | FAL-Modus | FALMOT hydr. Abgleich | ERR |
|---|---|---|---|
| Gas/Öl + FBH | Lastverteilung (Standard) | Ein (Standard) | Ja |
| WP + FBH, alle Räume gleich | Lastsammlung | Aus | Nein (alle auf ON) |
| WP + FBH, Räume unterschiedlich | Lastsammlung | Aus | Ja, selektiv |
| WP + FBH + Kühlung | Lastsammlung | Aus | Ja (Bad kühlen = unangenehm) |

### Modus B: Radiator mit HmIP-eTRV

**Geräte-Kombination:**
- HmIP-eTRV-2/eTRV-E (Heizkörperthermostat)
- Optional: HmIP-WTH-2 (Wandthermostat als externer Sensor)
- Optional: HmIP-SWDO (Fensterkontakt)

**Boost-Modus:** Über separaten Kanal (`SET_POINT_MODE: 1`).

**Urlaubsmodus (bevorzugter Weg):**
```yaml
action: homematicip_local.enable_away_mode_by_duration
data:
  device_id: "DEVICE_ID"
  hours: 168  # 7 Tage
  away_temperature: 16.0
```
Alternative (Legacy): `PARTY_MODE_SUBMIT` via `put_paramset` mit 4 Parametern gleichzeitig.

**Wochenprogramme:** Bis zu 6 Profile pro Gerät (P1–P6). Profilwechsel:
```yaml
action: homematicip_local.set_schedule_weekday
data:
  device_id: "DEVICE_ID"
  profile: P2
  weekday: MONDAY
  base_temperature: 16
  simple_weekday_list:
    - starttime: "06:00"
      endtime: "08:00"
      temperature: 21.0
    - starttime: "17:00"
      endtime: "22:00"
      temperature: 21.0
```

## Rollladen mit HmIP — Astro-Steuerung

**Geräte:**
- HmIP-BROLL (Rollladenaktor, Markenschalter)
- HmIP-FROLL (Rollladenaktor, Unterputz)
- HmIP-BBL (Jalousieaktor, Markenschalter)
- Optional: HmIP-SWO-PR (Wetterstation, Windgeschwindigkeit + Helligkeit + Regen)

**Sonnenstand-Trigger (HA-Äquivalent zu Black's Script Time Scheduler):**
```yaml
trigger:
  - trigger: numeric_state
    entity_id: sun.sun
    attribute: azimuth
    above: 180  # Sonne passiert Süd-West
    below: 270  # bis West
condition:
  - condition: numeric_state
    entity_id: sun.sun
    attribute: elevation
    above: 15   # Sonne muss hoch genug stehen
  - condition: numeric_state
    entity_id: sensor.hmip_swo_pr_windspeed
    below: 50   # km/h Sturmschutz
```

**Beschattungs-Parameter (pro Fassade):**
- Fassaden-Azimut (Himmelsrichtung der Fenster)
- Beschattungs-Schwelle Elevation (ab wann Sonne blendet)
- Beschattungs-Position (50% = halb, 100% = zu)
- Sturmschutz-Windgeschwindigkeit (Schwelle in km/h)
- Dämmerung-Offset (Minuten vor/nach Sonnenuntergang)

## Migrations-Workflow (3 Phasen)

### Phase 1: Parallelaufbau
CCU/OpenCCU + HA parallel. custom_homematic verbindet beide.
HmIP-Entities erscheinen in HA. Programme laufen noch auf CCU.

**LIA-Aktion:** `lia ccu scan` → Inventar erstellen.

### Phase 2: Logik-Migration
Programme von CCU nach HA übertragen.
DVs bleiben auf CCU (Failsafe).
Systemvariablen → `input_*` Helpers.

**LIA-Aktion:** `lia ccu program NAME --backup FILE` → Programm-Dekomposition,
Claude generiert HA-Automation(en), `lia validate` prüft.

### Phase 3: CCU als Gateway
Alle Logik in HA. CCU nur noch Funk-Gateway.
Programme auf CCU deaktiviert/gelöscht.
DVs bleiben als Hardware-Failsafe.

**LIA-Aktion:** `lia ccu orphans --backup FILE` → Nicht mehr benötigte CCU-Programme identifizieren.

## SDV-Filter → lia audit Checks (Migration von Black's .flt Dateien)

| SDV Filter (.flt) | lia audit Check | HA-Äquivalent |
|---|---|---|
| DisabledZeitmodul.flt | Deaktivierte Timer-Entities in aktiven Automations | `timer.*` unused |
| DisabledZeitmodulInEnabledProgram.flt | Aktive Automation referenziert deaktivierte Timer | Cross-Reference |
| PROGRAM_GeisterProg_CopyID.flt | Automation ohne Trigger (Leiche) | `lia audit --scope orphans` |
| SYSVAR_VerwaisterChannel.flt | input_* Helper ohne Automation-Referenz | `lia audit --scope orphans` |
| EnumUnknown.flt | Entity in Area aber Area existiert nicht | `lia cleanup registry` |
| FindRouterDevices.flt | Router-Geräte identifizieren (HmIP-HAP) | `lia kennen --integrations` |

## Checkliste CCU→HA Migration

```
□ CCU-Variante identifiziert (Original/OpenCCU/piVCCU/debmatic)
□ Funkmodul-Pfad identifiziert (GPIO/USB/LAN)
□ custom_homematic (homematicip_local) installiert über HACS
□ XML-RPC Schnittstellen konfiguriert (RF Port 2001, HmIP Port 2010)
□ Alle Geräte erscheinen als HA-Entities
□ lia ccu scan erfolgreich — Inventar erstellt
□ Direktverknüpfungen dokumentiert (bleiben auf CCU als Failsafe)
□ Systemvariablen → input_* Helpers angelegt
□ Programme priorisiert (einfache zuerst, komplexe später)
□ Pro Programm: Struktur verstanden (Trigger, Bedingung, Aktion)
□ HA-Automationen generiert + lia validate
□ Parallelbetrieb getestet (CCU-Programm + HA-Automation gleichzeitig)
□ CCU-Programm deaktiviert nach erfolgreichem HA-Test
□ Burst-Wakeup Delays bei Batterie-Aktoren berücksichtigt
□ DutyCycle-Budget bei vielen gleichzeitigen Befehlen beachtet
□ MASTER-Writes minimiert (AP-HmIP-MASTER-WRITE)
□ Shellys: CUxD-curl entfernt, HA-native Integration genutzt
□ CUxD-Taupunkt: Template-Sensoren statt CUxD-Geräte
□ Schedule-Services statt PutParamset für Profilwechsel
□ Away-Mode Actions statt PARTY_MODE_SUBMIT
□ Startup-Recovery für alle FSM-Automationen
□ "OFF" in input_select.options in Anführungszeichen
```

## lia ccu — Programm-Dekomposition & Orphan-Erkennung

### `lia ccu program NAME --backup FILE`

Zerlegt ein CCU-Programm in seine logischen Bestandteile und generiert einen
Claude-Prompt für die HA-Automations-Generierung.

**Input-Quellen (Prioritätsreihenfolge):**
1. ReGa HSS (Port 8181) — Live-Abfrage an CCU
2. `.sbk`-Backup — Offline-Parsing aus `homematic.regadom`

**CCU-Programmstruktur (SDV-Logik):**
```
Program
├── active: bool
├── Conditions (IF-Zweig)
│   ├── Rule[] (ODER-verknüpft)
│   │   ├── SingleCondition[] (UND-verknüpft)
│   │   │   ├── type: TRIGGER | CONDITION
│   │   │   ├── channel + datenpunkt
│   │   │   ├── operator (eq/gt/lt/ge/le/ne) + value
│   │   │   └── TimeModule (Astro/Zyklisch/Wochentag)
│   ├── Destinations[] (DANN-Zweig)
│   │   ├── SingleDestination[]
│   │   │   ├── channel + datenpunkt + value
│   │   │   ├── delay (Verzögerung)
│   │   │   └── duration (Dauer)
│   ├── DestinationsElse[] (SONST-Zweig)
```

**Output:** JSON-Report mit HA-Mapping:
```json
{
  "program_name": "Flur Licht bei Bewegung",
  "active": true,
  "triggers": [
    {
      "ccu": "HmIP-SMI:1.MOTION → true",
      "ha_trigger": {
        "trigger": "state",
        "entity_id": "binary_sensor.hmip_smi_XXXX_motion",
        "to": "on"
      }
    }
  ],
  "conditions": [],
  "actions_then": [
    {
      "ccu": "HmIP-FSM:3.STATE → true",
      "ha_action": {
        "action": "switch.turn_on",
        "target": {"entity_id": "switch.hmip_fsm_XXXX"}
      }
    }
  ],
  "actions_else": [],
  "sysvars_referenced": [],
  "unmappable": [],
  "suggested_level": "L0",
  "warnings": ["AP-HmIP-POLL: Batterie-BWM, Grace-Timer beachten"]
}
```

### `lia ccu orphans --backup FILE`

Vergleicht CCU-Programme gegen HA-Automationen.

**Matching-Logik:**
1. CCU-Programm → Trigger-Channels + Action-Channels extrahieren
2. HA-Automationen → Trigger-Entities + Action-Targets extrahieren
3. Channel→Entity Mapping über device_address + channel_number
4. Übereinstimmung ≥80% → "wahrscheinlich migriert, CCU-Programm deaktivierbar"

**Output:**
```
MIGRIERT (3):  Flur Licht, Bad Lüfter, Klingel
TEILWEISE (1): Rollladen Süd (nur morgens migriert, Beschattung fehlt)
OFFEN (5):     Heizung KG, Astro Winter, ...
SYSTEM (4):    Servicemeldung, DutyCycle-Wächter, ... (nicht migrierbar)
```

### `.sbk` als Input (Offline-Modus)

CCU-Backup `.sbk` = tar-Archiv mit `usr/local/etc/config/homematic.regadom` (XML).

**Verwendung:**
```bash
lia ccu scan --backup /path/to/backup.sbk
lia ccu program "Flur Licht" --backup /path/to/backup.sbk
lia ccu orphans --backup /path/to/backup.sbk
```

**Vorteil:** Kein Netzwerk, kein CCU-Zugang nötig. Read-only. Ideal für Planung vor Ort.
**Nachteil:** Kein Live-State, keine Entity-Verifizierung möglich.

**Parser-Kern:** `homematic.regadom` enthält Programme als XML-Nodes mit
`<id>`, `<name>`, `<active>`, `<rule>`, `<singleCondition>`, `<singleDestination>`.
Channels referenziert per interner ID → Auflösung über `<channel>` Nodes im selben XML.


## lia ccu — Vollständige Tools-Referenz

LIA CCU-Tools kombinieren: Programm-Dekomposition + Orphan-Erkennung + HA-Mapping + Offline-Betrieb.

### Kern-Workflow

```
lia ccu scan                          →  Inventar erstellen (online oder offline)
lia ccu orphans --backup backup.sbk   →  Migrationsfortschritt: was fehlt noch?
lia ccu program NAME --backup backup.sbk →  Einzelprogramm dekomponieren → Claude portiert es
lia ccu latest                        →  Letzten Report anzeigen
```

`scan` funktioniert online (JSON-RPC an CCU) und offline (`--backup`).
`program` und `orphans` erfordern `--backup FILE` (Offline-only).

---

### lia ccu scan

**Online (Standard):**
```bash
lia ccu scan
```
Verbindet sich per JSON-RPC mit der CCU (Adresse aus `homematicip_local` Integration).
Liest alle Programme, Systemvariablen und Direktverknüpfungen.

**Offline (Backup):**
```bash
lia ccu scan --backup /config/.lily-agent/ccu-backup.sbk
```
Extrahiert `homematic.regadom` aus dem `.sbk`-Archiv und parst offline.
Kein CCU-Zugang, kein Netzwerk, read-only.

**Report-Output** (Markdown + JSON):
```
## Zusammenfassung

### Beispiel-CCU3 (IP per Netzwerkscan)

| Kategorie              | Anzahl |
|------------------------|--------|
| Programme gesamt       | 47     |
| Programme aktiv        | 32     |
| 🟢 L0 Auto-Migration   | 12     |
| 🟡 L1 LIA-Unterstützung| 8      |
| 🟠 Review nötig        | 5      |
| 🔴 Manuell             | 7      |
| ⬜ Deaktiviert (Skip)  | 15     |
| Systemvariablen gesamt | 23     |
| Sysvars mit HAHM ✅    | 18     |
| Sysvars ohne HAHM ⬜   | 5      |
| Direkt-Links gesamt    | 34     |
```

**Migrations-Level Bedeutung:**

| Level | Bedeutung | Aufwand |
|-------|-----------|---------|
| `L0` | Trigger → Aktion, keine Bedingungen | Auto-Migration |
| `L1` | Mehrere Aktionen, einfache Bedingungen | LIA-gestützt, 5–10 min |
| `REVIEW` | Einfaches ReGa-Script | LIA prüft + schlägt HA-Equivalent vor |
| `MANUAL` | Komplexes ReGa-Script (>5 Zeilen) | Manuelle Portierung |
| `SKIP` | Deaktiviertes Programm | Ignorieren |
| `SYSTEM` | Servicemeldung, DutyCycle-Wächter etc. | Nicht migrierbar |

---

### lia ccu program NAME --backup FILE

Zerlegt ein einzelnes CCU-Programm in alle Bestandteile und liefert das HA-Mapping.
Erfordert `--backup` (Offline-only — CCU → Sicherheit → Systemsicherung).

```bash
lia ccu program "Flur Licht bei Bewegung" --backup backup.sbk
```

**Output (JSON):**
```json
{
  "program_name": "Flur Licht bei Bewegung",
  "active": true,
  "suggested_level": "L0",
  "triggers": [
    {
      "ccu": "HmIP-SMI:1.MOTION → true",
      "ha_trigger": {
        "trigger": "state",
        "entity_id": "binary_sensor.hmip_smi_XXXX_motion",
        "to": "on"
      }
    }
  ],
  "actions_then": [
    {
      "ccu": "HmIP-FSM:3.STATE → true",
      "ha_action": {
        "action": "switch.turn_on",
        "target": {"entity_id": "switch.hmip_fsm_XXXX"}
      }
    }
  ],
  "warnings": ["AP-HmIP-POLL: Batterie-BWM, Grace-Timer beachten"]
}
```

**Verwendung in der Session:**
```
1. lia ccu program "Flur Licht" --backup backup.sbk → Output in Kontext laden
2. "Baue mir die HA-Automation für dieses Programm" → Claude portiert
3. lia validate → YAML prüfen
4. CCU-Programm deaktivieren
```

---

### lia ccu orphans --backup FILE

Vergleicht CCU-Programme gegen vorhandene HA-Automationen.
Erkennt was bereits migriert ist — verhindert Doppelarbeit und vergessene Programme.
Erfordert `--backup` (Offline-only).

```bash
lia ccu orphans --backup backup.sbk
```

**Matching-Logik:**
1. CCU-Programm → Trigger-Channels + Action-Channels extrahieren
2. HA-Automationen → Trigger-Entities + Action-Targets
3. Channel→Entity Mapping über device_address + channel_number
4. ≥80% Übereinstimmung → "wahrscheinlich migriert"

**Output:**
```
MIGRIERT (12):   Flur Licht, Bad Lüfter, Klingel, ...
TEILWEISE (3):   Rollladen Süd (nur morgens), WZ Heizung (kein Nachtmodus), ...
OFFEN (8):       Astro Winter, Alarm Außen, ...
SYSTEM (4):      Servicemeldung, DutyCycle-Wächter, ...  ← nicht migrierbar
```

**Entscheidungsregel:**
- MIGRIERT + läuft stabil ≥2 Wochen → CCU-Programm **deaktivieren** (nicht löschen)
- TEILWEISE → fehlendes Stück nachbauen, dann MIGRIERT
- SYSTEM → in CCU lassen (kein HA-Equivalent)

---

### lia ccu latest

Zeigt die ersten 40 Zeilen des letzten Migrations-Reports.

```bash
lia ccu latest
cat /config/logs/lia-migration-*.md  # vollständig
```

---

### .sbk Offline-Modus — Wann nutzen

| Situation | Empfehlung |
|-----------|------------|
| CCU läuft, Netzwerk vorhanden | Online-Modus (kein `--backup`) |
| Planung vor Inbetriebnahme | `--backup` aus aktuellem Backup |
| CCU nicht erreichbar (Wartung) | `--backup` aus gesichertem Backup |
| Analyse auf anderem Rechner | `--backup` — portierbar |

**Backup erstellen (CCU WebUI):**
```
Einstellungen → Systemsteuerung → Datensicherung → Sicherung erstellen → Download
```

**Backup-Pfad:** Einfach in `/config/` ablegen — kein Schreiben in `/config/.lily-agent/`.

---

### CCU-Migrations-Session: kompletter Ablauf

```bash
# Schritt 1: Inventar
lia ccu scan
# → Lese Report: wie viele Programme? welches Level?

# Schritt 2: Fortschritt
lia ccu orphans --backup backup.sbk
# → Was ist schon in HA? Was ist noch offen?

# Schritt 3: Erstes Programm
lia ccu program "Flur Licht bei Bewegung" --backup backup.sbk
# → Claude baut HA-Automation aus dem JSON

# Schritt 4: Automation testen
lia validate
# → YAML korrekt?

# Schritt 5: In HA deployen + testen
# Schritt 6: CCU-Programm deaktivieren (NICHT löschen)

# Schritt 7: Fortschritt aktualisieren
lia ccu orphans --backup backup.sbk
# → Programm sollte jetzt als MIGRIERT erscheinen
```

---

### Was LIA nicht macht (Behavioral — kein CLI)

Diese Operationen sind **Claude-Behavioral** — kein eigenständiger CLI-Befehl:

- `lia ccu migrate NAME` → Claude portiert das Programm vollständig nach YAML
- `lia ccu explain NAME` → Claude erklärt die Logik des CCU-Programms

Beides direkt in der Session: *"Portiere mir CCU-Programm 'Flur Licht' nach HA"*

---

### Bekannte Limits

- Direkte Programmverknüpfungen (CCU→CCU) haben kein HA-Equivalent — manuell
- REGA-Scripts mit Variablen-Schreibzugriffen: MANUAL-Level, kein Auto-Mapping
- Funk-Geräte die noch nicht in HA gelernt sind: Channels bleiben leer im Mapping
- `get_hmip_config()` liest aus HA Storage — braucht laufendes HA (nicht für Offline)

---

## HmIP WINDOW_STATE — Fensterkontakt direkt auf Thermostat

`WINDOW_STATE` ist ein HmIP-Thermostat-Datenpunkt der dem TRV mitteilt ob das Fenster offen ist.
Bei gesetztem WINDOW_STATE schaltet der TRV in den Frost-Schutz-Modus — ohne die aktive Heizgruppe zu stören.

**Warum `set_device_value` statt `climate.set_preset_mode`:**
`set_preset_mode` ändert das aktive Heizprofil — das überschreibt den Schedule.
`set_device_value` mit `WINDOW_STATE` ist ein Low-Level-Override der vom Gerät selbst verwaltet wird.

```yaml
# Fenster offen → WINDOW_STATE = 1
- action: homematicip_local.set_device_value
  data:
    device_id: "{{ device_attr(thermostat_device, 'id') }}"
    channel: 1          # Kanal des Thermostats (meist 1, abhängig vom Gerät)
    parameter: WINDOW_STATE
    value: "1"
    value_type: int

# Fenster geschlossen → WINDOW_STATE = 0
- action: homematicip_local.set_device_value
  data:
    device_id: "{{ device_attr(thermostat_device, 'id') }}"
    channel: 1
    parameter: WINDOW_STATE
    value: "0"
    value_type: int
```

**Wichtig:** `device_id` erfordert die HA-interne Device-ID, nicht die HmIP-Adresse.
Ermitteln: Developer Tools → Template → `{{ device_attr('climate.ENTITY', 'id') }}`

### Dynamisches Schließ-Delay (Außentemperatur × Offendauer)

Je länger das Fenster offen und je kälter es draußen ist, desto länger warten bis der
Thermostat wieder freigebeben wird — sonst heizt er sofort gegen die abgekühlte Luft.

```yaml
variables:
  temp: "{{ states('sensor.aussentemperatur') | float(20) }}"
  open_seconds: >
    {{ (now() - states['binary_sensor.fenster'].last_changed).total_seconds() }}
  dynamic_delay: >
    {% if temp >= 20 %}
      60
    {% else %}
      {% set diff = 20 - temp %}
      {% set factor = diff / 20 %}
      {% set calc = 60 + (open_seconds * factor) %}
      {{ [calc, 1800] | min | int }}
    {% endif %}

action:
  - delay:
      seconds: "{{ dynamic_delay }}"
  - action: homematicip_local.set_device_value
    data:
      device_id: "{{ device_attr(thermostat_device, 'id') }}"
      channel: 1
      parameter: WINDOW_STATE
      value: "0"
      value_type: int
```

Formel: `delay = 60 + (offendauer_sek × (20 - außentemp) / 20)`, max 1800s (30 Min).
Bei ≥ 20°C außen: immer 60s. Bei 0°C und 10 Min offen: ca. 660s.

**LiA-Template:** `lia fsm scaffold` mit Heizung + Fenster generiert dieses Muster automatisch.


---

*CLAUDE_HMIP.md · lily-agent · SmarthomeLily · GPL v3*
