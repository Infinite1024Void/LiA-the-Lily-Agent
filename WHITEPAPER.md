# lily-agent — Architektur & Deepdive

> Stand: 2026-04-03

---

## Was lily-agent ist

Ein Guard-Wrapper fuer Claude Code im Home Assistant OS. Vorne duenn: Integritaetspruefung, Telegram, Dispatcher. Hinten schwer: FSM-Toolbox, Onboarding-Engine, Memory-System und Altlasten-Scanner.

Drei Aufgaben: kontrolliertes Schreiben (Backup + `ha core check` + Rollback), Betriebssicherheit (Policy, Claude Code Guard, Telegram, CLAUDE.md-Drift-Erkennung), FSM-Engineering + Cleanup.

**Leitsatz:** *Read freely. Write narrowly. Backup locally. Validate before apply.*

---

## Komponenten

| Komponente | LOC | Aufgabe |
|---|---|---|
| `lily-agent` | 180 | Dispatcher (Lazy Loading), DE-Aliasse, Guard, Guided-Onboarding-Start |
| `lib/core.sh` | 279 | Runtime: Logging, Telegram, _find_tool, _load, _ensure_symlink, _update_hint |
| `lib/fsm.sh` + `commands/fsm/*.sh` | ~1.831 | FSM-Dispatcher + 8 lazy-loaded Subcommands |
| `commands/setup.sh` | 150 | Interaktiver Wizard: Telegram + Systemname + Guided Onboarding |
| `commands/cleanup.sh` + `commands/cleanup/*.sh` | ~1.627 | Cleanup-Dispatcher + 8 Subcommands inkl. common.sh |
| `commands/health.sh` | 512 | System-Health + `--diff` (Supervisor-API Snapshot-Vergleich) |
| `commands/can-edit.sh` | 126 | Schreibbarkeits-Prüfung: echtes Allow+Deny gegen settings.json |
| `commands/yaml-write.sh` | ~60 | Kommentar-erhaltende YAML-Änderungen (patch/set/merge/check) |
| Weitere 22 Commands | ~2.350 | query, learn, ccu, migrate, update, validate, audit, review, impact, scan, energy-check, token, syntax-upgrade, sensor-lookup, inventory, refcheck, kennen, hmip, diagnose, dashboard, hacs-audit, memory |
| `chronicler.sh` | 197 | System-Snapshot via Supervisor API → JSON |
| `install.sh` | ~510 | Lokale Installation (kein Netzwerk), PCRE+PyYAML als harte Blocker, Self-Validation (P-11), first_run.pending Sentinel |
| `reinstall.sh` | ~270 | Boot-Restore aus STATE_DIR: Binary + Modules + Docs + Settings, CLAUDE.md-Drift-Check |
| `bootstrap.sh` | 127 | Online-Einstieg: lädt Release-ZIP von GitLab, SHA256-verifiziert, startet install.sh |
| Python-Tools (29 Dateien) | ~12.744 | Review, Audit, Impact, Room-Scan, Energy-Check, Sensor-Lookup, Syntax-Upgrade, CCU-Migration, Onboarding, Memory, Deadtime, YAML-Write u.a. |

**Gesamt: ~9.500 LOC Shell + ~17.000 LOC Python ≈ 26.500 LOC Code · 243 Dateien**

---

## Dateisystem

**Runtime (flüchtig — wiederhergestellt via reinstall.sh nach Reboot):**

- `/usr/local/bin/lily-agent` → Dispatcher
- `/usr/local/bin/lily-agent.d/lib/` → core.sh, fsm.sh
- `/usr/local/bin/lily-agent.d/commands/` → alle Commands
- `/usr/local/bin/lily-agent.d/docs/` → Normative Docs (FSM-KB, Playbook, Quickref, Framework)
- `/etc/profile.d/lily-agent.sh` → Alias

**Persistenz (ueberlebt Reboots):**

- `/config/.lily-agent/` → Binary, Module, Docs, CLAUDE.md, CLAUDE.md.release, settings.json, reinstall.sh, chronicler.sh, lily-notify.conf, system-snapshot.json, pre-change/, first_run.pending (nach Erstinstall bis Guided-Onboarding)

**Kontext (in /config, für Claude sichtbar):**

- `CLAUDE.md` (settings.json Deny-geschuetzt), `system-info.md` (LIA-editierbar)

---

## Session-Ablauf

1. core.sh laden — fehlt → exit 1. Rest lazy on-demand.
2. Claude Code Guard: innerhalb Claude Code nur Subcommands (setup/fsm/cleanup) — sonst exit 1
3. `first_run.pending` prüfen → Guided Onboarding wenn vorhanden
4. Dispatcher: Subcommand erkannt → ausführen + exit
5. CLAUDE.md + settings.json Existenz pruefen — fehlt → Abbruch + Telegram
6. Telegram Start, `claude "$@"`, Telegram Ende mit Dauer + Exit Code

---

## Policy (settings.json)

**Schreibbarkeit via Allow+Deny (F-007):**

`lia can-edit <pfad>` wertet jetzt beide Seiten aus:
- Deny → BLOCKED (Deny-Regel trifft zu)
- explizites Write/Edit-Allow → OK
- kein explizites Write/Edit-Allow, aber `Bash(*)` aktiv → CAUTION (bash_surface)
- kein Bash-Surface und kein Write/Edit-Allow → BLOCKED (no_write_allow)

Defaultmäßig erlaubt: `packages/**`, `automations.yaml`, `scripts.yaml`, `scenes.yaml`, `/tmp/**`

Deny: Credentials, Instruktionsdateien, STATE_DIR-Core, destruktive Befehle, Supervisor Auth/Ingress

---

## Sicherheits-Schichten (der aktuellen Version)

| Schicht | Mechanismus |
|---------|-------------|
| Install-Integrität | Release-ZIP + SHA256-Verifikation. bootstrap.sh (Komfortpfad) lädt aus `main` — Offline-ZIP bleibt der robustere Pfad |
| CLAUDE.md-Drift | install.sh + reinstall.sh vergleichen sha256 gegen CLAUDE.md.release, warnen bei Drift |
| Abhängigkeiten | PCRE-grep + PyYAML als harte Blocker — Install bricht fail-closed ab wenn fehlend |
| Policy | Allow+Deny-Auswertung in lia_policy_check.py + can-edit.sh |
| Write-Pfade | Backup + ha core check + Rollback pro Command |
| First-Run | first_run.pending Sentinel — unabhängig von system-info.md |

---

## Chronicler

`chronicler.sh` schreibt `/config/.lily-agent/system-snapshot.json`:

```json
{
  "timestamp": "2026-03-29T10:30:00",
  "system": {
    "hostname": "<local-only>",
    "hardware": "odroid-n2",
    "haos": "14.2",
    "ha_core": "2026.3.0",
    "supervisor": "2026.03.0"
  },
  "disk": { "total_mb": 59801, "free_mb": 47321, "used_pct": 21 },
  "addons": ["..."],
  "lily_agent": "auto"
}
```

> `system-snapshot.json` enthält systemspezifische Daten. Diese Datei ist **lokal und nicht-öffentlich**.

---

## Restore nach Reboot

Manuell: `bash /config/.lily-agent/reinstall.sh`

reinstall.sh kopiert alle Artefakte aus STATE_DIR nach /usr/local/bin. Manifest-Verifikation + CLAUDE.md-Drift-Check. HAOS-Realitaet: /etc/ ist RAM. Funktioniert immer wenn STATE_DIR intakt ist.

---

## Was entfernt wurde

10 Commands, managed-settings.json (101 Deny), Idle-Watchdog, inotifywait, Auto-Git-Commit, Session-Reports, Auto-Update, Runtime-Self-Heal, LIA_BOOT_CONTEXT.md, Session-Logging, Log-Rotation, shell_command.lily_agent_reinstall.

**Vorher:** 8.185 LOC, 47 Dateien, 10 public commands.
**Nachher:** 4.274 LOC, 29 Dateien, 3 public commands.
**Aktuell (der aktuellen Version):** ~26.500 LOC, 243 Dateien, 35 public commands.

---

## Produktgrenzen & Card-Policy

### Non-Goals

lily-agent ist das leichte Schweizer Messer für Home Assistant + KI.
Was LiA bewusst **nicht** ist:

- Kein generischer Dashboard-Generator
- Kein Thermostat-Controller (Better Thermostat, Scheduler Component, panhans existieren)
- Kein Alarm-System (Alarmo)
- Kein Powercalc-Klon
- Kein Notification-Framework (notify.* ist HA-Core)
- Kein Blueprint-Baukasten als Produkt
- Kein UI-Builder oder Drag-and-Drop-Editor

**Gezielte Kernfeature-Cards sind erlaubt** — wenn native HA die Funktion nicht vollständig abbildet und eine echte Visualisierungslücke existiert. Beispiel: HmIP-Wochenprogramm-Editor (native HA liefert keinen Stufengraph + Inline-Schreibpfad).

### Card-Policy (der aktuellen Version+)

| Regel | Inhalt |
|-------|--------|
| R-01 Native-first | Vor jeder neuen Card prüfen: reicht eine native HA-Card? Nur wenn nein → `lily-*`-Card |
| R-02 Zwei Klassen | (a) YAML-Output mit nativen HA-Cards; (b) eigene `lily-*`-Custom-Card für echte Lücken |
| R-03 Naming | Commands: `lia <domain> card`; Frontend: `frontend/lily-<domain>-<purpose>-card.js`; Tool: `tools/lia_<domain>_card.py` |
| R-04 JSON-Pflicht | Jede cardfähige Core-Funktion hat stabilen `--json`-Output. Ohne JSON keine neue Card |
| R-05 Preview-first | Card-Funktion liefert zuerst YAML/JSON-Preview; kein automatisches `--write` |
| R-06 Datenvertrag | Jede Card hängt an einem kanonischen JSON-Contract aus LiA-Tooling — kein Raw-Entity-Scraping im Frontend |
| R-07 Write-Guardrail | UI schreibt nur über belegten, technisch verifizierten Service-Pfad |
| R-08 Source of Truth | Nur Gruppen-/Virtual-Entities; keine Logik aus Einzelgeräten zusammenbauen |
| R-09 Edit-UX | Visualisierung oben (read-only), strukturierte Eingabe unten — kein Drag-Editor als Standard |
| R-10 Release-Gate | Neue Card nur mit: Dokumentation, JSON-Contract, Beispiel-Dashboard, Installpfad |

### lily-agency-Kompatibilität

LiA ist die **vollständige Lösung** — nutzbar ohne agency. Gleichzeitig legt LiA JSON-Contract und Write-Pfad so ab, dass agency später nahtlos eine reichere UI aufbauen kann ohne Fachlogik neu zu implementieren.

**Grenze:** LiA definiert Schema + JSON + Core-Services. Agency baut die reichere UI darauf.
Keine Doppelimplementierung von Fachlogik auf beiden Seiten.


---

*lily-agent · SmarthomeLily · GPL v3*
