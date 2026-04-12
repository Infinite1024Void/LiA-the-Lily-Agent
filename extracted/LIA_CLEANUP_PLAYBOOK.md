# LIA Cleanup Playbook
<!-- v2.2 · 2026-03-20 · lily-agent -->
<!-- Laden bei: lia cleanup / lia cleanup registry / lia cleanup yaml -->

## Zweck

Systematisches Aufraeumen von HA-Systemen: Entity-Registry-Leichen, Device-Orphans,
tote YAML-Referenzen, Dateisystem-Muell. Immer mit Verifikation, nie blind.

**Grundsatz:** Scannen → Kategorisieren → Batch-weise loeschen → Verifizieren.

---

## 1. TOOLING

### 1.1 Scripts

| Script | Funktion |
|--------|----------|
| `lia_orphan_detect.py` v2.2 | 6-Phasen-Scan + Strukturfilter (Entities, Automations, Recorder-DB, Devices, Filesystem, Stale Helpers) |
| `lia_registry_cleanup.py` v2 | WebSocket-basiertes Loeschen mit Auto-Backup |

### 1.2 Dependencies

```bash
# L-ER-08/18: --break-system-packages IMMER mitgeben (PEP 668)
pip install websocket-client --break-system-packages -q
```

### 1.3 Deployment

Scripts werden von `install.sh` nach `/config/.lily-agent/tools/cleanup/` installiert.
Voraussetzung: `pip install websocket-client --break-system-packages -q`

```

---

## 2. SCAN — 5 Phasen

### Phase 1 — Entity Registry (unavailable + restored)

Sammelt alle Entities mit state=unavailable. Zusaetzlich `restored=true`
(L-ER-09: HA hat sie aus DB wiederhergestellt, aber keine Integration definiert sie mehr).

**Strukturfilter (Phase 0)** — folgende Entities werden VOR der Analyse ausgeschlossen:

| Pattern | Grund | Typische Anzahl |
|---------|-------|-----------------|
| HmIP RCV-50 virtuelle Kanaele | 50+ Buttons/Events pro Geraet, strukturell unavailable | 150+ |
| HmIP A630 Eingangsmodul | 32 Kanaele, nie alle belegt | 32 |
| HmIP Glasdisplay | 41 Kanaele | 41 |
| `*_rssi_peer` Sensoren | Unavailable ohne Peer-Link, kein Orphan (L-ER-36) | 8+ |
| `scene.*` (Hue) | state=unknown ist normal fuer Szenen (L-ER-35) | 27+ |
| `update.*` Entities | Zigbee FW, HACS — strukturell unavailable | variabel |
| HmIP `verknuepfungspartner` | Fussbodenheizung ohne Thermostat-Partner | 4+ |
| HmIP Kanaele >16 | Multi-Channel-Devices mit hohen Kanalnummern | variabel |

### Phase 2 — Automation-Leichen

Automation in Entity-Registry aber NICHT in automations.yaml = sicher loeschbar.
Pruefung: `automation.xyz` → ist `xyz` ODER `automation.xyz` in automations.yaml?

### Phase 3 — Recorder-DB Drei-Klassen-Check

**L-ER-03: `last_changed` ist wertlos.** HA setzt bei jedem Restart alle Entities
kurz auf unavailable → `last_changed` wird ueberschrieben. Einzig valide Quelle:
`states` Tabelle in home-assistant_v2.db.

Query: Letzter State der NICHT `unavailable` oder `unknown` war.

| Klasse | Kriterium | Aktion |
|--------|-----------|--------|
| NIE gueltig | Kein nicht-unavailable State in DB | Sicher loeschen |
| Stale >7d | Letzter gueltiger State >7 Tage alt | Manuell pruefen |
| Kuerzlich aktiv <7d | Letzter gueltiger State <7 Tage | Nicht anfassen |

### Phase 4 — Device Orphans

Devices ohne zugehoerige Entities. Entsteht nach Entity-Cleanup (L-ER-11).

**Filter:** hci0/Bluetooth Radio ist kein Orphan (L-ER-22) — aktive Hardware
die ueber BT-Proxies arbeitet.

**L-ER-20:** Fritz/ZHA/ESPHome blockieren programmatisches Device-Removal.
Nur ueber HA-UI loeschbar:
- Fritz: Geraet in FritzBox loeschen (Heimnetz → Netzwerk)
- ZHA: Einstellungen → Geraete & Dienste → ZHA → Geraet entfernen
- ESPHome: ESPHome Dashboard → Device loeschen

### Phase 5 — Dateisystem

| Kategorie | Pfad | Sicher? | Hinweis |
|-----------|------|---------|---------|
| `__pycache__` | `/config/custom_components/**/` | Ja | L-ER-12: Dreame allein ~42 MB. HA erstellt neu. |
| Z2M Logs | `/config/zigbee2mqtt/log/` | Ja | L-ER-14: Kein Auto-Rotate. Alles ausser aktuellstem. |
| Bambu Cache | `/config/www/media/ha-bambulab/` | Ja | L-ER-13/25: ~300 MB bei moderater Nutzung. |
| Pre-Change | `/config/.lily-agent/pre-change/` | Ja | Eigene Backups, Originale laengst aktiv. |
| Deploy | `/config/lily-agent-v*/` | Ja | L-ER-26: Bleiben nach Install liegen. |
| YAML Backups | `/config/*.bak*` | Ja | L-ER-27: Redundant wenn pre-change existiert. |
| Recorder DB | `/config/home-assistant_v2.db` | NEIN | L-ER-15: 365d History gewollt. Nie purgen. |
| Z2M Backup | `coordinator_backup.json` | NEIN | L-ER-24: Aktiv genutzt. Nie loeschen. |

### Phase 6 — Stale Helpers (L-ER-56)

Helper-Entities (`input_boolean`, `input_number`, `input_select`, `input_text`,
`input_datetime`, `timer`, `counter`) die in `packages/*.yaml` definiert sind
aber nirgends referenziert werden.

**Suchraum:**
- `automations.yaml` — Trigger, Conditions, Actions
- `scripts.yaml` — Script-Aktionen
- `packages/*.yaml` — Kreuzreferenzen zwischen Packages
- `configuration.yaml` — Templates, Customize
- `.storage/lovelace*` — Dashboard-Karten

**Einschraenkung:** Dynamische Jinja2-Referenzen (`states('input_boolean.' ~ var)`)
werden nicht erkannt. Stale Helpers daher immer manuell pruefen bevor loeschen.

**Nicht loeschen:** FSM-Helpers (`fsm_*`), aktive Timer, alles was in laufenden
Automations gebraucht wird.

**Output:** `/tmp/lia_stale_helpers.json` mit Definition-Pfad pro Helper.

---

## 3. CLEANUP REIHENFOLGE (L-ER-17, erweitert)

```
1. Automation-Leichen (sicherste Kategorie)
   → grep gegen automations.yaml
   → WebSocket entity_registry/remove

2. Bekannte Duplikate (HmIP/Template/firmware_auto_update)
   → Domain-basiert, Integration-Update erzeugt Massen-Duplikate (L-ER-05)

3. Nie-gueltig per Recorder-DB
   → Phase 3 "never_valid" Klasse

4. restored=true Helpers
   → L-ER-09: grep ueber alle YAML, wenn nirgends → loeschen

5. Verwaiste Devices
   → Phase 4, hci0 gefiltert
   → Fritz/ZHA/ESPHome nur ueber UI (L-ER-20)

6. Dateisystem
   → __pycache__, Z2M Logs, Bambu Cache, pre-change, deploy artifacts

6b. Stale Helpers (L-ER-56)
   → Package-Definition loeschen + Entity per WebSocket entfernen
   → Vorsicht: Jinja2-Dynamik nicht erkennbar, manuell pruefen

7. Grauzone manuell
   → Stale >7d Entities: Geraet einschalten, pruefen, entscheiden
```

---

## 4. LOESCHEN — Entity Registry

### 4.1 Einziger Weg: WebSocket

**L-ER-07:** REST DELETE (`DELETE /api/states/entity_id`) entfernt nur den State,
nicht den Registry-Eintrag. Einziger Weg: WebSocket `config/entity_registry/remove`.

### 4.2 Ablauf

```bash
# 1. Komplett-Scan (read-only)
lia cleanup all

# 2. Kandidatenliste prüfen (!)

# 3. Anwenden (Backup + Trash + ha core check + Auto-Rollback)
lia cleanup apply

# 4. Papierkorb prüfen
lia cleanup trash list

# 5. Bei Bedarf: wiederherstellen
lia cleanup trash restore <SID>

# 6. Erst nach Verifikation: permanent löschen
lia cleanup trash empty <SID>
```

> **Intern:** `lia cleanup` nutzt `tools/cleanup/lia_orphan_detect.py` und
> `tools/cleanup/lia_registry_cleanup.py` als Backend. Nicht direkt aufrufen —
> der CLI-Pfad bietet Session-Tracking, Manifest, Trash und Auto-Rollback.

### 4.3 Regeln

```
□ IMMER Report pruefen vor Loeschen
□ NIE alle unavailable auf einmal — Reihenfolge einhalten
□ NIE REST DELETE fuer Registry
□ IMMER Automations-Leichen zuerst (sicherste Kategorie)
□ IMMER Backup vorhanden (cleanup-script macht Auto-Backup)
□ Bei Integrationen: Integration aktiv? Geraet online?
□ Nach Entity-Cleanup: Device-Orphans als Follow-up pruefen (L-ER-11)
□ pip install --break-system-packages nicht vergessen (L-ER-08/18)
```

---

## 5. CLEANUP PROCEDURE (pro Anlage)

```
Phase A — Inventory (read-only)
  □ lia cleanup all
  □ Kandidatenliste lesen
  □ Entscheidung: welche Kategorien heute loeschen?

Phase B — Safe Cleanup
  □ lia cleanup apply
  □ Verifikation: lia cleanup trash list
  □ ha automation reload

Phase C — Device Cleanup
  □ Verwaiste Devices aus Report
  □ Cast/Fritz/ZHA: ueber HA-UI loeschen
  □ hci0: nicht anfassen (L-ER-22)

Phase D — Filesystem Cleanup
  □ __pycache__: find ... -name "__pycache__" -exec rm -rf {} +
  □ Z2M Logs: alles ausser aktuellstem
  □ Bambu Cache: rm -rf www/media/ha-bambulab/*
  □ Pre-change Backups: rm /config/.lily-agent/pre-change/*
  □ Deploy Artifacts: rm -rf /config/lily-agent-v*

Phase D2 — Stale Helpers
  □ /tmp/lia_stale_helpers.json pruefen
  □ Pro Helper: Jinja2-Templates + custom Dashboard-Cards checken
  □ Package-Definition entfernen (YAML editieren)
  □ Entity per WebSocket loeschen (lia cleanup apply)
  □ ha core check + reload

Phase E — Grauzone (tagsüber)
  □ Stale >7d Entities prüfen: Gerät einschalten
  □ Wenn online → behalten
  □ Wenn nie online → loeschen

Ergebnis dokumentieren in system-info.md:
  "Cleanup YYYY-MM-DD: N Entities, N Devices, N MB Dateien"
```

---

## 6. SICHERHEITSNETZ

**Auto-Backup:** `lia cleanup apply` erstellt automatisch Kopie von
`core.entity_registry` in `/config/.lily-agent/pre-change/`.

**Rollback:**
```bash
cp /config/.lily-agent/pre-change/core.entity_registry.<timestamp> \
   /config/.storage/core.entity_registry
ha core restart
```

**Wichtig:**
- Entity-Registry-Aenderungen sind sofort wirksam (WebSocket)
- Device-Registry-Aenderungen ebenso
- Kein einfaches Undo — Backup ist Pflicht
- Recorder-DB nie purgen ohne explizite Anweisung (L-ER-15)

---

## 7. ANTI-PATTERNS

| Code | Pattern | Regel |
|------|---------|-------|
| L-ER-03 | `last_changed` fuer Stale-Detection | Immer Recorder-DB verwenden |
| L-ER-07 | REST DELETE fuer Entity-Registry | Nur WebSocket entity_registry/remove |
| L-ER-08 | pip install ohne --break-system-packages | HAOS hat PEP 668 aktiv |
| L-ER-20 | Programmatisches Device-Removal bei Fritz/ZHA | Nur ueber HA-UI |
| L-ER-22 | hci0 als Orphan melden | Aktive Hardware, filtern |
| L-ER-24 | coordinator_backup.json loeschen | Z2M-Netzwerk-Restore, nie loeschen |
| L-ER-28 | Git-Operationen auf Live-System | Nie proaktiv, nur auf Anweisung |
| L-ER-30 | git add -A auf /config/ | Zieht .storage, secrets, DB ins Repo |
| L-ER-32 | Optionslisten statt direkt handeln | Klare Anweisung = direkt ausfuehren |
| L-ER-33 | HmIP RCV-50/A630/Glasdisplay als Orphan melden | Strukturell unavailable, filtern |
| L-ER-34 | Scan-Zahlen springen ohne Filter | Immer gleiche Filter, sonst verunsichern Zahlen |
| L-ER-35 | Hue-Szenen (unknown) als Muell melden | Szenen haben keinen klassischen State |
| L-ER-36 | HmIP rssi_peer als Orphan melden | Unavailable ohne Peer-Link ist strukturell |
| L-ER-49 | Device loeschen ohne Entity-Check | Entities ueberleben Device-Removal, Folge-Scan noetig |
| L-ER-56 | Stale Helpers ignorieren | Definiert aber unreferenziert = Ballast, Phase 6 pruefen |

---

*LIA_CLEANUP_PLAYBOOK.md v2.2 — lily-agent | SmarthomeLily*
