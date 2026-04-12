# Entscheidungsbaum: Welches Muster fuer welchen Raum?

> Fuer Claude: Nutze diesen Baum nach `lia scan` um das richtige Muster zu waehlen.

## Schritt 1: Was ist im Raum? (lia scan Ergebnis)

```
Hat der Raum einen Bewegungssensor?
  JA → Schritt 2a (Licht)
  NEIN → Hat er einen Tuersensor?
    JA → licht_l0_closet_door.yaml (Schrank/Abstellraum)
    NEIN → licht_l0_sunset_light.yaml (Aussen/Flur ohne Sensor)

Hat der Raum ein Climate-Entity (Heizung)?
  JA → Schritt 2b (Heizung)
  NEIN → weiter

Hat der Raum einen Feuchte-Sensor?
  JA → Schritt 2c (Lueftung)
  NEIN → weiter

Hat der Raum einen Cover (Rollladen)?
  JA → Schritt 2d (Cover)
  NEIN → weiter

Hat der Raum einen Power-Sensor (Smart Plug)?
  JA → Schritt 2e (Geraete)
  NEIN → weiter
```

## Schritt 2a: Licht-Muster waehlen

```
Braucht der Raum Manual Override (Taster, Szenen)?
  NEIN → Wie komplex?
    Einfach (nur AN/AUS): licht_l0_motion_light.yaml
    Mit Lux-Guard: licht_l0_motion_light_lux.yaml
    Mit Tag/Nacht-Szenen: licht_l1_scene_time_fsm.yaml
  JA → licht_l2_motion_light_fsm.yaml (5-State FSM)

Braucht der Raum Wecklicht?
  JA → licht_l0_wakeup_sunrise.yaml

Braucht der Raum Circadian Lighting?
  JA → anwesenheit_l0_circadian_light.yaml
```

## Schritt 2b: Heizung-Muster waehlen

```
Wie viele Raeume?
  1 Raum, einfach: heizung_l0_schedule_presence.yaml
  1 Raum, FSM mit States: heizung_l1_radiator_fsm.yaml
  Mehrere Raeume: heizung_l2_multizone_fsm.yaml

Hat der Raum einen Fenstersensor?
  JA → ZUSAETZLICH: heizung_l0_window_climate_off.yaml
  NEIN, aber Temperatursensor → heizung_l0_window_detect_temp.yaml

Ist es kalt draussen (< 10°C)?
  JA → ZUSAETZLICH: heizung_l0_window_frost_protect.yaml
```

## Schritt 2c: Lueftung-Muster waehlen

```
Welcher Raumtyp?
  Keller (Feuchtigkeitsproblem): lueftung_l0_basement_dewpoint.yaml
    + helper_template_absolute_humidity.yaml
    + helper_template_dewpoint.yaml
  Bad (Dusch-Erkennung): lueftung_l0_bathroom_humidity_fan.yaml
    + helper_derivative_sensor.yaml
  Raum mit Referenz-Sensor (Flur): lueftung_l0_humidity_diff_fan.yaml

Braucht der Raum Komfort-Monitoring?
  JA → klima_l1_comfort_fsm.yaml + helper_template_comfort_zone.yaml
```

## Schritt 2d: Cover-Muster waehlen

```
Braucht der Raum Sonnenschutz?
  NEIN → cover_l0_schedule_sun.yaml (einfach: morgens auf, abends zu)
  JA → cover_l1_shading_fsm.yaml (Azimut/Elevation)
       Erweitert: cover_l2_multi_condition_fsm.yaml (+ Temp + Fenster + Manual)

Ist es eine Markise?
  JA → ZUSAETZLICH: cover_l0_rain_wind_protect.yaml (PFLICHT!)

Ist es ein Garagentor?
  JA → cover_l0_garage_gate.yaml
```

## Schritt 2e: Geraete-Muster waehlen

```
Was fuer ein Geraet?
  Waschmaschine/Trockner/Spuelmaschine:
    Einfach (nur Fertig-Meldung): geraete_l0_appliance_finish.yaml
    Mit State-Tracking: geraete_l1_appliance_fsm.yaml
  Standby-Verbraucher (TV, PC): geraete_l0_standby_detect.yaml
  PV-steuerbar: geraete_l0_smart_start_pv.yaml
```

## Schritt 3: Uebergreifende Mustere

```
Braucht das Haus einen zentralen Modus?
  JA → anwesenheit_l1_house_mode_fsm.yaml (Home/Away/Sleep/Vacation/Guest)

Braucht das Haus ein Alarmsystem?
  JA → sicherheit_l1_alarm_fsm.yaml

Braucht das Haus PV-Ueberschuss-Steuerung?
  JA → energie_l0_pv_excess.yaml
  Erweitert: energie_l1_tarif_steuerung.yaml

Braucht das Haus Batterie-Monitoring?
  JA → batterie_l0_low_battery_scan.yaml

Braucht das Haus Offline-Erkennung?
  JA → batterie_l0_offline_detect.yaml

Hat das Haus IR-Klimaanlage?
  JA → klima_l1_ir_climate_tracker.yaml

Muellabfuhr-Kalender?
  JA → kalender_l0_muellabfuhr.yaml

Medikamenten-Erinnerung?
  JA → gesundheit_l0_medication_reminder.yaml
```

## Schritt 4: Helper immer pruefen

```
Braucht eine Automation Hysterese?
  JA → helper_hysteresis_binary.yaml

Braucht eine Automation Aenderungsrate?
  JA → helper_derivative_sensor.yaml

Braucht eine Automation Taupunkt?
  JA → helper_template_dewpoint.yaml + helper_template_absolute_humidity.yaml

Braucht eine Automation Komfortzonen?
  JA → helper_template_comfort_zone.yaml
```
