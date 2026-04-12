# lia kennen — System-Ueberblick

> **Hinweis:** Du tippst diese Befehle nicht selbst ein. Schreib Claude einfach was du willst — Claude nutzt diese Werkzeuge automatisch im Hintergrund. Diese Seite dokumentiert die technische Referenz.


`lia kennen` gibt einen schnellen, strukturierten Ueberblick ueber das HA-System: installierte Integrationen, Raum-Capabilities, Sensor-Gaps und was als naechstes automatisierbar ist.

---

## Subcommands

| Subcommand | Aufgabe |
|---|---|
| `--system` | HA-Version, Integrationen, FSM-Status (Standard) |
| `--areas` | Capability-Scan aller Raeume |
| `--gaps RAUM` | Was fehlt in einem Raum? |
| `--integrations` | Integrations-Liste mit Typ und Entity-Count |

Ohne Subcommand: `--system`.

---

## lia kennen --system

```bash
lia kennen --system
lia kennen                  # identisch
```

## lia kennen --areas

Scannt alle Raeume auf Capabilities: Licht, Praesenz, Klima, Rollladen, Energie.

```bash
lia kennen --areas
lia kennen --areas --json
```

## lia kennen --gaps RAUM

Zeigt was installiert ist, was fehlt, was als naechstes moeglich ist.

```bash
lia kennen --gaps 02_Wohnzimmer
```

## lia kennen --integrations

```bash
lia kennen --integrations
```

---

## DE-Alias

```bash
lia erkunden    # → lia kennen --system
```

---

*lily-agent · smarthomelily · GPL v3*
