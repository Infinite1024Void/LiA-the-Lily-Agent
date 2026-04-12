# CCU→HA Migration — Benutzeranleitung

## Was ist das?

LIA migriert deine CCU3-Logik (Programme, Systemvariablen, Zähler) nach Home Assistant.
Die CCU bleibt als Hardware-Backbone (Funk, Direktverknüpfungen). Nur die Logik zieht um.

**Du musst dich nicht in der CCU einloggen.** Alles läuft über Home Assistant.

## Voraussetzungen

- Home Assistant mit homematicip_local Integration
- CCU3 (oder RaspberryMatic) im Netzwerk erreichbar
- lily-agent installiert + Claude Terminal Pro

## Kurzanleitung

### 1. Preflight-Check

```
lia ccu preflight
```

Prüft ob alles bereit ist: Ports, Firewall, CCU-Erreichbarkeit.
Wenn etwas fehlt, sagt LIA dir genau was zu tun ist.

### 2. Migration starten

```
lia ccu migrate start
```

LIA scannt deine CCU, findet alle Programme und zeigt dir was migrierbar ist.

### 3. Programme auswählen

LIA zeigt dir die gefundenen Programme in der CLI.
Wähle die Programme die du migrieren möchtest.
Du musst nicht alles auf einmal machen — fang klein an.

### 4. Migration ausführen

Zurück zu LIA:

```
lia ccu migrate choice 1
```

LIA erstellt die HA-Automationen, deployed sie (deaktiviert) und schaltet
pro Programm um: HA-Automation an, CCU-Programm aus.

### 5. Beobachten

48 Stunden beobachten ob alles läuft. Bei Problemen:
LIA kann jedes einzelne Programm zurückrollen (CCU wieder an, HA aus).

### 6. Aufräumen

Wenn alles stabil, starte die Cleanup-Phase:

```
lia ccu migrate resume
```

Im OBSERVING-State wähle "Aufräumen" (Option 1). LIA räumt auf: obsolete Sysvars, Reports archivieren.
Dashboard kann gelöscht werden.

## Was wird migriert?

| Element | Aktion |
|---------|--------|
| User-Programme (Benachrichtigungen, Tür/Fenster-Logik) | → HA Automationen |
| Zähler-Programme (Energie, Regen, Sonnenschein) | → HA utility_meter |
| Beschreibbare Systemvariablen | → HA Helpers (input_boolean etc.) |
| Direkt-Links | Bleiben auf CCU (kein Handlungsbedarf) |
| Heizungsgruppen | Bleiben auf CCU |
| CUxD-Programme | Werden markiert, nicht migriert |

## Was passiert bei Problemen?

| Problem | Was LIA tut |
|---------|-------------|
| CCU nicht erreichbar | Preflight blockiert, klare Fehlermeldung |
| HA-Automation feuert nicht | Rollback: CCU-Programm wieder an |
| HA stürzt ab | Status-File persistent, LIA macht da weiter wo sie war |
| Claude-Session stirbt | `lia ccu migrate resume` zum Weitermachen |
| Du machst 2 Wochen Pause | Kein Problem. `lia ccu migrate` und LIA weiß wo du warst |

## Wichtig

- **Erst scannen, dann entscheiden.** Nicht blind alles migrieren.
- **Klein anfangen.** 3 Programme testen, dann den Rest.
- **CCU-Programme werden deaktiviert, nicht gelöscht.** Rollback jederzeit möglich.
- **Direktverknüpfungen bleiben.** Die laufen ohne CCU-Prozessor und werden nicht angefasst.
