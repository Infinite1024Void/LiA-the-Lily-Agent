# Weitere Tools — Referenz

> **Hinweis:** Du tippst diese Befehle nicht selbst ein. Schreib Claude einfach was du willst — Claude nutzt diese Werkzeuge automatisch im Hintergrund. Diese Seite dokumentiert die technische Referenz.

Kompakte Referenz fuer alle Tools die keinen eigenen Artikel haben.

---

## lia validate — YAML-Validierung

Prueft eine YAML-Datei auf HA-Konformitaet: Syntax, Anti-Patterns, Entity-Referenzen.

```bash
lia validate /config/automations.yaml
lia validate /config/automations.yaml --json
```

Exit-Codes: 0 = OK, 1 = Blocker, 2 = Warnung.

---

## lia impact — Entity-Auswirkungsanalyse

Findet alle Stellen die eine Entity referenzieren — Pflicht vor Umbenennung oder Loeschung.

```bash
lia impact binary_sensor.01_flur_motion
lia impact device abcd1234
lia impact area Wohnzimmer
lia impact --orphan-check timer.bad
```

---

## lia scan — Raum-/Area-Scan

Scannt einen Raum nach Hardware und schlaegt passende Automationen vor.

```bash
lia scan --area Flur
lia scan --all
lia scan --area Bad --json
```

---

## lia query — HA-API-Abfragen

Lesender Zugriff auf die HA Supervisor-API.

```bash
lia query states [filter]
lia query state <entity_id>
lia query attr <entity_id>
lia query devices <class>
lia query search <pattern>
lia query domains
```

---

## lia learn — Erkenntnisse sichern

Sichert eine Erkenntnis in `/config/system-info.md` mit automatischem Datum.

```bash
lia learn hardware   "01_Flur: HmIP-SMI PIR, Totzeit 240s, Decke"
lia learn design     "01_Flur: L3 PIR, Grace 300s, flur_normal"
lia learn workaround "Z2M: Nach Update immer Permit-Join neu aktivieren"
lia learn incident   "Kueche Grace-Bug | FP2 bleibt on | AP-GR Fix"
lia learn template   "L2 Waschmaschine: input_select + notify"
```

Typen: `hardware`, `design`, `workaround`, `incident`, `template`.
Incidents erhalten automatisch ein Datum. DE: `lia merken`.

---

## lia refcheck — Entity-Referenz-Suche

Findet alle Dateien die eine bestimmte Entity referenzieren.

```bash
lia refcheck input_boolean.fsm_01_flur_automatik
lia refcheck light.wohnzimmer_decke --json
```

---

## lia sensor-lookup — Sensor-Datenblatt

Schlaegt einen Sensor in der Sensor-KB nach.

```bash
lia sensor-lookup HmIP-SMI
lia sensor-lookup aqara
lia sensor-lookup --list
lia sensor-lookup --type pir
```

---

## lia energy-check — Energy-Dashboard-Pruefung

Validiert Energy-Dashboard-Sensoren: `state_class`, `device_class`, `unit_of_measurement`.

```bash
lia energy-check scan               Alle Sensoren pruefen
lia energy-check scan --json        JSON-Output
lia energy-check help               Hilfe anzeigen
```

DE: `lia energie`.

---

## lia syntax-upgrade — YAML modernisieren

Findet veraltete YAML-Syntax: `platform` → `trigger`, `service` → `action`, `data_template` → `data`.

```bash
lia syntax-upgrade scan                     Scan (default, read-only)
lia syntax-upgrade scan --patches           Patches anzeigen
lia syntax-upgrade scan --fix               Patches anwenden
lia syntax-upgrade scan --json              JSON-Output
lia syntax-upgrade scan --include-blueprints  Auch Blueprints pruefen
```

---

## lia token — Token-Tracking

Zeigt Token-Verbrauch und Kosten aus dem Statusline-Hook.

```bash
lia token                  Letzte 7 Tage + Monatsprojektion
lia token --today          Nur heute
lia token --month          Monatsansicht
lia token --all            Gesamtverlauf
lia token --sessions       Sessions mit Verbrauch
lia token --json           JSON-Output
```

DE: `lia kosten`.

---

## lia migrate — Struktur-Diff

Prueft die Installationsstruktur auf Kompatibilitaet und hilft bei Pfad-Migration nach Updates.

```bash
lia migrate status         Aktuellen Status anzeigen
lia migrate apply          Migration ausfuehren
```

DE: `lia strukturdiff`.

---

## lia hacs-audit — Custom Integration Audit

Prueft alle HACS-Integrationen auf Aktualitaet und Kompatibilitaet.

```bash
lia hacs-audit
lia hacs-audit --json
```

DE: `lia hacs-pruefen`.

---

## lia diagnose — Automation-Diagnose

Zeigt Trace, Entity-States, Timer-Status und Trigger-Kontext einer Automation.

```bash
lia diagnose automation.flur_licht
lia diagnose automation.flur_licht --json
```

---

## lia setup — Ersteinrichtung

Gefuehrtes Setup beim ersten Start. Wird automatisch aufgerufen wenn `/config/.lily-agent/settings.json` fehlt.

```bash
lia setup                  Interaktiver Assistent
lia setup --readonly       Nur-Lese-Modus (keine Schreibrechte)
lia setup --readwrite      Standard-Modus mit Schreibrechten
lia setup --monitoring     Monitoring-Paket einrichten
```

Konfiguriert: Telegram-Token, System-Name, Sprache, Add-on-Monitoring.

---

## lia inventory — Entity-Inventar

Listet alle Entities, Geraete und Areas aus Home Assistant.

```bash
lia inventory                          Alle Entities
lia inventory --short                  Kompakt (nur entity_id + state)
lia inventory --area Flur              Nur ein Raum
lia inventory --domain climate         Nur eine Domain
lia inventory --search fenster         Freitext-Suche
lia inventory --json                   JSON-Output
```

Alias: `lia collect`, DE: `lia inventar`, `lia sammeln`.

---

*lily-agent · smarthomelily · GPL v3*
