# lia kennen — System Overview

> **Note:** You don't type these commands yourself. Just tell Claude what you need — Claude uses these tools automatically in the background. This page documents the technical reference.


`lia kennen` provides a quick, structured overview of the HA system: installed integrations, room capabilities, sensor gaps and what can be automated next.

---

## Subcommands

| Subcommand | Task |
|---|---|
| `--system` | HA version, integrations, FSM status (default) |
| `--areas` | Capability scan of all rooms |
| `--gaps ROOM` | What's missing in a room? |
| `--integrations` | Integration list with type and entity count |

Without subcommand: `--system`.

---

## lia kennen --system

```bash
lia kennen --system
lia kennen                  # identical
```

## lia kennen --areas

```bash
lia kennen --areas
lia kennen --areas --json
```

## lia kennen --gaps ROOM

```bash
lia kennen --gaps 02_LivingRoom
```

## lia kennen --integrations

```bash
lia kennen --integrations
```

---

## DE Alias

```bash
lia erkunden    # → lia kennen --system
```

---

*lily-agent · smarthomelily · GPL v3*
