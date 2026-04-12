# FAQ / Troubleshooting

## Haeufige Fragen

### Muss ich Befehle lernen?

Nein. Schreib Claude einfach was du willst. Claude waehlt die passenden Werkzeuge automatisch. Die [Befehlsreferenz](Befehle) ist fuer technisch Interessierte.

### Schreibt LIA einfach in meine Config?

Nein. LIA fragt vor jedem Write-Vorgang um Erlaubnis. Du kannst mit `lia can-edit` pruefen was schreibbar ist.

### Was bedeuten die Levels (L0-L4)?

Das ist das FIL-System (Finite Integration Level) fuer Automationen:
- **L0**: Einfach (1 Trigger → 1 Aktion)
- **L1**: Multi-Trigger oder Conditions
- **L2**: State Machine mit input_select
- **L3**: Recovery + Degraded States
- **L4**: Supervisory (ueberwacht andere FSMs)

### Brauche ich eine CCU3 fuer LIA?

Nein. Die CCU-Migration ist optional. LIA funktioniert mit jedem Home Assistant Setup.

### Was passiert bei einem HA-Neustart?

LIAs Gedaechtnis (`/config/.lily-agent/`) ist persistent. Nichts geht verloren.

---

## Troubleshooting

### LIA startet nicht

1. Add-on-Log pruefen (Supervisor → Add-ons → lily-agent → Log)
2. `lia health` laufen lassen
3. Neustart des Add-ons versuchen

### "Tool nicht gefunden"

LIA kann ein Python-Script nicht finden. Moeglich:
- Installation unvollstaendig → `lia setup` ausfuehren
- Datei geloescht → `reinstall.sh` ausfuehren

### CCU-Verbindung schlaegt fehl

1. `lia ccu preflight` ausfuehren
2. Ports pruefen: JSON-RPC (2001), ReGa (8181)
3. `homematicip_local` Integration in HA pruefen
4. Firewall-Regeln pruefen

### Heizungs-Dashboard fehlt

1. `lia heating card setup` ausfuehren
2. Browser-Cache leeren (Ctrl+Shift+R)
3. HA-Dashboard-Liste pruefen (Einstellungen → Dashboards)

### Automation macht nicht was sie soll

1. `lia fsm review <datei>` — 6-Phasen-Analyse
2. `lia fsm scan <datei>` — Anti-Pattern-Check
3. Developer Tools → States → input_select pruefen

### Batterie-Warnung obwohl Batterie voll

Manche Geraete melden den Batterie-Status nicht zuverlaessig. `lia battery` zeigt den letzten gemeldeten Wert.

---

## Hilfe bekommen

- Claude fragen: "Hilf mir mit [Problem]"
- [GitLab Issues](__REPO_URL__/-/issues)

---

*lily-agent · smarthomelily · GPL v3*
