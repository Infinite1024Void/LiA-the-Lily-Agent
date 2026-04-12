# lia review & lia audit — Automations-Analyse

> **Hinweis:** Du tippst diese Befehle nicht selbst ein. Schreib Claude einfach was du willst — Claude nutzt diese Werkzeuge automatisch im Hintergrund. Diese Seite dokumentiert die technische Referenz.

`lia review` und `lia audit` analysieren Automationen auf Qualitaet, Anti-Pattern und potenzielle Fehler. `review` arbeitet mit Claude (inhaltliches Review), `audit` arbeitet rein regelbasiert (schnell, ohne API-Aufruf).

---

## lia audit — Regelbasierter Schnell-Check

Scannt alle Automationen gegen einen festen Katalog von Anti-Patterns und Best-Practice-Regeln. Laeuft vollstaendig lokal.

### Gepruefte Regeln (Auswahl)

| ID | Regel | Severity |
|----|-------|----------|
| BP-01 | `mode: queued` mit `max: 10` statt `restart` + `delay:` | WARNING |
| BP-02 | `timer.*` statt `delay:` fuer >2s | WARNING |
| BP-05 | `initial:` bei `input_select` | ERROR |
| BP-06 | `"OFF"` unquoted in options-Listen | ERROR |
| BP-07 | `not_from: [unavailable, unknown]` fehlt an State-Triggern | WARNING |

### Verwendung

```bash
lia audit                          Vollstaendiger Audit
lia audit --json                   JSON fuer Claude
lia audit --fix                    Deterministische Patches
lia audit --scope hmip             Nur HmIP-spezifische Checks
lia audit --scope orphans          Nur Orphan-Checks
lia audit --scope live             Nur Live-State-Checks
lia audit --scope syntax           Nur Syntax + Complexity
```

Exit-Codes: 0 = clean, 1 = P1 Findings, 2 = P2/P3 only.

---

## lia review — Inhaltliches Claude-Review

Tiefes Review einer einzelnen Automation mit System-Kontext.

```bash
lia review "Flur Licht Abend"              Suche nach Alias
lia review automation.flur_licht --json    JSON fuer Claude
lia review --file /config/automations.yaml Aus Datei reviewen
lia review --list                          Alle Automationen auflisten
lia review "Flur Licht" --fix             Review + Patches
```

---

## Zusammenspiel

```
Taeglich / bei jedem Build:   lia audit          → schnell, regelbasiert
Vor FSM-Deployment:           lia fsm validate   → FSM-spezifisch
Bei komplexen Problemen:      lia review         → tief, Claude-gestuetzt
Nach Syntax-Upgrade:          lia audit --fix    → auto-fix + re-audit
```

---

*lily-agent · smarthomelily · GPL v3*
