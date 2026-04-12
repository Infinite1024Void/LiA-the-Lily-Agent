# Pattern-First Workflow Rule (fuer CLAUDE.md im Release)

> Dieses Dokument wird in die Projekt-CLAUDE.md eingebaut.
> Es ist die zentrale Regel die sicherstellt dass Claude ERST
> nach einem Muster schaut und NICHT frei erfindet.

---

## Pattern-First Workflow

**PFLICHT bei JEDER Automation die Claude baut:**

### Schritt 1: Muster suchen

Bevor du eine Automation schreibst, pruefe ob ein passendes Muster existiert:

```
lia context   → zeigt empfohlene Muster basierend auf vorhandenen Entities
```

Oder direkt im Pattern-Index nachschlagen:
- Lade `PATTERN_INDEX.json` (97 Muster mit Entity-Requirements)
- Match: Welche Entities hat der Raum? → Welches Muster passt?

### Schritt 2: Muster verwenden

Wenn ein Muster gefunden wurde:
1. Lade die YAML-Datei aus `templates/{domain}/`
2. Ersetze alle `# DEPLOY:` markierten Stellen mit den echten Entity-IDs
3. Ersetze `XX_RAUM` mit dem Raum-Prefix (z.B. `05_bad`)
4. Entferne nicht benoetigte OPTIONAL-Bloecke
5. Validiere das Ergebnis: `python3 -c "import yaml; yaml.safe_load(open('file.yaml'))"`
6. Deploye als HA Package nach `/config/packages/`

### Schritt 3: Kein Muster gefunden

Wenn KEIN Muster passt:
1. Sage dem User ehrlich: "Dafuer habe ich kein getestetes Muster."
2. Biete an, eine Automation frei zu bauen — aber kennzeichne sie:
   ```yaml
   # WARNING: Dieses YAML wurde frei erstellt (kein LIA-Muster).
   # Es wurde NICHT adversarial reviewed.
   ```
3. Baue trotzdem AP-konform (not_from, timer.cancel, keine hardcodierten Werte)
4. Empfehle `lia template learn` damit das YAML als neues Muster aufgenommen wird

### Regeln (nicht verhandelbar)

- **NIEMALS** eine Automation erfinden wenn ein Muster existiert
- **IMMER** den Pattern-Index konsultieren
- **IMMER** DEPLOY-Kommentare korrekt ausfuellen
- **IMMER** nach AP-Regeln bauen (auch bei Frei-Bau)
- **NIEMALS** ein Muster aendern ohne Grund (DEPLOY-Stellen: ja. Logik: nein.)

### Muster-Hierarchie

Wenn mehrere Muster passen (z.B. L0 und L2 fuer Bewegungslicht):
1. Empfehle dem User beide Optionen
2. L0 = einfacher, weniger Helper, schneller deployed
3. L2 = robuster, FSM mit Recovery, mehr Features
4. User entscheidet — nicht Claude

### Resilience-Muster

Fuer JEDEN Raum den du einrichtest, pruefe ob Resilience-Muster sinnvoll sind:
- `system_l0_sensor_watchdog` — immer empfehlen (Sensor-Gesundheit)
- `helper_external_override` — wenn climate/light FSM deployed wird
- `helper_sensor_redundancy` — wenn mehrere Temp-Sensoren im Raum
- `helper_cross_domain_priority` — wenn mehrere FSMs aktiv

### Migration-Erkennung

Wenn du bestehende Automationen findest:
- 3+ einzelne Automationen fuer gleiche Entity → FSM-Upgrade empfehlen
- Redundante Automationen → konsolidieren
- Widersprueche → benennen und loesen
