# lia battery — Batterie-Monitoring

> **Hinweis:** Du tippst diese Befehle nicht selbst ein. Schreib Claude einfach was du willst — Claude nutzt diese Werkzeuge automatisch im Hintergrund. Diese Seite dokumentiert die technische Referenz.


`lia battery` ueberwacht alle Batterie-Entities automatisch. Keine manuelle Liste noetig — Auto-Discovery ueber `device_class: battery`.

---

## Subcommands

### lia battery status

Zeigt alle Batterien gruppiert nach Level.

```
lia battery status         Kritisch (<10%) | Niedrig (<20%) | OK | Unbekannt
lia battery status --json  JSON fuer Claude
```

Zeigt pro Geraet: Name, Prozentwert, letzte Aenderung.

### lia battery card

Generiert Dashboard-Card YAML fuer Claude zum direkten Einbau.

```
lia battery card                       Native HA Markdown Card
lia battery card --mushroom            Mushroom-Variante (HACS noetig)
lia battery card --exclude E1,E2       Entities ausschliessen (Handy, Tablet etc.)
lia battery card --todo <entity>       Todo-Liste fuer Einkauf (default: todo.batterien_einkaufsliste)
lia battery card --json                Card-Definition als JSON fuer Claude
```

---

## Todo-Listen-Integration

### So funktioniert es

1. Sag Claude: *"Baue eine Batterie-Monitoring-Automation mit Todo-Liste"*
2. Claude erstellt die Automation massgeschneidert fuer dein System
3. Die Automation prueft taeglich alle Batterien
4. Niedrige Batterien erscheinen automatisch auf der Todo-Liste
5. Nach dem Tausch (Level wieder ueber Schwelle) verschwinden sie automatisch

Claude nutzt das kanonische L0-Template `l0_battery_low_alert` als Basis und passt es an deine Entities an — kein manuelles Konfigurieren noetig.

### Exclude — Geraete ausschliessen

Geraete die nicht ueberwacht werden sollen (typisch: Smartphones, Tablets, Laptops):
- Beim Erstellen Claude sagen: *"Schliesse Handy und Tablet aus"*
- In der Dashboard-Card: `--exclude sensor.handy_battery,sensor.tablet_battery`

---

## Dashboard-Card

Die Card zeigt automatisch alle Batterien sortiert nach Level. Claude baut die Card direkt ins Dashboard ein — kein manuelles YAML-Kopieren noetig. Bei UI-managed Dashboards fuehrt Claude durch den UI-Editor.

---

*lily-agent · smarthomelily · GPL v3*
