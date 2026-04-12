# Erste Schritte mit lily-agent

**Das leichte Schweizer Messer fuer Home Assistant + KI.**

lily-agent gibt Claude Code das Wissen ueber dein System — damit Fehler vermieden werden, bevor sie passieren.

---

## Schritt 0 — Erststart (einmalig)

Beim ersten Start (im **SSH-Terminal**, nicht in Claude Terminal Pro):

```
lia setup
```

**Was passiert:**
- Alle Integrationen werden erkannt (HmIP, Hue, Shelly, ESPHome, Z2M, EVCC, PV...)
- Jeder Raum wird auf installierte Hardware geprueft (Licht, Praesenz, Heizung, Rollladen, Energie)
- LIA gibt einen priorisierten Plan: womit anfangen, was als naechstes
- Startet automatisch wenn kein bekanntes System gefunden wird

Danach **Claude Terminal Pro** oeffnen, einmal `lia` tippen — und ab sofort einfach schreiben:

> **Handy-Nutzer (Companion App):** Claude Terminal Pro **nicht** ueber die Sidebar oeffnen — bei jedem Seitenwechsel wird die Session zerstoert. Stattdessen: Dreipunkt-Menue → "In neuem Tab oeffnen". Am Desktop kein Problem.

```
Zeig mir mein System
Was ist im Flur installiert?
Was fehlt im Bad?
```

---

## Drei Wege — waehle deinen

### Weg A: Automation oder FSM neu bauen

Du willst Licht automatisieren, eine Heizungssteuerung, Rollladen — irgendetwas neu aufbauen.

```
1. Raum pruefen        →  "Was ist im Flur installiert? Was fehlt?"
2. Level waehlen       →  LIA fragt (oder du sagst es direkt)
3. Bauen               →  "Baue ein Bewegungslicht fuer den Flur"
```

**Automation-Stufen — keine Angst vor FSM (eine Automation die sich merkt in welchem Zustand sie ist):**

| Stufe | Was | Wie |
|-------|-----|-----|
| L0 — einfach | Zeitschalter, Trigger → Aktion | Claude baut direkt, kein Geruest |
| L1/L2 — mittel | Bedingungen, Override, Timer | "Baue L2 Bewegungslicht mit Override" |
| L3+ — vollstaendig | Zustandsmaschine, Recovery, Dashboard | "Baue vollstaendige FSM fuer den Flur" |

Du musst kein FSM-Wissen haben. Sag einfach: *"Bewegungslicht im Bad"* — LIA waehlt den richtigen Level und baut alles.

---

### Weg B: Bestehende Automation verbessern oder reparieren

Etwas funktioniert nicht mehr, oder du willst pruefen ob deine Automationen korrekt sind.

```
1. Analysieren        →  "Warum geht mein Kuechenlicht nicht aus?"
                         "Pruefe alle meine Automationen"
                         "Review Kueche_Licht"
2. Impact pruefen     →  "Was bricht wenn ich den Bewegungsmelder Kueche aendere?"
3. Fixen              →  "Fix die Kueche_Licht Automation"
```

---

### Weg C: CCU-Programme nach Home Assistant migrieren

Du hast eine CCU3/CCU2 und willst Programme nach HA holen. Die CCU selbst bleibt als Funk-Gateway fuer Homematic/HmIP — nur die Logik wandert.

**Gefuehrter Workflow (empfohlen):**
```
1. Starten            →  "Migriere meine CCU" oder lia ccu migrate
2. Preflight          →  LIA prueft Erreichbarkeit, Ports, Firewall, CUxD
3. Scannen            →  LIA liest alle Programme und klassifiziert sie
4. Plan               →  LIA zeigt was migrierbar ist, du waehlst Programme
5. Ausfuehren         →  LIA baut HA-Automationen, deployed und verifiziert
6. Aufraemen          →  LIA zeigt was auf der CCU deaktiviert werden kann
```

Das Dashboard zeigt den Fortschritt mit Checkboxen. Du kannst jederzeit pausieren und spaeter weitermachen (`lia ccu migrate` → Resume).

**Manuell (einzelne Programme):**
```
1. Inventar           →  "Scanne meine CCU-Programme"
2. Fortschritt        →  "Welche CCU-Programme sind noch offen?"
3. Portieren          →  "Portiere CCU-Programm Flur Licht"
4. Testen + warten    →  48h beobachten, dann CCU-Programm deaktivieren
```

Offline (ohne CCU-Zugang): Sag Claude dass du ein .sbk-Backup hast — z.B. *"Scanne meine CCU, nutze das Backup backup.sbk"*.

---

## Heizungs-Setup

Wochenprogramm-Dashboard fuer HmIP-Heizgruppen einrichten:

```
lia heating card setup
```

LIA erkennt deine Heizgruppen automatisch, baut die Custom Card und das Dashboard.

---

## Wissen das bleibt

LIA merkt sich Erkenntnisse ueber dein System:

```
"Merk dir: PIR im Bad hat 240s Totzeit, Grace-Timer auf 300s setzen"
"Was weisst du ueber den PIR?"
"Exportiere dein Wissen fuer mein anderes System"
```

Erkenntnisse ueberleben Sessions und koennen zwischen Systemen synchronisiert werden.

---

## Was du sagen kannst — und was LIA daraus macht

Du schreibst ganz normal. LIA nutzt die Werkzeuge im Hintergrund:

| Du sagst | LIA nutzt intern |
|----------|-----------------|
| "Zeig mir was im Bad installiert ist" | `lia kennen --gaps Bad` |
| "Was habe ich — Ueberblick" | `lia kennen --system` |
| "Bau mir ein Bewegungslicht im Bad" | Claude baut direkt oder nutzt `lia fsm scaffold` |
| "Warum geht mein Kuechenlicht nicht aus?" | `lia review` + `lia audit` |
| "Migriere meine CCU" | `lia ccu migrate` |
| "Scanne meine CCU-Programme" | `lia ccu scan` |
| "Was sind meine verwaisten Entities?" | `lia cleanup scan` |
| "Merk dir: PIR im Bad hat 240s Totzeit" | `lia memory learn ...` |
| "Gibt's ein Update?" | `lia update` |

**Du musst keine Befehle kennen.** Schreib einfach was du brauchst.

---

## System aufraeumen

```
"Pruefe mein System auf verwaiste Entities und kaputte Automationen."
```

LIA scannt und zeigt was gefunden wurde. Nichts wird ohne deine Bestaetigung geaendert.

---

## Tipps

- **Klein anfangen** — Erster Raum: Flur oder Bad, nicht Wohnzimmer mit 5 Szenen
- **L0 zuerst** — Zeitschalter verstehen, dann FSM. LIA fuehrt dich.
- **Vor jedem neuen Raum:** *"Was fehlt im Flur?"* — damit LIA zeigt was moeglich ist
- **Wissen festhalten** — Nach jeder Entscheidung: *"Merk dir: ..."* damit das Wissen bleibt
- **Session richtig beenden** — *"lia bye"* eingeben oder *"tschuess"* sagen, fertig. Das Add-on wird nach 15 Minuten Inaktivitaet automatisch gestoppt. Neue Session: einfach Claude Terminal Pro starten und `lia` tippen.

---

## Transparenz — was LIA auf deinem System macht

LIA protokolliert jede Aktion in `/config/logs/lily-agent/lia-activity.jsonl`:

```json
{"ts":"2026-03-31T14:32:01Z","cmd":"audit","rc":0,"detail":{"p1":0,"p2":3}}
```

Kein User-Text, keine Entity-Werte, keine Secrets — nur welcher Befehl, wann, mit welchem Ergebnis. Du kannst diese Datei jederzeit einsehen und auch freiwillig auf GitLab teilen um LIA zu verbessern.

Session-Mitschriften (was du getippt hast, was Claude geantwortet hat) werden lokal in `/config/logs/lily-agent/sessions/` gesichert. Diese enthalten persoenliche Daten — pruefe sie bevor du sie teilst.

---

## Wenn etwas nicht klappt

Siehe FAQ im Wiki oder INSTALL.md fuer Troubleshooting.

---

*lily-agent — SmarthomeLily — GPL-3.0*
