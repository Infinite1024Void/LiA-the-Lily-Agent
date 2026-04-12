# lily-agent

**Das leichte Schweizer Messer fuer Home Assistant + KI.**

lily-agent gibt Claude Code das Wissen ueber dein System — damit Fehler vermieden werden, bevor sie passieren.

## So funktioniert es

Du oeffnest [Claude Terminal Pro](https://github.com/ESJavadex/claude-code-ha) (Home Assistant Add-on), tippst einmal `lia` — und schreibst danach ganz normal:

```
Du:      "Zeig mir was im Bad installiert ist"
Claude:  (prueft das System und zeigt dir Devices, Entities, Sensoren im Bad)

Du:      "Die Flur-Automation schaltet zu frueh ab"
Claude:  (analysiert die Automation, findet den Fehler, schlaegt einen Fix vor)

Du:      "Raeum mal die toten Entities auf"
Claude:  (scannt das System, zeigt was weg kann, raeumt auf nach Bestaetigung)
```

**Du musst keine Befehle kennen.** Schreib einfach was du brauchst — Claude waehlt die passenden Werkzeuge im Hintergrund.

## Installation

Du brauchst:
- Home Assistant OS (HAOS)
- [Advanced SSH & Web Terminal](https://github.com/hassio-addons/addon-ssh) Add-on
- [Claude Terminal Pro](https://github.com/ESJavadex/claude-code-ha) Add-on
- Claude-Zugang (Claude Pro, Claude Max oder API-Key)

lily-agent ist kostenlos und Open Source (GPL-3.0).

**Online-Install (empfohlen — ein Befehl):**
```bash
curl -fsSL https://raw.githubusercontent.com/smarthomelily/LiA-the-Lily-Agent/main/bootstrap.sh -o /tmp/bootstrap.sh && bash /tmp/bootstrap.sh
```

**Offline-Install (ZIP hochladen):**
```bash
mkdir -p /tmp/lily-install && cd /tmp/lily-install
rm -rf *
cp /config/lily-agent-v*.zip .
unzip -qo *.zip
bash install.sh
```

ZIP herunterladen: [GitLab Releases](https://gitlab.com/smarthomelily/lia-the-lily-agent/-/releases) · [GitHub Releases](https://github.com/smarthomelily/LiA-the-Lily-Agent/releases)

**Update (wenn bereits installiert):**
```bash
lia update
```

Die ausfuehrliche Anleitung steht in **[INSTALL.md](INSTALL.md)**, der erste Workflow in **[GETTING_STARTED.md](GETTING_STARTED.md)**.

## Was kann lily-agent?

**Im Alltag:**
- System-Ueberblick: was ist installiert, wie steht alles
- YAML pruefen bevor sie geschrieben wird
- Herausfinden ob eine Datei bearbeitbar ist
- Alle Stellen finden die eine Entity nutzen (vor Umbenennung/Loeschung)
- Erkenntnisse zwischen Sessions sichern (Learnings, Workarounds, Design-Entscheidungen)

**Heizung (HmIP):**
- Wochenprogramm-Dashboard mit eigener Custom Card (SVG-Graph + Editor)
- Heizgruppen-Erkennung ueber schedule_data, automatisches Setup
- Profil-Management (P1-P6), Dutycycle-Schutz, Ist/Soll-Kurvenvergleich
- Setup: `lia heating card setup`

**CCU-Migration (NEU):**
- Gefuehrter Workflow: `lia ccu migrate` — Preflight, Scan, Plan, Execute, Deploy, Verify
- Dashboard mit Fortschrittsanzeige und Checkboxen
- Automatisches Entity-Matching (CCU-Serial → HA-Entity)
- Deploy mit Rollback bei Fehlern
- Benoetigt `homematicip_local` v2.5.0+

**Automationen:**
- 97 Automation-Patterns (Licht, Heizung, Rollladen, Sicherheit, Energie, Resilience)
- Zustandsmaschinen fuer Lichtsteuerung (Bewegungsmelder + Taster, L0-L4)
- FSM Anti-Pattern-Erkennung (31 bekannte Anti-Patterns)
- Automation-Review und Bulk-Audit

**Aufraumen:**
- Verwaiste Entities und Altlasten finden und entfernen
- Energy Dashboard pruefen
- YAML modernisieren
- HACS-Audit

## Unterstuetzte Integrationen

lily-agent arbeitet mit jeder HA-Integration. Spezielle Unterstuetzung gibt es fuer:
- HomeMatic IP (homematicip_local) — Heizung, Taster, CCU-Migration
- Philips Hue
- Shelly
- MQTT
- ESPHome
- ZigBee (ZHA/Z2M)

## Dokumentation

| Dokument | Inhalt |
|----------|--------|
| [INSTALL.md](INSTALL.md) | Schritt-fuer-Schritt Installation |
| [GETTING_STARTED.md](GETTING_STARTED.md) | Erster Workflow nach der Installation |
| [CHANGELOG.md](CHANGELOG.md) | Versionshistorie |

## Voraussetzungen

- Home Assistant OS (getestet mit HA 2026.4.0)
- Python 3.12+ (in HAOS enthalten)
- Alpine 3.21+ (in HAOS enthalten)
- Claude Terminal Pro Add-on
- Advanced SSH & Web Terminal Add-on

## Lizenz

GPL-3.0 — siehe [LICENSE](LICENSE)

---

*lily-agent — SmarthomeLily*
