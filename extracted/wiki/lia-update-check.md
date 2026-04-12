# lia update-check — Update-Risiken pruefen

> **Hinweis:** Du tippst diese Befehle nicht selbst ein. Schreib Claude einfach was du willst — Claude nutzt diese Werkzeuge automatisch im Hintergrund. Diese Seite dokumentiert die technische Referenz.

`lia update-check` aggregiert Syntax-Deprecations, HACS-Risiken und bekannte Breaking-Change-Patterns unter einem Einstiegspunkt. Alles read-only.

---

## Verwendung

```
lia update-check              Vollstaendiger Check (Syntax + HACS + Patterns)
```

Fuer JSON-Output und Patches die Einzel-Tools verwenden:
```
lia syntax-upgrade scan --json       JSON-Output
lia syntax-upgrade scan --patches    Konkrete Patch-Bloecke
```

---

## Was geprueft wird

### 1. YAML-Syntax Deprecations

| Veraltet | Korrekt |
|----------|---------|
| `platform: state` | `trigger: state` |
| `service: light.turn_on` | `action: light.turn_on` |
| `data_template:` | `data:` |

### 2. HACS-Integrations-Risiken

Kein `config_flow`, kein HACS-Manifest, bekannte Breaking-Change-History.

### 3. Deprecation-Patterns

5 grep-basierte Muster fuer haeufige HA-Breaking-Changes.

---

## Workflow vor HA-Update

```bash
lia update-check                       # 1. Risiken pruefen
lia syntax-upgrade scan --patches      # 2. Fixes anzeigen
lia syntax-upgrade scan --fix          # 3. Automatisch patchen
lia validate /config/automations.yaml  # 4. Validieren
```

---

*lily-agent · smarthomelily · GPL v3*
