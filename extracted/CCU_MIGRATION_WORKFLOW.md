# CCU → HA Migration Workflow
<!-- v2.0 · 2026-03-20 · Generisch für alle Anlagen mit homematicip_local -->
<!-- Ersetzt: LIA_CCU_MIGRATION_PLAYBOOK.md v1.0 + CCU_MIGRATION_WORKFLOW.md v1.0 -->
<!-- Laden bei: lia ccu scan / lia ccu migrate -->

## Ziel

ReGa-Entlastung durch schrittweise Migration von CCU-Programmen und Systemvariablen nach HA.
Die CCU bleibt als Hardware-Backbone (Direkt-Links, Heizungsgruppen), verliert aber die Logik-Last.

Anlagenspezifische Details (Programme, Geräte, Entity-IDs, Fortschritt) → `CCU_MIGRATION_<ANLAGE>.md`.

---

## Prinzipien

| ID | Prinzip | Kurzregel |
|----|---------|-----------|
| P-M1 | Scan first, migrate second | Nie blind aus CCU-Screenshots portieren |
| P-M2 | Deaktivieren statt Löschen | 48h Beobachtung → dann löschen |
| P-M3 | Direkt-Links bleiben in CCU | Laufen ohne CCU-Prozessor, Migration = Verschlechterung |
| P-M4 | Heizungsgruppen bleiben in CCU | VirtualDevices (INT000000x) = beste Heizungssteuerung |
| P-M5 | HAHM-Marker vor Automations | Reihenfolge: HAHM → clear_cache → Restart → Deploy |
| P-M6 | Entity-IDs immer verifizieren | Nie annehmen — immer Developer Tools oder Query-Script |

---

## Übersicht

```
VORBEREITUNG
  V-1  HA-Bestandsaufnahme
  V-2  CCU-Scan
  V-3  Abgleich + Kategorisierung
  V-4  Entity-Mapping
  V-5  secrets.yaml + entry_id
  ── GATE V ──

INFRASTRUKTUR
  I-1  CCU-Firewall verifiziert
  I-2  HAHM-Marker gesetzt
  I-3  clear_cache + ha core restart
  I-4  Neue Entities verifiziert
  ── GATE I ──

PHASE 1 — USER-PROGRAMME
  P1-1  YAML generieren
  P1-2  Entity-IDs verifiziert (kein Platzhalter)
  P1-3  Backup automations.yaml
  P1-4  Deploy + ha core check + reload
  P1-5  Funktionstest (Trace)
  P1-6  48h Beobachtung
  P1-7  CCU-Programme deaktivieren
  ── GATE P1 ──

PHASE 2 — ZÄHLER-PROGRAMME
  P2-1  Energy/Weather Entity-IDs verifiziert
  P2-2  utility_meter YAML generiert
  P2-3  Backup configuration.yaml
  P2-4  Deploy + ha core check + ha core restart (!)
  P2-5  utility_meter Entities sichtbar + Wert ≠ unknown
  P2-6  Mitternacht abwarten → daily reset prüfen
  P2-7  48h Beobachtung
  P2-8  CCU-Zähler-Programme deaktivieren
  ── GATE P2 ──

PHASE 3 — AUFRÄUMEN
  P3-1  7 Tage stabil nach P2
  P3-2  Obsolete Sysvars in CCU löschen
  P3-3  Deaktivierte CCU-Programme löschen
  P3-4  system-info.md aktualisieren
  P3-5  Scan-Report archivieren
  ── GATE P3 ──
```

---

## Abhängigkeiten

```
V-1 ──┐
V-2 ──┼── V-3 ── V-4 ── V-5 ── GATE V
      │
I-1 ──┼── I-2 ── I-3 ── I-4 ── GATE I
      │                            │
      │                     ┌──────┘
      │                     ▼
      │              P1-1 ── P1-2 ── P1-3 ── P1-4 ── P1-5 ── P1-6 ── P1-7 ── GATE P1
      │                                                                           │
      │                                                                    ┌──────┘
      │                                                                    ▼
      │                                                  P2-1 ── ... ── P2-8 ── GATE P2
      │                                                                            │
      │                                                                     ┌──────┘
      │                                                                     ▼
      │                                                       P3-1 ── ... ── GATE P3
```

V-1 und V-2 können parallel laufen. Phase 1 und 2 sind sequentiell (Phase 2 braucht Restart).

---

## VORBEREITUNG

### V-1: HA-Bestandsaufnahme

**Was:** Verstehen was SCHON in HA läuft, bevor die CCU angefasst wird.

**Prüfen:**
- Alle vorhandenen Automations
- Vorhandene utility_meter Entities
- Energy-Sensoren (device_class=energy)
- Rain/Sunshine-Sensoren
- `configuration.yaml`: existiert `utility_meter:` bereits?
- Bestehende input_boolean/input_number Helpers

**Tool:** `bestandsaufnahme.py` oder Developer Tools → States

**Gate V-1:** Liste aller vorhandenen HA-Automations und Helper liegt vor.

---

### V-2: CCU-Scan

**Voraussetzung:** CCU erreichbar (kann I-1 vorziehen wenn Scan scheitert).

```bash
python3 /config/.lily-agent/tools/migration/lia_ccu_migration_scan.py
python3 /tmp/lia_ccu_migration_scan.py
```

**Output:** `/config/logs/lia-migration-<datum>.md`

**Gate V-2:** Scan-Report liegt vor: Programmliste, Sysvar-Liste, Direktlink-Inventar.

---

### V-3: Abgleich + Kategorisierung

**Was:** CCU-Report (V-2) gegen HA-Bestandsaufnahme (V-1) legen. Pro Programm entscheiden.

**Kategorien:**

| Kategorie | Bedeutung | Aktion |
|-----------|-----------|--------|
| MIGRATE | Logik gehört nach HA | YAML erstellen |
| ALREADY_IN_HA | HA hat bereits equivalente Automation | Nur CCU deaktivieren |
| STAYS_CCU | Direkt-Link / Heizungsgruppe / Hardware-Logik | Nichts tun |
| OBSOLETE | Programm tut nichts Sinnvolles mehr | Direkt deaktivieren |
| REVIEW | Unklar, manuelle Analyse nötig | Einzeln besprechen |

**Abgleich-Fragen pro Programm:**
1. Hat HA bereits eine Automation die dasselbe tut? → ALREADY_IN_HA
2. Ist es ein Direkt-Link-Programm? → STAYS_CCU
3. Ist es ein Zähler (`prgEnergyCounter_*`, `prgRainCounter_*`)? → MIGRATE Phase 2
4. Ist es User-Logik (Benachrichtigung, Sysvar, Heizung-Tür)? → MIGRATE Phase 1
5. Braucht jemand das noch? → OBSOLETE / REVIEW

**LIA-Beratung pro MIGRATE-Programm:**

```
Programm [ID] "Name"
─────────────────────────────
Trigger:   [was in CCU triggert]
Aktion:    [was die CCU tut]
HA-Equiv:  [was LIA vorschlägt]

Format:       Grafisch ✅ / YAML ❌
Begründung:   [kurz]
Zusammenfassen mit: [IDs] / Nein
```

**Entscheidungshilfe Format:**

| Kriterium | Empfehlung |
|-----------|------------|
| Einfacher Trigger → eine Aktion | ✅ Grafisch (HA UI Editor) |
| Mehrere Trigger, gleiche Aktion | ✅ Grafisch |
| Telegram-Benachrichtigung | ✅ Grafisch (User will Text anpassen) |
| Bedingungen + choose | ⚠️ YAML |
| Zähler, utility_meter | ❌ YAML (kein UI-Support) |
| FSM | ❌ YAML |

**Entscheidungshilfe Zusammenfassung:**

Zusammenfassen wenn: identische Logik, gleiche Ziel-Entity, User will gemeinsam schalten.
Nicht zusammenfassen wenn: unterschiedliche Timer, unterschiedliche Eskalation, einzeln deaktivierbar.

**Gate V-3:** Jedes CCU-Programm hat eine Kategorie. Ergebnis → `CCU_MIGRATION_<ANLAGE>.md`.

---

### V-4: Entity-Mapping

**Was:** Für jedes MIGRATE-Programm: CCU-Gerätenamen → HA Entity-IDs auflösen.

**Methode:**
1. HW-Adresse aus Scan-Report
2. Developer Tools → States → nach HW-Adresse filtern
3. ODER Query-Script

**Typische Fallen:**
- Umlaute → HA slugified anders als erwartet
- Mehrkanalige Geräte → mehrere Entities pro HW-Adresse
- `binary_sensor` vs `sensor` — Typ muss stimmen
- climate Entities für Heizungsgruppen heißen nicht wie erwartet

**Gate V-4:** Entity-Mapping-Tabelle: CCU-Gerät → HW-Adresse → HA Entity-ID (verifiziert).

---

### V-5: secrets.yaml + entry_id

```bash
cat > /tmp/lia_query.py << 'PYEOF'
import json
with open('/config/.storage/core.config_entries') as f:
    d = json.load(f)
for e in d['data']['entries']:
    if e.get('domain') == 'homematicip_local':
        print(f"entry_id: {e['entry_id']}")
        print(f"host: {e.get('data',{}).get('host','?')}")
PYEOF
python3 /tmp/lia_query.py
```

Eintragen in `/config/secrets.yaml`:
```yaml
<s>_entry_id: "xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx"
```

**Gate V-5:** `!secret <s>_entry_id` referenzierbar.

---

### ── GATE V ──

```
✅ HA-Bestandsaufnahme liegt vor (V-1)
✅ CCU-Scan-Report liegt vor (V-2)
✅ Jedes Programm kategorisiert (V-3)
✅ Entity-Mapping-Tabelle verifiziert (V-4)
✅ entry_id in secrets.yaml (V-5)
```

---

## INFRASTRUKTUR

### I-1: CCU-Firewall

CCU WebUI → Einstellungen → Systemsteuerung → Firewall:

```
Firewall-Richtlinie:        Ports offen
Homematic XML-RPC API:      Vollzugriff
Remote Homematic-Script:    Vollzugriff
Port-Freigabe:              2000; 2001; 2010; 42001; 42010; 8181; 49292
IP-Adressen (optional):     192.168.x.x/24 UND 172.16.0.0/12
```

**Problem „Eingeschränkter Zugriff":**
Das Scan-Script läuft im Docker-Container (172.x.x.x). Entweder „Ports offen" oder 172.16.0.0/12 in IP-Allowlist.

**Test:**
```bash
cat > /tmp/lia_query.py << 'PYEOF'
import urllib.request, json
req = urllib.request.Request("http://<CCU-IP>/api/homematic.cgi",
    headers={"Content-Type": "application/json"},
    data=json.dumps({"method": "Session.login",
        "params": {"username": "Admin", "password": ""}}).encode())
try:
    r = urllib.request.urlopen(req, timeout=5)
    print("✅ CCU erreichbar")
except Exception as e:
    print(f"❌ CCU nicht erreichbar: {e}")
PYEOF
python3 /tmp/lia_query.py
```

**Gate I-1:** CCU antwortet auf JSON-RPC aus dem HA-Container.

---

### I-2: HAHM-Marker setzen

Nur nötig für Sysvars die HA SCHREIBEN soll (Phase 1 Automations).
Nicht nötig für Nur-Lese-Sysvars oder Zähler-Sysvars.

CCU WebUI → Status und Bedienung → Systemvariablen → Variable → Beschreibung: `HAHM`

Welche Sysvars → steht in `CCU_MIGRATION_<ANLAGE>.md`.

**Gate I-2:** Alle beschreibbaren Sysvars haben HAHM-Marker.

---

### I-3: clear_cache + ha core restart

```bash
# Cache leeren
ha rest post /api/services/homematicip_local/clear_cache '{"entry_id": "<ENTRY_ID>"}'

# Restart (Pflicht nach HAHM-Änderung)
ha core restart
```

**⚠️ ha core restart = Downtime ~2 Min. Zeitpunkt absprechen.**

**Gate I-3:** HA ist wieder online.

---

### I-4: Neue Entities verifiziert

Nach Restart: HAHM-Sysvars als beschreibbare Entities sichtbar?

```bash
cat > /tmp/lia_query.py << 'PYEOF'
import json, os, urllib.request
SUPERVISOR_TOKEN = os.environ.get("SUPERVISOR_TOKEN", "")
req = urllib.request.Request("http://supervisor/core/api/states",
    headers={"Authorization": f"Bearer {SUPERVISOR_TOKEN}"})
with urllib.request.urlopen(req) as r:
    states = json.loads(r.read())
for s in states:
    if "sv_" in s["entity_id"].lower():
        print(f"{s['entity_id']} = {s['state']}")
PYEOF
python3 /tmp/lia_query.py
```

**Gate I-4:** Alle HAHM-Sysvars sichtbar und beschreibbar.

---

### ── GATE I ──

```
✅ CCU-Firewall offen (I-1)
✅ HAHM-Marker gesetzt (I-2)
✅ clear_cache + restart durchgeführt (I-3)
✅ Neue Entities verifiziert (I-4)
```

---

## PHASE 1 — USER-PROGRAMME

### P1-1: YAML generieren

Automations-YAML für alle MIGRATE-Programme aus V-3.

**YAML-Regeln:**
- `mode: single` für Benachrichtigungen, `mode: restart` für Tür/Fenster-Logik
- `not_from: [unavailable, unknown]` bei State-Triggern
- `!secret <s>_entry_id` für entry_id
- `description:` mit CCU-Programm-ID
- `trigger: homeassistant` + `event: start` (nie `trigger: homeassistant_started`)
- `"OFF"` in Anführungszeichen in YAML options (parst sonst als boolean false)

**Typische CCU → HA Muster:**

```
CCU: Systemzustand bei Änderung → Sysvar setzen
HA:  trigger: state → set_variable_value

CCU: Kanalzustand offen → verzögert N Minuten → Kanalauswahl (Heizung)
HA:  trigger: state to: on → delay: Nmin → climate.set_temperature: 12°

CCU: Zeit: täglich 07:00 → Aktion
HA:  trigger: time at: "07:00:00" → ...

CCU: Systemzustand bei Neustart
HA:  trigger: homeassistant event: start → delay: 30s → ...
```

**Gate P1-1:** YAML-Datei existiert.

---

### P1-2: Entity-IDs verifiziert

```bash
grep -n "PLACEHOLDER\|ERSETZEN\|PRÜFEN\|anpassen" <phase1_yaml>
```

**Gate P1-2:** 0 Treffer.

---

### P1-3: Backup

```bash
cp /config/automations.yaml /config/.lily-agent/pre-change/automations.yaml.$(date +%s)
```

---

### P1-4: Deploy + Check + Reload

```bash
cat <phase1_yaml> >> /config/automations.yaml
ha core check
ha automation reload
```

**Gate P1-4:** `ha core check` grün + neue Automations in Developer Tools sichtbar.

---

### P1-5: Funktionstest

Pro Automation: manuell triggern (Developer Tools → Run Actions) ODER natürliches Event abwarten → Trace prüfen.

**⚠️ Automations die physische Geräte schalten (Heizung, Licht) erzeugen reale Effekte. Nur testen wenn Ergebnis akzeptabel.**

**Gate P1-5:** Mindestens eine Automation erfolgreich getriggert, Trace korrekt.

---

### P1-6: 48h Beobachtung

CCU-Programme laufen parallel zu HA-Automations. Doppelt-Feuern akzeptabel (z.B. doppelte Telegram).

**Prüfen nach 48h:**
- Alle HA-Automations: `last_triggered` ≠ nie
- Keine Fehler: `ha core logs | grep -i error`
- CCU und HA kommen zum selben Ergebnis

**Gate P1-6:** 48h ohne Fehler, Verhalten identisch.

---

### P1-7: CCU-Programme deaktivieren

CCU WebUI → Programme → Checkbox „aktiv" entfernen. **Nicht löschen — erst Phase 3.**

**Gate P1-7:** Programme deaktiviert.

---

### ── GATE P1 ──

```
✅ YAML deployed (P1-1 bis P1-4)
✅ Funktionstest bestanden (P1-5)
✅ 48h ohne Fehler (P1-6)
✅ CCU-Programme deaktiviert (P1-7)
```

---

## PHASE 2 — ZÄHLER-PROGRAMME

Zähler sind der eigentliche ReGa-Flaschenhals — sie feuern bei jedem Sensor-Update.
Erkennbar an: `prgEnergyCounter_*`, `prgRainCounter_*`, `prgSunshineCounter_*`.

HA-Equivalent: `utility_meter` mit `cycle: daily` — Mitternacht-Reset automatisch.
`prgSetEnergyValuesAtMidnight` wird damit komplett obsolet.

### P2-1: Entity-IDs Energy + Weather

Echte Entity-IDs für alle Energie- und Wetter-Sensoren ermitteln.

**Benötigte Entities:**
- HmIP-BSM/FSM/PSM → `sensor.*_energy` (device_class: energy, unit: kWh)
- HmIP-SWO-PL → `sensor.*_rain_counter` + `sensor.*_sunshine_duration`

**Kritisch:** `state_class` muss `total_increasing` sein — sonst funktioniert utility_meter nicht.

**Tool:** `phase2_entity_check.py`

**Gate P2-1:** Entity-Mapping für alle Zähler, state_class verifiziert.

---

### P2-2: utility_meter YAML

Geht in `configuration.yaml`, NICHT `automations.yaml`. Immer YAML, nie grafisch.

```yaml
utility_meter:
  <s>_energy_<typ>_<id>_daily:
    source: sensor.<verifizierte_entity>_energy
    cycle: daily
    name: "<S> Energie <Name> täglich"

  <s>_energy_<typ>_<id>_monthly:
    source: sensor.<verifizierte_entity>_energy  # gleiche Entity
    cycle: monthly
    name: "<S> Energie <Name> monatlich"
```

Pro Zähler-Gerät: daily + monthly. Wetter: rain + sunshine jeweils daily + monthly.

**Gate P2-2:** YAML ohne PLACEHOLDERs.

---

### P2-3: Backup

```bash
cp /config/configuration.yaml /config/.lily-agent/pre-change/configuration.yaml.$(date +%s)
```

---

### P2-4: Deploy + Check + Restart

**⚠️ utility_meter = neue Helper-Entities → `ha core restart` PFLICHT (nicht nur reload).**

```bash
# utility_meter Block in configuration.yaml einfügen
ha core check
ha core restart
```

**Gate P2-4:** Restart erfolgreich.

---

### P2-5: Entities sichtbar

Developer Tools → States → neue `sensor.*_daily` / `sensor.*_monthly` Entities.

Jede Entity muss: state ≠ `unknown`, unit_of_measurement vorhanden, source-Attribut korrekt.

**Gate P2-5:** Alle utility_meter Entities haben numerischen Wert.

---

### P2-6: Mitternacht-Reset

Nächste Mitternacht abwarten → `sensor.*_daily` muss auf 0 zurücksetzen.

Prüfen: `last_reset` ~00:00 Uhr. Monthly hat NICHT zurückgesetzt.

**Gate P2-6:** Mindestens ein daily-Reset beobachtet.

---

### P2-7 + P2-8: Beobachtung + CCU deaktivieren

Identisch zu P1-6 / P1-7. Alle Zähler-Programme deaktivieren.

---

### ── GATE P2 ──

```
✅ utility_meter deployed + Werte korrekt
✅ Mitternacht-Reset beobachtet
✅ 48h ohne Fehler
✅ CCU-Zähler-Programme deaktiviert
```

---

## PHASE 3 — AUFRÄUMEN

### P3-1: 7-Tage-Stabilitätsfenster

7 volle Tage nach letzter CCU-Deaktivierung. Deckt Wochenrhythmus ab (wöchentlicher Backup, monatlicher Test, Edge Cases bei bestimmten Tageszeiten).

---

### P3-2: Obsolete Sysvars löschen

CCU-Sysvars die nur von migrierten Zähler-Programmen genutzt wurden:
- `svEnergyCounter_*` / `svEnergyCounterOldVal_*`
- `svHmIPRainCounter*` / `svHmIPSunshineCounter*`

CCU WebUI → Systemvariablen → löschen. Nicht löschen: Sysvars die von HA-Automations oder noch-aktiven CCU-Programmen verwendet werden.

---

### P3-3: CCU-Programme endgültig löschen

Alle seit Phase 1 + 2 deaktivierten Programme. Nur wenn kein Programm reaktiviert werden musste.

---

### P3-4 + P3-5: Dokumentation

- `system-info.md`: Migration abgeschlossen, Datum, verbleibende CCU-Funktionen
- Scan-Report archivieren: `/config/logs/lia-migration-*.md`

---

### ── GATE P3 ──

```
✅ 7 Tage stabil
✅ Obsolete Sysvars gelöscht
✅ CCU-Programme gelöscht
✅ Dokumentation aktualisiert
```

**Migration abgeschlossen.** CCU = Direkt-Links + Heizungsgruppen + Hardware-Proxy.

---

## Direkt-Link-Inventar (kein Handlungsbedarf)

Direkt-Links laufen ohne CCU-Prozessor — sie werden NICHT migriert.

| Link-Typ | Beschreibung | Entscheidung |
|----------|-------------|-------------|
| `KEY_TRANSCEIVER` → `BLIND_VIRTUAL_RECEIVER` | Taster → Rolllade | BLEIBT CCU |
| `SHUTTER_CONTACT` → `HEATING_*` | Fenster → Thermostat | BLEIBT CCU |
| `HEATING_*` ↔ `HEATING_*` | Wandthermostat ↔ Heizkörper bidirektional | BLEIBT CCU |
| Interne Gerätetaste → eigener Aktor | Factory-Default | BLEIBT CCU |

Ausnahme: Rollladensteuerung mit HA-Logik erweitern → Direkt-Link bleibt + HA-Automation ergänzt.

---

## Rollback-Kriterien

| Symptom | Aktion |
|---------|--------|
| HA-Automation feuert nicht | CCU-Prog reaktivieren, YAML debuggen |
| utility_meter zeigt `unknown` | CCU-Zähler reaktivieren, Entity fixen |
| Heizung reagiert nicht auf Tür | CCU-Prog reaktivieren, Logik prüfen |
| Telegram kommt nicht | CCU-Prog für Notifications reaktivieren |

**Regel:** Im Zweifel sofort CCU-Programm reaktivieren, dann in Ruhe debuggen.
Deaktivieren ist reversibel — deshalb nie löschen vor Phase 3.

---

## Fehlerbehandlung

| Problem | Ursache | Fix |
|---------|---------|-----|
| Scan: „CCU nicht erreichbar" | Firewall | I-1 |
| Scan: „Login fehlgeschlagen" | Falsches Passwort | Integration → Configure |
| XML-RPC 401 | Docker-IP nicht in Allowlist | 172.16.0.0/12 freigeben |
| `set_variable_value` schlägt fehl | HAHM-Marker fehlt | I-2 |
| `clear_cache` ohne Effekt | Restart vergessen | I-3 |
| utility_meter: `unknown` | Entity-ID falsch | P2-1 wiederholen |
| Automation feuert nicht | Entity-ID falsch | V-4 / P1-2 |

---

## Tool-Inventar

| Tool | Schritt | Zweck |
|------|---------|-------|
| `lia_ccu_migration_scan.py` | V-2 | CCU vollständig scannen |
| `bestandsaufnahme.py` | V-1 | HA-Ist-Zustand auslesen |
| `phase2_entity_check.py` | P2-1 | Energy/Weather Entity-IDs finden |
| Developer Tools → States | V-4, P2-5 | Entity-IDs manuell verifizieren |

**Scan-Script Voraussetzungen:**
- `SUPERVISOR_TOKEN` in Environment (Claude Terminal Pro: automatisch)
- `homematicip_local` Integration aktiv
- CCU-Firewall: JSON-RPC erreichbar (Port 80)
- XML-RPC optional (Port 2001/2010) für Direkt-Links

**Report-Pfad:** `/config/logs/lia-migration-<datum>.md`

---

## Timing-Schätzung

| Phase | Arbeit | Wartezeit |
|-------|--------|-----------|
| Vorbereitung (V) | 1-2h | — |
| Infrastruktur (I) | 30min | 5min (Restart) |
| Phase 1 | 1-2h | 48h |
| Phase 2 | 1h | 48h + 1 Mitternacht |
| Phase 3 | 30min | 7 Tage |
| **Gesamt** | **~5h** | **~10 Tage** |

---

*CCU_MIGRATION_WORKFLOW.md v2.0 · 2026-03-20 · SmarthomeLily*
