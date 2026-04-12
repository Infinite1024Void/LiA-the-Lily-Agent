# LIA Release-Guideline — ZIP-Build & Versionshebung
<!-- Normatives Referenzdokument | LLM-optimiert | MUST/SHOULD/MAY gemäß RFC 2119 -->
<!-- lily-agent Release-Guideline -->

## Zweck

Dieses Dokument definiert den verbindlichen Prozess für jeden Release-ZIP-Build.
Es verhindert Versionsdrift (P-06), fehlende Artefakte und SHA256SUMS-Inkonsistenz.

---

## 1. Pflichtartefakte im ZIP

Jeder DEPLOY-ZIP MUSS exakt diese Dateien enthalten:

### Root

| Datei | Bemerkung |
|-------|-----------|
| `lily-agent` | Haupt-Binary (Dispatcher + Session) |
| `install.sh` | Lokale Installation (kein Netzwerk) |
| `reinstall.sh` | Boot-Recovery |
| `bootstrap.sh` | Online-Einstieg (ZIP laden + verifizieren) |
| `chronicler.sh` | System-Snapshot → JSON |
| `settings.json.default` | **Kanonische aktive Policy** — wird bei Erstinstall nach `.claude-global/settings.json` kopiert. Operator-Overrides via `settings.local.json`. |
| `settings.local.json.template` | Claude Code lokale Overrides Template |
| `VERSION` | Versionsdatei (eine Zeile, nur Semver) |
| `SHA256SUMS` | Prüfsummen aller Artefakte |
| `LICENSE` | GPL v3 |
| `CHANGELOG.md` | Versionshistorie |
| `README.md` | Haupt-README |
| `README_GitHub.md` | GitHub-spezifisches README |
| `README_GitLab.md` | GitLab-spezifisches README |
| `WHITEPAPER.md` | Architektur-Deepdive |
| `CLAUDE.md` | LIA-Instruktionsdatei |
| `LIA_FSM_PLAYBOOK.md` | FSM-Playbook |
| `LIA_GUARDIAN_PRINCIPLES.md` | Normatives Design-Dokument |
| `LIA_RELEASE_GUIDELINE.md` | Dieses Dokument |
| `FSM-Engineering-Standard-HA-OS-LLM-KB.md` | FSM Knowledge Base |
| `SMARTHOMELILY_FRAMEWORK.md` | Framework-Beschreibung |
| `system-info.md` | System-Info-Template |
| `CCU_MIGRATION.md` | CCU-Migrationsdoku |
| `CCU_MIGRATION_TEMPLATE.md` | CCU-Migrations-Template |
| `CCU_MIGRATION_WORKFLOW.md` | CCU-Migrationsworkflow |
| `GETTING_STARTED.md` | Erste Schritte |
| `lia-start.sh` | Session-Start mit Auto-Recovery |
| `INSTALL.md` | Installationsanleitung |
| `README_EN.md` | Englische Projektuebersicht |

### Unterverzeichnisse

| Datei | Bemerkung |
|-------|-----------|
| `lib/core.sh` | Telegram, _find_tool(), _load_domain(), SYSTEM_NAME |
| `lib/fsm.sh` | FSM-Toolbox (12 _fsm_*() Funktionen + Dispatcher) |
| `commands/setup.sh` | Setup-Wizard |
| `commands/cleanup.sh` | Altlasten-Scanner |
| `commands/inventory.sh` | Entity/Device/Area Inventar |
| `commands/validate.sh` | YAML + Entity + Best-Practice Validator |
| `commands/can-edit.sh` | Schreibbarkeits-Aussage |
| `commands/query.sh` | Read-only HA-API-Abfragen |
| `commands/refcheck.sh` | Consumer-Suche vor Rename/Delete |
| `commands/ccu.sh` | CCU3 Migrations-Dispatcher |
| `commands/health.sh` | Schnelldiagnose |
| `commands/learn.sh` | Write-at-Discovery (system-info.md) |
| `templates/fsm/fsm_l2_motion_light.yaml` | FSM Level 2 Template |
| `templates/fsm/fsm_l3_motion_light_recovery.yaml` | FSM Level 3 Template |
| `templates/fsm/fsm_l4_supervisory_scene.yaml` | FSM Level 4 Template |
| `templates/fsm/fsm_l3_pir_automation_template.yaml` | L3 PIR FSM-Geruest (Package + Automation) |
| `templates/fsm/fsm_l3_pir_package_template.yaml` | L3 PIR Package-Teil |
| `templates/fsm/fsm_l3_event_taster_patch.yaml` | Event-Taster Patch (Hue/ZHA) |
| `templates/fsm/fsm_dashboard_card_raum.yaml` | Dashboard Card Raum |
| `templates/fsm/fsm_dashboard_card_uebersicht.yaml` | Dashboard Card Uebersicht |
| `tools/cleanup/lia_orphan_detect.py` | Entity-Registry Scanner |
| `tools/cleanup/lia_registry_cleanup.py` | WebSocket Bulk-Delete |
| `tools/migration/lia_ccu_migration_scan.py` | CCU3→HA Programm-Analyse |
| `tools/migration/lia_regadom_parser.py` | CCU .sbk Extraction + XML Parsing |
| `tools/lia-button-onboard.sh` | HmIP/HmIPW Taster-Tausch |
| `tools/lia_registry.py` | Entity/Device/Area Registry Loader |
| `tools/lia_entity_check.py` | Entity-ID Validator |
| `tools/lia_refcheck.py` | Consumer-Suche |
| `tools/lia_policy_check.py` | Runtime Policy-Matcher (settings.json) |
| `tools/lia_validate.py` | 4-Stufen YAML-Validator |
| `tools/lia_context.py` | Session-Kontext Collector |
| `tools/lia_fsm_gather.py` | FSM Fat Context Collector |
| `tools/lia_fsm_status.py` | FSM Status-Tabelle |
| `tools/lia_cleanup_gather.py` | Cleanup Fat Context Collector |
| `tools/lia_memory.py` | Persistentes Lern-System |
| `tools/lia_onboarding.py` | Erststart-/Integrations-Erkennung |
| `tools/lia_measure_deadtime.py` | Sensor-Totzeit-Bestimmung |
| `tools/lia_review.py` | 2-Layer Automation-Review |
| `tools/lia_audit.py` | Automation-Audit |
| `tools/lia_impact.py` | Entity-Auswirkungsanalyse |
| `tools/lia_room_scan.py` | Raum-/Area-Scan |
| `tools/lia_common.py` | Shared Python-Infrastruktur |
| `tools/lia_energy_check.py` | Energy Dashboard Validator |
| `tools/lia_syntax_upgrade.py` | YAML-Syntax Modernisierung |
| `tools/lia_sensor_lookup.py` | Sensor KB Lookup |
| `tools/lia_token.py` | Token & Cost Tracker |
| `tools/lia-statusline.sh` | Kompakte Statuszeile |
| `tools/data/sensor_kb.json` | Sensor-Wissensbasis |
| `tools/data/capability-map-hmip.json` | HmIP Capability-Map |
| `docs/CLAUDE_FSM.md` | FSM-Details (Tiered Loading) |
| `docs/CLAUDE_HMIP.md` | HmIP/CCU-Details |
| `docs/CLAUDE_CLEANUP.md` | Cleanup-Details |
| `docs/CLAUDE_HEATING.md` | Heizungs-Domaene |
| `docs/CLAUDE_SHADING.md` | Rollladen/Beschattung |
| `docs/CLAUDE_VENTILATION.md` | Lueftung/Feuchte |
| `docs/CLAUDE_ENERGY.md` | Energie/PV/Wallbox |
| `docs/CLAUDE_PLATFORMS.md` | Plattformen (Z2M/Shelly/ESPHome/MQTT/Tuya) |
| `docs/CLAUDE_SCENES.md` | Szenen/Routinen/Anwesenheit |
| `commands/memory/*.sh` | Memory-Subcommands (learn/search/export/import/status/delete) |

**Gesamt: ~148 Dateien (automatisch gezaehlt aus SHA256SUMS)**

---

## 2. Versionshebung — alle Pflicht-Stellen

Bei jedem neuen Release MUSS `{NEW}` an **allen** folgenden Stellen eingetragen werden.
Fehlende Stelle = P-06-Verletzung = Release-Blocker.

| Datei | Feld / Muster | Typ |
|-------|--------------|-----|
| `VERSION` | gesamter Inhalt | Datei |
| `lily-agent` | `VERSION="{NEW}"` | Variable |
| `lily-agent` | `# v{NEW}` (Header-Kommentar) | Kommentar |
| `settings.json.default` | `"_version": "{NEW}"` | JSON |
| `reinstall.sh` | `# ...v{NEW}` (Header) | Kommentar |
| `CLAUDE.md` | `lily-agent {NEW}` (HTML-Kommentar) | Kommentar |
| `README.md` | Badge + `lily-agent-latest.zip` + Setup-Block | Markdown |
| `README_GitHub.md` | identisch wie README.md | Markdown |
| `README_GitLab.md` | identisch wie README.md | Markdown |
| `CHANGELOG.md` | `## v{NEW}` (Eintrag oben) | Markdown |
| `WHITEPAPER.md` | Titel + JSON-Beispiel + Footer | Markdown |
| `LIA_GUARDIAN_PRINCIPLES.md` | `Version: v{NEW}` (HTML-Kommentar) + Footer | Kommentar |
| `LIA_FSM_PLAYBOOK.md` | HTML-Kommentar + Footer | Kommentar |
| `commands/cleanup.sh` | `# lily-agent v{NEW}` (Header) | Kommentar |
| `LIA_CLEANUP_PLAYBOOK.md` | HTML-Kommentar + Footer | Kommentar |
| `templates/fsm/fsm_l3_pir_*.yaml` | Description / Header | YAML |
| `templates/fsm/fsm_dashboard_card_raum.yaml` | Header | YAML |

**Historische Ausnahmen** — diese Stellen werden bewusst NICHT geändert:
- `CHANGELOG.md` Einträge alter Versionen
- `LIA_RELEASE_GUIDELINE.md` Release-Guideline

---

## 3. SHA256SUMS-Generierung

SHA256SUMS MUSS alle Artefakte aus Abschnitt 1 enthalten (ausgenommen SHA256SUMS selbst).

Automatisch aus dem Dateibaum generiert — keine manuelle Dateiliste:

```bash
cd lily-agent-v{NEW}/
find . -type f ! -name SHA256SUMS | sort | while read f; do
  sha256sum "$f"
done > SHA256SUMS

# Verifikation
sha256sum -c SHA256SUMS
```

---

## 4. ZIP-Build und finaler Versionscheck

```bash
# __pycache__ und *.pyc entfernen (LL-04)
find lily-agent-v{NEW}/ -name "__pycache__" -type d -exec rm -rf {} +
find lily-agent-v{NEW}/ -name "*.pyc" -delete

# ZIP packen
cd /tmp
zip -r lily-agent-latest.zip lily-agent-v{NEW}/

# SHA256 des ZIP
# In the directory containing the ZIP:
cd /path/to/zip && sha256sum lily-agent-latest.zip > lily-agent-latest.zip.sha256

# Versionsprüfung (alle Stellen aus Abschnitt 2 automatisch gegenprüfen)
D=lily-agent-v{NEW}
V=$(cat $D/VERSION)
[[ "$(grep '^VERSION=' $D/lily-agent | cut -d'"' -f2)" == "$V" ]]            || echo "❌ lily-agent VERSION"
[[ "$(python3 -c "import json; print(json.load(open('$D/settings.json.default'))['_version'])")" == "$V" ]] || echo "❌ settings.json.default _version"
grep -q "Version: v${V}" $D/reinstall.sh 2>/dev/null || grep -q "v${V}" $D/reinstall.sh || echo "❌ reinstall.sh header"
grep -q "version-${V}" $D/README.md                                           || echo "❌ README badge"
grep -q "lily-agent Setup v${V}" $D/README.md                                 || echo "❌ README setup-block"
grep -q "Version: v${V}" $D/LIA_GUARDIAN_PRINCIPLES.md                        || echo "❌ GUARDIAN_PRINCIPLES header"
grep -q "lily-agent v${V}" $D/LIA_GUARDIAN_PRINCIPLES.md                      || echo "❌ GUARDIAN_PRINCIPLES footer"
grep -q "## v${V}" $D/CHANGELOG.md                                            || echo "❌ CHANGELOG entry"
echo "✅ Versionsmatrix vollständig geprüft — $V"
```

---

## 5. Release-Checkliste (sequenziell abarbeiten)

```
[ ] 1. VERSION-Datei auf {NEW} setzen
[ ] 2. Alle Stellen aus Abschnitt 2 auf {NEW} heben
[ ] 3. CHANGELOG.md — neuen Eintrag ## v{NEW} oben einfügen
[ ] 4. bash -n auf alle Shell-Dateien (8/8 grün)
[ ] 5. SHA256SUMS neu generieren (Abschnitt 3)
[ ] 6. Verifikationsskript aus Abschnitt 4 ausführen (0 Fehler)
[ ] 7. ZIP packen + SHA256 des ZIP
[ ] 8. Card-Release-Gate (wenn neue lily-*-Card enthalten):
       - Native-first-Prüfung dokumentiert (warum reicht native HA nicht?)
       - JSON-Contract für die Card-Funktion vorhanden (--json Output)
       - Installpfad in install.sh + reinstall.sh komplett
       - frontend/*.js in SHA256SUMS enthalten
       - Wiki-Seite mit Beispiel-Dashboard vorhanden
[ ] 8. ZIP-SHA256 notieren für GitLab Release-Asset
[ ] 9. GitLab: Tag v{NEW} + Release erstellen + ZIP als Asset anhängen
```

---

## 6. Neue Pflichtdateien aufnehmen

Wenn eine neue Datei dauerhaft ins Release gehört:

1. In Abschnitt 1 (Pflichtartefakte) eintragen
2. In den SHA256SUMS-Generierungsblock (Abschnitt 3) einfügen
3. Falls die Datei einen Versionsstring trägt: in Abschnitt 2 eintragen
4. Dieses Dokument committen bevor das Release getaggt wird

---

## 7. Release-Bundle für Windows-Push (GitLab)

Zusätzlich zum DEPLOY-ZIP wird ein **BUNDLE-ZIP** gebaut der alles enthält
was für den GitLab-Push von Windows/PowerShell benötigt wird.

### Bundle-Inhalt (flache Struktur, kein Unterordner)

| Datei | Zweck |
|-------|-------|
| `lily-agent-latest.zip` | Deploy-ZIP (Ziel-System + Offline-Install) |
| `lily-agent-latest.zip.sha256` | Prüfsumme des Deploy-ZIP |
| `gitlab-push-v{NEW}.ps1` | PowerShell-Skript für GitLab-Push + Release |
| `LIA_RELEASE_GUIDELINE.md` | Dieses Dokument |

### Bundle-ZIP bauen

```bash
mkdir -p /tmp/lia-bundle-v{NEW}
cp lily-agent-latest.zip          /tmp/lia-bundle-v{NEW}/
cp lily-agent-latest.zip.sha256   /tmp/lia-bundle-v{NEW}/
cp gitlab-push-v{NEW}.ps1               /tmp/lia-bundle-v{NEW}/
cp LIA_RELEASE_GUIDELINE.md             /tmp/lia-bundle-v{NEW}/

cd /tmp
zip -j lily-agent-v{NEW}-BUNDLE.zip lia-bundle-v{NEW}/*
sha256sum lily-agent-v${NEW}-BUNDLE.zip > lily-agent-v${NEW}-BUNDLE_zip.sha256
```

### Auf Windows verwenden

```powershell
# 1. BUNDLE-ZIP entpacken
Expand-Archive lily-agent-v{NEW}-BUNDLE.zip .

# 2. PAT eintragen (einmalig)
# in gitlab-push-v{NEW}.ps1: $PAT = "glpat-..."

# 3. Push ausführen
.\gitlab-push-v{NEW}.ps1
```

### Namensschema

| Artefakt | Schema |
|----------|--------|
| Deploy-ZIP | `lily-agent-latest.zip` |
| Deploy-SHA256 | `lily-agent-latest.zip.sha256` |
| Push-Skript | `gitlab-push-v{NEW}.ps1` |
| Bundle-ZIP | `lily-agent-v{NEW}-BUNDLE.zip` |
| Bundle-SHA256 | `lily-agent-v{NEW}-BUNDLE_zip.sha256` |

---

*LIA Release-Guideline · lily-agent · SmarthomeLily · GPL v3*
