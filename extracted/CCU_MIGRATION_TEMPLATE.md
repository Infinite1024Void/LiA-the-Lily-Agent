# CCU Migration — <SYSTEM_NAME>
<!-- v1.0 · <DATUM> -->
<!-- Workflow-Referenz: CCU_MIGRATION_WORKFLOW.md -->
<!-- Erstellt von: lia ccu scan → Report → dieses Dokument -->

## Anlage

| | |
|---|---|
| System | <SYSTEM_NAME> |
| CCU | CCU3 · Firmware <VERSION> |
| CCU-IP | <CCU_IP> |
| HA-Integration | homematicip_local |
| entry_id | `!secret <s>_entry_id` |

---

## Ausgangslage

<!-- Aus V-2 Scan-Report übernehmen -->

| Kategorie | Anzahl | Bemerkung |
|-----------|--------|-----------|
| CCU-Programme | | |
| Systemvariablen | | |
| Direkt-Links HmIP-RF | | bleiben in CCU |
| Heizungsgruppen | | bleiben in CCU (VirtualDevices) |

---

## V-1: HA-Bestandsaufnahme

<!-- Vor dem CCU-Scan: was läuft SCHON in HA? -->
<!-- Tool: bestandsaufnahme.py -->

**Vorhandene Automations:** <!-- Anzahl + relevante Namen -->

**Vorhandene utility_meter:** <!-- ja/nein, welche -->

**Vorhandene Helpers:** <!-- input_boolean, input_number, timer -->

**configuration.yaml utility_meter: Sektion:** <!-- vorhanden / nicht vorhanden -->

---

## V-3: Kategorisierung

### Phase 1 — MIGRATE: User-Programme

| # | CCU-Prog-ID | Programm | HA-Equivalent | Kat |
|---|-------------|----------|---------------|-----|
| 1 | | | | MIGRATE |
<!-- Weitere Zeilen nach Scan-Report -->

### Phase 2 — MIGRATE: Zähler-Programme

**Energie:**

| CCU-Prog-ID | Programm | Gerät (HW-Adresse) | Typ |
|-------------|----------|---------------------|-----|
| | | | |

**Wetter:**

| CCU-Prog-ID | Programm | Gerät (HW-Adresse) | Typ |
|-------------|----------|---------------------|-----|
| | | | |

### ALREADY_IN_HA

<!-- Programme die HA bereits abdeckt — nur CCU deaktivieren -->

| CCU-Prog-ID | Programm | HA-Equivalent |
|-------------|----------|---------------|
| | | |

### STAYS_CCU

<!-- Direkt-Links, Heizungsgruppen, Hardware-Logik -->

| CCU-Prog-ID | Programm | Grund |
|-------------|----------|-------|
| | | |

### OBSOLETE

<!-- Programme ohne Funktion — direkt deaktivieren -->

| CCU-Prog-ID | Programm | Grund |
|-------------|----------|-------|
| | | |

### REVIEW

<!-- Unklar, manuelle Analyse nötig -->

| CCU-Prog-ID | Programm | Frage |
|-------------|----------|-------|
| | | |

**Gate V-3:** ⬜ Alle Programme kategorisiert, keine unbewerteten.

---

## V-4: Entity-Mapping

### Phase 1

| CCU-Gerät | HW-Adresse | Typ | HA Entity-ID | Verifiziert |
|-----------|------------|-----|-------------|-------------|
| | | | | ⬜ |

### Phase 2 — Energie

| CCU-Gerät | HW-Adresse | Typ | HA Entity-ID | state_class | Verifiziert |
|-----------|------------|-----|-------------|-------------|-------------|
| | | | `sensor.???_energy` | | ⬜ |

### Phase 2 — Wetter

| CCU-Gerät | HW-Adresse | Typ | HA Entity-ID | state_class | Verifiziert |
|-----------|------------|-----|-------------|-------------|-------------|
| | | | `sensor.???_rain_counter` | | ⬜ |
| | | | `sensor.???_sunshine_duration` | | ⬜ |

**Gate V-4:** ⬜ Alle Entity-IDs verifiziert, keine `???` übrig.

---

## I-2: HAHM-Marker

<!-- Nur Sysvars die HA schreiben muss -->

| SysVar | Typ | Phase | Status |
|--------|-----|-------|--------|
| | | | ⬜ |

---

## P3-2: Obsolete Sysvars

<!-- Erst löschen nach Phase 2 + 7 Tage stabil -->

| Sysvar-Gruppe | Anzahl | Löschen nach |
|---------------|--------|-------------|
| `svEnergyCounter_*` | | P2 + 7d |
| `svEnergyCounterOldVal_*` | | P2 + 7d |
| `svHmIPRainCounter*` | | P2 + 7d |
| `svHmIPSunshineCounter*` | | P2 + 7d |

---

## Lese-Sysvars (optional)

<!-- Interessante Sysvars als HA-Sensoren, kein HAHM nötig -->

| SysVar | Interesse |
|--------|----------|
| | |

---

## Direkt-Links

<!-- Aus Scan-Report, kein Handlungsbedarf -->

| Kategorie | Anzahl | Entscheidung |
|-----------|--------|-------------|
| Taster → Rolllade | | CCU |
| Fensterkontakt → Thermostat | | CCU |
| Wandthermostat ↔ Heizkörper | | CCU |
| Interne Gerätetaste → Aktor | | CCU |

---

## Artefakte

| Datei | Phase | Status |
|-------|-------|--------|
| `<s>_migration_phase1_automations.yaml` | P1 | ⬜ |
| `<s>_migration_phase2_utility_meters.yaml` | P2 | ⬜ |
| `<s>_bestandsaufnahme.py` | V-1 | ⬜ |
| `<s>_phase2_entity_check.py` | P2-1 | ⬜ |

---

## Fortschritt-Tracker

```
Vorbereitung
  ⬜ V-1  HA-Bestandsaufnahme
  ⬜ V-2  CCU-Scan
  ⬜ V-3  Kategorisierung
  ⬜ V-4  Entity-Mapping verifiziert
  ⬜ V-5  entry_id in secrets.yaml
  ── GATE V ──

Infrastruktur
  ⬜ I-1  CCU-Firewall
  ⬜ I-2  HAHM-Marker
  ⬜ I-3  clear_cache + ha core restart
  ⬜ I-4  Neue Entities verifiziert
  ── GATE I ──

Phase 1 — User-Programme
  ⬜ P1-1  YAML generiert
  ⬜ P1-2  Entity-IDs verifiziert
  ⬜ P1-3  Backup automations.yaml
  ⬜ P1-4  Deploy + check + reload
  ⬜ P1-5  Funktionstest
  ⬜ P1-6  48h Beobachtung
  ⬜ P1-7  CCU-Programme deaktivieren (<IDs>)
  ── GATE P1 ──

Phase 2 — Zähler-Programme
  ⬜ P2-1  Entity-IDs Energy/Weather verifiziert
  ⬜ P2-2  utility_meter YAML fertig
  ⬜ P2-3  Backup configuration.yaml
  ⬜ P2-4  Deploy + check + restart
  ⬜ P2-5  Entities sichtbar
  ⬜ P2-6  Mitternacht-Reset geprüft
  ⬜ P2-7  48h Beobachtung
  ⬜ P2-8  CCU-Programme deaktivieren (<IDs>)
  ── GATE P2 ──

Phase 3 — Aufräumen
  ⬜ P3-1  7 Tage stabil
  ⬜ P3-2  Obsolete Sysvars löschen
  ⬜ P3-3  Programme löschen
  ⬜ P3-4  system-info.md aktualisiert
  ⬜ P3-5  Scan-Report archiviert
  ── GATE P3 ──
```

---

## Besonderheiten dieser Anlage

<!-- Alles was vom Standard-Workflow abweicht -->
<!-- z.B.: kein Telegram, andere Heizungslogik, zusätzliche Integrationen -->

---

*CCU_MIGRATION_<SYSTEM_NAME>.md v1.0 · <DATUM> · SmarthomeLily*
