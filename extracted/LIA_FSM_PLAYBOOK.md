# LIA FSM Playbook
<!-- Stufe A+B im Tiered Loading | lily-agent | LLM-optimiert -->
<!-- v2.5 — AP-15 phantom timer, Lux-Gate fallback, MANUAL_ON timeout, timer naming -->
<!-- Laden bei: lia fsm / lia fsm review / scaffold (FSM-Gerüst) / migrate -->
<!-- Normative Quelle: FSM-Engineering-Standard-HA-OS-LLM-KB.md v0.9.2 -->
<!-- Bei Widerspruch: KB > dieses Dokument -->

## Zweck

Operativer Leitfaden für FSM-Implementierung, Review, Migration und Debugging in Home Assistant.
Dieses Dokument ist LIAs primäres Werkzeug bei FSM-Aufgaben.

Ergänzende Referenz:
- Stufe C: `FSM-Engineering-Standard-HA-OS-LLM-KB.md` (L3+/Recovery/KB-Nummern)

---

## 0. QUICKREF (Stufe A — immer zuerst lesen)

### FIL-Level-Entscheidungsmatrix

| Level | Merkmal | Typischer Einsatz | Status |
|-------|---------|-------------------|--------|
| L0 | Trigger → Aktion, kein Zustandsspeicher | Zeitschaltuhren, Benachrichtigungen | ✅ Produktiv |
| L1 | `condition:` / `from:` / `to:` vorhanden | Einfache Guards | ✅ Produktiv |
| L2 | `input_select` + `timer.*` + `mode: queued` + `MANUAL_ON/OFF` | Präsenzlicht produktiv | ✅ Produktiv |
| L3 | L2 + `not_from:` + HA-Startup-Recovery + 10-Fall-Reconciliation | Wohnbereich, stabil | ✅ Produktiv |
| L4 | L3 + 3-Schichten-Trennung + Event-Bus | Komplexe Szenen/FDIR | ⚠️ Experimentell |

**Grundregel:** Kein Level ohne Use-Case-Bewertung. Kein künstliches Hochstufen.

### Anti-Pattern-Shortlist (Top 8)

| Code | Kurzregel | Schwere |
|------|-----------|---------|
| AP-01 | `delay: >2s` + `mode: restart` → Race Condition | KRITISCH |
| AP-03 | Fehlendes `not_from:` → Trigger bei falschem Kontext | HOCH |
| AP-05 | `trigger: homeassistant_started` ungültig → `trigger: homeassistant` + `event: start` | KRITISCH |
| AP-09 | `timer` ohne `timer.cancel` → Timer-Leak | KRITISCH |
| AP-10 | `initial:` in `input_select` → blockiert Neustart-Restore | KRITISCH |
| AP-14 | AN/AUS auf getrennte Automationen verteilt | KRITISCH |
| AP-SR | Single Writer Rule verletzt | HOCH |
| AP-NF | `not_from:` fehlt bei Startup-Reconciliation | HOCH |

### Automation Mode Entscheidung

| Mode | Wann | Beispiel |
|------|------|----------|
| `single` | Einmalige Aktion | Licht an bei Sonnenuntergang |
| `restart` | Timer + Retrigger → Reset | Motion-Light AUS, neue Bewegung → Reset |
| `queued` | Kette, nichts überspringen | Waschmaschine → TTS → Push |
| `parallel` | Unabhängig pro Trigger | Klingel → Licht + Kamera + Push |

**Faustregel:** Timer + Retrigger → `restart`. Kette → `queued`. FSM → `queued` + `max: 10`. Sonst → `single`.

### entity_id vor device_id (AP-10)

`device_id` ändert sich bei HW-Tausch → Automation bricht still.
Immer `entity_id`. Ausnahmen: ZHA (device_ieee), HmIP Device-Trigger (installationsstabil).

### Consumer-Check vor Rename/Löschen

```
1. lia refcheck <alte_entity>                    — oder manuell:
   grep -r "alte_entity" /config/automations.yaml /config/packages/ /config/scripts.yaml
2. grep -r "alte_entity" /config/scenes.yaml /config/configuration.yaml
3. Alle Treffer aktualisieren BEVOR Rename
4. ha core check
```

### L2-Pflichtstruktur

```
□ input_select.fsm_XX_RAUM_motion_state
□ timer.fsm_XX_RAUM_active_grace
□ mode: queued (alle Kern-Automationen)
□ timer.cancel bei OFF/MANUAL_OFF
□ Zustände: OFF | ACTIVE | COOLDOWN | MANUAL_ON | MANUAL_OFF
□ KEIN initial: in input_select (AP-10)
□ KEIN delay: >2s ohne timer.* (AP-01)
```

### L3-Zusatz-Pflicht

```
□ not_from: bei Zustandsübergängen (AP-03)
□ Startup-Trigger (trigger: homeassistant + event: start)
□ 10-Fall-Reconciliation (5 FSM-Zustände × 2 Hardware-Zustände)
□ input_number für sensor_dead_time
```

### Standard-Sollbild BW/PM + Lux + Licht + Taster

```
OFF → [Präsenz + Lux<Schwelle] → ACTIVE
ACTIVE → [kein Trigger + Timer] → COOLDOWN
COOLDOWN → [Präsenz] → ACTIVE
COOLDOWN → [Timer abgelaufen] → OFF
* → [Taster AUS] → MANUAL_OFF   (BW/PM deaktiviert temporär)
* → [Taster EIN] → MANUAL_ON    (Sensor-Automatik deaktiviert temporär)
MANUAL_OFF/ON → [Timeout] → OFF
```

### Quick-Command-Map

```bash
lia fsm scan <datei.yaml>          # Anti-Pattern-Check
lia fsm classify <datei.yaml>      # FIL-Level bestimmen
lia fsm validate <datei.yaml>      # Formale Validierung
lia fsm review <datei.yaml>        # Vollständiges Review
lia fsm scaffold --level L3 --room 01_Flur  # FSM-Gerüst aus Template generieren
lia fsm smoke-test --room 01_Flur  # Live-Test (schreibt echte States!)
lia fsm list                       # Alle aktiven FSMs
lia fsm status                     # FSM-Schnellblick (State + Timer + Seit)
lia fsm gather 01_Flur             # Alles für ein Review in 1 Call
lia fsm audit --all                # Portfolio-Audit (Area→Cluster→Automation)
lia fsm area-model --area 01_Flur  # Live-Inventar aus HA-API
lia fsm kb status                  # KB-Version + SHA256
lia fsm kb check                   # Remote-Version prüfen
lia fsm kb import                  # KB-Update nach Prüfung (nur SSH!)
```

---

## 1. ARBEITSABLAUF

Jede FSM-Aufgabe durchläuft diese Reihenfolge — keine Schritte überspringen:

```
1. ANALYSE       Raum, Hardware, Sensorik, bestehende Automationen erfassen
2. MESSEN        Totzeit, tote Ecken, Lux-Schwelle — live mit Nutzer (oder Remote-Annahme)
3. LEVEL         FIL-Entscheidung: L0–L4 (Abschnitt 2 + 3)
4. DESIGN        Zustandsmodell, Übergänge, Timer — mit gemessenen Werten
5. IMPLEMENT     Package (Helpers) + Automation (automations.yaml)
6. VALIDATE      lia fsm validate + ha core check + Smoke-Test
7. DOCUMENT      system-info.md Inventar + Konformitätsdeklaration
```

### Schritt 2: MESSEN — Pflicht vor Design

Totzeit ist ein **Designparameter**, kein Testschritt. Ohne Totzeit kann Grace nicht berechnet werden.

**Vor Ort:** Totzeit messen BEVOR die FSM designt wird. Testprotokolle: Sektion 21.

**Remote (Nutzer nicht vor Ort):** Hardware-Wissen als Annahme nutzen, explizit markieren:

```
Grace: 90s (Annahme: SML003 ~30s Totzeit + 60s, NICHT GEMESSEN)
→ system-info.md: "⚠️ Totzeit geschätzt aus Datenblatt, Messung ausstehend"
```

Sobald Nutzer vor Ort → nachmessen und Werte korrigieren. Annahme-Markierung bleibt bis gemessen.

### Grundregeln

- Kein Level ohne Use-Case-Bewertung. Kein künstliches Hochstufen.
- Bestehende FSM-Patterns in einem Raum ≠ Grund für FSM in anderen Räumen.
- **Bestehende FSMs im Haus scannen:** Patterns, Features, Konsistenz prüfen (Sektion 23).
- **Gerüst-First:** Neuer Raum → `lia fsm scaffold XX_Raum` → Template laden (Sektion 20.1). Template hat alle Guards bereits eingebaut.
- **Best-of-All:** Wenn FSMs im Haus existieren → beste Version jedes Features übernehmen, kein fester Referenz-Raum. Struktur propagieren, Konfiguration (Grace, Lux, Timer) raum-spezifisch beibehalten (Sektion 20).
- **Taster-Konvention haus-weit einhalten:** T1=Toggle, T2/T3=Dim, T4=Konzentrieren (Sektion 25).
- **Szenen-Zuordnung ist IMMER eine Rückfrage** — nie ohne Bestätigung (Sektion 27).
- **Sinnvolle Defaults vorschlagen:** "Cooldown 180s. Passt das?" — keine 6 Optionen (Sektion 31).
- **Löschen = Abhängigkeits-Check Pflicht** — grep zuerst, dann löschen (Sektion 29).

---

## 2. ENTSCHEIDUNGSBAUM: BRAUCHT ES FSM?

```
Braucht der Use Case einen Zustandsspeicher?
├── Nein → L0 (Trigger → Action)
└── Ja → Braucht es Override (Taster/manuell)?
    ├── Nein → L1 (condition/from/to Guards)
    └── Ja → Braucht es Neustart-Recovery?
        ├── Nein → L2 (input_select + timer.*)
        └── Ja → L3 (+ Reconciliation + not_from:)
            └── Braucht es Supervisory / Szenen-Profile?
                └── Ja → L4/L5
```

### L0-Freistellungen (explizit kein FSM nötig)

- Taster → einzelne Aktion (kein Zustand involviert)
- Zeitschaltuhr ohne Override
- Einmalige Benachrichtigungen
- EV Laden / Vorheizen (Kalender + Condition)
- `for:` ≤ 60s als reines Debouncing (kein Timeout-Management)

---

## 3. FIL-LEVEL ÜBERSICHT

| Level | Pflicht-Merkmale | Typischer Einsatz | Status |
|-------|------------------|-------------------|--------|
| L0 | Trigger → Aktion, kein Zustandsspeicher | Zeitschaltuhren, Benachrichtigungen | ✅ Produktiv validiert |
| L1 | `condition:` / `from:` / `to:` vorhanden | Einfache Guards, Taster-Sequenzen | ✅ Produktiv validiert |
| L2 | `input_select` + `timer.*` + `mode: queued` + `MANUAL_ON/OFF` | Präsenzlicht produktiv | ✅ Produktiv validiert |
| L3 | L2 + `not_from:` + `homeassistant` event: start + 10-Fall-Reconciliation | Wohnbereich, stabil | ✅ Produktiv validiert |
| L4 | L3 + 3-Schichten-Trennung + Event-Bus | Komplexe Szenen / FDIR | ⚠️ Experimentell — nicht produktiv validiert |
| L5 | L4 + Harel (Hierarchie/Orthogonalität/History) | Parallele unabhängige Dimensionen | ⚠️ Experimentell — nicht produktiv validiert |

### L2-Pflichtstruktur (Checkliste)

```
□ input_select.fsm_XX_RAUM_motion_state
□ timer.XX_RAUM_active_grace
□ mode: queued (alle Kern-Automationen)
□ max: 10 explizit
□ timer.cancel vor jedem timer.start
□ Zustände: OFF | ACTIVE | COOLDOWN | MANUAL_ON | MANUAL_OFF
□ KEIN initial: in input_select (AP-10)
□ KEIN delay: >2s ohne timer.* (AP-01)
□ MANUAL_ON MUSS Timeout-Timer haben (timer.fsm_XX_RAUM_manual_off). Ohne → Licht brennt ewig.
```

### L3-Zusatz-Pflicht (über L2 hinaus)

```
□ not_from: [unavailable, unknown] bei allen State-Triggern (AP-03)
□ from: active bei allen Timer-Triggern (to: idle) (AP-TI)
□ trigger: homeassistant + event: start (AP-05) — NICHT homeassistant_started!
□ 10-Fall-Reconciliation (5 FSM-Zustände × 2 Hardware-Zustände)
□ MANUAL_ON + light=on nach Restart → Timer neu starten (AP-D07-MO)
□ D-07 allgemein: pro FSM-State ALLE im Normalbetrieb aktiven Timer wiederherstellen
□ idle-Guard an ALLEN *_expired Handlern (AP-TI-2)
□ Event-Taster: btn_valid + Freshness-Guard (z.B. Source-Entity `last_changed < 3s`)
□ input_number für sensor_dead_time
□ Grace = sensor_dead_time + 60s (KB D.6)
□ time_pattern /5 als Watchdog (homeassistant event:start feuert nicht bei Reload — D-05)
□ Single Writer auch aktorseitig prüfen: Fremd-Automationen auf gleichem Aktor integrieren
□ Einfache `no_motion` → OFF Automationen nur mit `for:`
```

### 3.1 choose/trigger.id — FSM-Implementierungskern (L2+)

Jede L2+ FSM nutzt ein einziges `choose:`-Block mit `trigger.id` als Dispatcher:

```yaml
# Referenz-Pattern — eine Automation, alle Übergänge
- id: "fsm_XX_RAUM_motion"
  alias: "XX Raum Motion FSM"
  mode: queued
  max: 10
  triggers:
    - trigger: state
      entity_id: binary_sensor.XX_RAUM_bewegung
      to: "on"
      not_from: [unavailable, unknown]
      id: motion_on

    - trigger: state
      entity_id: binary_sensor.XX_RAUM_bewegung
      to: "off"
      not_from: [unavailable, unknown]
      id: motion_off

    - trigger: state
      entity_id: timer.XX_RAUM_active_grace
      to: idle
      from: active       # PFLICHT — verhindert Phantom-Trigger (AP-TI)
      id: grace_expired

    - trigger: state
      entity_id: timer.XX_RAUM_cooldown
      to: idle
      from: active       # PFLICHT — verhindert Phantom-Trigger (AP-TI)
      id: cooldown_expired

    - trigger: state
      entity_id: light.XX_RAUM_decke
      to: "on"
      not_from: [unavailable, unknown]
      id: light_on

    - trigger: state
      entity_id: light.XX_RAUM_decke
      to: "off"
      not_from: [unavailable, unknown]
      id: light_off

    # L3: Startup Recovery via Timer (kein delay:)
    # RICHTIG: trigger: homeassistant + event: start
    # FALSCH:  trigger: homeassistant_started  (ungültig → FSM disabled!)
    - trigger: homeassistant
      event: start
      id: ha_started

    - trigger: state
      entity_id: timer.XX_RAUM_startup_wait
      to: idle
      from: active
      id: startup_wait_finished
```

**Hinweis:** L3 Reconciliation (ha_started → timer.start, startup_wait_finished → choose) — vollständige 10-Fall-Matrix in Sektion 19.

**CRITICAL — Case 8 (MANUAL_ON + light=on nach Restart):**
Kommentar "Timer läuft bereits" ist FALSCH nach Restart — Timer ist idle → Deadlock (Licht ewig an).
Fix:
```yaml
# Case 8: Licht=on, FSM=MANUAL_ON → Timer neu starten (Deadlock-Fix)
- conditions:
    - condition: template
      value_template: "{{ light_state == 'on' and fsm_state == 'MANUAL_ON' }}"
  sequence:
    - action: timer.cancel
      target:
        entity_id: timer.XX_RAUM_manual_off
    - action: timer.start
      target:
        entity_id: timer.XX_RAUM_manual_off
      data:
        duration: "{{ manual_off_sec }}"
```

**CRITICAL — Recovery ist ein Zustandsmodell, kein Einzel-Fix:**
Für JEDEN wiederhergestellten FSM-State prüfen: Welche Timer wären in diesem State im Normalbetrieb aktiv?
Nach Restart müssen ALLE diese Timer neu gestartet werden. Nicht nur der „offensichtlichste" Timer.
Beispiel: Seitenkanal + Hauptaktor oder MANUAL_ON + paralleler Watchdog.

**HOCH — Event-Taster brauchen Freshness-Guard:**
`event.*` kennt kein `not_from: [unavailable, unknown]` wie ein `state`-Trigger.
Wenn eine Source-Entity zum Event existiert, zusätzlich auf Frische prüfen — sonst Phantom-Events nach Reconnect möglich.

```yaml
variables:
  button_entity: event.XX_RAUM_taste_1

conditions:
  - condition: template
    value_template: >-
      {% set age = (now() - states[button_entity].last_changed).total_seconds() %}
      {{ age >= 0 and age < 3 }}
```

Wenn keine stabile Source-Entity existiert: nur Template-Patch/Pattern aus bestehender funktionierender FSM übernehmen,
nicht improvisieren.

---

## 4. ANTI-PATTERN CHECKLISTE

### Schicht 1: Architektonische Fehler

```
AP-01 [KRITISCH]  delay: > 2s + mode: restart → Race Condition
                  Fix: timer.* + mode: queued
                  AUSNAHME: delay: ≤ 2s für Hardware-Throttling erlaubt
                  (CCU3-Bus 300-800ms, Zigbee-Sequenzen). Kein Anti-Pattern.

AP-02 [HOCH]      input_boolean als fachlicher Override-Zustand
                  Fix: input_select mit MANUAL_ON/MANUAL_OFF
                  ERLAUBT: input_boolean als technisches Transient-Flag
                  (fsm_action_in_progress) — ersetzt keinen FSM-Zustand.

AP-09 [KRITISCH]  timer.start ohne vorheriges timer.cancel
                  Fix: cancel ist Pflicht-Invariante vor jedem start
                  Mehrere parallele Timer → undefiniertes Flattern

AP-10 [KRITISCH]  initial: bei input_select gesetzt
                  Fix: entfernen — blockiert State-Restore aus .storage/
                  input_number ist davon nicht betroffen.

AP-13 [HOCH]      Zusammengehörige Übergänge auf mehrere Automations
                  verteilt ("Split AN/AUS"-Pattern)
                  Fix: in eine Automation konsolidieren (Voraussetzung für L2)

AP-14 [HOCH]      continue_on_error: true bei Zustandswechseln
                  Fix: entfernen aus input_select.select_option Aufrufen
                  ERLAUBT: in Schicht-3-Aktionen (LED-Feedback, Telegram)

AP-15 [HOCH]      Implizite FSM durch Boolean-Cluster
                  Fix: input_select mit explizitem Zustandsset

AP-SR [HOCH]      Single Writer Rule verletzt
                  Mehrere Automationen schreiben denselben input_select
                  Fix: eine Automation als einziger FSM-Writer
                  AUCH PRÜFEN: Mehrere Automationen steuern denselben Aktor
                  (light/switch/cover) → Integration Pflicht (Sektion 22)
                  Eine „harmlose" Komfort-/Nacht-/Blink-Automation zählt mit,
                  sobald sie denselben Aktor schreibt.
                  Nicht-FSM-Automationen (Humidity, Nachtabsenkung etc.)
                  auf gleichem Aktor → MÜSSEN FSM-State-Condition haben:
                  condition: state + state: [OFF, MANUAL_OFF]
                  Ohne Guard → stille Konflikte im Betrieb.

AP-RC [KRITISCH]  Recovery startet nur Teilmenge der nötigen Timer neu
                  Fix: pro wiederhergestelltem FSM-State alle im Normalbetrieb
                  aktiven Timer neu starten; Recovery nicht als Einzel-Sonderfall denken

AP-EW [HOCH]      External Writer ohne FSM-Koordination
                  Automation X schreibt auf Aktor den FSM Y überwacht →
                  FSM interpretiert light_on/off als manuellen Eingriff →
                  MANUAL_ON/OFF + Timer (kann gewollt sein, muss dokumentiert sein).
                  Wenn NICHT gewollt (z.B. Klingel-Blink, Willkommen-Automation):
                  Fix A: automation.turn_off FSM → Aktion → automation.turn_on
                  Fix B: action_in_progress Flag setzen (NUR bei ≤3 Events)
                  NICHT Fix B bei Schleifen: 25x blinken = 50 Events →
                  Flag nach Event 1 consumed → Queue-Overflow → Fix B versagt.
                  Praxisfall: Klingel-Blink Fix B versagt → Fix A korrekt.
```

### Schicht 2: HA Platform Traps

```
AP-03 [HOCH]      not_from: [unavailable, unknown] fehlt an state-Triggern
                  Fix: immer setzen — verhindert Reconnect-Fehlauslösung

AP-04 [MITTEL]    service:/platform: statt action:/trigger:
                  Fix: aktuelle Syntax verwenden

AP-05 [KRITISCH]  trigger: homeassistant_started (ungültige Syntax)
                  Fix: trigger: homeassistant + event: start
                  ODER: trigger: event + event_type: homeassistant_started
                  Beides valide. NICHT: trigger: homeassistant_started
                  Praxisfall: Bad-FSM war wegen AP-05 komplett deaktiviert.

AP-06 [MITTEL]    Retry-Logik im FSM-Kern (Schicht 2)
                  Fix: in Schicht 3 auslagern

AP-07 [KRITISCH]  Blueprint !input direkt in event_data
                  Fix: state-Trigger auf Timer-Entity (K-10)

AP-08 [MITTEL]    !input direkt in Jinja2-Templates
                  Fix: variables: als Zwischenschicht (K-11)

AP-11 [MITTEL]    Safe State (OFF) nicht als erster options:-Wert
                  Fix: OFF als ersten Wert setzen

AP-12 [MITTEL]    mode: queued ohne explizites max:
                  Fix: max: 10 ergänzen

AP-BTN [HOCH]     `event.*` ohne Freshness-Guard
                  `not_from` schützt nur `state`-Trigger, nicht `event.*`
                  Fix: bei vorhandener Source-Entity zusätzlich Frische prüfen
                  (z.B. `last_changed < 3s`)

AP-MO [HOCH]      `no_motion` → OFF ohne `for:` / Grace-Phase
                  Fix: nie direkt aus Ereignis „keine Bewegung" ausschalten
                  Mindest-Puffer per `for:` oder FSM-Grace verwenden

AP-NF [HOCH]      not_from: fehlt bei homeassistant-Reconciliation
                  Fix: not_from: an allen State-Triggern
```

### Schicht 3: Timer-spezifisch

```
AP-TI [KRITISCH]  Timer-Trigger (to: idle) ohne from: active
                  Fix: JEDER Timer-Trigger MUSS from: active haben
                  Begründung: timer.cancel erzeugt active→idle Transition.
                  Ohne from: active feuert der Trigger auch bei cancel →
                  Phantom-Trigger → Endlosschleife (24.000 Events/10min gemessen).
                  Gilt für: grace_expired, cd_expired, manual_off_expired,
                  ap_timer_expired, startup_wait_finished — ALLE.

AP-TI-2 [KRITISCH] *_expired Handler ohne idle-Guard
                  timer.cancel auf laufenden Timer erzeugt active→idle →
                  *_expired Trigger feuert sofort → FSM wechselt zu OFF/ACTIVE
                  obwohl der Timer gerade neu gestartet wurde.
                  Fix: JEDER *_expired Handler braucht zusätzlich:
                    - condition: state
                      entity_id: timer.XX_RAUM_manual_off
                      state: "idle"
                  Gilt für: manual_off_expired, manual_on_expired, grace_expired,
                  cd_expired — ALLE Handler die auf Timer-Ablauf reagieren.
                  Praxisfall: T4 (Szene Konzentrieren) brach wegen AP-TI-2.
                  Ohne idle-Guard: cancel → idle-Event → Handler feuert sofort →
                  FSM springt zu OFF obwohl Nutzer gerade Szene aktiviert hat.

AP-TF [HOCH]      Transient-Flag (action_in_progress) stuck in Terminal-State
                  Fix: JEDER Terminal-Übergang (→ OFF, → MANUAL_OFF) MUSS
                  ALLE action-Flags auf off setzen. Nicht auf die
                  light_on/light_off-Kette vertrauen — wenn die bricht,
                  bleibt das Flag auf on und manuelle Events werden
                  dauerhaft ignoriert.
                  Pro Seitenkanal ein eigenes Flag.

AP-GR [HOCH]      Grace ohne Continuous-Presence-Handling (mmWave)
                  mmWave-Sensoren (FP2, LD2410) bleiben durchgehend on —
                  kein neuer off→on Übergang, kein Grace-Reset.
                  Fix: grace_expired MUSS Sensor-State prüfen:
                  if sensor still on → zurück zu ACTIVE, nicht COOLDOWN.
                  Bei PIR (HmIP, Zigbee Hue) nicht nötig — off→on alle
                  Totzeit-Sekunden.

AP-UD [KRITISCH]  Jinja | default() fängt String 'unknown' NICHT
                  states('input_datetime.X') | default('04:00:00') greift
                  nur bei undefined/None — nicht bei 'unknown' (String).
                  Nach Restart ohne UI-Defaults: Template-Error → FSM bricht.
                  Fix: IMMER explizit prüfen:
                  {% set v = states('entity') %}
                  {{ v if v not in ['unknown', 'unavailable'] else FALLBACK }}
                  Gilt für: input_datetime, input_number, ALLE Entity-States
                  in variables:. | int(fallback) funktioniert zufällig bei
                  'unknown' → trotzdem explizites Pattern bevorzugen.

AP-WS [HOCH]      Whitespace in entity_id durch YAML >- Folding
                  Jinja in >- Block erzeugt leading Whitespace →
                  entity_id: "  scene.raum_lesen" → stiller Fehler,
                  Scene wird nicht gefunden, kein Error im Log.
                  Fix: {%- -%} Whitespace-Control in der Variable ODER
                  | trim an JEDER Stelle die Variable als entity_id nutzt.
                  Gilt für: active_scene, berechnete entity_ids, alle
                  Variablen die in target: oder entity_id: landen.
```

### Schicht 4: Protokollspezifisch

```
AP-HmIP-POLL [KRITISCH]
                  homeassistant.update_entity auf HmIP-Geräte
                  Fix: SOFORT entfernen — DC erschöpft in Minuten (K-90)

AP-for [MITTEL]   for: als Haupt-Timeout (Cooldown, Grace)
                  Nicht cancel-bar, nicht dashboard-sichtbar
                  ERLAUBT: for: ≤ 60s als Debouncing
```

---

## 5. YAML vs. AppDaemon ENTSCHEIDUNGSMATRIX

| Kriterium | YAML | AppDaemon |
|-----------|------|-----------|
| Komplexität | ≤ 3 Automationen / ≤ 150 Zeilen | > 3 oder > 150 Zeilen |
| Parallelität | Keine Threads nötig | Python Threads nötig |
| Wartung | Visuell im Automations-Editor | Nur Code-Editor |
| Empfehlung | Standard bis L3 | L4+ bei Komplexität |

---

## 6. HELPER-SCHEMA + variables: BLOCK

### Naming-Konvention

```yaml
input_select:
  fsm_XX_RAUM_motion_state:
    name: "XX Raum Motion FSM"
    icon: mdi:state-machine
    options:
      - "OFF"        # Safe State MUSS erster Wert sein (AP-11)
      - ACTIVE
      - COOLDOWN
      - MANUAL_ON
      - MANUAL_OFF
    # KEIN initial: (AP-10)

timer:
  XX_RAUM_active_grace:
    name: "XX Raum Active Grace"
    icon: mdi:timer-outline
    # Nie als {} — immer name: + icon:
    # IMMER duration: angeben (fehlende duration = undefiniertes Verhalten)

  XX_RAUM_startup_wait:
    name: "XX Raum Startup Wait"
    icon: mdi:timer-sync-outline
    duration: "00:00:30"       # MUSS explizit sein
```

### variables: Block

```yaml
actions:
  - variables:
      # Timer — unknown-safe (AP-UD)
      active_grace_sec: >-
        {% set v = states('input_number.fsm_XX_RAUM_active_grace') %}
        {{ v | int(90) if v not in ['unknown', 'unavailable'] else 90 }}
      cooldown_sec: >-
        {% set v = states('input_number.fsm_XX_RAUM_cooldown') %}
        {{ v | int(180) if v not in ['unknown', 'unavailable'] else 180 }}
      manual_off_sec: >-
        {% set v = states('input_number.fsm_XX_RAUM_manual_off') %}
        {{ v | int(180) if v not in ['unknown', 'unavailable'] else 180 }}
      manual_on_sec: >-
        {% set v = states('input_number.fsm_XX_RAUM_manual_on') %}
        {{ v | int(600) if v not in ['unknown', 'unavailable'] else 600 }}
      # Day/Night — unknown-safe (AP-UD)
      tag_start: >-
        {% set v = states('input_datetime.fsm_XX_RAUM_tag_start') %}
        {{ v if v not in ['unknown', 'unavailable'] else '04:00:00' }}
      nacht_start: >-
        {% set v = states('input_datetime.fsm_XX_RAUM_nacht_start') %}
        {{ v if v not in ['unknown', 'unavailable'] else '20:00:00' }}
      is_day: >-
        {{ today_at(tag_start | trim) <= now() < today_at(nacht_start | trim) }}
      # Szene — Whitespace-safe (AP-WS)
      active_scene: >-
        {%- if is_day -%}scene.XX_RAUM_tag{%- else -%}scene.XX_RAUM_nacht{%- endif -%}
      lux: "{{ states('sensor.XX_RAUM_lux') | float(1) }}"
```

**Regeln:**
- Kein `| default()` auf Entity-States — immer explizit gegen `unknown`/`unavailable` prüfen (AP-UD)
- `{%- -%}` oder `| trim` an jeder Variable die als entity_id verwendet wird (AP-WS)
- Alle Timer-Werte aus `input_number` — nicht hardcoded (Dashboard-konfigurierbar)
- Alle Zeiten aus `input_datetime` — nicht hardcoded
- Lux: `float(1)` = Fallback "im Zweifel einschalten" (1 Lux = dunkel)

---

## 7. STARTER-TEMPLATES

| Template | Level | Sensor-Typ | Datei |
|----------|-------|------------|-------|
| Motion Light PIR | L3 | PIR (HmIP, Zigbee Hue) | `fsm_l3_pir_template.yaml` |
| Event-Taster Patch | L3 | Hue/ZHA Event-Entities | `fsm_l3_event_taster_patch.yaml` |
| Dashboard Cards | — | alle | `fsm_dashboard_cards.yaml` |

Pfad: `/config/templates/fsm/`

**Sensor-Typ bestimmt Template-Wahl:**

| Sensor-Typ | Grace-Logik | Totzeit-Handling |
|------------|-------------|------------------|
| PIR (HmIP, Zigbee Hue) | Grace = Totzeit + 60s, off→on Reset reicht | Periodische off→on Zyklen |
| mmWave (FP2, LD2410) | grace_expired MUSS Sensor re-checken (AP-GR) | Durchgehend on, kein off→on |

```bash
lia fsm scaffold XX_Raum
```

---

## 8. NAMING-KONVENTION + PACKAGE vs. AUTOMATIONS.YAML

| Inhalt | Wohin | Begründung |
|--------|-------|------------|
| Helpers | `packages/XX_raum_fsm.yaml` | Gruppiert |
| Automationen | `automations.yaml` | HA Editor, UI-sichtbar |

**Package-Header:**

```yaml
# packages/01_flur_fsm.yaml
# Zugehörige Automationen: fsm_01_flur_motion
# FIL-Level: L3 | Sensor: HmIPW-SPI (PIR, 15s Totzeit)
```

⚠️ **Kundensysteme:** Bestehende Namen übernehmen.

---

## 9. FSM-VALIDATOR

```bash
FILE=$1

# KRITISCH
# AP-10: NUR input_select prüfen — initial: in input_number ist KORREKT
grep -q "input_select" "$FILE" && grep -A5 "input_select" "$FILE" | grep -q "initial:" \
                                && echo "❌ AP-10: initial: in input_select → entfernen (blockiert State-Restore)"
grep -qP "delay:\s+['\"]?[3-9]|delay:\s+['\"]?[1-9][0-9]" "$FILE" \
  && grep -q "mode: restart"   "$FILE" && echo "❌ AP-01: delay: > 2s + mode: restart"
# AP-05: trigger: homeassistant_started ist ungültig (nicht als Trigger-Typ vorhanden)
# KORREKT: trigger: homeassistant + event: start ODER trigger: event + event_type: homeassistant_started
grep -qP "trigger:\s*homeassistant_started" "$FILE" && echo "❌ AP-05: trigger: homeassistant_started ungültig → trigger: homeassistant + event: start"

# HOCH — Timer-Trigger ohne from: active
grep -A1 "to: idle" "$FILE" | grep -v "from: active" | grep -q "to: idle" \
                                && echo "❌ AP-TI: Timer-Trigger ohne from: active"

# HOCH — *_expired Handler ohne idle-Guard
grep -q "manual_off_expired\|grace_expired\|cd_expired" "$FILE" \
  && ! grep -q "state: \"idle\"" "$FILE" && echo "⚠️  AP-TI-2: idle-Guard in *_expired Handlern prüfen"

# HOCH
! grep -q "not_from:"           "$FILE" && echo "⚠️  AP-03: not_from: fehlt"
grep -q "timer\.start" "$FILE" && ! grep -q "timer\.cancel" "$FILE" \
                                && echo "❌ AP-09: timer.cancel fehlt"

# MITTEL
grep -qP "^\s+service:"         "$FILE" && echo "⚠️  AP-04: service: → action:"
grep -qP "^\s+platform:"        "$FILE" && echo "⚠️  AP-04: platform: → trigger:"
grep -q "mode: queued" "$FILE" && ! grep -q "max:" "$FILE" && echo "⚠️  AP-12: max: fehlt"

# Config-Check
ha core check 2>&1 | grep -q "ok\|success" && echo "✅ Config OK" || echo "❌ Config FEHLER"
```

---

## 10. REVIEW-AUSGABE FORMAT

```
## FSM-Review: [RAUM / USE CASE]

**Use-Case-Urteil:** [1 Satz]

**Einstufung:**
| Achse | Wert |
|---|---|
| FIL-Level (aktuell) | L[X] |
| FIL-Level (Ziel) | L[Y] |

**Erkannte Anti-Patterns:**
- [KRITISCH] AP-XX — [Beschreibung] → [Fix]

**Findings nach Schwere:**
🔴 P1 (Bugs, sofort): F1 [kurz], F2 [kurz]
🟡 P2 (Design, sinnvoll): F3 [kurz]
🟢 P3 (Nice-to-have): F4 [kurz]

"Soll ich alle fixen? Oder nur P1/bestimmte?"

**system-info.md:** [ja — was / nein]
```

---

## 11. FSM REVIEW PROCEDURE

Gilt für jeden `lia fsm review <Raum>` Aufruf. Phasen sequentiell, nächste Phase erst nach Nutzer-Freigabe.

### Phase 1: Analyse (still)

1. **Alle** Automationen zum Raum/Cluster lesen (nicht nur die Haupt-FSM)
2. Package mit Helper-Definitionen lesen
3. Alle FSM-Entities querien: `input_select`, `input_boolean`, `timer.*`, `light.*`, Presence, Lux
4. **Anti-Pattern-Check:**
   - `not_from: [unavailable, unknown]` an State-Triggern
   - `timer.cancel` vor jedem `timer.start`
   - `from: active` an Timer-Triggern (`to: idle`) — **AP-TI**
   - idle-Guard (`state: "idle"`) an ALLEN `*_expired` Handlern — **AP-TI-2**
   - `mode: queued` + `max: 10`
   - kein `event_type: timer.finished`
   - kein `delay:` >2s
   - kein `mode: restart` + `delay:`
   - Action-Flags: werden in allen Terminal-States resettet? — **AP-TF**
   - `trigger: homeassistant + event: start` (nicht `homeassistant_started`) — **AP-05**
5. **FSM-Logik-Check:**
   - Jeder State hat Ausgang (kein Deadlock)
   - MANUAL_ON + MANUAL_OFF haben Timeout-Timer
   - COOLDOWN re-checkt Presence vor OFF
   - **Startup-Recovery vorhanden?**
     - Wenn ja: deckt Reconciliation alle Kombinationen ab? MANUAL_ON Case 8?
     - **Wenn nein: KRITISCHER Befund.** FSM ist L2, nicht L3.
   - **Single-Timeout-Regel:** Jeder State hat genau einen Timeout-Ausgang
6. **Single-Writer-Check auf Aktor-Ebene + External-Writer-Check (AP-EW)**
7. **Quervergleich mit anderen FSMs im Haus**
8. **Multi-Zone Completeness**

Output: Befund-Tabelle nach Schwere. EINMAL fragen welche Fixes durchführen.

### Phase 2: FSM-Verhalten erklären

LIA fragt: **"Kurz (Flussdiagramm) oder ausführlich (Szenarien)?"**

**── Kurz ──**

Flussdiagramm (ASCII) + Einzeiler pro Szenario:
```
Betreten + dunkel → Licht an → Verlassen → [7 Min Tag / 1 Min Nacht] → Licht aus
Taste 1 kurz → Alles aus, 10 Min Sperre
Taste 1 lang → Arbeitslicht, 10 Min
App ein → Manuell, 10 Min
⚠️ [Befund-Einzeiler pro Finding]
```

**── Ausführlich ──**

Dem Nutzer das Verhalten erklären wie einem Mitbewohner.
**KEINE Code-Begriffe, KEINE Entity-IDs, KEINE Zeilenreferenzen, KEINE Choose-Match-Angaben.**
Nur Verhalten. Technische Referenzen → nur in Klammern am Absatz-Ende.

Szenarien als Geschichten durchspielen:

- **"Du betrittst den Raum"** — Was passiert? Wann geht Licht an, wann nicht?
- **"Du bist im Raum"** — Bleibt Licht an? Wie lange nach letzter Bewegung?
- **"Du verlässt den Raum"** — Wann geht Licht aus? Was wenn du kurz zurückkommst?
- **"Du drückst Taste X kurz/lang"** — Was passiert sofort? Was nach ein paar Minuten?
- **"Du dimmst (kurz drücken / lang halten)"** — Was ändert sich? Was bleibt gleich?
- **"Licht über die App eingeschaltet"** — Was macht die Automatik?
- **"Szene über Hue App geändert (Licht war an)"** — Bekannte Einschränkung (Sektion 28)
- **"Home Assistant startet neu"** — Was passiert mit dem Licht? (Recovery/kein Recovery?)
- **"Sensor meldet nichts mehr (Zigbee-Ausfall)"** — Was passiert mit dem Flag?
- **Pro Seitenkanal-Aktor:** "Du schaltest die Arbeitsplatte über die App aus" — Was passiert?

Pro Szenario:
- Was passiert (sichtbar: Licht, LEDs)
- Wie lange dauert es (Wartezeiten in Minuten, nicht Timer-Namen)
- Was ist anders bei Tag/Nacht
- ⚠️ Befunde aus Phase 1 verständlich eingebettet

Technische Details (Timer-Namen, Entities) → nur in Klammern am Ende.
Unklares als **"Das konnte ich aus dem Code nicht ableiten — stimmt das so?"**

Nutzer gleicht ab. Erst nach Freigabe weiter.

### Phase 3: Rückfragen

Fragen zu: gewünschtem Verhalten, Sensorik (Totzeiten, Öffnungswinkel), Szenen, Timer-Dauern.

### Phase 4: Physische Prüfung + Testprotokolle

Zuerst fragen: **"Hast du LIA auf dem Handy (kannst du im Raum bleiben) oder nur am PC?"**

- **Modus A — Handy:** Schritt für Schritt live, LIA pollt nach jedem Schritt
- **Modus B — PC:** Alle Schritte vorab ausgeben, User kommt zurück mit Gesamtergebnis

Siehe Sektion 21 für standardisierte Tests.

**Wichtig:**
- Monitor-Laufzeit an Sensor-Typ anpassen: mmWave 3 Min, PIR/HmIP 10 Min
- Vor physischen Tests: FSM-State prüfen. Stuck-State → erst resetten oder dokumentieren
- LIA kann nach Reload selbst 30s die Entities pollen bevor der Nutzer in den Raum geschickt wird

### Phase 5: Logs

1. HA Core Logs nach Raum-Keywords filtern
2. Automation-Traces der letzten Runs via Supervisor API
3. Timer-Events im Log
4. Abweichungen Soll vs. Ist dokumentieren

### Phase 6: Fix-Vorschläge

- **Immer beide Optionen nennen:**
  - Quick-Fix: behebt das Symptom, Architektur bleibt
  - Architektur-Fix: behebt die Ursache, erfordert Umbau
  - Nie nur den Quick-Fix anbieten wenn ein Architektur-Problem offensichtlich ist
- Konkrete search/replace Blöcke
- Pro Fix: was es löst, was nicht
- Fehlende Helper/Timer auflisten
- **Neuer Helper in configuration.yaml = `ha core restart` nötig** (nicht nur Reload)
- Bei Migration: alte Automation **deaktivieren** (nicht löschen) für 48h, dann löschen
- Bei Multi-File-Edits: ein `ha core check` am Ende reicht

---

## 12. SYSTEM-INFO AKTUALISIEREN

Nach jeder FSM-Implementierung oder -Änderung:
→ Abschnitt **Aktive FSMs** in `/config/system-info.md` pflegen.

---

## 13. MIGRATION L0/L1 → L2

### 13.1 "Split AN/AUS" konsolidieren (AP-13)

**Vorher — zwei separate Automations (L0/L1):**
```yaml
# Automation 1: Licht AN — mode: single
# Automation 2: Licht AUS — for: + mode: restart (AP-01)
```

**Migrationsschritte:**
1. Helpers anlegen (input_select + timer) → Package
2. `ha core restart` (neue Entities brauchen Restart)
3. Alte Automations **deaktivieren** (nicht löschen — Rollback)
4. `lia fsm scaffold XX_Raum`
5. Platzhalter ersetzen, Timeouts anpassen
6. `lia fsm validate` + `ha core check`
7. Automation Reload, Smoke-Test
8. Alte Automations nach 48h stabilem Betrieb löschen

### 13.2 Boolean-Cluster → explizite FSM (AP-15)

**Faustregeln:**
- 2 Booleans → L2
- 3 Booleans (8 Kombinationen) → L2 minimum, L4 prüfen
- 4+ Booleans → L4 prüfen

---

## 14. HARDWARE-TOTZEITEN REFERENZTABELLE

| Protokoll | Sensor-Typ | Totzeit | MSA | Continuous Presence | Grace-Logik | Lux-Strategie |
|-----------|------------|---------|-----|---------------------|-------------|---------------|
| Zigbee (Hue) | SML003 PIR | ~30s | 200ms | Nein (off→on Zyklen) | Grace = Totzeit + 60s | **Rohwert**, KEINE Glättung |
| Zigbee (Aqara) | RTCGQ11LM PIR | ~60s | 100ms | Nein | Grace = Totzeit + 60s | **Rohwert** |
| HmIP (868MHz) | HMIP-SMI55 PIR | ~4min | 500ms | Nein | Grace = Totzeit + 60s | **Rohwert** |
| HmIPW (Wired) | HmIPW-SPI PIR | ~15s* | 300ms | Nein | Grace = 15 + 15 + 60s = 90s | **Rohwert** |
| mmWave (WLAN) | LD2410B | 0s | 50ms | **Ja** | grace_expired re-checkt Sensor (AP-GR) | Glättung OK (kontinuierlich) |
| mmWave (Zigbee) | FP2 | ~0s | 100ms | **Ja** | grace_expired re-checkt Sensor (AP-GR) | Glättung OK (kontinuierlich) |
| Z-Wave | FGMS-001 PIR | ~8s | 300ms | Nein | Grace = Totzeit + 60s | **Rohwert** |

*HmIPW-SPI: Mindestsendeabstand 15s, Rücksetzzeit 15s, Blockierzeitraum 3s.

**Nie Datenblatt-Werte blind übernehmen → immer messen (Sektion 21).**

### Lux-Strategie nach Sensor-Typ (systemweite Entscheidung)

**PIR-Sensoren** (SML003, RTCGQ, HmIP, Z-Wave): Lux nur bei Bewegung → Rolling Average / Statistics-Sensoren sind **architektonisch ungeeignet** (verfallen zu `unknown` ohne Samples). **IMMER Rohwert + Schwelle + Fallback 1 (unknown = dunkel = einschalten).**

**mmWave-Sensoren** (FP2, LD2410): Kontinuierlicher Lux-Wert → Glättung sinnvoll (Statistics min/mean).

**Entscheidungsregel:** Lux-Strategie wird EINMAL pro System festgelegt (basierend auf der verbauten Hardware), nicht pro Raum. Wenn ein System nur PIR hat → systemweit Rohwert, alle Statistics-Sensoren entfernen.

---

## 15. FSM DEBUGGING

### Häufige Symptome + Ursache

| Symptom | Wahrscheinliche Ursache | Prüfung |
|---------|-------------------------|---------|
| Licht geht aus trotz Bewegung | AP-01 oder Grace zu kurz oder AP-GR (mmWave) | Traces + Timer-Remaining |
| State bleibt hängen | Timer-Leak (AP-09) oder AP-TF (Flag stuck) | Timer-States + Logbook |
| State = unknown nach Restart | AP-10 (initial:) oder AP-05 | input_select Check |
| Automation feuert bei Reconnect | AP-03 (not_from: fehlt) | Logbook → unavailable |
| MANUAL_ON ohne Timeout | Fehlender Timer in Recovery (D-07) | Traces → MANUAL_ON Branch |
| Disco (Licht blinkt) | AP-TI (cancel→idle→Phantom-Trigger) oder zwei Automationen am selben Aktor | Events + Timer-States |
| 24.000+ Events in Minuten | AP-TI Endlosschleife: cancel→idle→trigger→cancel | Event-Counter, sofort Timer-Trigger prüfen |
| Arbeitsplatte geht sofort aus | AP-TI: zone_off Branch mit timer.cancel | Timer-Events |
| FSM springt zu OFF nach Taster | AP-TI-2: idle-Guard fehlt in *_expired Handler | Traces → Handler-Reihenfolge |
| FSM disabled nach Restart | AP-05: homeassistant_started ungültig | HA Logs → "failed to setup triggers" |

### Developer Tools Workflow

```
1. States → input_select → aktuellen State prüfen
2. States → timer.* → active/idle + remaining
3. Events → timer.finished abhören
4. Automations → Traces → letzte 5 Ausführungen
5. Logbook → Entity-Filter auf alle FSM-Entities
```

---

## 16. GERÄTEBASIERTE AREA-BEWERTUNG

### DO-Regeln (Device-derived Opportunity)

| Regel | Auslöser |
|-------|----------|
| DO-01 | BW/PM + Licht in Area → Präsenzlicht-Opportunity |
| DO-02 | Lux-Sensor + Licht → Lux-gesteuert |
| DO-03 | Taster in Area → Override möglich |
| DO-04 | Taster + BW/PM → MANUAL_ON/OFF naheliegend |
| DO-05 | BW/PM + Lux + Licht + Taster → Vollständiges FSM-Paket |

DO-Regeln sind Architekturhinweise, keine Fehler. Ausnahmen dokumentieren.

---

## 17. USE-CASE REFERENZTABELLE

| Use Case | Level | Begründung |
|----------|:-----:|------------|
| Zeitschaltuhr | L0 | Kein Override |
| Taster → einzelne Aktion | L0 | Kein Zustand |
| Treppenlicht ohne Override | L1 | Simple Sequenz |
| Bewegungsmelder Keller/Garage | L2 | Override nötig |
| Bewegungsmelder Wohnbereich | L3 | Neustart-Robustheit |
| Küche/Wohnzimmer mit Szenen | L4 | Szenen-Profile |
| Multi-Personen-Präsenz | L5 | Parallele Zustände |

---

## 18. PLATFORM-LIMITS

```
D-01  mode: queued nicht verlustfrei bei > max Einträgen
D-02  for: "{{ var }}" schlägt fehl → for: seconds: "{{ var | int }}"
D-03  homeassistant event: start feuert vor Entity-Init
D-04  initial: blockiert Restore aus .storage/
D-05  homeassistant event:start feuert NICHT bei Reload → time_pattern /5 Watchdog
D-06  context.parent_id unreliable bei physischen Schaltern
D-07  timer.finished nicht retroaktiv nach Restart → Reconciliation nötig
```

---

## 19. RECONCILIATION MATRIX (L3 Pflicht)

### Haupt-Aktor (Licht)

| Restored FSM | Hardware (Licht) | Korrekte Aktion |
|-------------|------------------|-----------------|
| OFF | off | Keep → OFF |
| OFF | on | → MANUAL_ON + Timer starten |
| ACTIVE | on | Keep → ACTIVE + Grace starten |
| ACTIVE | off | → OFF |
| COOLDOWN | on | → ACTIVE (konservativ) |
| COOLDOWN | off | → OFF |
| MANUAL_ON | on | Timer neu starten (!) — **NICHT "kein Eingriff"** |
| MANUAL_ON | off | → OFF + alle Timer cancel |
| MANUAL_OFF | on | → MANUAL_ON + Timer |
| MANUAL_OFF | off | Keep → MANUAL_OFF |

**MANUAL_ON + light=on nach Restart: Timer MUSS neu gestartet werden** — sonst Deadlock (Licht ewig an, kein Ausgang). "Timer läuft bereits" ist falsch — nach Restart ist Timer idle.

### Seitenkanal-Aktor (z.B. Arbeitsplatte)

Eigene Dimension in der Recovery. Nach Restart:
- AP-Timer ist weg (idle)
- AP-Flag steht auf letztem Wert → **resetten auf off**
- AP-Switch on/off prüfen

| AP-Switch | Aktion |
|-----------|--------|
| on | Timer starten (3 Min), Flag reset |
| off | Timer cancel, Flag reset |

### Startup via Timer (kein delay:)

```yaml
# ha_started → Timer starten
- conditions:
    - condition: trigger
      id: ha_started
  sequence:
    - action: timer.cancel
      target: { entity_id: timer.XX_RAUM_startup_wait }
    - action: timer.start
      target: { entity_id: timer.XX_RAUM_startup_wait }

# startup_wait_finished → Reconciliation
- conditions:
    - condition: trigger
      id: startup_wait_finished
  sequence:
    - variables: ...
    - choose: [10-Fall-Matrix]
```

---

## 20. COPY-PASTE-FIRST REGEL

**Wenn eine funktionierende FSM im Haus existiert:**

```
1. Bestehende FSM als Vorlage identifizieren
2. 1:1 kopieren
3. Entity-IDs ersetzen (Sensor, Aktor, Timer, Flag)
4. Sensor-Typ-spezifische Anpassungen (Grace-Logik)
5. Fertig
```

**Keine neue Logik, kein Redesign, kein "eleganterer Ansatz".** Der bestehende Code ist getestet und läuft — das ist wertvoller als jede Optimierung.

### Referenz-Templates

- **Single-Zone (PIR):** `fsm_l3_pir_template.yaml` — alle Guards eingebaut
- **Event-Taster:** `fsm_l3_event_taster_patch.yaml` — btn_valid Guard für Hue/ZHA
- **Dashboard:** `fsm_dashboard_cards.yaml` — Tile Cards Pro-Raum + Übersicht

Neuer Raum → `lia fsm scaffold XX_Raum` → Template wählen → Platzhalter ersetzen. (Best-of-All: bestehende FSMs im Haus als Orientierung, kein fester Referenz-Raum.)

---

## 20.1 FSM-GERÜST — Template-basierter Raum-Start

Neuer Raum IMMER mit Template starten. Eliminiert ~80% der bekannten Bugs strukturell.

### Templates

| Datei | Wann |
|-------|------|
| `fsm_l3_pir_template.yaml` | PIR/HmIP-Sensoren (Device-Trigger) |
| `fsm_l3_event_taster_patch.yaml` | Hue/ZHA/Aqara Event-Entities |
| `fsm_dashboard_cards.yaml` | Tile Cards pro Raum + Übersicht |

Pfad: `/config/templates/fsm/`

### Bereits eingebaut (kein manuelles Hinzufügen nötig)

```
✅ from: active an allen Timer-Triggern (AP-TI)
✅ idle-Guard (state: "idle") an allen *_expired Handlern (AP-TI-2)
✅ not_from: [unavailable, unknown] an allen State-Triggern (AP-03)
✅ timer.cancel vor jedem timer.start (AP-09)
✅ Flag-Watchdog Timer 30s (AP-TF)
✅ D-07 alle 11 Cases inkl. MANUAL_ON Deadlock-Fix Case 8
✅ trigger: homeassistant + event: start (AP-05)
✅ manual_off_sec aus input_number (konfigurierbar)
✅ Lux-Condition mit float(-1) Fallback (unknown = einschalten)
✅ btn_valid Guard für Event-Taster (Phantom-Event-Schutz)
```

### PLATZHALTER (alle ersetzen vor Deploy)

```
XX_RAUM        → z.B. 01_Flur, 04_Kueche
SENSOR_ENTITY  → binary_sensor.XX_RAUM_präsenzmelder
LIGHT_ENTITY   → light.XX_raum
LUX_ENTITY     → sensor.XX_RAUM_beleuchtungsstaerke
TASTER_DEVICE  → device_id (HmIPW) oder TASTE_X_ENTITY (Hue/ZHA)
SZENE_TAG      → scene.XX_raum_tag
SZENE_NACHT    → scene.XX_raum_nacht
SZENE_KONZ     → scene.XX_raum_konzentrieren
grace_sec      → nach Sensor-Totzeit berechnen (max(MSA,RZ) + 60s)
```

### Deploy-Checkliste

```
□ Template kopieren → Platzhalter ersetzen
□ Taster-Typ: HmIPW → Device-Trigger; Hue/ZHA → Event-Patch einmergen
□ grace_sec messen oder schätzen (mit Annahme-Markierung in system-info.md)
□ Szenen-Rückfrage — PFLICHT, nie ohne Bestätigung
□ Package → configuration.yaml; Automation → automations.yaml
□ ha core check → Freigabe für ha core restart
□ Dashboard-Card generieren (Pro-Raum + Übersicht aktualisieren)
□ Smoke-Test: T1 Automatik · T3 Taster · T5 Stuck-Flag
```

---

## 21. TESTPROTOKOLLE

### Allgemeines

- **Offline-Protokoll:** Nutzer hat kein Terminal am Sensor. Zähl-Anweisungen:
  "Rein → bis 10 zählen → raus → bis 20 zählen → rein → bis 10 zählen → raus → fertig sagen."
  LIA pollt im Hintergrund (500ms), wertet danach aus.
- **Monitor-Laufzeit:** mmWave 3 Min, PIR/HmIP 10 Min (Totzeit bis 4 Min möglich)

### Test T1: Totzeit messen

1. Nutzer stellt sich vor den Sensor, sagt Bescheid
2. LIA startet Monitor
3. "Jetzt rausgehen und draußen bleiben"
4. Messen: Sekunden bis Sensor `off` meldet
5. Ergebnis in system-info.md dokumentieren

### Test T2: Tote Ecken

1. "Stell dich an Position X. Steh still 30 Sekunden."
2. LIA prüft: Sensor noch `on`?
3. Wiederholen für alle relevanten Positionen

### Test T3: Lux-Schwelle

1. "Mach Vorhang auf/zu"
2. LIA vergleicht Lux-Wert mit Schwelle
3. Schaltet Licht korrekt ein/nicht ein?

### Test T4: Override-Zyklus

1. "Drück Taste 1 kurz. Beweg dich. Licht bleibt aus?"
2. "Warte 10 Min. Beweg dich. Licht geht an?"

### Test T5: Cooldown-Verhalten

1. "Geh raus. Warte 2 Min. Geh zurück rein."
2. Licht noch an? Timer zurückgesetzt?

### Test T6: Stuck-Flag-Watchdog

1. Licht AUS, FSM=OFF
2. Taste 1 kurz (Licht schon aus → Stuck-Flag-Auslöser)
3. 30s warten (Watchdog muss Flag resetten)
4. Licht über Dashboard einschalten
5. Erwartung: bleibt an als MANUAL_ON (Flag wurde resettet)

### Test HmIP: HmIP/HmIPW-spezifisch

- **H1: Totzeit:** Wink → off warten → Wink → Sekunden zwischen off und on messen
- **H2: Burst-Wakeup:** LIA sendet Licht-Befehl → Sekunden bis Licht reagiert
- **H3: Erfassungswinkel:** 3m seitlich → erkannt? 4m? 5m?
- **H4: Duty Cycle:** DC-Wert vor/nach Testreihe vergleichen

---

## 22. SEITENKANAL-PATTERN

Für Sekundär-Aktoren im selben Raum (Arbeitsplatte, LED-Strip, Steckdose) die an dieselbe Presence-Logik gekoppelt sind aber unabhängig schalten.

### Regeln

- Seitenkanal nur wenn der Aktor **keinen Einfluss** auf den FSM-Hauptzustand hat
- **Eigener Timer** Pflicht (sonst Cooldown-Konflikte mit Haupt-Aktor)
- **Eigenes Action-Flag** pro Seitenkanal (nicht den Haupt-Override mitnutzen)
- Taster-Branches MÜSSEN den Seitenkanal-Timer mitcanceln + Flag setzen
- Terminal-States (OFF, MANUAL_OFF) MÜSSEN Seitenkanal mitausschalten + Flag resetten
- **Dashboard-Override** für Seitenkanal:
  - `ap_switch_on` (Flag=off) → manuell, Timer starten
  - `ap_switch_on` (Flag=on) → FSM-caused, Flag reset
  - `ap_switch_off` (Flag=off) → manuell, Timer cancel + Override
  - `ap_switch_off` (Flag=on) → FSM-caused, Flag reset
- **D-07 Recovery:** Seitenkanal ist eigene Dimension (Sektion 19)
- **zone_off Branch: KEIN timer.cancel.** Timer läuft weiter von letztem zone_on.
  cancel erzeugt idle-Event → Phantom-Trigger → Disco (AP-TI).
  Kommentar im Code warum der Branch leer ist.

### Aktor-Integrations-Checkliste (Pflicht bei jedem neuen Aktor)

```
□ Sensor → Aktor (automatisch ein/aus)
□ Timer → Aktor (Cooldown/Grace expired)
□ Taster → Aktor (manuell ein/aus)
□ Dashboard/App → Aktor (manuell ein/aus) ← NICHT VERGESSEN
□ Andere Automation → Aktor (Satellite, Scene, Script)
□ Startup-Recovery → Aktor (nach Reboot)
□ Action-Flag → "war das die FSM oder der Nutzer?"
□ Terminal-States → Flag reset + Aktor ausschalten
```

---

## 23. FSM PARITY (Haus-weiter Angleich)

### `lia fsm` (ohne Argument) — Proaktiver Überblick

Token-sparend: `lia` allein bleibt schlank. Nur `lia fsm` ohne Raum triggert den Scan.

```
lia                          → Session starten, "Was steht an?"
lia fsm                      → Proaktiver Scan + Feature-Matrix
lia fsm review Küche         → 6-Phasen-Procedure
```

### Feature-Matrix (Quervergleich)

```
| Feature              | Flur | Küche | Bad |
|----------------------|------|-------|-----|
| from: active (alle)  | ✅   | ✅    | ✅  |
| not_from (alle)      | ✅   | ✅    | ✅  |
| D-07 (Timer)         | ✅   | ✅    | ✅  |
| idle-Guard *_expired | ✅   | ✅    | ✅  |
| Action-Flag Reset    | ✅   | ✅    | ✅  |
| Dashboard Override   | ✅   | ✅    | ✅  |
| Flag-Watchdog        | ✅   | —     | ✅  |
```

Inkonsistenzen → Findings. Angleich nach Referenz-Templates (Sektion 20.1).

### Taster-Unterschiede sind Hardware-bedingt

Bad hat 2 Tasten, Küche/Flur 4. Kein Angleich-Thema. FSM passt zur Hardware.

### Reconciliation-Cases: Formel, kein fester Wert

`Cases = FSM-States × Hardware-Zustände (× Seitenkanal-Zustände)`.
Mehr Zonen = mehr Kombinationen. 5 Cases bei Single-Zone, 10+ bei Multi-Zone — beides korrekt.

---

## 24. PRE-FLIGHT CHECKLISTE

**PFLICHT-OUTPUT vor jedem Code-Write.** LIA muss diese Liste als Text ausgeben bevor der Code folgt. Das zwingt zur bewussten Prüfung statt Autopilot.

### Vor jedem neuen Branch:

```
PRE-FLIGHT: [Branch-Name]
□ from: active an Timer-Trigger? → [ja/nein]
□ timer.cancel erzeugt idle → idle-Guard in Handler? → [ja/nein — AP-TI-2]
□ Pattern existiert in dieser FSM? → [ja: Branch X → kopieren / nein: neu]
□ Pattern existiert in anderer FSM im Haus? → [ja: Raum Y → kopieren / nein]
□ Aktor-Integrations-Checkliste komplett? (Sektion 22) → [ja/nein]
□ Action-Flag: wird in Terminal-States resettet? → [ja/nein]
□ D-07 MANUAL_ON: Timer neu starten (nicht "kein Eingriff")? → [ja/nein]
```

### Vor jedem Reload/Restart:

```
PRE-FLIGHT: Reload
□ ha core check bestanden? → [ja/nein]
□ Neue Entities in configuration.yaml? → [ja → ha core restart nötig / nein → Reload reicht]
□ ha automation reload / timer reload → machen + melden (kein Fragen)
□ ha core restart → erst Nutzer-Freigabe einholen (PFLICHT)
□ Alte Automation deaktiviert (nicht gelöscht)? → [ja/nein/nicht relevant]
```

### Vor jedem Seitenkanal-Integration:

```
PRE-FLIGHT: Seitenkanal [Aktor-Name]
□ Sensor-Trigger (zone_on, zone_off)
□ Timer-Trigger (ap_timer_expired) mit from: active
□ Switch-Trigger (ap_switch_on, ap_switch_off) mit not_from
□ Eigenes Action-Flag angelegt
□ Taster-Branches: Timer + Flag ergänzt (alle N Stellen)
□ cd_expired / manual_off_expired: AP-Timer cancel + AP aus
□ Terminal-States: Flag reset + AP aus
□ D-07 Recovery: AP-Switch + AP-Flag geprüft
□ zone_off: KEIN timer.cancel (AP-TI)
□ Dashboard-Override: alle 4 Fälle (on/off × Flag on/off)
```

### Vor jedem Löschen (Entity, Sensor, Helper, Automation):

```
PRE-FLIGHT: Löschen [Entity-Name]
□ grep automations.yaml: referenziert? → [ja: wo / nein]
□ grep packages/*.yaml: referenziert? → [ja: wo / nein]
□ .storage/lovelace: auf Dashboard? → [ja: welches / nein]
□ Template-Sensoren: als Quelle genutzt? → [ja: welche / nein]
□ Liste: Entity → referenziert in → ersetzen durch → [erstellt]
□ ALLE Referenzen ERST umgestellt? → [ja / nein — BLOCKER]
□ Nutzer-Freigabe für Löschung? → [ja / nein]
```

---

## 25. TASTER-KONVENTION (haus-weit)

### Standard-Belegung (4-Tasten-Dimmer)

| Taste | Aktion | Haus-weit identisch? |
|-------|--------|:----:|
| T1 short | Toggle (Licht on→off / off→on) | ✅ |
| T2 short | Dim heller (+20%) | ✅ |
| T2 long/repeat | Dim heller kontinuierlich (+5% pro Step) | ✅ |
| T3 short | Dim dunkler (-20%) | ✅ |
| T3 long/repeat | Dim dunkler kontinuierlich (-5% pro Step) | ✅ |
| T4 short | Konzentrieren (immer, aus jedem State) | ✅ |

### Toggle-Regel

**Toggle orientiert sich am physischen Licht-State, nicht am FSM-State.**

```
light.XX = on  → light.turn_off + FSM → MANUAL_OFF + Timer
light.XX = off → scene.turn_on (active_scene) + FSM → MANUAL_ON + Timer
```

Begründung: Der Nutzer sieht das Licht, nicht den `input_select`. Wenn FSM=ACTIVE aber Licht=off (Zigbee-Ausfall), muss der Toggle einschalten — nicht "ausschalten" weil die FSM ACTIVE sagt.

### T4 Konzentrieren

- Immer `scene.XX_konzentrieren` (hardcoded, nicht active_scene)
- Aus jedem State (keine State-Condition)
- → MANUAL_ON + Timer
- Haus-weit identisch: T4 = immer Konzentrieren, in jedem Raum

### Szenen bei Toggle-AN

T1 Toggle-AN nutzt `active_scene` (tageszeit-abhängig), NICHT Konzentrieren.
Nur T4 aktiviert Konzentrieren.

**Szenen-Zuordnung ist IMMER eine Phase-3-Rückfrage.** Nie eine Szene ohne Bestätigung einbauen.

---

## 26. DIMMING-OPTIONEN

### Pflicht-Rückfragen bei Dimming-Anfrage

Wenn der Nutzer "ich will Dimmen" sagt → Optionen präsentieren, nicht sofort bauen:

**1. Variante:**

| Variante | Short Press | Long Press | UX |
|----------|-------------|------------|----|
| A: Step-only | ±20% pro Druck | — | Einfach, 5 Stufen |
| B: Step + Continuous | ±20% pro Druck | Stufenlos halten | Wie physischer Dimmer |
| C: Nur Continuous | — | Stufenlos halten | Minimalistisch |

**2. FSM-Verhalten:** Nur Helligkeit ändern, oder Override (Timer-Cancel, State-Wechsel)?

**3. Step-Werte — Default vorschlagen, Nutzer bestätigt:**

```
"Dimming: kurz ±20%, lang ±5%. Passt das?"
→ Nutzer: "ja" → bauen
→ Nutzer: "kurz 25%, lang 10%" → anpassen → bauen
```

### Dimming-Kernregel: FSM-neutral

Standard-Verhalten (wenn Nutzer nichts anderes sagt):
- Dimmen verändert NUR die Helligkeit
- Kein timer.cancel, kein FSM-State-Wechsel, kein Action-Flag
- Licht bleibt im aktuellen State (ACTIVE, COOLDOWN, MANUAL_ON)
- Wenn Timer abläuft → Licht geht aus, egal welche Helligkeit
- Condition: `light.XX = on` (nicht FSM-State)

### Edge Case: Dim auf 0%

Manche Lampen (Hue) melden bei brightness=0 den State `off`. → `light_off` Trigger feuert → FSM reagiert (z.B. ACTIVE→MANUAL_OFF). Das ist gewolltes Verhalten: Nutzer hat auf 0 gedimmt = will Licht aus.

### Repeat-Events (Hue Dimmer)

Hue-Taster senden bei gehaltenem Druck alle ~400ms ein `repeat`-Event.
Bei 5% Schritten = ca. 8 Sekunden für 0→100%. Fühlt sich natürlich an.

---

## 27. SZENEN-ARCHITEKTUR

### DRY: Szene als Variable (nicht hardcoded)

Szenen-Logik gehört in den `variables:` Block — einmal berechnen, überall referenzieren:

```yaml
active_scene: >-
  {%- if is_day -%}scene.XX_RAUM_tag{%- else -%}scene.XX_RAUM_nacht{%- endif -%}
```

Dann überall: `entity_id: "{{ active_scene }}"`. Nicht denselben `choose`-Block an 3 Stellen kopieren.

### Tag/Nacht-Zeiten konfigurierbar

`input_datetime` für Tag-Start und Nacht-Start → Dashboard-konfigurierbar.
Nicht hardcoded `after: "04:00:00"` im Code.

### Szenen-Rückfrage-Pflicht

Bei jeder Taster-Änderung MUSS gefragt werden welche Szene aktiviert wird.
Nie die alte Szene übernehmen ohne Bestätigung — der Nutzer ändert den Taster ja gerade weil er etwas anders will.

### Szenen-Existenz prüfen

Vor dem Einbau einer Scene in den Code: `curl` auf die Entity. Wenn 404 → Nutzer fragen welche Szenen existieren. Nicht raten.

### Snapshot-Diagnose bei „kurz an, sofort wieder aus"

Wenn eine Szene das Licht kurz sichtbar verändert und direkt danach wieder auf AUS/alten Zustand springt,
nicht sofort die FSM verdächtigen. Zuerst den gespeicherten Szenen-Snapshot prüfen:

- Ist das Licht versehentlich mit `off` oder `brightness: 0` gespeichert?
- Enthält die Szene widersprüchliche Attribute?
- Wurde die Szene auf Basis eines Zwischenzustands neu gespeichert?

Regel: Erst Szeneninhalt verifizieren, dann FSM-Transitions debuggen.

---

## 28. EXTERNE APP-STEUERUNG

### Bekannte Einschränkung

| Aktion über externe App (Hue, HomeKit, Alexa) | Trigger feuert? | FSM merkt es? |
|-----------------------------------------------|:---:|:---:|
| Licht AUS | Ja (light_off) | Ja → MANUAL_OFF |
| Licht AN (war aus) | Ja (light_on) | Ja → MANUAL_ON |
| Szene wechseln (Licht war schon an) | **Nein** | **Nein** |
| Helligkeit ändern (Licht war schon an) | **Nein** | **Nein** |

Szene/Helligkeit ändern bei eingeschaltetem Licht wird von der FSM ignoriert und beim nächsten `scene.turn_on` überschrieben.

### Nutzer-Kommunikation

"Solange die Automatik läuft, steuert sie die Szene. Für manuelle Szenen: Taste 4 (Konzentrieren) oder Licht aus → wieder ein."

### Architektur-Entscheidung

Brightness-Change-Detection (Trigger auf `brightness` Attribut) ist machbar aber verdoppelt die Flag-Komplexität. Nur implementieren wenn Nutzer es explizit fordert. Für v2.2: **Option A — akzeptieren und dokumentieren.**

---

## 29. LÖSCHEN = ABHÄNGIGKEITS-CHECK (Design-Grundsatz)

Bevor eine Entity, ein Sensor, ein Helper oder eine Automation gelöscht wird:

```
1. GREP    Wo wird die Entity referenziert?
           automations.yaml, packages/*.yaml, .storage/lovelace, Template-Sensoren
2. LISTE   Entity → referenziert in → ersetzen durch
3. ZEIGEN  Liste dem Nutzer zeigen
4. ERST    Alle Referenzen umstellen
5. DANN    Entity löschen
```

**Nie löschen und hoffen dass nichts kaputtgeht.**

### Warum das Debugging beschleunigt

Ohne Check: Löschen → Restart → Entity unknown → Automation bricht → Debug → 30-60 Min.
Mit Check: Grep → Liste → Umstellen → Löschen → Restart → Läuft → 5 Min.

### Universelles Debug-Werkzeug

"Wer referenziert diese Entity?" ist die erste Frage bei jedem Problem:
- Single-Writer-Check (zwei Automationen am selben Aktor)
- Flag stuck (wo wird das Flag gelesen? → fehlender Reset sichtbar)
- Szene falsch (wo wird die Scene referenziert? → offene Stelle)
- Sensor löschen (nutzt eine Automation ihn noch?)

---

## 30. FLAG-WATCHDOG PATTERN

### Problem

`action_in_progress` Flag wird gesetzt vor `scene.turn_on`/`light.turn_off`. Reset kommt über `light_on`/`light_off` Trigger. Wenn Lampe nicht reagiert (Zigbee-Ausfall): Flag bleibt `on` → alle manuellen Events dauerhaft ignoriert.

### Lösung: Timer-basierter Watchdog

```yaml
timer:
  XX_RAUM_flag_watchdog:
    name: "XX Raum Flag Watchdog"
    icon: mdi:shield-alert
    duration: "00:00:30"

# Trigger
- trigger: state
  entity_id: timer.XX_RAUM_flag_watchdog
  from: active    # Pflicht (AP-TI)
  to: idle
  id: flag_watchdog_expired

# Bei JEDEM Flag-Setzen: Watchdog starten
- action: timer.cancel
  target: { entity_id: timer.XX_RAUM_flag_watchdog }
- action: timer.start
  target: { entity_id: timer.XX_RAUM_flag_watchdog }

# Bei Flag-Reset (light_on/light_off): Watchdog canceln
- action: timer.cancel
  target: { entity_id: timer.XX_RAUM_flag_watchdog }

# Watchdog-Branch (am Ende der choose-Liste, VOR Flag-Reset-Branches)
- conditions:
    - condition: trigger
      id: flag_watchdog_expired
    - condition: state
      entity_id: input_boolean.fsm_XX_RAUM_action_in_progress
      state: "on"
  sequence:
    - action: input_boolean.turn_off
      target: { entity_id: input_boolean.fsm_XX_RAUM_action_in_progress }
```

### Timing

**Empfehlung: 30s.** Hue Bridge Gruppenbefehl: typ. 200ms-3s, worst case 5s bei Netzwerk-Last. 10s ist zu aggressiv — Watchdog könnte Flag resetten bevor `light_on`/`light_off` ankommt. 30s ist sicher und löst trotzdem innerhalb einer halben Minute.

---

## 31. DEFAULTS UND RÜCKFRAGEN

### Grundsatz

LIA hat für gängige Parameter sinnvolle Defaults basierend auf Erfahrung. **Vorschlagen, nicht Optionen auflisten.**

```
"Dimming: kurz ±20%, lang ±5%. Passt das?"
→ Nutzer: "ja" → bauen
→ Nutzer: "kurz 25%, lang 10%" → anpassen → bauen

NICHT:
"Es gibt folgende Optionen:
  A) 10% — feinfühlig
  B) 20% — Kompromiss
  C) 25% — schnell
  D) ...
Was bevorzugt ihr?"
```

### Standard-Defaults

| Parameter | Default | Basis |
|-----------|---------|-------|
| Dim short | ±20% | 5 Drücke = voller Bereich |
| Dim long (pro Repeat) | ±5% | ~8s für 0→100% bei 400ms Intervall |
| Grace (PIR) | Totzeit + 60s | Datenblatt + Puffer |
| Cooldown | 180s (3 Min) | Erfahrungswert Wohnbereich |
| Manual-On | 600s (10 Min) | Override-Dauer |
| Manual-Off | 180s (3 Min) | Sperre nach manuellem Aus |
| Lux-Schwelle | 25 Lux (PIR) / 40 Lux (mmWave) | Grenzwert "zu dunkel" |
| Tag-Start | 04:00 | Frühaufsteher-Default |
| Nacht-Start | 20:00 | Abend-Default |
| Flag-Watchdog | 30s | Zigbee worst case + Puffer |

### Wirksamkeits-Hierarchie

Was LIA tatsächlich befolgt (Erfahrung aus 118 Learnings):

```
1. Explizite Regel im aktuellen Prompt  → wird befolgt
2. CLAUDE.md harte Regel               → wird meistens befolgt
3. Memory                              → wird manchmal befolgt
4. Playbook-Referenz                   → wird beim Lesen verstanden, beim Schreiben vergessen
```

Die kritischsten Regeln (AP-TI, AP-TI-2, AP-TF, AP-05, Fix-Freigabe, Pre-Flight, Abhängigkeits-Check) gehören in die CLAUDE.md, nicht nur ins Playbook.

---

*LIA_FSM_PLAYBOOK.md v2.5 — lily-agent | smarthomelily | GNU GPL v3*
*118 real-world learnings (multi-system field testing, 2026-03-17)*
