# lia heating — Heizungs-Werkzeuge

> **Hinweis:** Du tippst diese Befehle nicht selbst ein. Schreib Claude einfach was du willst — Claude nutzt diese Werkzeuge automatisch im Hintergrund. Diese Seite dokumentiert die technische Referenz.

`lia heating` verwaltet HmIP-Wochenprogramm-Cards und Heizungssteuerung. Der Befehl hat zwei Namespaces: `card` (Dashboard + Schedule-Card) und `control` (eTRV/FBH-Steuerung, zukuenftig).

---

## Voraussetzungen

- `homematicip_local` Integration aktiv
- Mindestens eine HmIP-Heizgruppe konfiguriert
- Fuer Card-Setup: `/config/www/` beschreibbar

---

## Subcommands im Ueberblick

| Subcommand | Aufgabe | Schreibt |
|---|---|---|
| `card setup` | Komplettes Card-Setup (Scan, Dashboard, Raum-Cards) | Ja |
| `card update` | Card + Dashboard aktualisieren | Ja |
| `card scan` | Heizgruppen scannen (kein Write) | Nein |
| `control` | Heizungssteuerung (eTRV, FBH) — zukuenftig | - |

---

## lia heating card setup

Richtet das komplette Wochenprogramm-Dashboard ein:

1. Scannt alle HmIP-Heizgruppen via HA-API
2. Erstellt Dashboard-YAML (`/config/dashboards/hmip-wochenprogramme/`)
3. Generiert Raum-Cards fuer jede Heizgruppe
4. Registriert die Custom Card `lily-hmip-schedule-card.js` in `/config/www/`
5. Registriert das Dashboard in HA (WebSocket)

**Deterministisches Setup:** Ergebnis ist immer gleich bei gleichen Heizgruppen. Erneutes Ausfuehren ueberschreibt bestehende Konfiguration.

```bash
lia heating card setup
```

---

## lia heating card update

Aktualisiert bestehende Card und Dashboard ohne komplettes Neu-Setup. Nützlich nach Firmware-Updates oder wenn neue Heizgruppen hinzugekommen sind.

```bash
lia heating card update
```

---

## lia heating card scan

Scannt Heizgruppen und zeigt das Ergebnis — ohne Dateien zu schreiben. Gut zum Pruefen vor dem Setup.

```bash
lia heating card scan
```

---

## lia heating control (zukuenftig)

Namespace fuer direkte Heizungssteuerung (eTRV-Solltemperatur, FBH-Ventile). Noch nicht implementiert.

---

## Breaking Change v0.7.3

**Alt:** `lia heating setup`
**Neu:** `lia heating card setup`

Der alte Befehl funktioniert nicht mehr. Die Umbenennung spiegelt die neue Namespace-Struktur wider (card vs. control).

---

## Technische Details

- Setup-Script: `lia_heating_card_setup.py` (Python, ~885 Zeilen)
- Card: `lily-hmip-schedule-card.js` (Custom Lovelace Card)
- Dashboard: `/config/dashboards/hmip-wochenprogramme/`
- Abhaengigkeit: `aiohttp` (fuer WebSocket-Registrierung)

---

*lily-agent · smarthomelily · GPL v3*
