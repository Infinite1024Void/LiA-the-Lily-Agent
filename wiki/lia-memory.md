# lia memory — Gedaechtnis-Verwaltung

> **Hinweis:** Du tippst diese Befehle nicht selbst ein. Schreib Claude einfach was du willst — Claude nutzt diese Werkzeuge automatisch im Hintergrund. Diese Seite dokumentiert die technische Referenz.

`lia memory` verwaltet LIAs persistentes Gedaechtnis. Erkenntnisse aus Analysen, User-Praeferenzen und System-Wissen werden gespeichert und koennen abgefragt werden.

---

## Subcommands im Ueberblick

| Subcommand | Aufgabe | Schreibt |
|---|---|---|
| `status` | Gedaechtnis-Status anzeigen | Nein |
| `learn` | Neues Wissen speichern | Ja |
| `search` | Im Gedaechtnis suchen | Nein |
| `export` | Gedaechtnis exportieren | Nein |
| `import` | Gedaechtnis importieren | Ja |
| `delete` | Eintrag loeschen | Ja |

---

## lia memory status

Zeigt den aktuellen Zustand des Gedaechtnisses: Anzahl Eintraege, Kategorien, letzte Aktualisierung.

```bash
lia memory status
```

---

## lia memory learn

Speichert neues Wissen. Wird automatisch von anderen Befehlen aufgerufen (z.B. nach `lia scan`, `lia fsm review`).

```bash
lia memory learn
```

---

## lia memory search

Sucht im gespeicherten Wissen nach einem Begriff.

```bash
lia memory search "heizung"
lia memory search "flur licht"
```

---

## lia memory export

Exportiert das gesamte Gedaechtnis (z.B. fuer Backup oder Migration).

```bash
lia memory export
```

---

## lia memory import

Importiert ein zuvor exportiertes Gedaechtnis.

```bash
lia memory import
```

---

## lia memory delete

Loescht einen einzelnen Gedaechtnis-Eintrag.

```bash
lia memory delete
```

---

## Speicherort

Gedaechtnis-Dateien liegen in `/config/.lily-agent/memory/`. Persistent ueber HA-Neustarts.

---

*lily-agent · smarthomelily · GPL v3*
