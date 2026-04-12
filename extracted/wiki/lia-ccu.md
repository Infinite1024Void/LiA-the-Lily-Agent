# lia ccu — CCU3-Migration

> **Hinweis:** Du tippst diese Befehle nicht selbst ein. Schreib Claude einfach was du willst — Claude nutzt diese Werkzeuge automatisch im Hintergrund. Diese Seite dokumentiert die technische Referenz.

`lia ccu` unterstuetzt die Migration von HomeMatic CCU3-Programmen nach Home Assistant. Es analysiert Programme online (via JSON-RPC) oder offline (aus einem `.sbk`-Backup), fuehrt durch den gesamten Migrations-Workflow und erkennt verwaiste Programme.

---

## Voraussetzungen

**Online-Modus:** Aktive `homematicip_local` Integration in HA (v2.5.0+). CCU3-Zugangsdaten werden automatisch aus der Integration gelesen.

**Offline-Modus:** `.sbk`-Backup-Datei (HomeMatic Sicherungsdatei) auf dem System verfuegbar.

---

## Subcommands im Ueberblick

| Subcommand | Aufgabe | Schreibt |
|---|---|---|
| `scan` | Alle CCU3-Programme analysieren → Report | Nein |
| `scan --backup FILE` | Offline-Scan aus .sbk-Backup | Nein |
| `preflight` | Preflight-Check vor Migration | Nein |
| `migrate` | Gefuehrter Migrations-Workflow (NEU v0.7.3) | Ja |
| `latest` | Letzten Migrations-Report anzeigen | Nein |
| `program NAME --backup FILE` | Einzelnes Programm dekomponieren (nur offline) | Nein |
| `orphans --backup FILE` | Verwaiste Programme erkennen (nur offline) | Nein |
| `setup` | homematicip_local Integration einrichten | Ja |
| `teardown` | homematicip_local Integration entfernen | Ja |

---

## lia ccu preflight

Prueft ob alle Voraussetzungen fuer die Migration erfuellt sind:
- Ports erreichbar (JSON-RPC, ReGa)
- Firewall-Regeln OK
- CUxD-Status
- ReGa-Verbindung

```bash
lia ccu preflight
```

---

## lia ccu scan

Analysiert alle CCU3-Programme und erstellt einen strukturierten Migrations-Report.

**Online-Ablauf:**
1. CCU-Zugangsdaten aus HA lesen (`homematicip_local` Config Entry)
2. JSON-RPC-Verbindung zur CCU3 aufbauen
3. Alle Programme via `Program.getAll()` laden
4. Trigger, Bedingungen, Aktionen parsen
5. Komplexitaets-Score berechnen
6. HA-Entsprechung vorschlagen
7. Report als Markdown in `/config/logs/`

**Offline-Ablauf:**
1. `.sbk`-Datei oeffnen (tar-Archiv)
2. `homematic.regadom` extrahieren
3. `lia_regadom_parser.py` parst die XML-Struktur
4. Gleicher Analyse-Pfad wie Online

```bash
lia ccu scan
lia ccu scan --backup /config/homematic-backup-2026.sbk
```

---

## lia ccu migrate (NEU v0.7.3)

Gefuehrter Migrations-Workflow mit State Machine. Fuehrt durch alle Schritte:

1. **Preflight** — Voraussetzungen pruefen
2. **Scan** — Programme analysieren
3. **Plan** — Migrationsplan erstellen
4. **Execute** — YAML-Automationen generieren
5. **Deploy** — Automationen nach HA deployen
6. **Verify** — Pruefen ob alles funktioniert

Der Workflow ist zustandsbasiert — Unterbrechung und Fortsetzen jederzeit moeglich.

```bash
lia ccu migrate start       # Neue Migration starten
lia ccu migrate resume      # Unterbrochene Migration fortsetzen
lia ccu migrate status      # Aktuellen Stand anzeigen
lia ccu migrate choice N    # Option N waehlen (nummerierte Auswahl)
lia ccu migrate system N    # CCU N waehlen (bei Multi-CCU)
```

**Dashboard:** Migration-Fortschritt ist auch ueber die Sidebar (`ccu-migration`) sichtbar. Programme koennen dort per Checkbox ausgewaehlt werden.

**Multi-CCU:** Bei mehreren CCUs wird eine nummerierte Liste angezeigt. Auswahl ueber die Nummer.

**Rollback:** Bei Fehlern im Deploy-Schritt wird automatisch zurueckgerollt.

---

## lia ccu latest

Zeigt den zuletzt erstellten Migrations-Report ohne neuen Scan.

```bash
lia ccu latest
```

---

## lia ccu program --backup FILE

Dekomponiert ein einzelnes CCU3-Programm in eine strukturierte Darstellung mit Trigger-Mapping, Condition-Mapping und vorgeschlagenen HA-Automationen.

```bash
lia ccu program "Flur Licht Abend" --backup backup.sbk
```

---

## lia ccu orphans --backup FILE

Vergleicht CCU3-Programme mit HA-Automationen:
- **Migriert**: Programme die als HA-Automation existieren
- **Offen**: Programme die noch nicht migriert wurden
- **Verwaist**: HA-Automationen ohne zugehoeriges CCU-Programm

```bash
lia ccu orphans --backup /config/backup.sbk
```

---

## Empfohlener Workflow

```
1. lia ccu preflight           → Voraussetzungen pruefen
2. lia ccu scan                → Ueberblick aller Programme
3. lia ccu migrate start       → Gefuehrte Migration starten
   (oder manuell: Programm fuer Programm mit Claude)
4. lia ccu orphans --backup F  → Fortschritt tracken
```

---

## Offline-Modus (.sbk)

Das `.sbk`-Format ist ein tar-Archiv mit `homematic.regadom` als zentraler XML-Datei. Geeignet fuer Migrationsplanung wenn die CCU3 nicht erreichbar ist.

```bash
scp backup.sbk root@homeassistant:/config/
lia ccu scan --backup /config/backup.sbk
```

---

## Technische Details

- 14 Python-Module in `tools/migration/`
- Custom Card: `lily-ccu-migration-card.js`
- Custom Integration: `custom_components/ccu_migration/`
- State Machine: `lia_ccu_fsm.py` + `lia_ccu_runner.py`
- Dashboard-Builder: `lia_ccu_dashboard.py` (WebSocket)
- Abhaengigkeit: `homematicip_local` v2.5.0+

---

*lily-agent · smarthomelily · GPL v3*
