# lia cleanup — System-Bereinigung

> **Hinweis:** Du tippst diese Befehle nicht selbst ein. Schreib Claude einfach was du willst — Claude nutzt diese Werkzeuge automatisch im Hintergrund. Diese Seite dokumentiert die technische Referenz.

`lia cleanup` findet und bereinigt ueberflüssige Entities, Konfigurationsreste und verwaiste Eintraege in Home Assistant.

---

## Voraussetzungen

- Home Assistant laeuft
- Fuer `apply`: Schreibzugriff auf `/config/`
- Fuer `db`: Zugriff auf die HA-Datenbank

---

## Subcommands im Ueberblick

| Subcommand | Aufgabe | Schreibt |
|---|---|---|
| `gather` | Alles fuer Cleanup-Analyse sammeln | Nein |
| `scan` | Cleanup-Kandidaten finden | Nein |
| `registry` | Registry-Eintraege pruefen | Nein |
| `db` | Datenbank-Bereinigung | Ja |
| `yaml` | YAML-Konfiguration pruefen | Nein |
| `subsystems` | Subsystem-spezifische Checks | Nein |
| `all` | Alle Checks auf einmal | Nein |
| `apply` | Gefundene Bereinigungen ausfuehren | Ja |
| `trash list` | Papierkorb anzeigen | Nein |
| `trash restore` | Aus Papierkorb wiederherstellen | Ja |
| `trash empty` | Papierkorb leeren | Ja |

---

## lia cleanup scan

Scannt nach Cleanup-Kandidaten: ungenutzte Entities, verwaiste Helper, tote Automationen.

```bash
lia cleanup scan
```

---

## lia cleanup gather

Sammelt alle Daten fuer eine umfassende Cleanup-Analyse.

```bash
lia cleanup gather
```

---

## lia cleanup registry

Prueft Entity- und Device-Registry auf Inkonsistenzen.

```bash
lia cleanup registry
```

---

## lia cleanup db

Datenbank-Bereinigung: alte States, Events, Statistiken.

```bash
lia cleanup db
```

---

## lia cleanup yaml

Prueft YAML-Konfigurationsdateien auf verwaiste Referenzen.

```bash
lia cleanup yaml
```

---

## lia cleanup subsystems

Prueft einzelne Subsysteme (Integrations, Scenes, Scripts) auf Bereinigungsbedarf.

```bash
lia cleanup subsystems
```

---

## lia cleanup all

Fuehrt alle Checks (scan, registry, db, yaml, subsystems) nacheinander aus.

```bash
lia cleanup all
```

---

## lia cleanup apply

Fuehrt die in einem vorherigen Scan gefundenen Bereinigungen aus. **Schreibt Dateien!**

```bash
lia cleanup apply
lia cleanup apply <id>         # Einzelnen Kandidaten ausfuehren
lia cleanup apply --force      # Ohne Rueckfrage
```

---

## lia cleanup trash

Papierkorb-Verwaltung. Geloeschte Entities landen zuerst im Papierkorb.

```bash
lia cleanup trash list         # Inhalt anzeigen
lia cleanup trash restore <id> # Session wiederherstellen
lia cleanup trash empty <id>   # Session endgueltig loeschen
lia cleanup trash empty --all  # Alles endgueltig loeschen
```

---

*lily-agent · smarthomelily · GPL v3*
