# lia template (DE: vorlage)

> **Hinweis:** Du tippst diese Befehle nicht selbst ein. Schreib Claude einfach was du willst — Claude nutzt diese Werkzeuge automatisch im Hintergrund. Diese Seite dokumentiert die technische Referenz.

## Was sind Templates?

Templates sind kanonische Gerueste fuer Automationen. Sie enthalten Logik mit typisierten Platzhaltern statt echten Entity-IDs. Claude nutzt das Template als Basis und passt es an dein Setup an.

**Drei Quellen:**
- Mitgelieferte Templates (`templates/`)
- Deine eigenen Templates — aus deinen Automationen gelernt
- Installierte Blueprints — aus dem HA Blueprint Exchange

---

## Befehle

```
lia template learn <datei.yaml>    Automation analysieren + als Template speichern
lia template scan [--learn]        Installierte Blueprints anzeigen
lia template list                  Gespeicherte Templates anzeigen
lia template show <name>           Template-Inhalt anzeigen
lia template export <name>         Template exportieren
lia template export --all          Alle exportieren
lia template import <datei.yaml>   Template importieren
```

Auch erreichbar via `lia learn template <datei.yaml>`.

---

## Template lernen

```
Sag Claude: "Lerne meine Flur-Automation als Template"
```

Das Tool erkennt Entity-IDs, ersetzt sie durch typisierte Platzhalter, erkennt FSM-Level und Pattern-Typ, und speichert das Ergebnis.

---

## Templates anwenden

```
Sag Claude: "Baue das l3_motion_light Template fuer die Kueche"
```

Claude befuellt das Template mit deinen Entities. Gleiches Setup in verschiedenen Raeumen → strukturell identisches Ergebnis.

---

## Templates teilen

Exportierte Templates sind einzelne YAML-Dateien ohne persoenliche Daten. Beim Import werden Templates automatisch auf gefaehrliche Inhalte geprueft.

---

## Datenschutz

- LIA liest nur lokal installierte Blueprints und Templates
- LIA laedt nichts aus dem Internet herunter
- LIA sendet nichts nach aussen

---

*lily-agent · smarthomelily · GPL v3*
