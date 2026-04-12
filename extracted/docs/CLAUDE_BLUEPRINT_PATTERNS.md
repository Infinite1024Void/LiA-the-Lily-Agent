# LIA — Blueprint-Muster aus realem Community-Code

Stand: 2026-03-30 · abgeleitet aus gelesenen Blueprint-YAMLs wie Low Battery Notifications & Actions, Bathroom Humidity Exhaust Fan, Cover Control Automation (CCA), Water Leak Alarm und einfachen Home-Empty/Home-Occupied-Pfaden.

## 1. Wiederkehrende Muster

### A. Simple vs Advanced
- Erfolgreiche Blueprints kommen oft in zwei Formen:
  - **simple**: wenige Inputs, ein klarer Trigger, direktes Action-Feld
  - **advanced**: viele optionale Schalter, Helper, Overrides, zusätzliche Conditions
- LIA sollte deshalb nicht ein Monster-Template pro Domäne liefern, sondern immer **L0/simple** und **L1+/advanced**.

### B. Helper First
- Größere Blueprints nutzen Hilfsentitäten als Vorstufe:
  - Derivative Helper für Badlüfter
  - Cover-Status-Helper für Beschattung
  - Rollups für Batterie/Unavailable
  - Occupancy-Helper für komplexe Präsenz
- Regel: Wenn eine Domäne mit rohen Sensoren flappig oder mehrdeutig ist, zuerst Helper, dann Automation.

### C. Restart-safe Defaults
- Viele robuste Blueprints setzen:
  - `mode: restart`
  - `max_exceeded: silent`
  - explizite Safeguards/Timeouts
- Für zustandsnahe oder lang laufende Automationen ist das LIA-Default.

### D. Notification Profiles
- Reife Blueprints trennen Notification-Kanal von Fachlogik:
  - mobile push
  - persistent_notification
  - Dashboard/UI
  - optionale Action Buttons / To-Do
- LIA soll Notification-Blöcke wiederverwendbar halten.

### E. Explainability im Artefakt
- Gute Blueprints dokumentieren Inputs direkt im YAML:
  - warum der Input nötig ist
  - welche Fallstricke es gibt
  - welche Helper vorher existieren müssen
- LIA-Blueprints sollen diese Inline-Erklärung mitliefern.

## 2. Was LIA daraus ableitet

### Security / Water Leak
- klein, deterministisch, keine unnötigen Abhängigkeiten
- getrennte Meldung für erkannt / behoben
- optional mobile + UI

### Battery
- Rollup statt zig Einzelautomationen
- low + unavailable + unknown zusammen denken
- Filter/Excludes als First-Class-Eingaben

### Bathroom Fan
- Derivative Helper ist Voraussetzung
- Manual Trigger und Safeguard sind kein Bonus, sondern Kernfunktion
- Winter-/Sommer-Abweichung kann als advanced Option kommen

### Cover/Shading
- L0 und L2 strikt trennen
- L2 benötigt Status-/Override-Helfer
- reine Sun/Time-Steuerung nicht mit voller Beschattungslogik vermischen

### Presence / Occupancy
- simple Home empty/occupied separat anbieten
- Raumbelegung über virtuelle Occupancy-Helfer statt nur PIR

## 3. LiA-Regeln

1. Pro Domäne mindestens ein **simple** und ein **advanced** Pfad.
2. Für komplexe Domänen zuerst Helper-Template shippen.
3. `mode: restart` + Safeguard als Default, außer Queue-Verhalten ist fachlich nötig.
4. Notification-Logik nicht hart in jedem Template neu erfinden.
5. Blueprint-Header immer mit Voraussetzungen, Anti-Patterns und Debug-Hinweisen.
