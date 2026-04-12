# lia hmip — HmIP-Namespace

> **Hinweis:** Du tippst diese Befehle nicht selbst ein. Schreib Claude einfach was du willst — Claude nutzt diese Werkzeuge automatisch im Hintergrund. Diese Seite dokumentiert die technische Referenz.

`lia hmip` buendelt alle HmIP-spezifischen (HomeMatic IP) Werkzeuge: Diagnose, Taster-Onboarding, Funk-Gesundheit, Heizungs-Hinweise und Schedule-Card-Verwaltung.

---

## Voraussetzungen

- `homematicip_local` Integration aktiv
- Fuer `card`: `/config/www/` beschreibbar

---

## Subcommands im Ueberblick

| Subcommand | Aufgabe | Schreibt |
|---|---|---|
| `doctor` | Integration / Runtime-Check | Nein |
| `buttons` | HmIP-Taster-Onboarding Wrapper | Ja |
| `rf-health` | Funk- / Router- / unavailable-Check | Nein |
| `heating` | Heizungs- / Wochenprogramm-Hinweise | Nein |
| `card` | Schedule-Card generieren | Ja |

---

## lia hmip doctor

Prueft die `homematicip_local` Integration:
- Config Entry vorhanden?
- Verbindung zur CCU3 OK?
- Entities geladen?
- Runtime-Fehler?

```bash
lia hmip doctor
```

---

## lia hmip buttons

Wrapper fuer HmIP-Taster-Onboarding. Hilft beim Einrichten von Wandtastern (HmIP-BSM, HmIP-KRCA, etc.) und generiert passende Automationen.

```bash
lia hmip buttons
lia hmip buttons HmIP-BSM_Flur
```

---

## lia hmip rf-health

Funk-Gesundheitscheck fuer alle HmIP-Geraete:
- Unavailable-Entities finden
- Router-Mesh pruefen
- DutyCycle-Status (nur HmIP-RF, nicht HmIPW)
- Signal-Qualitaet

```bash
lia hmip rf-health
```

---

## lia hmip heating

Zeigt Heizungs-spezifische Hinweise zu HmIP-Heizgruppen und Wochenprogrammen. Fuer das eigentliche Card-Setup siehe `lia heating card setup`.

```bash
lia hmip heating
lia hmip heating --schedules
```

---

## lia hmip card

Verwaltet die HmIP Schedule-Card (Wochenprogramm-Karte):

```bash
lia hmip card list                # Alle Cards auflisten
lia hmip card resources           # Card-Ressourcen pruefen
lia hmip card room <ENTITY>       # Card fuer einen Raum
lia hmip card overview            # Gesamt-Uebersicht
lia hmip card overview --json     # JSON-Output
```

---

## Abgrenzung: lia hmip vs. lia heating

| | lia hmip | lia heating |
|---|---|---|
| Scope | HmIP-Hardware (Funk, Taster, Diagnose) | Heizungs-Workflow (Dashboard, Cards) |
| `heating` | Hinweise zu Heizgruppen | Card-Setup + Steuerung |
| `card` | Card-Ressourcen verwalten | Dashboard einrichten |

Faustregel: `lia hmip` = Hardware-Ebene, `lia heating` = Anwendungs-Ebene.

---

*lily-agent · smarthomelily · GPL v3*
