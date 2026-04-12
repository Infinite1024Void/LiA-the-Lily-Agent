# CCU-Migrations-Tool

Das CCU-Migrations-Tool hilft dir dabei, Homematic-Logik **schrittweise** aus der CCU nach Home Assistant zu holen.

Das Ziel ist **nicht**: „CCU abschaffen“.
Das Ziel ist: **ReGa entlasten, Logik nach HA verlagern, Hardware-Stärken der CCU behalten.**

---

## Was der aktuelle Stand heute kann

Der aktuelle Stand ist **brauchbar und dokumentationsreif** — aber als **geführter Workflow**, nicht als „ein Knopf konvertiert alles“.

Gut geeignet für:

- aktive CCU-Programme inventarisieren
- Programme in **einfach / mittel / manuell** einordnen
- Systemvariablen prüfen
- Direkt-Links inventarisieren
- LIA ein einzelnes Programm erklären oder nach HA portieren lassen
- Schritt für Schritt migrieren, testen und erst dann alte CCU-Programme deaktivieren

Nicht die richtige Erwartung:

- komplette Anlage blind in einem Rutsch migrieren
- komplexe ReGa-Skripte vollautomatisch und risikofrei umschreiben
- Direkt-Links oder Heizungsgruppen pauschal nach HA ziehen

---

## Für wen ist das gedacht?

Für Nutzer mit:

- einer **CCU3** oder kompatiblen Homematic-Zentrale
- der HA-Integration **`homematicip_local`**
- vorhandenen CCU-Programmen, Systemvariablen oder Zähler-Logik
- dem Wunsch, Logik nach HA zu verlagern ohne die Anlage „hart“ umzubauen

---

## Wichtig: Was in der CCU bleiben soll

Nicht alles gehört nach Home Assistant.

**In der CCU bleiben sollen:**

- **Direkt-Links**
- **HmIP-Heizungsgruppen / VirtualDevices**
- Hardware-nahe Funklogik
- die CCU als Hardware-Backbone für Homematic/HmIP

Faustregel:

- **Logik und Auswertung** → oft nach HA
- **Funknahe Kopplung** → meist in der CCU lassen

**Taster-Ausblick:** Bisher brauchen HmIP-Taster oft Dummy-Programme in der CCU damit HA die Tastendrücke sieht. Geplant ist die direkte Auswertung über `homematicip_local` Events — dann entfallen diese Dummy-Programme komplett.

---

## Was wird typischerweise migriert?

Typische Kandidaten:

- Benachrichtigungen
- Tür/Fenster/Heizung-Logik
- Status- und Hilfsvariablen
- Tages-, Regen- oder Energiezähler
- alte User-Programme, die heute besser als HA-Automation, FSM oder `utility_meter` abgebildet werden

---

## Voraussetzungen

Bevor du loslegst:

1. **lily-agent ist installiert**
2. **Claude Terminal Pro läuft**
3. **`homematicip_local`** ist in HA eingerichtet
4. Die CCU ist aus HA erreichbar
5. Für den Scan muss die CCU-Firewall den Zugriff aus dem HA-Container erlauben

---

## Wo wird was ausgeführt?

Das ist wichtig, sonst scheitert der erste Versuch unnötig:

- **Advanced SSH & Web Terminal** → Installation, Reinstall, Grundsetup
- **Claude Terminal Pro** → CCU-Scan, Auswertung, Migration mit LIA

Der Scan braucht die HA-Umgebung mit `SUPERVISOR_TOKEN`. Deshalb gehört er in **Claude Terminal Pro**.

---

## Der empfohlene Ablauf

### 1. Scan ausführen

In **Claude Terminal Pro**:

```bash
python3 /config/.lily-agent/tools/migration/lia_ccu_migration_scan.py
```

Danach liegt ein Report unter:

```text
/config/logs/lia-migration-<datum>.md
```

Der Report enthält:

- Programme nach Komplexität sortiert
- Systemvariablen mit HAHM-Status
- Direkt-Link-Inventar
- erste Prioritäten für die Migration

### 2. Report mit LIA besprechen

Danach sprichst du mit LIA in normaler Sprache, zum Beispiel:

```text
Lies /config/logs/lia-migration-2026-03-21_14-30.md und zeig mir,
welche Programme wir zuerst migrieren sollten.
```

Oder gezielt:

```text
Erkläre mir CCU-Programm 123.
```

```text
Migriere CCU-Programm 123 nach Home Assistant.
```

### 3. Programm für Programm entscheiden

Für jedes Programm ist die Kernfrage:

- **grafische HA-Automation** oder **YAML**?
- **einzeln migrieren** oder **mit ähnlichen Programmen zusammenfassen**?
- **direkt übernehmen** oder **erst manuell prüfen**?

Grobe Orientierung:

- **einfacher Trigger → eine Aktion** = oft gut für grafische HA-Automation
- **mehrere Bedingungen / choose / FSM / utility_meter** = meist besser als YAML
- **komplexes ReGa-Skript** = erst erklären lassen, dann bewusst portieren

### 4. Erst testen, dann CCU deaktivieren

Der sichere Ablauf ist:

1. HA-Version erzeugen lassen
2. `ha core check`
3. Automation deployen
4. Funktion testen
5. **48 Stunden beobachten**
6. Erst danach altes CCU-Programm **deaktivieren**
7. Noch nicht sofort löschen

Das ist absichtlich konservativ. Doppelt feuern für kurze Zeit ist meist besser als ein harter Cutover.

---

## Die drei Migrationsphasen

### Phase 1 — User-Programme

Das sind typische erste Kandidaten:

- Telegram-/Benachrichtigungslogik
- Zustandslogik über Systemvariablen
- Tür/Fenster/Heizung-Kopplungen
- einfache Zeit- oder Ereignissteuerungen

### Phase 2 — Zähler-Programme

Hier geht es meist um alte CCU-Zähler wie:

- Energie
- Regen
- Wetter-Tageswerte

Diese Programme landen in HA oft besser als:

- `utility_meter`
- Sensor-Ketten
- klar dokumentierte YAML-Konfiguration

### Phase 3 — Aufräumen

Erst wenn Phase 1 und 2 stabil laufen:

- alte CCU-Programme löschen
- obsolete Systemvariablen entfernen
- Migrationsstand dokumentieren

---

## HAHM-Marker bei Systemvariablen

Ein wichtiger Punkt, der in Kurz-Dokus oft fehlt:

Beschreibbare CCU-Systemvariablen werden in HA nur dann sauber nutzbar, wenn sie korrekt vorbereitet sind.

Dafür wird in der CCU bei den betroffenen Systemvariablen in der **Beschreibung** der Marker

```text
HAHM
```

gesetzt.

Danach in HA:

1. Cache leeren (`homematicip_local.clear_cache`)
2. Home Assistant neu starten
3. neue / aktualisierte Entities prüfen

Ohne diesen Schritt erscheinen Variablen oft nur read-only oder gar nicht so, wie du sie brauchst.

---

## Häufigster Stolperstein: CCU-Firewall

Wenn der Scan keine Verbindung bekommt, ist sehr oft die Firewall der Grund.

Warum? Das Script läuft aus dem HA-/Addon-Kontext und greift aus einem Docker-Netz auf die CCU zu.

Praktische Lösungen:

- in der CCU-Firewall testweise **„Ports offen“**
- oder die Docker-Range **`172.16.0.0/12`** erlauben

Wenn der Scan an der Verbindung scheitert, lohnt sich der Rest der Migration noch nicht.

---

## Was der Scan-Bericht für dich bedeutet

Der Scanner teilt Programme grob in Klassen ein.

Typisch ist:

- **L0** → einfach, guter Migrationskandidat
- **L1** → mit LIA gut portierbar
- **REVIEW** → erst verstehen
- **MANUAL** → komplexes ReGa-Skript, bewusst manuell angehen
- **SKIP** → deaktiviert, erstmal ignorieren

Das ist keine absolute Wahrheit, sondern eine **Priorisierungshilfe**.

---

## Gute erste Kandidaten

Wenn du klein anfangen willst, nimm zuerst:

- ein kleines Benachrichtigungsprogramm
- eine einfache Tür-/Fensterlogik
- einen Tageszähler
- eine harmlose Status-Sysvar

Nicht als ersten Test:

- große Heizungslogik
- stark verzweigte ReGa-Skripte
- Programme mit vielen Seiteneffekten
- alles, was nachts oder sicherheitsrelevant laufen muss

---

## Beispiel-Workflow zum Nachmachen

In **Claude Terminal Pro**:

```bash
python3 /config/.lily-agent/tools/migration/lia_ccu_migration_scan.py
```

Dann an LIA:

```text
Lies den neuesten Report unter /config/logs und nenne mir die drei besten
Kandidaten für eine erste CCU-Migration.
```

Danach:

```text
Erkläre mir CCU-Programm 123 in normaler Sprache.
```

Und dann:

```text
Portiere CCU-Programm 123 als Home-Assistant-Automation nach YAML.
```

Danach prüfst du gemeinsam mit LIA:

- stimmen die Entity-IDs?
- ist grafisch oder YAML sinnvoll?
- brauchen wir `utility_meter`, Helper oder FSM?
- wann wird das alte CCU-Programm deaktiviert?

---

## Woran du erkennst, dass ihr „weit genug“ seid

Ja — für Doku seid ihr an diesem Punkt weit genug.

Der richtige Zuschnitt ist aber:

- **Workflow-Doku** statt Marketing-Claim
- **Schritt-für-Schritt mit Grenzen** statt „läuft automatisch“
- **klare Trennung zwischen Scan, Beratung und Migration**

Genau so solltest du das Thema aktuell in der Nutzer-Doku behandeln.

---

## Siehe auch

- [GETTING_STARTED.md](GETTING_STARTED.md)
- [CCU_MIGRATION_WORKFLOW.md](CCU_MIGRATION_WORKFLOW.md) — Technischer Deep-Dive: Entity-Mapping, ReGa-Analyse, Validierungsschritte (für Fortgeschrittene)
- [Wiki: Befehle](__WIKI_URL__/Befehle)
- [Wiki: FAQ / Troubleshooting](__WIKI_URL__/FAQ-Troubleshooting)
