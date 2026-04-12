# CCU → HA Migration — Flussdiagramm
<!-- v0.2 · 2026-04-04 · Team CCU-M -->
<!-- P0 implementiert, P1-P6 geplant -->

## Vision

```
User: "Migriere meine CCU"
LIA:  [30s] Inventar + Matching + Klassifizierung
LIA:  "42 Programme, 15 Sysvars. 38 sofort migrierbar, 4 Redesign. Los?"
User: "Ja"
LIA:  [2min] Alles erstellt (deaktiviert). 4 offene Fälle zur Entscheidung.
User: [bestätigt]
LIA:  Aktiviert nacheinander, prüft Parität, meldet Ergebnis.
User: "CCU-Programme abschalten"
LIA:  Deaktiviert. Fertig.
```

---

## Implementierungsstand

```
Phase 0  Discovery + Matching   ████████████  FERTIG  ← v2.0 Scanner
Phase 1  Klassifizierung        ████████████  FERTIG  ← shared lia_ccu_classify.py
Phase 2  Migrationsplan         ████████████  FERTIG  ← lia_ccu_plan.py
Phase 3  Execute (YAML)         ████████████  FERTIG  ← lia_ccu_execute.py
Phase 4  Umstieg + Verify       ████████████  FERTIG  ← lia_ccu_deploy.py
Phase 5  Cleanup                ████████████  FERTIG  ← lia_ccu_cleanup.py
```

### Module (in work/)

| Datei | Zweck | Status |
|-------|-------|--------|
| `lia_ccu_entity_match.py` | Serial → HA Entity Matching | FERTIG |
| `lia_ccu_classify.py` | Shared Klassifizierung (Programme, Sysvars, DVs, DPs) | FERTIG |
| `lia_ccu_migration_scan_v2.py` | Scanner v2.0 (Discovery + Matching + Report + Plan) | FERTIG |
| `lia_ccu_plan.py` | Migrationsplan (Reihenfolge, Risiko, Batches) | FERTIG |
| `lia_ccu_execute.py` | YAML-Generator (Automationen, Helpers, utility_meter) | FERTIG |
| `lia_ccu_deploy.py` | Deploy + Umstieg + Verify + Rollback | FERTIG |
| `lia_ccu_cleanup.py` | Cleanup-Analyse + Report + Archivierung | FERTIG |
| `lia_ccu_fsm.py` | State Machine (Orchestrator) | FERTIG |
| `lia_ccu_runner.py` | FSM-Runner (CLI-Interface) | FERTIG |
| `lia_ccu_preflight.py` | Preflight-Check (Ports, Firewall, CUxD, ReGa) | FERTIG |
| `lia_ccu_remote.py` | CCU Remote-Steuerung (HAHM, Programme deaktivieren) | FERTIG |
| `lia_ccu_dashboard.py` | Dashboard-Builder (WebSocket) | FERTIG |
| `lily-ccu-migration-card.js` | Custom Card (Checkboxen, Tap-to-Copy) | FERTIG |
| `custom_components/ccu_migration/` | HA Integration (Selection-Service) | FERTIG |
| `ccu_migrate.sh` | Shell-Dispatcher Integration | FERTIG |

---

## Flussdiagramm

```
                         ┌─────────────────┐
                         │   User sagt:    │
                         │ "Migriere CCU"  │
                         └────────┬────────┘
                                  │
          ════════════════════════╤════════════════════════
          ║         PHASE 0: DISCOVERY                   ║
          ║         (vollautomatisch)                     ║
          ║                                              ║
          ║  Module: lia_ccu_migration_scan_v2.py        ║
          ║          lia_ccu_entity_match.py              ║
          ║  Status: ██████████ IMPLEMENTIERT             ║
          ════════════════════════╤════════════════════════
                                  │
                         ┌────────┴────────┐
                         │ Sequentiell:    │
                    ┌────┤ CCU → HA        ├────┐
                    │    └──────────────────┘    │
                    ▼                            ▼
           ┌───────────────┐           ┌────────────────┐
           │ CCU auslesen  │           │  HA auslesen   │
           │               │           │                │
           │ JSON-RPC:     │           │ device_registry│
           │ · Program.    │           │ · Serial →     │
           │   getAll   ✅ │           │   device_id ✅ │
           │ · SysVar.     │           │                │
           │   getAll   ✅ │           │ entity_registry│
           │               │           │ · device_id →  │
           │ XML-RPC:      │           │   entities  ✅ │
           │ · listDevices │           │                │
           │   (partial)✅ │           │ REST /states:  │
           │ · getLinkPeers│           │ · Automations✅│
           │   (partial)✅ │           │ · Helpers    ✅│
           │               │           │ · utility_m. ✅│
           │ Auth:         │           │                │
           │ · AuthTransport│          │ Auth:          │
           │   (kein Cred  │           │ · SUPERVISOR_  │
           │    in URL) ✅ │           │   TOKEN     ✅ │
           └───────┬───────┘           └───────┬────────┘
                   │                           │
                   └──────────┬────────────────┘
                              │
                              ▼
                    ┌─────────────────────────┐
                    │  ENTITY MATCHING     ✅ │
                    │                         │
                    │  EntityMatcher:          │
                    │  · device_registry →     │
                    │    Serial extrahieren    │
                    │  · entity_registry →     │
                    │    unique_id parsen      │
                    │  · Serial:Kanal:DP →     │
                    │    entity_id             │
                    │                         │
                    │  Prüft: Device UND      │
                    │  Entities vorhanden     │
                    │  (nicht nur Device)  ✅ │
                    └─────────┬───────────────┘
                              │
                              ▼
                    ┌─────────────────────────┐
                    │  Match-Rate prüfen   ✅ │
                    └─────────┬───────────────┘
                              │
                     ┌────────┴────────┐
                     │                 │
                < 90%?               ≥ 90%
                     │                 │
                     ▼                 │
              ┌──────────────┐         │
              │ WARNUNG      │         │
              │ "X Geräte    │         │
              │  ohne Match. │         │
              │  hmip_local  │         │
              │  prüfen."    │         │
              │           ✅ │         │
              └──────────────┘         │
                                       │
          ════════════════════════════╤════════════════════════
          ║      PHASE 1: KLASSIFIZIERUNG                    ║
          ║      (vollautomatisch)                           ║
          ║                                                  ║
          ║  Modul: lia_ccu_classify.py                      ║
          ║  Status: ██████████ IMPLEMENTIERT                ║
          ════════════════════════════╤════════════════════════
                                      │
                              ┌───────┴────────┐
                              │  Jedes CCU-    │
                              │  Programm      │
                              │  klassifizieren│
                              │                │
                              │  MIT HA-Kontext│
                              │  (ha_referenced│
                              │  _serials)  ✅ │
                              └───────┬────────┘
                                      │
             ┌────────┬───────┬───────┼───────┬──────────┐
             ▼        ▼       ▼       ▼       ▼          ▼
        ┌────────┐┌──────┐┌──────┐┌──────┐┌───────┐┌────────┐
        │STAYS   ││MIGR. ││MIGR. ││OBSO- ││ALREAD.││REVIEW  │
        │CCU  ✅ ││P1 ✅ ││P2 ✅ ││LET ✅││IN  ✅ ││     ✅ │
        │        ││      ││      ││      ││HA     ││        │
        │System/ ││L0:   ││Zähler││Dead  ││Alle   ││Komplex │
        │Monitor.││Auto  ││Aggr. ││Code, ││Serials││ReGa,   │
        │DV,Funk ││L1:   ││→u.m. ││nie   ││in HA  ││> 5 Zl. │
        │        ││LIA   ││      ││gelauf││Autos  ││        │
        └────────┘└──┬───┘└──┬───┘└──┬───┘└───┬───┘└───┬────┘
                     │       │       │        │        │
                     └───┬───┘       │        │        │
                         │           │        │        │
                         ▼           ▼        ▼        ▼
                   ┌──────────┐  ┌───────┐┌───────┐┌────────┐
                   │ MIGRATE  │  │DIREKT ││NUR    ││USER    │
                   │ QUEUE    │  │DEAKT. ││CCU    ││DECIDE  │
                   └────┬─────┘  └───────┘└───────┘└───┬────┘
                        │                              │
                        │         ┌────────────────────┘
                        │         │
          ══════════════╤═════════╤════════════════════════
          ║      PHASE 2: MIGRATIONSPLAN                  ║
          ║      (User bestätigt EINMAL)                  ║
          ║                                               ║
          ║  Modul: lia_ccu_plan.py                       ║
          ║  Status: ██████████ IMPLEMENTIERT              ║
          ══════════════════════╤══════════════════════════
                                │
                       ┌────────┴──────────┐
                       │ LIA zeigt Plan:   │
                       │ · X → Automations │
                       │ · Y → Helpers     │
                       │ · Z → Redesign    │
                       │ · Reihenfolge  ✅ │
                       │ · Risiken      ✅ │
                       │ · Batches      ✅ │
                       │ · Abhängigk.   ✅ │
                       └────────┬──────────┘
                                │
                       ┌────────┴────────┐
                       │  User:          │
                       │  "Alles"        │
                       │  "Phase 1"      │
                       │  "Zeig Redesign"│
                       └────────┬────────┘
                                │
          ══════════════════════╤══════════════════════════
          ║      PHASE 3: EXECUTE                         ║
          ║      (vollautomatisch)                        ║
          ║                                               ║
          ║  Braucht: DP-Disambiguierung über device_type ║
          ║    SWITCH_VIRTUAL_RECEIVER + STATE  → switch   ║
          ║    DIMMER_VIRTUAL_RECEIVER + STATE  → light    ║
          ║    DIMMER_VIRTUAL_RECEIVER + LEVEL  → light    ║
          ║    BLIND_VIRTUAL_RECEIVER  + LEVEL  → cover    ║
          ║                                               ║
          ║  Modul: lia_ccu_execute.py                      ║
          ║  Status: ██████████ IMPLEMENTIERT              ║
          ══════════════════════╤══════════════════════════
                                │
                  ┌─────────────┴─────────────┐
                  │                           │
                  ▼                           ▼
         ┌────────────────┐         ┌─────────────────┐
         │ 3a: Helpers ✅ │         │ 3b: Automations │
         │ erstellen      │         │ erstellen    ✅ │
         │ (input_boolean │         │ (DEAKTIVIERT)   │
         │  input_number  │         │                 │
         │  input_text    │         │ Pro CCU-Prog:   │
         │  input_select) │         │ · Trigger→Trig. │
         │                │         │ · Bedingung→Cond│
         │ 3c: utility_ ✅│         │ · Aktion→Action │
         │ meter erstellen│         │ · DP-Disambig.✅│
         │ (daily+monthly)│         │ · enabled:false │
         │                │         │                 │
         └────────┬───────┘         └────────┬────────┘
                  │                          │
                  └────────────┬──────────────┘
                               │
                               ▼
                     ┌─────────────────┐
                     │  SNAPSHOT        │
                     │  (automatisch)   │
                     │  Backup Stand    │
                     │  vor Aktivierung │
                     └────────┬────────┘
                              │
          ════════════════════╤══════════════════════════
          ║      PHASE 4: UMSTIEG + VERIFY              ║
          ║      (pro Programm, kein Parallelbetrieb)   ║
          ║                                              ║
          ║  Kein Parallelbetrieb weil:                  ║
          ║  · Doppelte Aktionen (2x schalten, 2x TG)   ║
          ║  · CCU hat kein Event-Log per API            ║
          ║  · Paritäts-Check nicht prüfbar              ║
          ║  Stattdessen: direkter Umstieg + Rollback    ║
          ║                                              ║
          ║  Modul: lia_ccu_deploy.py                     ║
          ║  Status: ██████████ IMPLEMENTIERT              ║
          ════════════════════╤══════════════════════════
                              │
                              ▼
                  ┌───────────────────────┐
                  │ Pro Automation:       │
                  │                       │
                  │  1. Deploy YAML       │
                  │     (ha core check)   │
                  │           │           │
                  │           ▼           │
                  │  2. HA-Automation     │
                  │     EINSCHALTEN       │
                  │     (automation.      │
                  │      turn_on)         │
                  │           │           │
                  │           ▼           │
                  │  3. CCU-Programm      │
                  │     SOFORT AUS        │
                  │     (nicht löschen)   │
                  │           │           │
                  │           ▼           │
                  │  4. Verify:           │
                  │     · Entity exist?   │
                  │     · Trace ok?       │
                  │     · Kein Error?     │
                  │     · Feuert korrekt? │
                  │           │           │
                  │      ┌────┴────┐      │
                  │      │         │      │
                  │     OK       FAIL     │
                  │      │         │      │
                  │      ▼         ▼      │
                  │  ┌──────┐ ┌────────┐  │
                  │  │Nächs-│ │ROLLBACK│  │
                  │  │tes   │ │CCU an, │  │
                  │  │Prog. │ │HA aus, │  │
                  │  │      │ │debug   │  │
                  │  └──────┘ └────────┘  │
                  │                       │
                  └───────────┬───────────┘
                              │
                              ▼
                  ┌───────────────────────┐
                  │ Zähler (Phase 2):     │
                  │                       │
                  │ 1. utility_meter      │
                  │    deployen           │
                  │ 2. ha core restart    │
                  │ 3. CCU-Zähler-Prog.   │
                  │    deaktivieren       │
                  │ 4. Mitternacht        │
                  │    abwarten → Reset   │
                  │    prüfen             │
                  └───────────┬───────────┘
                              │
                              ▼
                  ┌───────────────────────┐
                  │ Beobachtung:          │
                  │ · 48h für Automations │
                  │ · 1 Nacht für Zähler  │
                  │ · Bei Problemen:      │
                  │   CCU-Prog wieder an  │
                  └───────────┬───────────┘
                              │
          ═══════════════════╤══════════════════════════
          ║   PHASE 5: CLEANUP                         ║
          ║   (User bestätigt, nach 4 Wochen)          ║
          ║                                            ║
          ║   Status: ██████████ IMPLEMENTIERT            ║
          ═══════════════════╤══════════════════════════
                              │
                              ▼
                  ┌────────────────────┐
                  │ · Deaktivierte     │
                  │   CCU-Programme    │
                  │   löschen          │
                  │ · Obsolete Sysvars │
                  │   löschen          │
                  │ · Zähler-Sysvars   │
                  │   löschen          │
                  │ · Report           │
                  │   archivieren      │
                  │ · Doku update      │
                  └────────┬───────────┘
                           │
                           ▼
                  ┌────────────────────┐
                  │     FERTIG         │
                  │                    │
                  │ CCU = Hardware-    │
                  │ Backbone           │
                  │ (Funk, DV, Param.) │
                  │                    │
                  │ HA = Logik-Engine  │
                  │ (Automationen,     │
                  │  Zähler, UI)       │
                  └────────────────────┘
```

---

## Entscheidungspunkte (wo User gefragt wird)

```
NR   WANN                    FRAGE                           DEFAULT
──   ────                    ─────                           ───────
E1   Nach Discovery          Match-Rate < 90% → Warnung     Auto-Warnung
E2   Nach Klassifizierung    "Unklar"-Programme              User muss entscheiden
E3   Migrationsplan          "Alles / Raum X / Zeig mir"    "Alles"
E4   Redesign-Fälle          LIA-Vorschlag ok?              Vorschlag annehmen
E5   Verify fehlgeschlagen   CCU-Prog wieder an?             Ja (Rollback)
E6   Cleanup                 Endgültig löschen?              Ja nach 4 Wochen
```

Alles andere ist **vollautomatisch**. Kein Entity-Nachschlagen, kein Checkbox-Tracking, kein manuelles YAML-Basteln.

---

## Der Schlüssel: Serial-basiertes Entity-Matching (IMPLEMENTIERT)

```
CCU-Seite                           HA-Seite
─────────                           ────────
Gerät: HmIPW-SCTHD                 device_registry:
  Serial: 000A1B2C3D                 identifiers: [["homematicip_local", "000A1B2C3D"]]
  Kanal 1: MAINTENANCE              
  Kanal 5: CLIMATECONTROL_FLOOR     entity: climate.wohnzimmer_000a1b2c3d
  Kanal 9: HEATING_SHUTTER_CONTACT  entity: binary_sensor.wohnzimmer_fenster

EntityMatcher (lia_ccu_entity_match.py):
  1. device_registry → Serial extrahieren (strip @interface)
  2. entity_registry → unique_id parsen (Serial:Kanal_Datenpunkt)
  3. match(serial) → {device, entities[]}
  4. match_dp(serial, kanal, dp) → exakte entity_id
  5. match_rate(ccu_serials) → {rate, matched, unmatched}

  Prüft: Device UND Entities vorhanden (nicht nur Device-Eintrag)
  Auth:  automations.yaml scannen für ALREADY_IN_HA Erkennung
```

---

## Klassifizierung (IMPLEMENTIERT)

```
lia_ccu_classify.py — eine Datei, eine Wahrheit

Programme:
  ┌─ aktiv?
  │   nein → SKIP
  │   ja ──┬─ System/Monitoring Pattern? → STAYS_CCU
  │        ├─ Zähler Pattern?            → MIGRATE Phase 2
  │        ├─ Obsolet + nie ausgeführt?  → OBSOLET
  │        ├─ Alle Serials in HA-Autos?  → ALREADY_IN_HA
  │        ├─ ReGa > 5 Zeilen?          → MANUAL (REVIEW)
  │        ├─ ReGa ≤ 5 Zeilen?          → REVIEW
  │        ├─ Script ≤ 3 Zeilen?        → L0 (Auto-Migration)
  │        └─ sonst                      → L1 (LIA-gestützt)

Systemvariablen:
  ┌─ beschreibbar?
  │   nein → read-only Sensor (kein HAHM nötig)
  │   ja ──┬─ HAHM gesetzt? → bereit für HA-Write
  │        └─ HAHM fehlt?   → Aktion: HAHM setzen
  └─ Zähler-Sysvar? → markiert für Phase 2 Cleanup

Datenpunkte (CCU → HA):
  35+ Mappings, ambige mit Kommentar:
    STATE  → switch/light  (device_type disambiguiert in Phase 3)
    LEVEL  → light/cover   (device_type disambiguiert in Phase 3)
    Alle anderen → eindeutig
```

---

## Report v2.0 Struktur (IMPLEMENTIERT)

```
┌─────────────────────────────────────────┐
│ SUMMARY (das Erste was der User sieht)  │
│                                         │
│ · Match-Rate: 94% ✅                    │
│ · 3 Programme bereits in HA             │
│ · 2 Programme obsolet                   │
│ · 12 Programme migrierbar (Phase 1)     │
│ · 4 Zähler-Programme (Phase 2)          │
│ · 2 Programme Review nötig              │
│ · 5 Sysvars brauchen HAHM              │
│ · 23 Direktverknüpfungen (bleiben)      │
│                                         │
│ Zahlen-Tabelle                          │
├─────────────────────────────────────────┤
│ PROGRAMME nach Kategorie                │
│ · 🟢 Migrierbar (L0 Scripts inline)     │
│ · ✅ Bereits in HA                       │
│ · 🗑️ Obsolet                            │
│ · 🟠 Review nötig (Scripts inline)       │
│ · ⚙️ Bleibt auf CCU                     │
│ · ⬜ Deaktiviert                         │
├─────────────────────────────────────────┤
│ SYSTEMVARIABLEN                         │
│ · Beschreibbar (HAHM-Status + Aktion)   │
│ · Read-Only                             │
├─────────────────────────────────────────┤
│ ENTITY-MATCHING                         │
│ · Zahlen + nicht gematchte Serials       │
├─────────────────────────────────────────┤
│ DIREKTVERKNÜPFUNGEN                     │
│ · Pro Interface (partial bei Fehler)     │
├─────────────────────────────────────────┤
│ HA-BESTANDSAUFNAHME                     │
│ · Automations, Helpers, utility_meter    │
├─────────────────────────────────────────┤
│ NÄCHSTE SCHRITTE                        │
│ · "Zeig mir den Migrationsplan"          │
│ · "Migriere Programm <ID>"              │
│ · "Migriere Phase 1"                    │
└─────────────────────────────────────────┘
```

---

## Codex-Review Fixes (alle angewendet)

| # | Issue | Fix | Status |
|---|---|---|---|
| 1 | match_rate zählt Device ohne Entities | Prüft `result and result["entities"]` | ✅ |
| 2 | ALREADY_IN_HA nie getriggert | Programme nach Entity-Matching klassifiziert; Scanner nutzt shared `_extract_serials_from_program()` (Regadom+JSON-RPC, bare Serial); kein duplizierter Regex mehr | ✅ |
| 3 | JSON ohne try/except | Alle Registry-Loader mit `(OSError, json.JSONDecodeError)` | ✅ |
| 4 | `data["data"]["entries"]` ohne .get() | Durchgehend `.get()` inkl. `entry.get("entry_id")` | ✅ |
| 5 | Unused import classify_direct_link | Entfernt | ✅ |
| 6 | OUTPUT_DIR.mkdir() als Seiteneffekt | In main() verschoben | ✅ |
| 7 | getLinkPeers Fehler verschluckt | Exceptions UND Error-Dicts in result["warnings"] geloggt | ✅ |
| 8 | DP-Mapping Ambiguität | Kommentar mit Disambiguierungs-Regel für Phase 3 | ✅ |
| 9 | Credentials in XML-RPC URL | Custom AuthTransport mit Base64 Header | ✅ |

---

## Was CCU-seitig NIE angefasst wird

- Direktverknüpfungen (laufen ohne CCU-Prozessor)
- Funk-Parameter (Sendeleistung, Roaming, AES)
- Geräte-Konfiguration (Kanaltypen, Profile)
- Heizungsgruppen / VirtualDevices (HmIP-HEATING)
- SCTHD/FALMOT Direktverknüpfungen + Schedule-Data
- **Energie-Counter der FSM/PSM/BSM** — die Sensoren existieren BEREITS in HA
  via homematicip_local (sensor.*_energy, state_class: total_increasing).
  Wir migrieren NUR die Aggregation (CCU prgEnergyCounter_* → HA utility_meter).
  Die Zähler-Werte selbst werden NICHT angefasst.

---

## Anti-Patterns

| NICHT                                    | STATTDESSEN                              |
|------------------------------------------|------------------------------------------|
| Entity-IDs manuell nachschlagen          | Serial-basiert auto-matchen              |
| Jede Automation einzeln bestätigen       | Batch-Bestätigung pro Kategorie          |
| Blueprints verwenden                     | Direkte Automationen                     |
| Alles auf einmal live schalten           | Deaktiviert erstellen, einzeln anschalten|
| CCU-Programme löschen                    | Nur deaktivieren, 4 Wochen warten       |
| CCU-Workarounds 1:1 übernehmen          | In HA sauber lösen oder weglassen        |
| User nach Raum-Zuordnung fragen          | CCU Räume/Gewerke auslesen               |
| Funk-Parameter anfassen                  | CCU bleibt Funk-Master                   |
| Big-Bang Migration                       | Schrittweise mit Parität                 |
| Credentials in URLs                      | AuthTransport mit Header                 |
| Ambige DP-Mappings blind nutzen          | device_type als Disambiguator            |
