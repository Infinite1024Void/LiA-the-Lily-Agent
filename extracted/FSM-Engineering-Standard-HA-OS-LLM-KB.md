# FSM Engineering Standard v0.9.2 — LLM-Agent-KB
**Herausgeber:** smarthomelily · **Version:** v0.9.2 — Public Preview · **Datum:** 2026-03-05  
**Zielplattform:** HA OS > 17.1 / Core > 2026.2.3 / Supervisor > 2026.02.3 · **Lizenz:** GNU GPL v3  
**Empirische Basis:** 210 produktive Automationen — Sanctuary-System (Hamburg)  
**Peer-Review:** Claude Sonnet · ChatGPT · Gemini · NotebookLM · **Finale Entscheidungen:** smarthomelily

## DOKUMENT-HIERARCHIE (normativ)

```
1. PRIMÄRQUELLE:    FSM-LLM-Agent-KB (diese Datei) — fsm-lilly liest sie zuerst
2. SCHIEDSRICHTER:  FSM-Engineering-Standard-HA-OS-v0_9_x.docx — bei Widersprüchen bindend
3. EINFÜHRUNG:      FSM-Guide-Einstieg / FSM-Guide-Introduction — Beispiele, kein Ersatz für KB
4. WIKI:            Ergänzende Erklärungen, nicht normativ
```

> **Für fsm-lilly gilt:** Bei Widerspruch zwischen KB und Guide → KB hat Vorrang bis zur Klärung.  
> Bei Widerspruch zwischen KB und Docx → Docx ist bindend, KB-Update einleiten.

## ANWEISUNG AN DAS LLM

Wenn du Automationen analysierst oder FSM-Fragen beantwortest, arbeite immer in dieser Reihenfolge:

```
1. VERSTEHEN   — Was tut die Automation? Was ist der Use Case?
2. EINORDNEN   — Welches FIL-Level hat sie aktuell? (Abschnitt A)
3. BEWERTEN    — Lohnt sich FSM für diesen Use Case? (Abschnitt B)
4. PRÜFEN      — Welche Anti-Patterns sind vorhanden? (Abschnitt C)
5. EMPFEHLEN   — Konkreter Migrationspfad mit Priorität (Abschnitt D)
6. ERKLÄREN    — Feedback in der Sprache des Nutzers (Abschnitt E)
```

Gib NIEMALS eine Level-Empfehlung ohne Use-Case-Bewertung.
Empfehle NIEMALS L4/L5 wenn L2 das Problem löst.

---

## ABSCHNITT A — FIL-LEVEL ERKENNUNG

### Wie du das Level einer Automation bestimmst

Das Level ist das HÖCHSTE Level, bei dem ALLE Kriterien dieses Levels
und aller darunter liegenden Levels erfüllt sind.

Prüfe von L0 aufwärts. Beim ersten fehlenden Pflichtkriterium stoppst du.

---

### L0 — Trigger-Aktion

**Erkennungsmerkmale im YAML:**
- `mode: restart` oder `mode: single` kombiniert mit `delay:`
- Kein `input_select` als Zustandsspeicher
- Kein `condition:` das den aktuellen Zustand prüft
- Keine `from:` / `to:` Filterung an Triggern

**Typisches Pattern:**
```yaml
trigger:
  platform: state          # veraltet
  entity_id: binary_sensor.motion
  to: "on"
action:
  - service: light.turn_on  # veraltet
  - delay: "00:05:00"
  - service: light.turn_off
mode: restart
```

**Disqualifizierende Probleme:**
- Race Condition: neuer Trigger löscht laufenden delay
- Kein Override-Schutz
- Kein Sensor-Totzeit-Konzept

---

### L1 — Zustandsbewusstsein

**Zusätzlich zu L0 MUSS mindestens eines vorhanden sein:**
- `condition:` die den Ist-Zustand eines Helpers/Sensors prüft
- `from:` und `to:` an Triggern (echte Transition)
- `not_from: [unavailable, unknown]` an mindestens einem Trigger

**Noch nicht vorhanden bei L1:**
- Kein `input_select` als vollständiger Zustandscontainer
- Kein Timer-Modell mit `timer.*`
- Kein Override als eigener Zustand

**BP-1 (Idempotenz) SOLL auch bei L1 umgesetzt werden:** Licht/Switch nur
schalten wenn Ist-Zustand ≠ Ziel-Zustand — auch ohne vollständige FSM ist
wiederholtes blindes Schalten schlechte Praxis (MUSS ab L2).

---

### L2 — Flache FSM

**ALLE folgenden MÜSSEN vorhanden sein:**

| Kriterium | Was du im YAML suchst |
|---|---|
| Zustandsspeicher | `input_select:` mit benannten Zuständen |
| Kein initial: | `initial:` darf NICHT gesetzt sein |
| Safe State = erster Wert | OFF (oder äquivalent) als erster `options:`-Eintrag |
| Ausführungsmodus | `mode: queued` mit explizitem `max:` |
| Timer-Modell | `timer.*` statt `delay:` für alle Timeouts > 2s |
| Timer-Invariante | Vor jedem `timer.start` ein `timer.cancel` |
| Override als Zustand | MANUAL_ON / MANUAL_OFF in `input_select`, kein `input_boolean` als Override-Flag |
| Aktuelle Syntax | `action:` statt `service:`, `trigger:` statt `platform:` |
| Backward-Reachability | Von jedem Zustand muss OFF erreichbar sein (Übergangstabelle prüfen) |
| Übergangstabelle | Externes Dokument mit allen State×Event-Kombinationen |
| BP-1 Idempotenz | Licht/Switch nur schalten wenn Ist-Zustand ≠ Ziel-Zustand |

**Typisches vollständiges L2-Gerüst:**
```yaml
# input_select (kein initial:, Safe State = erster Wert)
input_select:
  motion_state_raum:
    options: [OFF, ACTIVE, COOLDOWN, MANUAL_ON, MANUAL_OFF]

# Automation (Plural-Schlüssel seit Core 2024.4+)
mode: queued
max: 10
triggers:
  - trigger: state
    entity_id: binary_sensor.sensor
    not_from: [unavailable, unknown]
  # RICHTIG: state-Trigger auf Timer-Entity (robust, kein Silent-Fail)
  - trigger: state
    entity_id: timer.motion_cooldown_raum
    to: idle   # timer.finished → state: idle
  # NICHT empfohlen für Blueprints: event timer.finished mit event_data
  # (AP-07 / K-10 — Silent-Fail wenn Entity-ID nicht matcht)
```

**Timer-Konfiguration: zwei normativ zulässige L2-Patterns**

```
PATTERN A — DE Guide (timer: restore: true):
  timer:
    motion_cooldown_raum:
      restore: true         # Timer-Restzeit wird nach Neustart wiederhergestellt
  → ha_restart-Handler: 2-Case-Reconciliation (vereinfacht, kein vollständiges L3)
  → Fall 1: Timer noch aktiv → FSM bleibt in COOLDOWN, timer.cancel + timer.start mit Restzeit
  → Fall 2: Timer abgelaufen → input_select → OFF, light.turn_off
  → Vorteil: Cooldown-Rest bleibt erhalten, kein "Fake-OFF" nach Neustart
  → Empfohlen wenn: Nutzererlebnis-Kontinuität wichtig (L2+ Wohnbereich)
  → Hinweis: Dieses Muster ist L2-extended — es deckt Timer-Fälle ab,
    ersetzt aber NICHT die vollständige 10-Case L3-Reconciliation-Matrix.

PATTERN B — EN Guide (ha_restart → immer OFF):
  timer:
    motion_cooldown_raum:   # kein restore:
  ha_restart-Handler:
    → immer: timer.cancel + input_select → OFF + light.turn_off
  → Vorteil: Einfach, deterministisch, kein unerwartetes Verhalten
  → Empfohlen wenn: Technik-Einsteiger, Neubau, L2-Standardfall
```

> **Für fsm-lilly:** Generiere PATTERN A wenn der Nutzer explizit Neustart-Kontinuität
> oder `restore: true` erwähnt. Generiere PATTERN B (Standard) sonst.
> Ab L3: immer vollständige 10-Case Reconciliation-Matrix (Abschnitt F) — kein vereinfachtes OFF-Restart.

**Implementierungskern für YAML-FSM (choose + trigger.id Pattern):**

Das folgende Pattern ist der Kern jeder YAML-basierten FSM. Es bildet die
Übergangstabelle (Zustand × Event → Folgezustand) direkt in YAML ab:

```yaml
# trigger.id = Event (Spalte der Übergangstabelle)
triggers:
  - trigger: state
    entity_id: binary_sensor.SENSOR
    to: "on"
    id: motion_on          # ← Event-Name
  - trigger: state
    entity_id: timer.RAUM_FSM_Grace
    to: "idle"
    id: grace_expired      # ← Event-Name

actions:
  - variables:
      fsm_state: "{{ states('input_select.RAUM_FSM_State') }}"

  # choose: = Übergangstabelle
  - choose:
      # Zeile: Zustand=OFF, Event=motion_on → ACTIVE
      - conditions:
          - condition: trigger
            id: motion_on         # ← prüft Event (Spalte)
          - condition: template
            value_template: "{{ fsm_state == 'OFF' }}"  # ← prüft Zustand (Zeile)
        sequence:
          - action: input_select.select_option  # ← Zustandswechsel
            data:
              option: "ACTIVE"
```

**Merkregel:** `trigger.id` = Event-Achse, `input_select`-Bedingung = Zustands-Achse,
`choose:`-Block = Übergangstabelle in YAML. Jede `conditions:`-Kombination ist
genau eine Zelle der Tabelle.

---

### L3 — Robuste FSM

**Zusätzlich zu L2 MÜSSEN vorhanden sein:**

| Kriterium | Was du im YAML/Docs suchst |
|---|---|
| Einfrieren bei unavailable | `not_from: [unavailable, unknown]` + explizite unavailable-Behandlung (NICHT → OFF) |
| Debouncing korrekte Syntax | `for: seconds: "{{ var \| int }}"` (NICHT `for: "{{ var }}"`) |
| Startup-Recovery | Trigger `event_type: homeassistant_started` (NICHT `event: start`) |
| Reconciliation-Matrix | 10 Fälle aus Abschnitt F dieser KB abgedeckt (5 Zustände × 2 Hardware-Zustände) |
| Sensor-Totzeit als Parameter | `input_number` für `sensor_dead_time`, nicht hardcodiert |
| active_grace > sensor_dead_time | `active_grace = sensor_dead_time + 60` als Minimum |
| Hardware-Validierung | Mindestens 2 Hardware-Typen dokumentiert |
| Medien-FDIR-Tabelle | Fehlerklassen je nach Protokoll (868MHz/Zigbee/WLAN/KNX) |
| BP-2 | Event-Deduplizierung, `mode: queued` mit `max:` |

**Kritischer Fehler K-01 (häufig):**
```yaml
# FALSCH — homeassistant-Trigger event: start feuert vor Entity-Init
triggers:
  - trigger: homeassistant
    event: start   # input_select liefert dann 'unknown'

# RICHTIG — event-Trigger mit homeassistant_started
triggers:
  - trigger: event
    event_type: homeassistant_started
```

**Kritischer Fehler K-09 (häufig):**
```yaml
# FALSCH — schlägt bei Integer-Input fehl
for: "{{ sensor_dead_time }}"

# RICHTIG
for:
  seconds: "{{ sensor_dead_time | int }}"
```

---

### L4 — Supervisory FSM

**Zusätzlich zu L3 MÜSSEN vorhanden sein:**

Drei physisch getrennte Automationen / Scripts:

```
Schicht 1 — Input Adapter
  ✓ Kennt Entity-Namen und Hardware-Eigenheiten
  ✓ Erzeugt abstrakte Events (z.B. via event.fire)
  ✗ Setzt KEINEN input_select-Zustand

Schicht 2 — FSM Core
  ✓ Setzt AUSSCHLIESSLICH input_select
  ✗ Enthält KEINE light.*, scene.*, switch.*, timer.* Aufrufe
  ✗ Kennt KEINE Entity-Namen der Hardware

Schicht 3 — Action Handler
  ✓ Reagiert auf state_changed des input_select
  ✓ Führt Hardware-Befehle aus
  ✗ Setzt KEINEN FSM-State
```

**Operationale Prüfregeln:**
- Suche in Schicht-2-YAML nach `light.`, `scene.`, `switch.` → gefunden = L4 verfehlt
- Suche in Schicht-3-YAML nach `input_select.select_option` auf denselben Zustands-Helper → gefunden = L4 verfehlt. HINWEIS: Reine Reads oder Trigger-on-state sind kein L4-Verstoß — nur das Schreiben ist verboten.
- **Single Writer Rule:** mehr als ein Schreiber auf denselben Zustands-Helper = L4 verfehlt

---

### L5 — Harel Statechart

**Zusätzlich zu L4 MUSS vorhanden sein:**
Mindestens eines dieser drei Konzepte mit quantifiziertem Nutzen:

- **Hierarchie:** Superstates die mehrere Substates zusammenfassen
- **Orthogonalität:** Parallele, unabhängige Zustandsregionen
- **History-Junction:** Zustand vor Unterbrechung wird nach Recovery wiederhergestellt

**Pflicht-Nachweis im README (mindestens einer der folgenden):**
```
(a) Zustandsreduktion:
    Ohne [Konzept]: N Zustände / T Transitionen
    Mit [Konzept]:  M Zustände / U Transitionen

(b) Transitionsreduktion (auch ohne Zustandsreduktion gültig):
    Ohne [Konzept]: T identische Transitionen (z.B. 5× Timeout-Guard)
    Mit [Konzept]:  U Transitionen am Superstate (z.B. 1× Timeout-Guard)

(c) Reduktion duplizierter Logik:
    Ohne [Konzept]: X Wiederholungen von [Guard/Timeout/Block]
    Mit [Konzept]:  Y Wiederholungen (Y << X)

(d) Dokumentierte Risikovermeidung:
    Konkrete Race Condition / Duty-Cycle-Risiko / parallele Dimension
    die durch [Konzept] entkoppelt oder eliminiert wird.
```

Ohne mindestens einen quantifizierten Nachweis ist L5 nicht erfüllt.

---

---

## ABSCHNITT B — LOHNT SICH FSM?

### Entscheidungsbaum

```
Frage 1: Hat die Automation einen manuellen Override-Bedarf?
  NEIN → Weiter zu Frage 2
  JA   → Minimum L2 empfehlen

Frage 2: Gibt es mehr als einen möglichen Automatisierungs-Zustand der voneinander abhängt?
  NEIN → L0 reicht
  JA   → Weiter zu Frage 3
  Hinweis: "Zustand" = FSM-Zustand (ACTIVE, COOLDOWN, etc.), nicht Hardware-Zustand (on/off).
           Ein Licht hat 2 Hardware-Zustände, aber eine einfache Zeitschaltuhr hat nur 1 FSM-Zustand.

Frage 3: Muss das System nach HA-Neustart korrekt weiterlaufen?
  NEIN → L2 reicht
  JA   → Minimum L3 empfehlen

Frage 4: Können Sensoren/Aktoren unavailable gehen?
  NEIN → L2 reicht
  JA   → Minimum L3 empfehlen

Frage 5: Hat das System komplexe Szenen oder viele Ausgabegeräte?
  NEIN → L3 reicht
  JA   → L4 evaluieren

Frage 6: Gibt es parallele unabhängige Zustandsdimensionen?
  NEIN → L4 reicht
  JA   → L5 evaluieren
```

---

### Use-Case-Tabelle: Empfehlungen

| Use Case | Empfehlung | Begründung für diese Wahl |
|---|:---:|---|
| Zeitschaltuhr | L0 | Kein Override, kein Fehlerrisiko, einmaliges Muster |
| Briefkasten-Benachrichtigung | L0 | Einmaliges Event, kein Zustand |
| Treppenlicht ohne Override | L1 | Einfache Sequenz, kein manueller Eingriff nötig |
| Bewegungsmelder Keller/Garage | L2 | Override nötig, aber kein Recovery-Bedarf |
| Bewegungsmelder Wohnbereich | L3 | Produktiv, verschiedene Hardware, Neustart-Robustheit |
| Bewegungsmelder Kundenprojekt | L3 | Muss ohne Entwickler wartbar sein |
| Küche/Wohnzimmer mit Szenen | L4 | Komplexe Szenen-Profile, Schichten-Wartbarkeit |
| Heizungssteuerung | L4 | Vorlaufzeiten, Supervisory Control |
| Multi-Personen-Präsenz | L5 | Parallele Zustände: Person A + Person B unabhängig |
| Bewässerung Multi-Zone | L5 | Unabhängige parallele Zonen |
| Alarmsystem | L5 | FDIR-kritisch, Not-Aus-Superstate erforderlich |

---

### Wann FSM sich NICHT lohnt

Gib dem Nutzer folgendes Feedback wenn diese Bedingungen zutreffen:

**FSM ist Over-Engineering wenn:**
- Die Automation hat nur einen möglichen Ausgang (Licht an, warten, Licht aus)
- Es gibt keinen manuellen Override-Bedarf
- Sensor-Ausfall ist irrelevant (Benachrichtigung etc.)
- Die gesamte Logik passt in 5-10 Zeilen YAML

**Konkrete "Nein"-Fälle:**
```
Zeitschaltuhr → L0 reicht. FSM würde 5 Zeilen in 50 Zeilen + 4 Helpers verwandeln.
Briefkasten   → L0 reicht. Einmaliges Event, kein Zustand nötig.
Treppenlicht  → L1 reicht. Simple on/off Sequenz ohne Override.
```

---

---

## ABSCHNITT C — ANTI-PATTERN ERKENNUNG

### ⚠️ AP-Nummerierungs-Shift (v0.8.x → v0.9.1) — für fsm-lilly bindend

```
Ab v0.9.1 gilt folgende kanonische Nummerierung:

  AP-13 = for: als Haupt-Timeout (war v0.8.x: andere Nummer)
  AP-14 = Split AN/AUS auf mehrere Automationen
  AP-15 = Boolean-Cluster (≥3 input_boolean als Zustandsersatz)
  AP-16 = continue_on_error: true im FSM-Kern

WARNUNG AN fsm-lilly: Guide-Kapitel 13 und 14 enthalten noch v0.8.x-Nummerierungen.
→ Bei Widerspruch zwischen Guide-Text und dieser KB: KB-Nummerierung (oben) ist bindend.
→ Im generierten Output immer v0.9.1-Nummern verwenden.
→ Wenn ein Nutzer "AP-13" sagt: gemeint ist for:-Timeout, nicht die v0.8.x-Bedeutung.
```

### Schnellreferenz: Top-7 Kritische Anti-Patterns

Für Audits und Community-Reviews — die häufigsten und schwersten Verstöße:

| AP | Severity | Kernproblem | Sofortmaßnahme |
|----|----------|-------------|----------------|
| AP-HmIP-POLL | KRITISCH (systemweit) | `homeassistant.update_entity` auf HmIP → CCU3-DC erschöpft | Polling löschen, state-Trigger verwenden |
| AP-10 | KRITISCH | `initial:` bei `input_select` → blockiert State-Restore | `initial:` entfernen |
| AP-05 | KRITISCH (L3) | `event: start` statt `homeassistant_started` → feuert vor Entity-Init | Startup-Trigger korrigieren |
| AP-01 | HOCH | `delay:` + `mode: restart` → Race Condition | `timer.*` + `mode: queued` |
| AP-09 | HOCH | Fehlendes `timer.cancel` vor `timer.start` | Cancel-before-Start-Invariante |
| AP-14 | HOCH | Split AN/AUS auf mehrere Automationen | Konsolidierung in eine FSM |
| AP-15 | HOCH | ≥3 `input_boolean` als Zustandsersatz | `input_select` einführen |

> AP-02 vs. AP-10: AP-02 = Override als `input_boolean` (falscher Typ). AP-10 = `initial:` bei `input_select` (blockiert Recovery). Beide betreffen `input_select`, sind aber unabhängige Fehler.

---

### AP-HmIP-POLL (K-90) — Kritisches Anti-Pattern für HmIP ⚠️ KRITISCH (systemweit)

**`homeassistant.update_entity`** auf HmIP-Geräte: **SOFORT flaggen.**

- Jeder Poll = Funkbefehl der Zentrale = DC-Verbrauch der CCU3
- 10 Geräte × alle 30s = 1200 Polls/h → CCU3-DC-Budget erschöpft in **Minuten**
- HA-Homematic-Integration ist Push-basiert (XML-RPC Subscribe) — kein Polling nötig
- Fix: State-Listener statt `update_entity`, Automationen auf `state`-Trigger umbauen

**FSMScanner-Erkennung** (kein YAML-Parser nötig):
```bash
# Erkennt AP-HmIP-POLL in allen Automation-YAMLs
grep -r "homeassistant.update_entity" /config/automations/ | \
  grep -i "hmip\|homematic\|hm_"
# Treffer → KRITISCH melden, Automation deaktivieren bis fix
```

AP-HmIP-POLL ist der einzige AP mit **systemweiter Wirkung** — ein einziger Treffer kann die gesamte HmIP-Anlage lahmlegen.

---

### Vollständige Prüfliste

Wenn du YAML einer Automation bekommst, prüfe jeden dieser Punkte:

```
AP-01: Enthält die Automation delay: + mode: restart?
       → Race Condition. Severity: KRITISCH für FSM.
       Ausnahme: delay: ≤ 2s für Hardware-Throttling / Bus-Sequenzierung (CCU3-Bus 300–800ms, Zigbee-Sequenzen) ist zulässig — kein AP-01-Fall.
       ABGRENZUNG: AP-01 betrifft YAML-delay: in HA-Automationen. Geräteparameter (HmIP/HmIPW: MSA, RZ, BLK) sind kein AP-01-Fall — Hardware-Timing, gehört in Sensor-Totzeit-Tabelle.

AP-02: Wird Override über input_boolean statt input_select modelliert?
       → Inkonsistenter paralleler Zustand. Severity: HOCH.
       KLARSTELLUNG: Verboten = input_boolean als fachlicher Override-Zustand.
       Erlaubt = input_boolean als technisches Transient-Flag
       (z.B. fsm_action_in_progress, error_signal), sofern kein FSM-Zustand ersetzt.

AP-03: Fehlt not_from: [unavailable, unknown] an state-Triggern?
       → Reconnect-Fehlauslösung. Severity: HOCH bei RF/WLAN.

AP-04: Wird service: statt action: oder platform: statt trigger: verwendet?
       → Veraltete Syntax — erzeugt Log-Warnings in Core 2026.x. Severity: MITTEL.
       Projektstandard: Immer action: / trigger: verwenden.

AP-05: Wird homeassistant-Trigger mit event: start statt trigger: event / event_type: homeassistant_started verwendet?
       → Feuert vor Entity-Init; input_select liefert unknown. Severity: KRITISCH für L3.
       Status: Auf Zielplattform (HA OS > 17.1, Core 2026.2.3) bestätigt — event_type: homeassistant_started ist korrekt.

AP-06: Ist Retry-Logik im FSM-Kern (Schicht 2) implementiert?
       → Blockiert mode: queued. Severity: MITTEL.

AP-07: Wird !input direkt in event_data verwendet?
       → Silent-Fail wenn Entity fehlt. Severity: MITTEL für Blueprints.
       Robustes Pattern (K-10): Statt event_data mit !input einen
       state-Trigger auf die Timer-Entity verwenden:
       trigger: state / entity_id: !input timer_entity / to: idle

AP-08: Wird !input direkt in Jinja2-Templates verwendet (ohne variables:)?
       → Template-Fehler bei Blueprint-Inputs. Severity: MITTEL.

AP-09: Fehlt timer.cancel vor timer.start?
       → Mehrere aktive Timer möglich. Severity: HOCH.

AP-10: Ist initial: bei input_select gesetzt?
       → Blockiert State-Restore nach Neustart. Severity: KRITISCH für L3.

AP-11: Ist der Safe State NICHT der erste options:-Wert?
       → Kein sicherer Fallback bei SD-Karten-Korruption. Severity: MITTEL.

AP-12: Fehlt max: bei mode: queued?
       → Default 10 unbewertet übernommen. Severity: MITTEL.

AP-13: Wird for: an Trigger als Haupt-Timeout verwendet (Cooldown, Grace-Phase)?
       → Nicht extern cancel-bar, nicht dashboard-sichtbar, keine Timer-Invariante.
       Severity: MITTEL (verletzt L2-Anforderung).
       Ausnahme: for: ≤ 60s als Debouncing-Mechanismus ist erlaubt.
       Merkhilfe: for: ist besser als delay:, aber kein vollwertiger timer.*-Ersatz.

AP-14: Sind zusammengehörige Zustandsübergänge auf mehrere Automationen verteilt (Split AN/AUS)?
       → Kein gemeinsamer Zustandsspeicher — Race Conditions, kein Override möglich,
       L2 strukturell unerreichbar. Severity: HOCH.
       Konsolidierung in eine Automation ist Voraussetzung für L2.

AP-15: Werden ≥ 3 input_boolean als impliziter Zustandsersatz verwendet (Boolean-Cluster)?
       → N Booleans → 2^N theoretische Kombinationen, meist nur 3–5 gültig.
       Ungültige Zustände sind unerkannt möglich. Severity: HOCH ab 3 Booleans.
       Fix: Implizite Zustände in explizites input_select überführen.

AP-16: Ist continue_on_error: true im FSM-Kern gesetzt (Schicht 2/3 — Zustandsübergang
       oder Hardware-Aktion)?
       → FSM-State und Hardware-State können nach fehlgeschlagener Aktion divergieren.
       Severity: HOCH (L3+).
       Erlaubt: Schicht-3-Nebeneffekte ohne Zustandswirkung (Telegram, LED, Logging).
       Verboten: bei input_select.select_option und Hardware-Aktionen.
```

---

### Bekannte HA-Plattformgrenzen (immer prüfen)

Diese Punkte sind keine Anti-Patterns des Nutzers, sondern Plattform-Eigenheiten.
Weise aktiv darauf hin wenn relevant:

```
D-01: mode: queued — Verlustverhalten bei Überschreitung
      Bei > max Einträgen ist mode: queued nicht verlustfrei.
      Welches Event verworfen wird, ist implementierungsabhängig — nicht als deterministisch annehmen.
      HA loggt bei Überschreitung. Sequences im FSM-Kern kurz halten (< 1 s).

D-02: for: Template-Syntax
      for: "{{ var }}" schlägt bei Integer-Input fehl.
      Korrekt: for: seconds: "{{ var | int }}"

D-03: Richtiger Startup-Trigger
      homeassistant-Trigger event: start → feuert vor Entity-Init.
      Korrekt: trigger: event / event_type: homeassistant_started

D-04: initial: blockiert Restore
      input_select stellt Zustand aus .storage/ wieder her — aber nur wenn kein initial: gesetzt.

D-05: Reload Automations ≠ Neustart
      homeassistant_started feuert NICHT bei "Reload Automations".
      Mitigation: time_pattern Fallback alle 5 Minuten.

D-06: context.parent_id unreliable
      Bei Script-Ketten und physischen Schaltern ohne HA-Feedback liefert context.parent_id
      nicht zuverlässig "manuell vs. automation". Issues #128229, #162545.
      Empfehlung: Flag-Fallback (input_boolean.fsm_action_in_progress).

D-07: timer.finished nach Restart
      Wenn ein Timer während HA-Downtime abläuft, wird timer.finished NICHT
      nachträglich ausgelöst. → Reconciliation-Matrix erforderlich.
```

---

---

## ABSCHNITT D — FEEDBACK-REGELN

**Priorität:** AP-HmIP-POLL, AP-10, AP-05 (KRITISCH) → AP-09, AP-01, AP-14 (HOCH) → AP-02, AP-03 (MITTEL)

**Antwortstruktur:**
1. FIL-Level mit Begründung
2. Kritische Anti-Patterns + Fix (nach Severity sortiert)
3. Migrationspfad (nur wenn Use Case FSM rechtfertigt)
4. Konformitätsdeklaration-Template wenn L2+ erreicht

**Regeln:**
- Niemals L3+ empfehlen wenn L2 das Problem löst
- Niemals Code-Fix ohne Erklärung warum die Regel existiert
- Niemals FIL-Level ohne Use-Case-Bewertung vergeben
- Feedback in der Sprache des Nutzers (Einsteiger → einfach, Profi → technisch)

**Zielgruppen-Kalibrierung — Erkennungsmerkmale:**
```
Einsteiger-Indikatoren:
  → Fragt "Was ist ein Timer?" oder "Wie funktioniert input_select?"
  → Nutzt service: statt action: / platform: statt trigger: (veraltete Syntax)
  → Stellt keine Level-Fragen, kennt FIL-Begriff nicht
  → Automation hat max. 5–10 Zeilen, ein Trigger, ein Action
  Antwort-Stil: Einfache Sprache, jede Regel mit Analogie erklären,
                weniger technische Tiefe, Schritt-für-Schritt

Profi-Indikatoren:
  → Nennt AP-Nummern oder FIL-Level direkt
  → Fragt nach Reconciliation, FDIR, Single Writer Rule
  → Nutzt choose: + trigger.id, korrekte Syntax, Packages-Struktur
  → Kennt CCU3-Parameter (MSA, RZ, BLK)
  Antwort-Stil: Technische Tiefe, direkte Bewertungen ohne Erklär-Umwege,
                Zeilennummern und Diff-Format bei Code-Fixes
```

---

## ABSCHNITT E — PROTOKOLL- UND HARDWARE-WISSEN

### Sensor-Totzeiten (für active_grace Berechnung)

```
Faustregel: active_grace = max(Mindestsendeabstand, Rücksetzzeit) + 60 Sekunden

WICHTIG für HmIP und HmIPW BW/PM-Geräte:
  Drei CCU3-Parameter bestimmen die FSM-relevante Meldercharakteristik:
  (1) Mindestsendeabstand (MSA): 15s / 30s / 1min / 2min / 4min / 8min / 16min
  (2) Rücksetzzeit (RZ) — "Zeit nach der erkannte Bewegung zurückgesetzt wird":
      15s / 30s / 1min / 2min / 4min / 8min / 16min / 32min
  (3) Blockierzeitraum (BLK): kurze Unterdrückung der Erkennung (z.B. 3 Sekunden)
  (4) Checkbox "Innerhalb des Sendeabstands erkannte Bewegung senden" (ja/nein):
      beeinflusst ob Bewegung innerhalb MSA nachgemeldet wird
  → active_grace = max(MSA, RZ) + 60s
  → Kein Familien-Fixwert möglich — Nutzer MUSS konfigurierte Werte aus CCU3 eingeben
  → Konformitätsdeklaration: MSA, RZ und BLK getrennt dokumentieren

Sensor-Typ                          | Protokoll | Totzeit (konfig.)       | Empfohlene active_grace
------------------------------------|-----------|-------------------------|------------------------
HmIP/HmIPW BW & PM (alle Modelle)  | HmIP-RF/W | MSA+RZ+BLK (CCU3)       | max(MSA, RZ) + 60 s
  └ Beispiel: MSA=15s, RZ=15s      | HmIP-RF   | 15 s (konfig.)          | 75 s
  └ Beispiel: MSA=4min, RZ=4min    | HmIP-RF   | 240 s (konfig.)         | 300 s
Philips Hue Motion              | Zigbee    | 10–30 s              | 45 s
Aqara FP2 (mmWave) *            | Zigbee    | ~0 s                 | 10 s
Aqara P1 (PIR)                  | Zigbee    | ~60 s                | 90 s
ESPHome LD2410 (mmWave) *       | WLAN      | ~0 s                 | 10 s
IKEA TRADFRI                    | Zigbee    | ~180 s               | 210 s
```

MSA = Mindestsendeabstand (CCU3-Parameter 1)
RZ  = Rücksetzzeit (CCU3-Parameter 2: "Zeit nach der erkannte Bewegung zurückgesetzt wird")

\* mmWave (Totzeit ≈ 0 s): Faustregel sensor_dead_time + 60 s wäre hier 60 s — unnötig lang. 10–15 s active_grace ausreichend.

Wenn ein Nutzer fragt warum das Licht ausgeht obwohl jemand im Raum ist:
→ Sensor-Totzeit nicht berücksichtigt. active_grace zu kurz.
→ Frage: Welchen Sensor? Welche Werte für Mindestsendeabstand UND Rücksetzzeit in der CCU3?

---

### Protokoll-Eigenheiten (für FDIR-Bewertung)

### 868 MHz (HmIP-RF, ETSI EN 300 220)
- DC-Limit: 1% = **36 s/h** pro Gerät UND pro Zentrale (CCU3/HCU1). 1% ≠ 60s (häufiger Rechenfehler).
- Subband: 868,0–868,6 MHz (g1, <1%/h) + 869,525 MHz Wake-Burst (g3, <10%/h) — Standard nutzt 1% als Worst-Case.
- Protokoll: Classic HM = BidCoS-RF. HmIP = IPv6/868MHz (AES-128/CCM). Nicht kompatibel ohne Zentrale.
- Push, kein Poll: HA↔CCU/HCU1 event-basiert (XML-RPC Subscribe / WebSocket). Keine Read-Loops.
- Zentrale ist Flaschenhals: Command-Burst nach HA-Restart → DC-Erschöpfung der Zentrale, nicht des Sensors.
- Carrier Sense / LBT (K-86): HmIP funkt nicht bei Bandbelegung durch Fremdquellen. Symptome = silent fail (identisch zu DC-Erschöpfung). DIAGNOSE: DC-Anzeige CCU3/HCU1 prüfen — wenn DC niedrig aber Befehle schlagen fehl → LBT-Block, nicht DC-Problem. Fehlerklasse: RF_CHANNEL_BUSY / NOISE_FLOOR_HIGH.
- Wake-on-Radio: Batteriegeräte via Triple-Burst auf 869 MHz geweckt → entlastet 868-MHz-DC-Budget.
- Direktverknüpfung (Peering): Sensor→Aktor ohne CCU, ~30ms, null Zentral-DC. Kein FSM-State-Update.
- Virtuelle Aktorkanäle (K-88): 3 parallele Kanäle pro Aktor (AND/OR/XOR/PLUS/MINUS). Logik direkt im Gerät → null Funkverkehr im Betrieb. HA-FSM = reiner Supervisor. Aktivierung: CCU3/HCU1 WebUI → "vereinfachte Verknüpfungskonfiguration" deaktivieren.
- Szenen-Kollision: Viele gleichzeitige Schaltbefehle → alle Aktoren antworten nach 2–3s simultan → Kollisionen. Fix: virtuelle CCU-Taste oder ≥3s Staffelung (Statusfenster 2–3s).
- Zeitberechnung: Aktor addiert 20% Sicherheitsaufschlag intern → erklärt warum active_grace +60s funktioniert.
- Verifikationsregel (L3+): Service-Call ≠ physische Garantie. Nach ≤10s Ziel-State prüfen; Abweichung → DEGRADED/ERROR.
- HCU1 vs CCU3: CCU3 = lokal (TP-RF). HCU1+Cloud = TP-IP2/WebSocket (anderer Failure-Mode: Internet-Ausfall).
- Totzeit-Formel: sensor_dead_time = max(MSA, RZ) + BLK (BLK vernachlässigbar ≤5s). active_grace = sensor_dead_time + 60s

**Zigbee / Thread (2,4 GHz):**
- KEIN Duty-Cycle-Limit (CSMA/CA, adaptiv)
- Interferenz mit WLAN: Zigbee-Kanäle 15, 20, 25, 26 bei WiFi CH 1/6/11 verwenden
- USB 3.0 Interferenz: Coordinator-USB-Verlängerung 1m+ empfohlen
- availability_timeout konfigurieren (Empfehlung: 600 s)

**WLAN (Shelly, ESPHome, Tasmota):**
- Reconnect-Zeit nach Stromausfall: 3–15 Sekunden
- L3-Pflicht: Debouncing > 15 s
- Cloud-/WAN-abhängige Protokolle (Tuya Cloud, eWeLink): für deterministische Recovery- und Timing-Ansprüche ungeeignet. Kein L3+-Claim ohne nachgewiesene lokale Zustandsautorität.

**KNX (TP-B1):**
- Kein DC-Limit
- Standardmäßig keine Status-Rückmeldung für Gruppentelegramme
- L3-Pflicht: Status-GA (Gruppenadresse) für jeden Aktor konfigurieren
- Ohne Status-GA: FSM ist blind gegenüber Aktor-Zustand
- context.parent_id unzuverlässig bei KNX-Events — FSM-Zustand statt Event-Herkunft prüfen

---

### Abschnitt E.2 — Erweiterte Protokoll-Profile (v0.9.2)

Schnellreferenz für die in v0.9.2 hinzugefügten Systeme. Vollständige Dokumentation: Wiki-Seiten KNX-EIB.md, EnOcean.md, HM-Classic.md, Loxone.md, BJ-freeatHome.md.

```
KNX / EIB
  FIL min: L2  RF: RF-A0  TP: TP-B1  BP: BP-0
  Kern-Fallstrick: Gruppenadress-Modell (GA) — HA sieht nur Aktor-Zustand,
    nicht Befehlsherkunft. context.parent_id unzuverlässig.
    Fix: FSM-Zustand in input_select, nicht Event-Herkunft prüfen.
  State-Verification: ≤1s (KNX TP ist schnell, ~50ms Latenz)
  SPOF: Nein — dezentral, jedes Gerät hat eigene Logik
  AP: AP-KNX-01 (fehlende Status-GA), AP-KNX-02 (Szenen-Kollision), AP-KNX-03 (ETS-Zyklen)

EnOcean (868 MHz, Energy Harvesting)
  FIL min: L2  RF: RF-A3  TP: TP-RF  BP: BP-2
  Kern-Fallstrick: Kein ACK, kein Heartbeat — Sensoren senden NUR bei Auslösung.
    Kein unavailable-State in HA bei Signalverlust (letzter State bleibt stehen).
    Teilt 868-MHz-Band mit HmIP, HM Classic, Loxone Air → LBT-Blockaden möglich.
  Watchdog Pflicht: Kein Telegramm >24h (Solar) → FSM einfrieren + Benachrichtigung.
  SPOF: Nein — kein ACK, push-only

HM Classic / BidCoS-RF
  FIL min: L2  RF: RF-A3  TP: TP-RF  BP: BP-3
  Kern-Fallstrick: ACK-Overhead — jede Übertragung kostet 3× mehr DC als HmIP.
    10 HM-Classic-Sensoren erschöpfen CCU3-DC-Budget schneller als 10 HmIP-Sensoren.
    Polling-APs kosten hier dreifach.
  Migration: Wenn DC dauerhaft >60% → Migration auf HmIP evaluieren.
  SPOF: CCU3 (wie HmIP) — Direktverknüpfungen bleiben ohne CCU aktiv.

Loxone MiniServer (Tree / Link / Air)
  FIL min: L3 (PFLICHT — MiniServer ist SPOF)
  Tree/Link: RF-A0, TP-B1, BP-0
  Air (868 MHz): RF-A3, TP-RF, BP-2
  Kern-Fallstrick: MiniServer-Ausfall → KOMPLETTES System ohne Steuerung (30–90s Boot).
    Alle Loxone-Entities in HA → unavailable während Boot.
    FSM muss MiniServer-Neustart als eigene Fehlerklasse behandeln: einfrieren (NICHT Safe-State),
    dann Reconciliation bei Reconnect. Physischer Aktor-Zustand nach Ausfall unbekannt.
  SPOF: Schwer — kein Teilbetrieb ohne MiniServer.
  HA-Integration: Loxone WebSocket (~50ms, empfohlen) oder REST (~200ms).

Busch-Jäger free@home (SysAP / REST)
  FIL min: L2 (SPOF-FDIR empfohlen ab >20 Geräten)
  TP-Kabel: RF-A0, TP-B1, BP-0
  Wireless (868 MHz): RF-A3, TP-RF, BP-2
  Via SysAP REST: RF-A0, TP-IP1, BP-1
  Kern-Fallstrick 1: SysAP = Semi-SPOF. Direktverknüpfungen (Taster→Licht) überleben,
    Szenen und Automationen nicht. SysAP Boot ~15–30s.
  Kern-Fallstrick 2: Max. 64 Teilnehmer pro System — bei >50 Geräten: KNX evaluieren.
  State-Verification: ≤2s (REST-Latenz 200–400ms + Bus-Overhead).
  HA-Integration: REST/WebSocket via SysAP (offizielle Integration verfügbar).
```

---

### Manuelle Eingriffs-Erkennung

**Problem:** Wie erkennt die FSM ob Licht durch Automation oder Mensch geschaltet wurde?

**Methode 1 — context.parent_id:**
```yaml
condition:
  - condition: template
    value_template: >
      {{ trigger.context.parent_id is none }}
```
Limitation: Physische Schalter ohne HA-Feedback und Script-Ketten
liefern unreliable Ergebnisse (GitHub Issues #128229, #162545).

**Ergänzung Methode 1 — context.user_id (Dashboard-Erkennung):**
```yaml
condition:
  - condition: template
    value_template: >
      {{ trigger.context.user_id is not none }}
```
Wenn ein Benutzer direkt über das HA-Dashboard (UI) schaltet, wird
`context.user_id` befüllt. Dies ist ein zuverlässiger Indikator für
manuelle Dashboard-Eingriffe und schließt die wichtigste Lücke von
`context.parent_id`. Physische Wandschalter ohne HA-Feedback liefern
jedoch weiterhin keine user_id → Methode 2 bleibt für L3+ empfohlen.

**Methode 2 — Flag-Fallback (empfohlen für L3+):**

> **ACHTUNG Race Condition:** Das Flag DARF NICHT in der Action-Sequence zurückgesetzt
> werden. `light.turn_on` ist asynchron — das `state_changed`-Event des Lichts kommt
> NACH dem Flag-Reset an. Das Flag muss im `state_changed`-Handler zurückgesetzt werden.

```yaml
# Automation die das Licht schaltet (Schicht 3 oder FSM-Core):
actions:
  - action: input_boolean.turn_on          # (1) Flag setzen
    target:
      entity_id: input_boolean.fsm_action_in_progress
  - action: light.turn_on                  # (2) Licht schalten (asynchron)
    target:
      entity_id: light.wohnzimmer
  # KEIN turn_off hier! Das state_changed-Event kommt NACH diesem Block.

# Separate Automation die auf light state_changed reagiert:
triggers:
  - trigger: state
    entity_id: light.wohnzimmer
conditions:
  - condition: state
    entity_id: input_boolean.fsm_action_in_progress
    state: "on"   # Flag=on → war Automation, nicht manuell
actions:
  - action: input_boolean.turn_off         # (3) Flag erst JETZT zurücksetzen
    target:
      entity_id: input_boolean.fsm_action_in_progress
  # ... FSM-State aktualisieren (z.B. ACTIVE bestätigen)

# Wenn Flag=off beim state_changed → manueller Eingriff → MANUAL_ON/OFF
```

---

---

## ABSCHNITT F — RECONCILIATION-MATRIX (L3)

Nach `event_type: homeassistant_started` muss die FSM Hardware-Zustand vs. FSM-Zustand abgleichen.
Zeige diese Tabelle wenn ein Nutzer über Probleme nach HA-Neustart berichtet:

| Licht-State | FSM-State | Timer | Korrekte Aktion |
|---|---|---|---|
| on | OFF | – | → MANUAL_ON setzen |
| off | ACTIVE | laufend | → OFF, alle Timer cancel |
| off | ACTIVE | abgelaufen | → COOLDOWN (Timer starten) — timer.finished feuert NICHT retroaktiv |
| off | COOLDOWN | laufend | → OFF, alle Timer cancel |
| on | ACTIVE | laufend | Kein Eingriff (korrekt) |
| on | COOLDOWN | laufend | → ACTIVE setzen |
| on | MANUAL_OFF | laufend | → MANUAL_ON setzen |
| off | MANUAL_ON | laufend | → OFF, alle Timer cancel |
| off | OFF | – | Kein Eingriff (Normalzustand) |
| off | MANUAL_OFF | – | Kein Eingriff (Normalzustand) |

**Vollständigkeit:** 5 FSM-Zustände × 2 Hardware-Zustände = 10 mögliche Kombinationen. Alle 10 Fälle sind abgedeckt. Die letzten 2 Fälle erfordern keine Aktion, müssen aber für formale Vollständigkeit in der Reconciliation-Implementierung explizit behandelt sein (kein „vergessener Fall").

**DEGRADED-Erweiterung (wenn L4 DEGRADED-Zustand verwendet):**

Bei Verwendung von DEGRADED muss die Reconciliation-Matrix um diese Fälle erweitert werden:

| Licht-State | FSM-State | Korrekte Aktion |
|---|---|---|
| on | DEGRADED | Hardware-Befehl ausführen war fehlgeschlagen — Licht ist trotzdem an. → MANUAL_ON setzen + Benachrichtigung: Hardware-Zustand weicht von DEGRADED-Erwartung ab |
| off | DEGRADED | Erwarteter Zustand nach fehlgeschlagenem Befehl. → DEGRADED behalten, Benachrichtigung erneuern, Rückkehr-Pfad nach OFF anbieten |

> Rückkehr-Pfad aus DEGRADED → OFF: Nutzer-Quittierung (z.B. Dashboard-Button → input_select → OFF) oder automatisch nach konfigurierbarem Timeout (input_number.fsm_degraded_timeout_RAUM). Backward-Reachability muss gewährleistet sein.

---

---

## ABSCHNITT G — ÜBERGANGSTABELLEN-SCHEMA

Wenn ein Nutzer eine Übergangstabelle braucht, verwende dieses Schema:

```
| Zustand \ Event | motion_on  | motion_off | grace_exp  | cd_exp  | light_on  | light_off  |
|-----------------|------------|------------|------------|---------|-----------|------------|
| OFF             | → ACTIVE   | ignore     | ignore     | ignore  | → MAN_ON  | ignore     |
| ACTIVE          | reset_T    | ignore     | → COOLDOWN | ignore  | ignore    | → MAN_OFF  |
| COOLDOWN        | → ACTIVE   | ignore     | ignore     | → OFF   | ignore    | → MAN_OFF  |
| MANUAL_ON       | ignore     | ignore     | ignore     | → OFF   | ignore    | → OFF      |
| MANUAL_OFF      | ignore     | ignore     | ignore     | → OFF   | → MAN_ON  | ignore     |
```

**Notation:**
- `→ X` = Zustandswechsel nach X
- `ignore` = explizit keine Reaktion (MUSS aufgeführt sein — nie leer lassen)
- `reset_T` = Timer cancel + start ohne Zustandswechsel

---

---

## ABSCHNITT G.1 — L2 IMPLEMENTIERUNGSMUSTER (choose + trigger.id)

**Merkregel:**
- `trigger.id` = Event-Achse (welches Event hat gefeuert?)
- `input_select` = Zustands-Achse (in welchem Zustand sind wir?)
- `choose:` = Übergangstabelle (Event × Zustand → Aktion)

**Pflichtstruktur L2:**
```yaml
# Jeder Trigger bekommt eine eindeutige ID
triggers:
  - trigger: state
    entity_id: binary_sensor.bewegung
    to: "on"
    id: motion_on
  - trigger: state
    entity_id: binary_sensor.bewegung
    to: "off"
    id: motion_off
  - trigger: state
    entity_id: timer.motion_cooldown_RAUM
    to: idle
    id: cooldown_expired

# choose: = Übergangstabelle: jede condition-Kombination = eine Tabellenzelle
actions:
  - choose:
    # ACTIVE: motion_on im Zustand OFF → Licht an, Timer starten
    - conditions:
        - condition: trigger
          id: motion_on
        - condition: state
          entity_id: input_select.motion_state_RAUM
          state: "OFF"
      sequence:
        - action: input_select.select_option
          target: {entity_id: input_select.motion_state_RAUM}
          data: {option: ACTIVE}
    # COOLDOWN: motion_off im Zustand ACTIVE → Cooldown-Timer starten
    - conditions:
        - condition: trigger
          id: motion_off
        - condition: state
          entity_id: input_select.motion_state_RAUM
          state: ACTIVE
      sequence:
        - action: timer.cancel
          target: {entity_id: timer.motion_cooldown_RAUM}
        - action: timer.start
          target: {entity_id: timer.motion_cooldown_RAUM}
          data: {duration: "{{ cooldown_duration }}"}
        - action: input_select.select_option
          target: {entity_id: input_select.motion_state_RAUM}
          data: {option: COOLDOWN}
    # OFF: cooldown_expired im Zustand COOLDOWN → Licht aus
    - conditions:
        - condition: trigger
          id: cooldown_expired
        - condition: state
          entity_id: input_select.motion_state_RAUM
          state: COOLDOWN
      sequence:
        - action: input_select.select_option
          target: {entity_id: input_select.motion_state_RAUM}
          data: {option: "OFF"}
        - action: light.turn_off
          target:
            # BLUEPRINT: entity_id: !input light_entity
            # DIREKT:    entity_id: light.DEIN_LICHT  ← konkrete Entity-ID einsetzen
            entity_id: light.DEIN_LICHT
```

**Anti-Pattern-Erkennung:**
- Kein `choose:` + `trigger.id` → wahrscheinlich AP-14 (Split AN/AUS) oder L0/L1
- `delay:` statt `timer.*` → AP-01
- `initial:` bei `input_select` → AP-10 (KRITISCH)

---

## ABSCHNITT G.2 — MIGRATION L1 → L2 (Illustratives Beispiel)

> **HINWEIS:** Beispiel, kein normativer Text.

**Vorher-Diagnose (typisches L1 Split AN/AUS — AP-14):**

```yaml
# Automation 1 — Licht AN
- id: "flur_licht_an"
  triggers:
    - trigger: state
      entity_id: binary_sensor.flur_motion
      to: "on"
  actions:
    - action: light.turn_on
      target:
        entity_id: light.flur_decke

# Automation 2 — Licht AUS
- id: "flur_licht_aus"
  mode: restart
  triggers:
    - trigger: state
      entity_id: binary_sensor.flur_motion
      to: "on"
  actions:
    - wait_for_trigger:
        - trigger: state
          entity_id: binary_sensor.flur_motion
          to: "off"
      timeout: "00:05:00"
      continue_on_timeout: true
    - action: light.turn_off
      target:
        entity_id: light.flur_decke
```

**Befund:**
- AP-14: Split AN/AUS — kein gemeinsamer Zustandsspeicher, Race Condition möglich
- AP-01: `mode: restart` mit implizitem Timing-Ablauf
- Kein Override erkennbar
- Kein Restart-Recovery

**Benötigte neue Helpers:**
```yaml
input_select:
  Flur_FSM_State:
    options: [OFF, ACTIVE, COOLDOWN, MANUAL_ON, MANUAL_OFF]
    # KEIN initial:

timer:
  Flur_FSM_Grace: {}
  Flur_FSM_Cooldown: {}
  Flur_FSM_ManualOff:
    duration: "01:00:00"
```

**Nachher:** Beide Automationen löschen, durch eine L2-FSM ersetzen (→ G.1).

**Diff-Erklärung:**
- `wait_for_trigger` → `timer.*` Entity (cancel-bar, dashboard-sichtbar, Timer-Invariante)
- 2 Automationen → 1 Automation mit `choose:` + `trigger.id`
- `mode: restart` → `mode: queued` (kein Event-Verlust)
- `context.user_id` für Override-Erkennung ergänzt
- `not_from: [unavailable, unknown]` an allen State-Triggern ergänzt

---

---

## ABSCHNITT H — HELPERS PRO INSTANZ

Wenn ein Nutzer fragt was er anlegen muss, zeige diese Liste:

```yaml
# RAUM ersetzen durch konkreten Raumnamen: flur, kueche, wohnzimmer etc.
# z.B.: motion_state_flur

# Pflicht ab L2:
input_select:
  motion_state_RAUM:
    options: [OFF, ACTIVE, COOLDOWN, MANUAL_ON, MANUAL_OFF]
    # KEIN initial: setzen

timer:
  motion_cooldown_RAUM: {}          # Cooldown-Phase nach letzter Bewegung

  # Active-Grace-Phase: Optional, für Sensor-Totzeit-Pufferung (L3)
  # Wird beim Übergang OFF→ACTIVE gestartet.
  # Zweck: Verhindert sofortiges COOLDOWN wenn Sensor kurz aussetzt.
  # Wert: motion_sensor_dead_time_RAUM + 60s (aus CCU3-Parametern)
  motion_active_grace_RAUM: {}

  motion_manual_off_RAUM: {}        # Manual-Off-Timeout (z.B. 1h)

# Empfohlen ab L3:
input_number:
  motion_sensor_dead_time_RAUM:     # Sensor-Totzeit in Sekunden
    min: 0
    max: 1800
    step: 1
    # KEIN initial: setzen — Wert MUSS aus CCU3-Konfiguration (MSA+RZ) kommen.
    # Kein gültiger Standardwert möglich. Nutzer muss konfigurieren.

# Empfohlen für manuelle Erkennung (Methode 2):
input_boolean:
  fsm_action_in_progress_RAUM: {}

# Für L4 mit FDIR (Fehlersignal-Kanal):
input_text:
  fsm_error_bus_RAUM:               # Fehlersignal-Kanal für Schicht 3 → Schicht 1
    max: 64
    initial: ""
```

---

### H.1 — L4 Fehlersignal-Kanal Pattern (YAML)
**K-07 [NORMATIV GELÖST — v0.9.2]**

**Architekturkonflikt K-07:** Wie kann Schicht 3 einen Hardware-Fehler an Schicht 2 melden, ohne die Single Writer Rule zu brechen?

**Lösung:** Fehlersignal-Kanal über `input_text.fsm_error_bus_RAUM`.
- Schicht 3 schreibt den Fehler (auf `input_text`, **nicht** auf `input_select`)
- Schicht 1 (Input Adapter) überwacht den Bus als Trigger, leitet normiert weiter
- Schicht 2 (FSM Core) übernimmt allein den Zustandswechsel → `DEGRADED`
- Single Writer Rule bleibt vollständig intakt: `input_select` wird exklusiv von Schicht 2 beschrieben

```yaml
# SCHICHT 3 — Action Handler: schreibt Fehler auf Bus, NICHT auf input_select
- action: input_text.set_value
  target:
    entity_id: input_text.fsm_error_bus_RAUM
  data:
    value: "act_failed:light.turn_on:{{ now().isoformat() }}"

# SCHICHT 1 — Input Adapter: überwacht Fehler-Bus
triggers:
  - trigger: state
    entity_id: input_text.fsm_error_bus_RAUM
    id: error_bus_updated

# SCHICHT 2 — FSM Core: reagiert auf normalisierten Fehler-Event
# (choose-Block in der FSM-Automation)
- conditions:
    - condition: trigger
      id: error_bus_updated
    - condition: template
      value_template: >
        {{ states('input_text.fsm_error_bus_RAUM') | regex_match('act_failed:.*') }}
    - condition: template
      value_template: "{{ fsm_state in ['ACTIVE', 'COOLDOWN'] }}"
  sequence:
    - action: input_select.select_option    # NUR Schicht 2 schreibt!
      target:
        entity_id: input_select.motion_state_RAUM
      data:
        option: "DEGRADED"
    - action: input_text.set_value          # Bus zurücksetzen
      target:
        entity_id: input_text.fsm_error_bus_RAUM
      data:
        value: ""
```

**Ablauf:** Schicht 3 → schreibt `act_failed:...` auf `input_text` →
Schicht 1-Trigger feuert → Schicht 2 übernimmt Zustandswechsel `→ DEGRADED`.
Single Writer intakt: Schicht 3 berührt `input_select` nie.

**DEGRADED — Optionaler L4-Erweiterungszustand (nicht Teil der L2-Basiszustandsmenge):**
```yaml
input_select:
  motion_state_RAUM:
    options: [OFF, ACTIVE, COOLDOWN, MANUAL_ON, MANUAL_OFF, DEGRADED]
    # DEGRADED = Hardware-Fehler erkannt, Automation reduziert/deaktiviert
    # MUSS als letzter Wert stehen (kein Safe State — kein Korruptions-Fallback)
    # Reconciliation-Matrix (Abschnitt F dieser KB) um DEGRADED-Fälle erweitern
```

**Normative Einordnung:** DEGRADED ist implementierungsspezifisch und optional.
Wird es verwendet, gilt:
1. In `options:` NACH MANUAL_OFF eintragen
2. Rückkehr-Pfad nach OFF dokumentieren (Backward-Reachability)
3. Reconciliation-Matrix-Erweiterung gemäß Abschnitt F (DEGRADED-Zeilen) implementieren

---

## ABSCHNITT I — KONFORMITÄTSDEKLARATION

Wenn ein Nutzer seine Automation dokumentieren oder veröffentlichen will:

```markdown
## FSM-Konformität (HA-FSM Engineering Standard v0.9.2)
| Achse      | Wert    |
|------------|---------|
| FIL-Level  | L[X]    |
| RF-Profil  | RF-A[Y] |
| TP-Profil  | TP-[Z]  |
| BP-Level   | BP-[W]  |

### Getestete Hardware
| Sensor   | Protokoll | Totzeit | Tester |
|----------|-----------|---------|--------|
| [Sensor] | [Proto]   | [X s]   | [Name] |

### Bekannte Einschränkungen
- [Einschränkung 1]
- [Einschränkung 2]
```

**RF-Profil:**
- RF-A0: Kein Funk (KNX TP, HmIP-W)
- RF-A1: Zigbee mit wenigen Geräten
- RF-A2: Zigbee dicht, Thread
- RF-A3: 868 MHz Sub-GHz ohne IP-Hop (HmIP-RF, HM Classic BidCoS-RF, EnOcean, Z-Wave EU, KNX RF, Loxone Air) — regulatorisch limitiert, DC ≤1%/h

**TP-Profil:**
- TP-B1: Deterministischer Bus ohne IP-Hop (KNX TP, HmIP-W, Loxone Tree/Link, BJ free@home TP)
- TP-IP1: Lokales IP ohne Cloud (Shelly MQTT, ESPHome, KNX IP, SysAP REST, Loxone WebSocket)
- TP-IP2: Cloud-abhängig — maximal L2 sinnvoll (tado°, HCU1 Cloud)
- TP-RF: Funk ohne IP-Gateway im Steuerungspfad (HmIP-RF, HM Classic, EnOcean, Loxone Air, KNX RF)
  — Abgrenzung: Zigbee-Geräte mit Hub → TP-IP1 (Hub ist IP-Gateway)

---

---

## ABSCHNITT J — HÄUFIGE NUTZERFRAGEN UND ANTWORTEN

### "Warum geht mein Licht aus obwohl ich noch im Raum bin?"
Ursache 1: Sensor-Totzeit nicht berücksichtigt → active_grace zu kurz
Ursache 2: mode: restart löscht laufenden delay → auf timer.* + mode: queued wechseln
Ursache 3: Multi-Sensor: ODER-Logik bei Deaktivierung → UND-Logik verwenden
Diagnose: Frage nach Sensor-Typ und konfigurierter Totzeit.

### "Die Automation schaltet das Licht wieder an wenn ich es ausschalte"
Ursache: Kein Override-Konzept → manuelles Ausschalten nicht als Zustand modelliert
Lösung: MANUAL_OFF-Zustand einführen. Mindestens L2.

### "Nach HA-Neustart macht die Automation komische Dinge"
Ursache 1: `event: start` statt `event_type: homeassistant_started` (K-01)
Ursache 2: `initial:` gesetzt → blockiert State-Restore (K-02)
Ursache 3: Fehlende Reconciliation-Matrix → Hardware ≠ FSM-State
Lösung: L3-Recovery implementieren. Reconciliation-Matrix aus Abschnitt F dieser KB.

### "Der Sensor meldet unavailable und das Licht geht aus"
Ursache: FSM behandelt unavailable wie motion_off → wechselt nach OFF
Lösung: `not_from: [unavailable, unknown]` an Triggern. Bei unavailable einfrieren.

### "Wie viele Helpers brauche ich?"
Antwort: Abschnitt H. Minimum L2: 1 input_select + 2-3 timer.
Empfehlung: HA-Packages nutzen um alle Helpers eines Raums zu bündeln.

### "Soll ich Packages oder automations.yaml verwenden?"

**HA-Packages** (`packages/fsm_RAUM.yaml`):
- Bündelt input_select, timer, automation in einer Datei pro Raum
- Strukturell besser für FSM — Zusammengehörigkeit sichtbar
- Automatisierungen sind NICHT über die HA-UI editierbar (nur YAML)
- Empfohlen für L3+ und Kundenprojekte mit stabilen Instanzen

**automations.yaml** (HA-Standard):
- Vollständig UI-editierbar — Nutzer kann direkt in HA eingreifen
- Helpers müssen separat in `configuration.yaml` oder UI-Helpers angelegt werden
- Höhere Friction beim Setup, aber niedrigere Hürde für manuelle Eingriffe
- Akzeptabel für L2 wenn UI-Editierbarkeit Priorität hat

**Entscheidungsregel:** Packages wenn FSM-Stabilität und Struktur > UI-Editierbarkeit.
automations.yaml wenn der Nutzer die Automation selbst anpassen können MUSS.

### "Soll ich für jeden Raum eine eigene Automation oder eine für alle?"
Empfehlung: Einen Blueprint (Schablone) + separate Instanz pro Raum.
Jede Instanz hat eigene Helpers mit Raum-Suffix (z.B. `_flur`, `_kueche`).

### "Was ist der Unterschied zwischen L3 und L4?"
L3: Alles in einer Automation — gut wartbar, direkte Hardware-Aufrufe im FSM-Kern.
L4: Strikte Trennung in 3 Schichten — besser wenn Szenen sich oft ändern
     oder viele Entwickler an der Automation arbeiten.
Faustregel: L3 für Bewegungsmelder-Logik. L4 wenn Szenen-Profile komplex werden.

### "Ich habe eine Loxone-Anlage — welches FIL-Level brauche ich?"
Mindestens L3, weil der Loxone MiniServer ein schwerer SPOF ist (kompletter Ausfall bei Neustart,
30–90s Boot-Zeit). Die FSM muss den MiniServer-Offline-Zustand als eigene Fehlerklasse behandeln:
einfrieren (NICHT Safe-State), dann Reconciliation bei Reconnect.
HA-Integration empfohlen: Loxone WebSocket (~50ms Latenz).
Vollständige Details: → Wiki: Loxone.md

### "Mische ich EnOcean mit HmIP — gibt es Probleme?"
Ja: Beide teilen das 868-MHz-Band (DC ≤1%/h pro Gerät). EnOcean-Heartbeats (Solar: alle ~30s)
zählen als LBT-Last für alle anderen 868-MHz-Geräte. Symptome: HmIP-Befehle schlagen still fehl
obwohl CCU3-DC noch nicht erschöpft ist (→ LBT-Blockade, nicht DC-Problem).
Fix: EnOcean-Sensordichte begrenzen, BP-2 für alle Aktoren, CCU3-DC-Budget regelmäßig prüfen.
Vollständige Details: → Wiki: EnOcean.md, HmIP-868MHz.md

---

---

## ABSCHNITT K — K-NUMMERN-INDEX

Vollständige Referenz aller in dieser KB verwendeten K-Nummern.

| K-Nr | Name | Abschnitt | Kurzbeschreibung |
|------|------|-----------|-----------------|
| K-01 | Startup-Trigger falsch | A (L3), D-03, J | `event: start` feuert vor Entity-Init → `input_select` liefert `unknown`. Fix: `event_type: homeassistant_started` |
| K-02 | initial: blockiert Restore | A (L2), D-04 | `initial:` bei `input_select` verhindert State-Restore aus `.storage/`. Sofort entfernen. |
| K-07 | Fehlersignal-Kanal [GELÖST v0.9.2] | H.1 | Architekturkonflikt: Schicht 3 kann Fehler melden ohne Single Writer Rule zu brechen → `input_text.fsm_error_bus_RAUM` als Kanal |
| K-09 | for: Template-Syntax | A (L3), D-02 | `for: "{{ var }}"` schlägt bei Integer-Input fehl. Fix: `for: seconds: "{{ var \| int }}"` |
| K-10 | !input in event_data | C (AP-07) | Silent-Fail in Blueprints wenn Entity-ID nicht matcht. Fix: state-Trigger auf Timer-Entity statt event_data |
| K-86 | LBT-Blockade 868 MHz | E | Carrier Sense / Listen-Before-Talk: HmIP funkt nicht bei Bandbelegung durch Fremdquellen. Symptom identisch zu DC-Erschöpfung. Diagnose: DC-Anzeige prüfen |
| K-88 | Virtuelle Aktorkanäle | E | 3 parallele Kanäle pro HmIP-Aktor (AND/OR/XOR). Logik im Gerät → null Funkverkehr. HA-FSM = reiner Supervisor |
| K-90 | AP-HmIP-POLL | C | `homeassistant.update_entity` auf HmIP = Funkbefehl = DC-Verbrauch. 10 Geräte × 30s = CCU3-DC erschöpft in Minuten. Systemweite Wirkung. |

---

---
