# lia can-edit — Schreibbarkeits-Pruefung

> **Hinweis:** Du tippst diese Befehle nicht selbst ein. Schreib Claude einfach was du willst — Claude nutzt diese Werkzeuge automatisch im Hintergrund. Diese Seite dokumentiert die technische Referenz.


`lia can-edit` prueft vor jedem Write ob ein Pfad gemaess aktiver `settings.json`-Policy wirklich beschreibbar ist. Es wertet sowohl Deny-Regeln als auch Write/Edit-Allow-Regeln aus.

---

## Ergebnis-Status

| Status | Bedeutung |
|--------|-----------|
| `OK` | Pfad ist durch explizites `Write(...)` oder `Edit(...)` abgedeckt |
| `CAUTION (bash_surface)` | Kein explizites Write/Edit-Allow, aber `Bash(*)` deckt den Pfad indirekt ab |
| `BLOCKED (Deny-Regel)` | Explizit blockiert — nicht aendern |
| `BLOCKED (no_write_allow)` | Kein Write/Edit-Allow und kein Bash-Surface fuer diesen Pfad |
| `BLOCKED (Policy-Check fehlgeschlagen)` | Fehler bei settings.json-Auswertung — P-01 fail-closed |

---

## Verwendung

```bash
lia can-edit /config/automations.yaml
lia can-edit /config/secrets.yaml
lia can-edit packages/wohnzimmer.yaml   # relative Pfade werden ergaenzt
```

---

## Bekannte BLOCKED-Pfade

| Pfad | Reason | Naechster Schritt |
|------|--------|-----------------|
| `/config/secrets.yaml` | Deny | Manuell im File Editor bearbeiten |
| `/config/CLAUDE.md` | Deny | Nur via install.sh aktualisieren |
| `/config/.storage/**` | Deny | Ueber HA Services, nicht direkt |
| `/config/custom_components/**` | Deny | Updates ueber HACS oder File Editor |
| `/config/home-assistant_v2.db` | Deny | Nie direkt modifizieren |

---

## Policy anpassen

Wenn ein Pfad zu Unrecht `BLOCKED` ist, `settings.local.json` ergaenzen:

```json
{
  "permissions": {
    "allow": [
      "Write(/config/mein_verzeichnis/**)"
    ]
  }
}
```

---

*lily-agent · smarthomelily · GPL v3*
