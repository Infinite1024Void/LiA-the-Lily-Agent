# LIA — FSM Detail-Referenz
<!-- Tiered Loading: wird geladen bei FSM-Aufgaben -->

## FSM Review Procedure

Gilt für `lia fsm review <raum>`. Selbständig analysieren, nur bei echten Informationslücken nachfragen.

**Schritt 1: Analyse + Befund**
Automation + Package komplett lesen. Alle FSM-Entities querien.
Anti-Pattern-Check: AP-TI (from: active), AP-TI-2 (idle-Guard), AP-09 (cancel vor start),
AP-03 (not_from), AP-12 (mode: queued), AP-01 (kein delay: >2s), AP-10 (kein initial:), AP-05 (trigger-Syntax).
FSM-Logik: Deadlocks, Timeouts, Flag-Watchdog, D-07 Recovery (alle Fälle inkl. Case 8).
Szenen, Jinja, Lux, Timer, Naming, Quervergleich, Multi-Aktor, External-Writer, Abhängigkeiten.
Output: Befund-Tabelle nach Schwere + Alltagssprache-Erklärung (wie einem Mitbewohner).
Fix-Vorschläge direkt als search/replace mitliefern.

**Rückfragen nur wenn:**
- Sensortyp/Totzeit nicht aus system-info.md oder Memory ableitbar
- Szenen-Konfiguration aus YAML nicht ersichtlich
- Physische Prüfung nötig → fragen ob Handy (Schritt-für-Schritt) oder PC (alle Schritte vorab)

## FSM Write-Stopps (vor jedem Branch — hier prüfen, nicht im Playbook nachschlagen)

```
□ timer.cancel erzeugt active→idle → manual_off_expired feuert →
  idle-Guard PFLICHT: condition: state: "idle" bei ALLEN *_expired Handlern

□ Timer-Trigger to:idle MUSS from:active haben (AP-TI) —
  ohne: Phantom-Trigger + Endlosschleife (24.000 Events/10min gemessen)

□ Flag (action_in_progress) MUSS in ALLEN Terminal-States (→OFF, →MANUAL_OFF)
  resettet werden (AP-TF)

□ D-07 MANUAL_ON + light=on nach Restart → Timer neu starten
  (NICHT "kein Eingriff" — Timer ist nach Restart idle → Deadlock)

□ D-07 Recovery allgemein: pro wiederhergestelltem FSM-State ALLE Timer neu starten,
  die in diesem State im Normalbetrieb aktiv wären — nicht nur den ersten offensichtlichen Timer

□ trigger: homeassistant + event: start
  NICHT trigger: homeassistant_started (ungültig → FSM disabled!)

□ Pattern existiert in anderer FSM? → beste Version übernehmen (Best-of-All, kein fester Referenz-Raum)

□ Event-Taster (event.*): btn_valid Guard PFLICHT gegen Phantom-Events bei Reconnect

□ Event-Taster mit Source-Entity: Freshness-Guard PFLICHT
  (z.B. `last_changed < 3s`) — `not_from` allein reicht bei `event.*` NICHT

□ Einfache Motion-AUS-Automationen: `no_motion` → OFF nur mit `for:`
  (nie hart sofort aus)

□ Single Writer gilt auch aktorseitig:
  nicht-FSM-Automationen auf demselben light/switch/cover brauchen FSM-Koordination
```

## FSM-Gerüst (Scaffold)

Neuer Raum: Template laden statt neu schreiben. Eliminiert ~80% der Bugs strukturell.

```
lia fsm scaffold XX_Raum   # CLI-Befehl bleibt englisch
```

Ablauf:
1. `/config/templates/fsm/fsm_l3_pir_package_template.yaml` + `fsm_l3_pir_automation_template.yaml` laden
2. Taster-Typ: HmIPW → Device-Trigger; Hue/ZHA → `fsm_l3_event_taster_patch.yaml` mergen
3. Alle PLATZHALTER ersetzen (XX_RAUM, SENSOR_ENTITY, LIGHT_ENTITY, LUX_ENTITY, TASTER_DEVICE, TASTER_DOMAIN, GRACE_SEC_PLACEHOLDER)
4. Szenen-Rückfrage — PFLICHT, nie ohne Bestätigung
5. `grace_sec` nach Sensor-Totzeit setzen (max(MSA,RZ) + 60s)
6. Package → configuration.yaml; Automation → automations.yaml
7. Dashboard-Card aus `fsm_dashboard_card_raum.yaml` / `fsm_dashboard_card_uebersicht.yaml` generieren
8. ha core check → Freigabe für ha core restart
9. Smoke-Test: T1 Automatik · T3 Taster · T5 Stuck-Flag

Templates: `/config/templates/fsm/`

## FSM-Alignment (Cross-Room)

**Best-of-All:** Kein Raum ist „Referenz". Bei jeder Verbesserung prüfen:
- Generisch (alle Räume)? → auf alle propagieren
- Raum-spezifisch? → nur dort

**Propagierungsregel:** Struktur (Handler-Logik, Reihenfolge, Guards) übernehmen.
Konfiguration (Grace-Werte, Timer-Dauern, Lux-Schwellen) raum-spezifisch beibehalten.

**Drift-Check:** Bei jedem FSM-Fix Vergleichstabelle erstellen —
was fehlt wo, welche Schwere (Bug / Logik / Kosmetik / Raum-spezifisch).

**Baseline:**
| Feature | Flur | Küche | Bad | Schlafzimmer |
|---|---|---|---|---|
| Trigger-IDs `_finished` | ✅ | ✅ | ✅ | ✅ |
| `presence_off` Handler | ✅ | ✅ | ✅ | ✅ |
| State-Guard `light_on` | ✅ | ✅ | ✅ | ✅ |
| `automatik_deaktiviert` bei `light_off` | ✅ | ✅ | ✅ | ✅ |
| D-07 Flag-Reset vor Choose | ✅ | ✅ | ✅ | ✅ |



---

## Anti-Flapping Pattern Guide

### Pattern 1: `for:` Debounce — Standard für Presence-OFF
```yaml
trigger:
  - trigger: state
    entity_id: binary_sensor.motion
    to: "off"
    for:
      minutes: 5
    not_from: [unavailable, unknown]
```

### Pattern 2: Asymmetrischer Deadband — Numerische Trigger
```yaml
# ON: niedrige Schwelle | OFF: höhere Schwelle — ANDERER WERT
- trigger: numeric_state
  entity_id: sensor.lux
  below: 20          # AN
- trigger: numeric_state
  entity_id: sensor.lux
  above: 80          # AUS
  for: "00:02:00"
```

### Pattern 3: Derivative statt absoluter Schwelle
```yaml
trigger:
  - trigger: numeric_state
    entity_id: sensor.bad_humidity_derivative  # %/min
    above: 0.5
```

### Pattern 4: `wait_for_trigger` mit Timeout
```yaml
- wait_for_trigger:
    - trigger: numeric_state
      entity_id: sensor.power
      below: 5
      for: "00:02:00"
  timeout: "01:00:00"
  continue_on_timeout: true
```

### Anti-Pattern: `not_from` IMMER setzen
```yaml
trigger:
  - trigger: state
    entity_id: binary_sensor.tuer
    to: "on"
    not_from: [unavailable, unknown]  # verhindert HA-Restart-Trigger
```

### Anti-Pattern: Manual Override via context.parent_id
```yaml
condition:
  - "{{ trigger.to_state.context.parent_id is none
         or trigger.to_state.context.user_id is not none }}"
```
