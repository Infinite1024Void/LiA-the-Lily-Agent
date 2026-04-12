# lily-hmip-schedule-card v2 — Design-Spezifikation

## Designprinzip
Nah am HmIP-App-Design: clean, linear, ein Ding nach dem anderen.
Kein Grid-Overload wie SukramJ. Farbschema: Gruen #10B981, HA-Theme-Variablen.

## Card-Ansicht (Standard, Read-only)

### Layout (von oben nach unten)

**Header:** Titel + HmIP-Adresse (wie bisher)

**Zeile 1 — Status Pills (3 Stueck, flach, volle Breite):**
- Ist-Temperatur
- Soll-Temperatur
- Modus (auto/heat)
- KEIN "Naechster Wechsel" (sieht man in der Kurve)

**Zeile 2 — Tagesauswahl:**
- Mo Di Mi Do Fr Sa So
- Aktueller Tag: blau hervorgehoben (--primary-color)
- Tap wechselt Tag

**Zeile 3 — Graph/Kurve:**
- Soll-Kurve: Gruene Stufenlinie (#10B981) aus schedule_data
- Ist-Kurve: Duenne zweite Linie (weiss/halbtransparent) aus History-API
  - Sensor: `sensor.{prefix}_temperatur` (selbes HmIP-HEATING Geraet)
  - API: `/api/history/period/{start}?filter_entity_id={sensor}`
  - Einmal beim Laden abrufen, kein Polling
- Jetzt-Linie: Gestrichelt rot (wie bisher)
- Zeitachse: 00 06 12 18 24

**Zeile 4 — Basistemperatur:**
- Read-only Anzeige: "Basis: 17.0 °C"
- Keine Inputs in der Standard-Ansicht

**Zeile 5 — Aktionen (2 Buttons nebeneinander):**
- [Bearbeiten] — oeffnet Editor-Dialog fuer den aktuellen Tag
- [Alle Tage] — oeffnet Wochenuebersicht

## Editor-Dialog (oeffnet bei "Bearbeiten")

- Modal/Dialog ueber der Card
- Basistemperatur: Input (editierbar)
- Heizphasen: Liste mit Start/Ende/Temperatur (wie bisher)
- Phase hinzufuegen (max 13)
- Phase loeschen
- "In anderen Tag kopieren" Button
- [Abbrechen] [Speichern]
- Speichern nur bei echten Aenderungen (Diff-Check)
- Dirty-Flag: Aenderungen bleiben bei Fehler erhalten

## Wochenuebersicht (oeffnet bei "Alle Tage")

- Alle 7 Tage untereinander
- Pro Tag: Tagesname + kleiner Graph (wie HmIP-App Screenshots)
- Tap auf Tag → oeffnet Editor-Dialog fuer diesen Tag
- Zurueck-Button zur Standard-Ansicht

## Technische Regeln

### Rendering
- Einmal-Render beim Laden, danach nur auf User-Interaktion
- Kein Re-Render bei hass-Updates (_initialRenderDone Pattern)
- History-API einmal beim Laden, kein Polling

### Schreiben
- Nur P2, nie P1 (Master-Schutz)
- Diff-Check vor jedem Write (Dutycycle schonen)
- Save-Button disabled wenn nichts geaendert
- P2 aktivieren via climate.set_preset_mode week_program_2
- Max 13 Perioden pro Tag
- _dirty bleibt bei Fehler erhalten

### Erkennung
- Heizgruppen ueber device_model "HmIP-HEATING", nicht Entity-Namen
- Alle Sensoren vom selben HmIP-HEATING Geraet

### Architektur
- Vanilla JS (kein Framework, keine Dependencies)
- Shadow DOM
- Einzelne Klasse (kein Multi-Component wie SukramJ)
- Aber sauber getrennte Methoden fuer: Render, Graph, Editor, Wochenuebersicht

## Farben (funktionieren auf hell UND dunkel)
- Soll-Kurve: #10B981 (Gruen, fest — mittlere Helligkeit, sichtbar auf beiden)
- Ist-Kurve: rgba(255,152,0,0.5) (Orange halbtransparent — sichtbar auf beiden)
- Jetzt-Linie: var(--error-color, #db4437) gestrichelt (Theme-adaptiv)
- Aktiver Tag: var(--primary-color) (Theme-adaptiv)
- Buttons Primary: #10B981 mit #fff Text
- Buttons Secondary: transparent + var(--divider-color) border
- Disabled Button: var(--divider-color) + opacity 0.5
- Pills: var(--secondary-background-color) (Theme-adaptiv)
- Alle Texte: var(--primary-text-color) / var(--secondary-text-color) (Theme-adaptiv)
- Inputs: var(--card-background-color) + var(--primary-text-color) (Theme-adaptiv)

## Abgrenzung zu SukramJ
- Kein LitElement (dependency-frei, leicht)
- Kein 7-Tage-Grid (zu ueberladen)
- Kein Profil-Wechsel aus der Card (zu gefaehrlich)
- Kein alert() fuer Fehler
- Master-Schutz (P1 blockiert)
- Dutycycle-Schutz (Diff-Check)
- Funkstille (kein Polling, Einmal-Render)
- Automatisierter Setup via lia heating card setup

## Uebernahme von SukramJ-Features
- Editor als Dialog (Save/Cancel statt direkt-edit) ✓
- "In anderen Tag kopieren" ✓
- Responsive Breakpoints (spaeter)
- Undo (mindestens 1 Schritt, spaeter)

## NICHT uebernehmen
- LitElement / Lit Framework
- 7-Tage-Grid-Ansicht
- Export/Import JSON (zu nischig)
- Profil-Wechsel in der Card
- Dual-API v1/v2 (nur wenn noetig)
- Farbkodierung nach Temperatur (bleibt einheitlich gruen)
