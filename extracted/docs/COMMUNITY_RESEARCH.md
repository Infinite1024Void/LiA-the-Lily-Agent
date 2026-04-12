# CCU→HA Migration — Community Research
<!-- Recherche: 2026-04-06 via Gemini -->

## Häufigste Probleme

1. **Entity-ID Chaos** — Wechsel zu homematicip_local ändert Entity-Namen (Seriennummern statt Klarnamen). Bricht Dashboards und Automationen.
2. **Status-Verzögerungen** — CCU-Firewall oder System-Firewalls blockieren Rückmeldungen. Besonders CCU2 und Cloud-Access-Points.
3. **Duty Cycle Spike** — HA fragt initial alle Gerätestati ab → Duty Cycle steigt massiv.
4. **Taster/Fernbedienungen** — Erscheinen nicht als Entities. Brauchen Event-Handling (`homematic.keypress`).

## Was User sich wünschen

1. **One-Click Migration** — Tool das CCU-Gerätenamen → HA Entity-IDs automatisch übersetzt.
2. **Direktverknüpfungen erhalten** — Autarkie (Heizprofile, DVs) muss ohne HA-Server weiterlaufen.
3. **Heizprofile aus HA steuern** — Wochenprogramm-Wechsel direkt aus HA-UI (Standard Climate-Card reicht nicht).
4. **Lokal, stabil, ohne Cloud** — Weg vom Access Point, rein lokale Steuerung.

## Bestehende Tools

- **RaspberryMatic** — CCU als Software auf HA. Backup/Restore, kein Neu-Anlernen.
- **homematicip_local (HACS)** — Die Integration von SukramJ. Deutlich besser als offizielle Integration.
- **HmIP-RF-USB / RPI-RF-MOD** — Hardware-Funkmodule als CCU-Ersatz.
- **Python-Skripte** — Diverse Entity-Renaming Skripte, aber Handarbeit.

## Community-Empfehlung

**Sanfte Migration:** CCU/RaspberryMatic als Gateway behalten (Funk, DVs), HA für Logik.
Größter Schmerzpunkt: **Manueller Aufwand beim Entity-Umbenennen.**

## Was LIA besser macht

| Problem | Community-Lösung | LIA-Lösung |
|---------|-----------------|------------|
| Entity-IDs zuordnen | Manuell/Skripte | Serial-basiertes Auto-Matching |
| Programme migrieren | Manuell nachbauen | Automatische YAML-Generierung |
| Fortschritt tracken | Notizzettel | Persistente FSM + Dashboard |
| Heizprofile | Standard Climate-Card | lily-hmip-schedule-card |
| Direktverknüpfungen | Angst dass sie verloren gehen | Klar markiert als "bleibt auf CCU" |
| Zähler umziehen | Manuell utility_meter | Automatisch erkannt + deployed |
| Taster | Verwirrung | Als "nicht migrierbar" markiert + Erklärung |
