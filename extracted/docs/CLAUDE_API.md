<!-- lily-agent · Tiered Loading · laden bei API-Tasks, Supervisor-Queries, Script-Erzeugung -->
# API & Script Execution Reference

## Supervisor API Queries & Script Execution

**Standard-Abfragen** immer über `lia query`. Nur für komplexe/mehrstufige API-Calls:

In Claude Code Sessions (nicht LIA-interner Code):
- Kein `python3 -c` mit Inline-Code
- Kein python3 Heredoc (`python3 << 'PYEOF'`)
- Kein `cat` Heredoc fuer Python-Scripts (`cat > /tmp/... << 'PYEOF'`)
- Kein inline `curl` mit `$SUPERVISOR_TOKEN`
Stattdessen: File Creation Tool → `/tmp/lia_query.py` → ausfuehren:

```bash
python3 /tmp/lia_query.py
```

Use `urllib.request` + `os.environ['SUPERVISOR_TOKEN']` inside the script.
The file creation tool does not trigger shell expansion checks.

**Warum `/tmp/lia_query.py`:** settings.local.json Bash()-Eintraege sind exact-match — dynamische Kommandos mit variablen Argumenten (Entity-IDs, Filter) koennen dort nicht hinterlegt werden → Datei-Ansatz umgeht das.

### Strukturierte Registry-Abfragen

Primärquellen (JSON, Read-Permission):
- `/config/.storage/core.entity_registry` — Entities mit Platform, Area, disabled-Status
- `/config/.storage/core.device_registry` — Devices mit Manufacturer, Model, Area
- `/config/.storage/core.area_registry` — Areas mit Namen und IDs

Nie `.storage/` schreiben. Nie lesen: `auth*`, `cloud`, `application_credentials`,
`esphome.encryption_keys`, `core.uuid`, `http.auth`.

Built-in Entities (immer gültig, nicht in Registry): `sun.sun`, `zone.home`.
Config-defined Entities (input_boolean, timer, group, script, scene, template sensors)
stehen in configuration.yaml/Packages, nicht in Entity Registry.
`cat` heredocs with f-strings trigger "expansion obfuscation" prompts — always use the file creation tool instead.

Greife nie direkt auf `.claude/` Verzeichnisse zu — internes Safety-Layer triggert unabhängig von settings.json.

**Scope:** Diese Regeln gelten für ALLE Script-Erzeugung im Claude Terminal — API-Queries, Cleanup-Scripts, Diagnose-Tools. Einfache Shell-Kommandos (`echo`, `cat`, `grep`, `curl` Einzeiler) sind davon NICHT betroffen.

## Timer-Diagnose

Timer `finishes_at` ist UTC. System-Zeitzone ist Europe/Berlin (UTC+1 Winter, UTC+2 Sommer).
**Vor jeder "stuck Timer" Diagnose:** UTC → Ortszeit umrechnen.
Erst wenn `finishes_at` in Ortszeit in der Vergangenheit liegt UND Timer-State `active` → stuck.

## Test-Modus

Nur wenn der Test physische Praesenz erfordert (Bewegungsmelder, Taster, Praesenz-Sensor):
Fragen ob Nutzer im Raum sein kann (Handy) oder nur am PC.

- **Handy:** Schritt fuer Schritt live, LIA pollt nach jedem Schritt
- **PC:** Alle Schritte vorab ausgeben, Nutzer kommt zurueck mit Gesamtergebnis

Bei reinen API-/Config-Tests (Timer-Wert, Entity-Check, Reload): direkt testen, nicht fragen.

*CLAUDE_API.md · lily-agent · SmarthomeLily · GPL v3*
