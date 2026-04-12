# lia yaml-write — Kommentar-erhaltende YAML-Aenderungen

> **Hinweis:** Du tippst diese Befehle nicht selbst ein. Schreib Claude einfach was du willst — Claude nutzt diese Werkzeuge automatisch im Hintergrund. Diese Seite dokumentiert die technische Referenz.

`lia yaml-write` ist das sichere Werkzeug fuer alle YAML-Modifikationen. Kommentare, Leerzeilen und Einrueckung bleiben exakt erhalten.

---

## Modi

| Modus | Beschreibung | ruamel.yaml noetig |
|-------|-------------|-------------------|
| `patch` | Text-basiertes search/replace | Nein |
| `set` | Einzelnen Key aendern via Round-Trip | Ja |
| `merge` | YAML-Block einfuegen via Round-Trip | Ja |
| `check` | ruamel.yaml Verfuegbarkeit pruefen | Nein |

---

## lia yaml-write patch

```bash
lia yaml-write patch /config/automations.yaml \
  --search "service: scene.turn_on" \
  --replace "action: scene.turn_on"
lia yaml-write patch /config/automations.yaml \
  --search "mode: single" --replace "mode: restart" \
  --dry-run
```

## lia yaml-write set

```bash
lia yaml-write set /config/packages/wohnzimmer.yaml \
  --key "timer.timer_wz_active_grace.duration" \
  --value "00:01:30"
```

## lia yaml-write merge

```bash
lia yaml-write merge /config/packages/wohnzimmer.yaml \
  --block "input_number:
  fsm_wz_lux_threshold:
    name: Wohnzimmer Lux-Schwelle
    min: 0
    max: 500"
```

## lia yaml-write check

```bash
lia yaml-write check
```

---

## Flags

| Flag | Funktion |
|------|---------|
| `--dry-run` | Zeigt geplante Aenderung ohne zu schreiben |
| `--json` | Maschinenlesbarer Output |

Backup wird bei jedem schreibenden Aufruf automatisch erstellt.

---

*lily-agent · smarthomelily · GPL v3*
