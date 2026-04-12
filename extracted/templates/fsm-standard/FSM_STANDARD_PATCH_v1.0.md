# FSM Engineering Standard — Patch v1.0

> Erweiterung zu v0.9.2. Basierend auf: CG-Review von 49 Musteren,
> Dekompilierung von 3 Top-Blueprints (20.075 Zeilen YAML),
> Analyse von 950+ Community Blueprints, 73 versteckten Schaetzen.

---

## 1. VERSCHAERFUNGEN BESTEHENDER REGELN

### AP-03 Verschaerfung: not_from PFLICHT an JEDEM State-Trigger

**Bisherige Regel:** "Fehlt not_from: [unavailable, unknown]? → Severity: HOCH bei RF/WLAN."

**Verschaerfung:** not_from ist PFLICHT an JEDEM state-Trigger, nicht nur bei RF/WLAN.

**Begruendung:** CG-Review fand AP-03 Verstoesse in 8+ Musteren — auch bei
rein lokalen Entities wie `switch.*` und `timer.*`. Bei HA-Restart gehen ALLE
Entities kurz auf `unavailable` → JEDER State-Trigger ohne not_from feuert falsch.

**Neue Regel:**
```yaml
# PFLICHT an jedem state-Trigger (keine Ausnahme):
triggers:
  - trigger: state
    entity_id: binary_sensor.beispiel
    not_from:
      - unavailable
      - unknown

# EINZIGE Ausnahme: Trigger der explizit auf unavailable reagieren SOLL:
  - trigger: state
    entity_id: sensor.beispiel
    to: unavailable
    id: sensor_offline
```

### AP-09 Verschaerfung: timer.cancel VOR JEDEM timer.start

**Bisherige Regel:** "Fehlt timer.cancel vor timer.start? → Severity: HOCH."

**Verschaerfung:** timer.cancel ist PFLICHT direkt vor JEDEM timer.start Aufruf.
Keine implizite Annahme dass der Timer "wahrscheinlich" idle ist.

**Begruendung:** CG fand 4 Stellen wo timer.start ohne cancel aufgerufen wurde.
Bei queued mode koennen zwei Events den gleichen Timer starten → undefiniertes Verhalten.

**Neue Regel:**
```yaml
# IMMER als Paar:
- action: timer.cancel
  target:
    entity_id: timer.beispiel
- action: timer.start
  target:
    entity_id: timer.beispiel
  data:
    duration: "00:05:00"

# KEIN timer.start ohne vorheriges timer.cancel im selben Branch.
# Auch wenn der Timer "sicher idle" ist — defensive Programmierung.
```

### AP-10 Erweiterung: Gilt auch fuer input_number und input_datetime

**Bisherige Regel:** "initial: bei input_select → blockiert State-Restore. KRITISCH."

**Erweiterung:** initial: ist bei ALLEN input_*-Helpers verboten wenn der Wert
zur Laufzeit geaendert wird und nach Restart erhalten bleiben soll.

**Begruendung:** CG fand 5 Stellen wo input_number mit initial: definiert war.
Nach HA-Restart wird der konfigurierte Wert (z.B. Komfort-Temperatur 21°C)
auf den initial-Wert zurueckgesetzt — Nutzer-Einstellungen gehen verloren.

**Neue Regel:**
```yaml
# FALSCH:
input_number:
  lia_temp_comfort:
    initial: 21  # ← VERBOTEN: ueberschreibt User-Wert nach Restart

# RICHTIG:
input_number:
  lia_temp_comfort:
    min: 15
    max: 28
    step: 0.5
    # Kein initial: — HA stellt letzten Wert aus .storage wieder her
```

### AP-01 Klarstellung: Delay-Grenze

**Bisherige Regel:** "delay: + mode: restart → Race Condition. KRITISCH fuer FSM."
**Ausnahme:** "delay: ≤ 2s fuer Hardware-Throttling ist zulaessig."

**Klarstellung fuer Mustere:**
- delay ≤ 5s: Erlaubt (Debouncing, Hardware-Sequenzierung)
- delay 5-60s: Erlaubt in L0-Automationen wenn mode: restart NICHT gesetzt
- delay > 60s: VERBOTEN — Timer verwenden
- delay in repeat-Loops: Berechnung der GESAMT-Dauer (steps * delay_per_step)
  muss < 60s sein oder Timer-basiert implementiert werden

**Begruendung:** CG fand delay-Bloecke bis 15 Minuten in Vacation-Replay
und mehrstufige Delays in Wake-up-Light die zusammen > 60s ergeben.

---

## 2. NEUE ANTI-PATTERNS (AP-17 bis AP-26)

### AP-17: Hardcodierte Schwellwerte (MITTEL)

```
Problem: Power-Thresholds, Temperatur-Grenzwerte, Lux-Schwellen direkt im YAML
         statt als input_number → nicht ohne YAML-Edit anpassbar.
Severity: MITTEL
Ausnahme: Frostschutz-Temperatur (5°C) und Sicherheitsschwellen duerfen hardcoded sein.
Fix: input_number mit sinnvollen min/max/step Werten.
Erkennung: Numerische Werte in conditions/actions die keine Konstanten sind.
```

### AP-18: Fehlende Hysterese (HOCH)

```
Problem: Schalten bei exaktem Schwellwert ohne Deadband → Flatter-Effekt.
         Besonders kritisch bei: Relais, Cover-Motoren, Heizungsventile.
Severity: HOCH
Beispiel: Luefter AN bei 70% RH, AUS bei 70% RH → staendiges Schalten.
Fix: Asymmetrische Schwellen (AN bei 70%, AUS bei 60%) oder
     template binary_sensor mit Hysterese-Logik.
Erkennung: Gleicher Schwellwert fuer on- und off-Trigger auf gleicher Entity.
```

### AP-19: Sonnenstand ohne Elevation-Guard (MITTEL)

```
Problem: Cover/Licht-Automation triggert bei Sonnenaufgang statt Sonnenuntergang
         (oder umgekehrt) weil Elevation-Schwelle 2x/Tag durchschritten wird.
Severity: MITTEL
Fix: Sunrise-Guard-Condition:
     condition: sun / after: sunrise / after_offset: "01:00:00"
     ODER: Kombination mit Zeitguard (after: "17:00:00").
Erkennung: numeric_state Trigger auf sun.sun elevation OHNE Zeitbedingung.
```

### AP-20: Template-Sensor als FSM-Ersatz (HOCH)

```
Problem: Komplexe Jinja2-Logik in template: sensor als Pseudo-State-Machine.
         Kein Zustandsspeicher zwischen Evaluierungen, kein cancel, kein Recovery.
Severity: HOCH
Beispiel: Template-Sensor der "heating"/"cooling"/"idle" ausgibt basierend auf
          5+ Bedingungen → nach Restart inkonsistent, nicht extern steuerbar.
Fix: input_select als State-Variable + Automation mit choose-Bloecken.
Erkennung: template sensor mit > 3 elif/else Zweigen die verschiedene "Modi" abbilden.
```

### AP-21: Polling statt Event (HOCH)

```
Problem: time_pattern als Hauptmechanismus statt State-Trigger.
         Latenz (bis zu 1 Minute), unnoetige CPU-Last, verpasste Events.
Severity: HOCH
Ausnahme: Heartbeat-Polling (alle 5-10 Min) als ERGAENZUNG zu Event-Triggern
          ist zulaessig (z.B. Dynamic Lighting, Keep-Alive).
Fix: State-Trigger auf die relevante Entity statt Polling.
Erkennung: time_pattern als einziger Trigger einer Automation.
```

### AP-22: Fehlende Prioritaetskette (MITTEL)

```
Problem: Cover/Heizung ohne explizite Vorrang-Regeln bei gleichzeitigen Events.
         Wind + Beschattung + Zeitsteuerung gleichzeitig → undeterministisch.
Severity: MITTEL
Fix: Explizite Prioritaetskette als choose-Reihenfolge:
     WIND > FROST > SHADING > SCHEDULE (fuer Cover)
     WINDOW > FROST > BOOST > COMFORT/ECO > AWAY (fuer Heizung)
Erkennung: Mehrere state-Trigger ohne priorisierte choose-Bloecke.
```

### AP-23: Zirkulaere Trigger (KRITISCH)

```
Problem: Automation A triggert Entity X, Entity X triggert Automation B,
         Automation B triggert Entity Y die Automation A triggert → Endlosschleife.
Severity: KRITISCH
Beispiel: Licht-Sync ohne Context-ID-Check (Loop-Prevention).
Fix: context.parent_id Check ODER input_boolean als Action-in-Progress Flag
     ODER mode: single mit max_exceeded: silent.
Erkennung: Zwei Automationen die gegenseitig auf ihre Ziel-Entities triggern.
```

### AP-24: Fehlende Kalibrierung bei Power-Monitoring (MITTEL)

```
Problem: Appliance-FSM mit Standard-Schwellwerten die nicht zum Geraet passen.
         Waschmaschine (10W Start) vs. Backofen (500W Start) → Fehl-Transitionen.
Severity: MITTEL
Fix: Schwellwerte als input_number ODER Geraeteliste mit individuellen Werten.
Erkennung: Feste Watt-Schwellen in Appliance-Automationen.
```

### AP-25: Globale statt Instanz-Variablen (MITTEL)

```
Problem: Mehrere Raeume/Geraete teilen sich input_boolean/input_number.
         Raum A schaltet Override → Raum B wird auch beeinflusst.
Severity: MITTEL
Fix: Helpers immer mit Raum-/Geraete-Prefix (lia_XX_RAUM_*).
Erkennung: input_* Entities ohne Raum/Geraete-Qualifier im Namen.
```

### AP-26: Float-Vergleich ohne Toleranz (MITTEL)

```
Problem: {{ temperature == 21.5 }} statt Bereichspruefung.
         Sensor-Rundung, Netzwerk-Jitter → exakter Match schlaegt fehl.
Severity: MITTEL
Fix: Bereichsvergleich: {{ temperature | float > 21.3 and temperature | float < 21.7 }}
     ODER: numeric_state Trigger (hat eingebaute Toleranz).
Erkennung: == Vergleich auf float-Werte in Templates.
```

---

## 3. NEUE PLATTFORMGRENZEN

### D-08: input_number initial: ueberschreibt User-Wert

```
input_number mit initial: setzt den Wert bei JEDEM HA-Restart
auf den initial-Wert zurueck — auch wenn der Nutzer ihn in der UI geaendert hat.
Fix: initial: entfernen. HA stellt den letzten Wert aus .storage wieder her.
```

### D-09: Duplicate YAML Keys in Mappings

```
Zwei gleiche Keys in einem YAML-Mapping (z.B. zwei "actions:" oder zwei "image:"):
Der Parser nimmt den LETZTEN Wert. Das Verhalten ist parser-abhaengig und
kann zwischen HA-Versionen variieren.
Fix: Jeden Key nur einmal verwenden. Plattform-spezifische Daten (iOS vs Android)
in ein gemeinsames data:-Mapping zusammenfuehren.
```

### D-10: wait_for_trigger ueberlebt HA-Restart NICHT

```
Eine laufende wait_for_trigger wird bei HA-Restart abgebrochen.
Der Trigger-Zustand geht verloren ohne Notification.
Fix: Timer-basierte Patterns (timer.start + state-Trigger auf timer) statt
     wait_for_trigger fuer lange Wartezeiten (> 5 Minuten).
Ausnahme: wait_for_trigger ≤ 60s ist akzeptabel (z.B. Notification-Button-Response).
```

---

## 4. VERSCHAERFTE GERUESST-REGELN

### Restore-Logik Pflicht

**Regel:** Kein hardcodierter Restore-Wert. Wenn eine Automation einen Zustand aendert
und spaeter wiederherstellen muss, MUSS der vorherige Wert gespeichert werden.

```yaml
# FALSCH:
- action: climate.set_temperature
  data:
    temperature: 21  # ← Woher kommt 21? Was wenn Nutzer 23 eingestellt hatte?

# RICHTIG:
# Vorher speichern:
- action: input_text.set_value
  target:
    entity_id: input_text.lia_saved_temp
  data:
    value: "{{ state_attr('climate.bad', 'temperature') }}"

# Spaeter wiederherstellen:
- action: climate.set_temperature
  data:
    temperature: "{{ states('input_text.lia_saved_temp') | float(21) }}"
```

### Restart-Safety Pflicht ab L1

**Regel:** Jedes L1+ Muster MUSS einen homeassistant_started Trigger haben.
Timer muessen `restore: true` haben.

```yaml
# PFLICHT ab L1:
triggers:
  - trigger: event
    event_type: homeassistant_started
    id: ha_restart
```

---

## 5. VALIDIERUNGS-CHECKLISTE (fuer CG-Review)

Jedes Muster MUSS alle Punkte bestehen:

```
[ ] Kein initial: bei input_select/input_number/input_datetime
[ ] not_from: [unavailable, unknown] an JEDEM state-Trigger
[ ] timer.cancel vor JEDEM timer.start
[ ] Kein delay > 60s (Timer stattdessen)
[ ] Kein hardcodierter Restore-Wert
[ ] homeassistant_started Trigger ab L1
[ ] timer restore: true bei allen Timern
[ ] mode: queued mit explizitem max: bei FSMs
[ ] Kein duplicate YAML Key
[ ] Prioritaetskette dokumentiert bei Multi-Trigger-Automationen
[ ] Keine zirkulaeren Trigger ohne Loop-Prevention
[ ] Hysterese bei Schwellwert-Automationen
```
