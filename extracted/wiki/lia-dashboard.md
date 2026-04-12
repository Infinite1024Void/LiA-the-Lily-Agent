# lia dashboard — Dashboard-Pruefung

> **Hinweis:** Du tippst diese Befehle nicht selbst ein. Schreib Claude einfach was du willst — Claude nutzt diese Werkzeuge automatisch im Hintergrund. Diese Seite dokumentiert die technische Referenz.


`lia dashboard check` prueft alle Dashboards auf tote Entities, fehlende Resources und strukturelle Probleme.

---

## Basic Check

```
lia dashboard check             Tote/unavailable Entities + Duplikate
lia dashboard check --json      JSON fuer Claude
```

Scannt `.storage/lovelace*` und `/config/ui-lovelace*.yaml` per Regex.

## Deep Check (D1-D5)

```
lia dashboard check --deep              Vollstaendige Strukturanalyse
lia dashboard check --deep --json       JSON fuer Claude
lia dashboard check --deep --dashboard <n>   Nur ein Dashboard
lia dashboard check --deep --file <path>     Nur eine Datei
```

### Was der Deep Check prueft

**D1 — Strukturinventar:** Views, Sections, Cards, Badges, Resources zaehlen.

**D2 — Referenzinventar:** Entity-IDs rekursiv aus allen Feldern extrahieren.

**D3 — Live-Validierung:** Jede Referenz gegen HA pruefen.

**D4 — Resource-Pruefung:** Custom Cards gegen vorhandene Resources und Dateien pruefen.

**D5 — Plausibilitaet:** Leere Views/Sections, Dead Conditionals, doppelte Entity-Cards.

### Regelkatalog

| Regel | Severity | Was |
|-------|----------|-----|
| D-REF-01 | CRITICAL | Entity existiert nicht |
| D-REF-02 | MEDIUM | Entity unavailable |
| D-REF-03 | MEDIUM | Entity unknown |
| D-ACT-02 | CRITICAL | Device existiert nicht |
| D-ACT-03 | CRITICAL | Area existiert nicht |
| D-RES-01 | HIGH | Custom Card ohne Resource |
| D-RES-03 | HIGH | Resource-Datei fehlt auf Disk |
| D-STR-01 | LOW | Leere View |
| D-STR-02 | LOW | Leere Section |
| D-STR-03 | LOW | Doppelte Entity in View |
| D-STR-04 | LOW | Card ohne Inhalt |
| D-STR-05 | MEDIUM | Dead Conditional |
| D-PL-01 | LOW | Unbekannter Card-Typ |
| D-IO-01 | CRITICAL | Dashboard-Datei nicht gefunden |
| D-IO-02 | CRITICAL | Dashboard-Datei nicht parsebar |

### Exitcodes

| Code | Bedeutung |
|------|-----------|
| 0 | Keine CRITICAL/HIGH Findings |
| 1 | Mindestens ein CRITICAL/HIGH Finding |
| 2 | Parse-/IO-Fehler |
| 3 | API nicht verfuegbar (nur Teilpruefung) |

---

*lily-agent · smarthomelily · GPL v3*
