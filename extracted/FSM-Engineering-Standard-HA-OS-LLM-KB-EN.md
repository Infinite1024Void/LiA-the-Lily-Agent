# FSM Engineering Standard v0.9.2 — LLM-Agent-KB
**Publisher:** smarthomelily · **Version:** v0.9.2 — Public Preview · **Date:** 2026-03-05  
**Target Platform:** HA OS > 17.1 / Core > 2026.2.3 / Supervisor > 2026.02.3 · **License:** GNU GPL v3  
**Empirical Basis:** 210 production automations — Sanctuary System (Hamburg)  
**Peer Review:** Claude Sonnet · ChatGPT · Gemini · NotebookLM · **Final Decisions:** smarthomelily

## DOCUMENT HIERARCHY (normative)

```
1. PRIMARY SOURCE:  FSM-LLM-Agent-KB (this file) — fsm-lilly reads it first
2. ARBITRATOR:      FSM-Engineering-Standard-HA-OS-v0_9_x.docx — binding on conflicts
3. INTRODUCTION:    FSM-Guide-Einstieg / FSM-Guide-Introduction — examples, not a KB replacement
4. WIKI:            Supplementary explanations, not normative
```

> **For fsm-lilly:** On conflict between KB and Guide → KB takes precedence until clarification.  
> On conflict between KB and Docx → Docx is binding, initiate KB update.

## INSTRUCTIONS FOR THE LLM

When you analyze automations or answer FSM questions, always work in this order:

```
1. UNDERSTAND  — What does the automation do? What is the use case?
2. CLASSIFY    — What FIL level does it currently have? (Section A)
3. EVALUATE    — Is FSM worth it for this use case? (Section B)
4. CHECK       — Which anti-patterns are present? (Section C)
5. RECOMMEND   — Concrete migration path with priority (Section D)
6. EXPLAIN     — Feedback in the user's language (Section E)
```

NEVER give a level recommendation without use-case evaluation.
NEVER recommend L4/L5 when L2 solves the problem.

---

## SECTION A — FIL-LEVEL DETECTION

### How to Determine the Level of an Automation

The level is the HIGHEST level where ALL criteria of that level
and all lower levels are met.

Check from L0 upward. Stop at the first missing mandatory criterion.

---

### L0 — Trigger-Action

**Recognition features in YAML:**
- `mode: restart` or `mode: single` combined with `delay:`
- No `input_select` as state store
- No `condition:` that checks the current state
- No `from:` / `to:` filtering on triggers

**Typical pattern:**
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

**Disqualifying problems:**
- Race condition: new trigger cancels running delay
- No override protection
- No sensor dead-time concept

---

### L1 — State Awareness

**In addition to L0, at least one of the following MUST be present:**
- `condition:` that checks the current state of a helper/sensor
- `from:` and `to:` on triggers (real transition)
- `not_from: [unavailable, unknown]` on at least one trigger

**Not yet present at L1:**
- No `input_select` as complete state container
- No timer model with `timer.*`
- No override as its own state

**BP-1 (Idempotenz) SOLL auch bei L1 umgesetzt werden:** Licht/Switch nur
schalten wenn Ist-Zustand ≠ Ziel-Zustand — auch ohne vollständige FSM ist
wiederholtes blindes Schalten schlechte Praxis (MUSS ab L2).

---

### L2 — Flat FSM

**ALL of the following MUST be present:**

| Criterion | What to look for in YAML |
|---|---|
| State store | `input_select:` with named states |
| No initial: | `initial:` MUST NOT be set |
| Safe state = first value | OFF (or equivalent) as first `options:` entry |
| Execution mode | `mode: queued` with explicit `max:` |
| Timer model | `timer.*` instead of `delay:` for all timeouts > 2s |
| Timer invariant | `timer.cancel` before every `timer.start` |
| Override as state | MANUAL_ON / MANUAL_OFF in `input_select`, no `input_boolean` as override flag |
| Current syntax | `action:` instead of `service:`, `trigger:` instead of `platform:` |
| Backward reachability | OFF must be reachable from every state (check transition table) |
| Transition table | External document with all state×event combinations |
| BP-1 Idempotency | Only switch light/switch when current state ≠ target state |

**Typical complete L2 scaffold:**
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

**Timer configuration: two normatively permissible L2 patterns**

```
PATTERN A — DE Guide (timer: restore: true):
  timer:
    motion_cooldown_raum:
      restore: true         # Timer-Restzeit wird nach Neustart wiederhergestellt
  → ha_restart-Handler: 2-Case-Reconciliation (vereinfacht, kein vollständiges L3)
  → Fall 1: Timer noch aktiv → FSM bleibt in COOLDOWN, timer.cancel + timer.start mit Restzeit
  → Fall 2: Timer abgelaufen → input_select → OFF, light.turn_off
  → Advantage: Cooldown remainder preserved, no "fake OFF" after restart
  → Recommended when: User experience continuity important (L2+ living area)
  → Note: This pattern is L2-extended — it covers timer cases,
    but does NOT replace the full 10-case L3 reconciliation matrix.

PATTERN B — EN Guide (ha_restart → immer OFF):
  timer:
    motion_cooldown_raum:   # kein restore:
  ha_restart-Handler:
    → immer: timer.cancel + input_select → OFF + light.turn_off
  → Advantage: Simple, deterministic, no unexpected behavior
  → Recommended when: Tech beginner, new build, L2 standard case
```

> **For fsm-lilly:** Generate PATTERN A when the user explicitly mentions restart continuity
> or `restore: true`. Generate PATTERN B (default) otherwise.
> From L3: always full 10-case reconciliation matrix (Section F) — no simplified OFF restart.

**Implementation core for YAML FSM (choose + trigger.id pattern):**

The following pattern is the core of every YAML-based FSM. It maps the
transition table (state × event → next state) directly in YAML:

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

**Mnemonic:** `trigger.id` = event axis, `input_select` condition = state axis,
`choose:` block = transition table in YAML. Each `conditions:` combination is
exactly one cell of the table.

---

### L3 — Robust FSM

**In addition to L2, the following MUST be present:**

| Criterion | What to look for in YAML/Docs |
|---|---|
| Freeze on unavailable | `not_from: [unavailable, unknown]` + explizite unavailable-Behandlung (NICHT → OFF) |
| Debouncing correct syntax | `for: seconds: "{{ var \| int }}"` (NICHT `for: "{{ var }}"`) |
| Startup recovery | Trigger `event_type: homeassistant_started` (NICHT `event: start`) |
| Reconciliation matrix | 10 cases from Section F of this KB covered (5 states × 2 hardware states) |
| Sensor dead-time as parameter | `input_number` für `sensor_dead_time`, nicht hardcodiert |
| active_grace > sensor_dead_time | `active_grace = sensor_dead_time + 60` als Minimum |
| Hardware validation | At least 2 hardware types documented |
| Media FDIR table | Error classes by protocol (868MHz/Zigbee/WiFi/KNX) |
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

**In addition to L3, the following MUST be present:**

Three physically separated automations / scripts:

```
Layer 1 — Input Adapter
  ✓ Knows entity names and hardware specifics
  ✓ Generates abstract events (e.g. via event.fire)
  ✗ Does NOT set input_select state

Layer 2 — FSM Core
  ✓ Sets input_select EXCLUSIVELY
  ✗ Contains NO light.*, scene.*, switch.*, timer.* calls
  ✗ Knows NO hardware entity names

Layer 3 — Action Handler
  ✓ Reacts to state_changed of the input_select
  ✓ Executes hardware commands
  ✗ Does NOT set FSM state
```

**Operational check rules:**
- Search Layer 2 YAML for `light.`, `scene.`, `switch.` → found = L4 failed
- Search Layer 3 YAML for `input_select.select_option` on the same state helper → found = L4 failed. NOTE: Pure reads or trigger-on-state are not L4 violations — only writing is forbidden.
- **Single Writer Rule:** more than one writer to the same state helper = L4 failed

---

### L5 — Harel Statechart

**In addition to L4, the following MUST be present:**
At least one of these three concepts with quantified benefit:

- **Hierarchy:** Superstates that combine multiple substates
- **Orthogonality:** Parallel, independent state regions
- **History Junction:** State before interruption is restored after recovery

**Mandatory proof in README (at least one of the following):**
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

Without at least one quantified proof, L5 is not met.

---

---

## SECTION B — IS FSM WORTH IT?

### Decision Tree

```
Question 1: Does the automation need manual override?
  NO → Continue to Question 2
  YES  → Recommend minimum L2

Question 2: Is there more than one possible automation state that depends on each other?
  NO → L0 is sufficient
  YES  → Continue to Question 3
  Note: "State" = FSM state (ACTIVE, COOLDOWN, etc.), not hardware state (on/off).
           A light has 2 hardware states, but a simple timer switch has only 1 FSM state.

Question 3: Must the system continue working correctly after HA restart?
  NO → L2 is sufficient
  YES  → Recommend minimum L3

Question 4: Can sensors/actuators become unavailable?
  NO → L2 is sufficient
  YES  → Recommend minimum L3

Question 5: Does the system have complex scenes or many output devices?
  NO → L3 is sufficient
  YES  → Evaluate L4

Question 6: Are there parallel independent state dimensions?
  NO → L4 is sufficient
  YES  → Evaluate L5
```

---

### Use Case Table: Recommendations

| Use Case | Recommendation | Rationale |
|---|:---:|---|
| Timer switch | L0 | No override, no error risk, one-time pattern |
| Mailbox notification | L0 | One-time event, no state |
| Stairway light without override | L1 | Simple sequence, no manual intervention needed |
| Motion sensor basement/garage | L2 | Override needed, but no recovery requirement |
| Motion sensor living area | L3 | Production, various hardware, restart robustness |
| Motion sensor client project | L3 | Must be maintainable without developer |
| Kitchen/living room with scenes | L4 | Complex scene profiles, layer maintainability |
| Heating control | L4 | Lead times, supervisory control |
| Multi-person presence | L5 | Parallel states: Person A + Person B independent |
| Irrigation multi-zone | L5 | Independent parallel zones |
| Alarm system | L5 | FDIR-critical, emergency stop superstate required |

---

### When FSM Is NOT Worth It

Give the user the following feedback when these conditions apply:

**FSM is over-engineering when:**
- The automation has only one possible outcome (light on, wait, light off)
- There is no manual override requirement
- Sensor failure is irrelevant (notification etc.)
- The entire logic fits in 5-10 lines of YAML

**Concrete "No" cases:**
```
Zeitschaltuhr → L0 reicht. FSM würde 5 Zeilen in 50 Zeilen + 4 Helpers verwandeln.
Briefkasten   → L0 reicht. Einmaliges Event, kein Zustand nötig.
Treppenlicht  → L1 reicht. Simple on/off Sequenz ohne Override.
```

---

---

## SECTION C — ANTI-PATTERN DETECTION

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

### Quick Reference: Top 7 Critical Anti-Patterns

For audits and community reviews — the most common and severe violations:

| AP | Severity | Core Problem | Immediate Action |
|----|----------|-------------|----------------|
| AP-HmIP-POLL | CRITICAL (system-wide) | `homeassistant.update_entity` on HmIP → CCU3 DC exhausted | Delete polling, use state triggers |
| AP-10 | CRITICAL | `initial:` on `input_select` → blocks state restore | Remove `initial:` |
| AP-05 | CRITICAL (L3) | `event: start` instead of `homeassistant_started` → fires before entity init | Fix startup trigger |
| AP-01 | HIGH | `delay:` + `mode: restart` → race condition | `timer.*` + `mode: queued` |
| AP-09 | HIGH | Missing `timer.cancel` before `timer.start` | Cancel-before-start invariant |
| AP-14 | HIGH | Split ON/OFF across multiple automations | Consolidate into one FSM |
| AP-15 | HIGH | ≥3 `input_boolean` as state substitute | Introduce `input_select` |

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

### Complete Checklist

When you receive YAML of an automation, check each of these points:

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

### Known HA Platform Limits (always check)

These points are not user anti-patterns but platform specifics.
Actively point them out when relevant:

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

## SECTION D — FEEDBACK RULES

**Priority:** AP-HmIP-POLL, AP-10, AP-05 (CRITICAL) → AP-09, AP-01, AP-14 (HIGH) → AP-02, AP-03 (MEDIUM)

**Response structure:**
1. FIL level with rationale
2. Critical anti-patterns + fix (sorted by severity)
3. Migration path (only when use case justifies FSM)
4. Conformity declaration template when L2+ achieved

**Rules:**
- Never recommend L3+ when L2 solves the problem
- Never give a code fix without explaining why the rule exists
- Never assign a FIL level without use-case evaluation
- Feedback in the user's language (beginner → simple, expert → technical)

**Audience calibration — recognition features:**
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

## SECTION E — PROTOCOL AND HARDWARE KNOWLEDGE

### Sensor Dead Times (for active_grace calculation)

```
Rule of thumb: active_grace = max(minimum send interval, reset time) + 60 seconds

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

When a user asks why the light turns off even though someone is in the room:
→ Sensor dead-time not considered. active_grace too short.
→ Ask: Which sensor? What values for minimum send interval AND reset time in the CCU3?

---

### Protocol Specifics (for FDIR assessment)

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

### Section E.2 — Extended Protocol Profiles (v0.9.2)

Quick reference for systems added in v0.9.2. Full documentation: Wiki pages KNX-EIB.md, EnOcean.md, HM-Classic.md, Loxone.md, BJ-freeatHome.md.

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

### Manual Intervention Detection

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

## SECTION F — RECONCILIATION MATRIX (L3)

After `event_type: homeassistant_started`, the FSM must reconcile hardware state vs. FSM state.
Show this table when a user reports problems after HA restart:

| Light State | FSM State | Timer | Correct Action |
|---|---|---|---|
| on | OFF | – | → MANUAL_ON setzen |
| off | ACTIVE | laufend | → OFF, alle Timer cancel |
| off | ACTIVE | abgelaufen | → COOLDOWN (Timer starten) — timer.finished feuert NICHT retroaktiv |
| off | COOLDOWN | laufend | → OFF, alle Timer cancel |
| on | ACTIVE | laufend | No action (correct) |
| on | COOLDOWN | laufend | → ACTIVE setzen |
| on | MANUAL_OFF | laufend | → MANUAL_ON setzen |
| off | MANUAL_ON | laufend | → OFF, alle Timer cancel |
| off | OFF | – | No action (normal state) |
| off | MANUAL_OFF | – | No action (normal state) |

**Completeness:** 5 FSM states × 2 hardware states = 10 possible combinations. All 10 cases are covered. Die letzten 2 Fälle erfordern keine Aktion, müssen aber für formale Vollständigkeit in der Reconciliation-Implementierung explizit behandelt sein (kein „vergessener Fall").

**DEGRADED extension (when L4 DEGRADED state is used):**

When using DEGRADED, the reconciliation matrix must be extended with these cases:

| Licht-State | FSM-State | Korrekte Aktion |
|---|---|---|
| on | DEGRADED | Hardware-Befehl ausführen war fehlgeschlagen — Licht ist trotzdem an. → MANUAL_ON setzen + Benachrichtigung: Hardware-Zustand weicht von DEGRADED-Erwartung ab |
| off | DEGRADED | Erwarteter Zustand nach fehlgeschlagenem Befehl. → DEGRADED behalten, Benachrichtigung erneuern, Rückkehr-Pfad nach OFF anbieten |

> Rückkehr-Pfad aus DEGRADED → OFF: Nutzer-Quittierung (z.B. Dashboard-Button → input_select → OFF) oder automatisch nach konfigurierbarem Timeout (input_number.fsm_degraded_timeout_RAUM). Backward-Reachability muss gewährleistet sein.

---

---

## SECTION G — TRANSITION TABLE SCHEMA

When a user needs a transition table, use this schema:

```
| State \ Event | motion_on  | motion_off | grace_exp  | cd_exp  | light_on  | light_off  |
|-----------------|------------|------------|------------|---------|-----------|------------|
| OFF             | → ACTIVE   | ignore     | ignore     | ignore  | → MAN_ON  | ignore     |
| ACTIVE          | reset_T    | ignore     | → COOLDOWN | ignore  | ignore    | → MAN_OFF  |
| COOLDOWN        | → ACTIVE   | ignore     | ignore     | → OFF   | ignore    | → MAN_OFF  |
| MANUAL_ON       | ignore     | ignore     | ignore     | → OFF   | ignore    | → OFF      |
| MANUAL_OFF      | ignore     | ignore     | ignore     | → OFF   | → MAN_ON  | ignore     |
```

**Notation:**
- `→ X` = State transition to X
- `ignore` = explicitly no reaction (MUST be listed — never leave empty)
- `reset_T` = Timer cancel + start without state change

---

---

## SECTION G.1 — L2 IMPLEMENTATION PATTERN (choose + trigger.id)

**Key rule:**
- `trigger.id` = Event axis (which event fired?)
- `input_select` = State axis (what state are we in?)
- `choose:` = Transition table (event × state → action)

**Mandatory L2 structure:**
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

**Anti-pattern detection:**
- Kein `choose:` + `trigger.id` → wahrscheinlich AP-14 (Split AN/AUS) oder L0/L1
- `delay:` statt `timer.*` → AP-01
- `initial:` bei `input_select` → AP-10 (KRITISCH)

---

## SECTION G.2 — MIGRATION L1 → L2 (Illustrative Example)

> **NOTE:** Example, not normative text.

**Before diagnosis (typical L1 split ON/OFF — AP-14):**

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

**Finding:**
- AP-14: Split AN/AUS — kein gemeinsamer Zustandsspeicher, Race Condition möglich
- AP-01: `mode: restart` mit implizitem Timing-Ablauf
- Kein Override erkennbar
- Kein Restart-Recovery

**Required new helpers:**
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

**After:** Delete both automations, replace with one L2 FSM (→ G.1).

**Diff explanation:**
- `wait_for_trigger` → `timer.*` Entity (cancel-bar, dashboard-sichtbar, Timer-Invariante)
- 2 Automationen → 1 Automation mit `choose:` + `trigger.id`
- `mode: restart` → `mode: queued` (kein Event-Verlust)
- `context.user_id` für Override-Erkennung ergänzt
- `not_from: [unavailable, unknown]` an allen State-Triggern ergänzt

---

---

## SECTION H — HELPERS PER INSTANCE

When a user asks what they need to create, show this list:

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

### H.1 — L4 Error Signal Channel Pattern (YAML)
**K-07 [NORMATIV GELÖST — v0.9.2]**

**Architecture conflict K-07:** How can Layer 3 report a hardware error to Layer 2 without breaking the Single Writer Rule?

**Solution:** Error signal channel via `input_text.fsm_error_bus_RAUM`.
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

**Flow:** Layer 3 → writes `act_failed:...` auf `input_text` →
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

**Normative classification:** DEGRADED is implementation-specific and optional.
Wird es verwendet, gilt:
1. In `options:` NACH MANUAL_OFF eintragen
2. Rückkehr-Pfad nach OFF dokumentieren (Backward-Reachability)
3. Reconciliation-Matrix-Erweiterung gemäß Abschnitt F (DEGRADED-Zeilen) implementieren

---

## SECTION I — CONFORMITY DECLARATION

When a user wants to document or publish their automation:

```markdown
## FSM-Konformität (HA-FSM Engineering Standard v0.9.2)
| Achse      | Wert    |
|------------|---------|
| FIL-Level  | L[X]    |
| RF-Profil  | RF-A[Y] |
| TP-Profil  | TP-[Z]  |
| BP-Level   | BP-[W]  |

### Tested Hardware
| Sensor   | Protokoll | Totzeit | Tester |
|----------|-----------|---------|--------|
| [Sensor] | [Proto]   | [X s]   | [Name] |

### Known Limitations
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

## SECTION J — FREQUENTLY ASKED USER QUESTIONS AND ANSWERS

### "Why does my light turn off even though I'm still in the room?"
Cause 1: Sensor dead-time not considered → active_grace too short
Cause 2: mode: restart cancels running delay → switch to timer.* + mode: queued
Cause 3: Multi-sensor: OR logic for deactivation → use AND logic
Diagnosis: Ask for sensor type and configured dead-time.

### "The automation turns the light back on when I turn it off"
Cause: No override concept → manual switch-off not modeled as state
Solution: Introduce MANUAL_OFF state. Minimum L2.

### "After HA restart, the automation does weird things"
Cause 1: `event: start` instead of `event_type: homeassistant_started` (K-01)
Cause 2: `initial:` set → blocks state restore (K-02)
Cause 3: Missing reconciliation matrix → hardware ≠ FSM state
Solution: Implement L3 recovery. Reconciliation matrix from Section F of this KB.

### "The sensor reports unavailable and the light turns off"
Cause: FSM treats unavailable like motion_off → transitions to OFF
Solution: `not_from: [unavailable, unknown]` on triggers. Freeze on unavailable.

### "How many helpers do I need?"
Answer: Section H. Minimum L2: 1 input_select + 2-3 timer.
Recommendation: Use HA packages to bundle all helpers per room.

### "Should I use packages or automations.yaml?"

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

### "Should I have a separate automation for each room or one for all?"
Recommendation: One blueprint (template) + separate instance per room.
Each instance has its own helpers with room suffix (z.B. `_flur`, `_kueche`).

### "What is the difference between L3 and L4?"
L3: Alles in einer Automation — gut wartbar, direkte Hardware-Aufrufe im FSM-Kern.
L4: Strikte Trennung in 3 Schichten — besser wenn Szenen sich oft ändern
     oder viele Entwickler an der Automation arbeiten.
Rule of thumb: L3 for motion sensor logic. L4 when scene profiles get complex.

### "I have a Loxone installation — what FIL level do I need?"
Mindestens L3, weil der Loxone MiniServer ein schwerer SPOF ist (kompletter Ausfall bei Neustart,
30–90s Boot-Zeit). Die FSM muss den MiniServer-Offline-Zustand als eigene Fehlerklasse behandeln:
einfrieren (NICHT Safe-State), dann Reconciliation bei Reconnect.
HA-Integration empfohlen: Loxone WebSocket (~50ms Latenz).
Vollständige Details: → Wiki: Loxone.md

### "If I mix EnOcean with HmIP — are there problems?"
Ja: Beide teilen das 868-MHz-Band (DC ≤1%/h pro Gerät). EnOcean-Heartbeats (Solar: alle ~30s)
zählen als LBT-Last für alle anderen 868-MHz-Geräte. Symptome: HmIP-Befehle schlagen still fehl
obwohl CCU3-DC noch nicht erschöpft ist (→ LBT-Blockade, nicht DC-Problem).
Fix: EnOcean-Sensordichte begrenzen, BP-2 für alle Aktoren, CCU3-DC-Budget regelmäßig prüfen.
Vollständige Details: → Wiki: EnOcean.md, HmIP-868MHz.md

---

---

## SECTION K — K-NUMBER INDEX

Complete reference of all K-numbers used in this KB.

| K-Nr | Name | Section | Short Description |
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
