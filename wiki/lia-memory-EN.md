# lia memory — Memory Management

> **Note:** You don't type these commands yourself. Just tell Claude what you want — Claude uses these tools automatically in the background. This page is the technical reference.

`lia memory` manages LIA's persistent memory. Insights from analyses, user preferences, and system knowledge are stored and can be queried.

---

## Subcommands Overview

| Subcommand | Purpose | Writes |
|---|---|---|
| `status` | Show memory status | No |
| `learn` | Store new knowledge | Yes |
| `search` | Search memory | No |
| `export` | Export memory | No |
| `import` | Import memory | Yes |
| `delete` | Delete entry | Yes |

---

## lia memory status

Shows current memory state: number of entries, categories, last update.

```bash
lia memory status
```

---

## lia memory learn

Stores new knowledge. Called automatically by other commands (e.g., after `lia scan`, `lia fsm review`).

```bash
lia memory learn
```

---

## lia memory search

Searches stored knowledge for a term.

```bash
lia memory search "heating"
lia memory search "hallway light"
```

---

## lia memory export

Exports the entire memory (e.g., for backup or migration).

```bash
lia memory export
```

---

## lia memory import

Imports a previously exported memory.

```bash
lia memory import
```

---

## lia memory delete

Deletes a single memory entry.

```bash
lia memory delete
```

---

## Storage Location

Memory files are stored in `/config/.lily-agent/memory/`. Persistent across HA restarts.

---

*lily-agent · smarthomelily · GPL v3*
