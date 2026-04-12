# lily-agent — Installation

## Was du brauchst

- Home Assistant OS
- **Advanced SSH & Web Terminal** Add-on (installiert + gestartet)
- **Claude Terminal Pro** Add-on (installiert)
- `lily-agent-latest.zip` + `lily-agent-latest.zip.sha256` (von GitLab/GitHub Releases)

## Installation

### 1. Dateien hochladen

Lade beide Dateien auf dein HA-System:

**Per File Editor** (einfachster Weg):
HA → Sidebar → File Editor → Upload-Button → beide Dateien hochladen

Die Dateien landen in `/homeassistant/` (= `/config/` im Terminal).

**Per Samba/SMB:**
In den `config`-Share kopieren.

### 2. Terminal öffnen

HA → Einstellungen → Add-ons → **Advanced SSH & Web Terminal** → Terminal öffnen

### 3. Installieren

```bash
rm -rf /tmp/lily-install && mkdir -p /tmp/lily-install
```

```bash
cp /config/lily-agent-latest.* /tmp/lily-install/
```

```bash
cd /tmp/lily-install
```

```bash
sha256sum -c lily-agent-latest.zip.sha256
```

Erwartete Ausgabe: `lily-agent-latest.zip: OK`

Falls FAILED: ZIP nochmal herunterladen. Nicht weitermachen.

```bash
unzip -qo lily-agent-latest.zip
```

```bash
bash install.sh
```

### 4. Setup

```bash
lily-agent setup
```

Fragt nach:
- **Systemname** — erscheint in Telegram-Nachrichten
- **Sprache** — de oder en
- **Telegram** — Bot Token + Chat-ID (optional, Enter zum Überspringen)

Fertig. Claude Terminal Pro starten, `lia` eintippen, losschreiben.

## Update

Im SSH Terminal:

```bash
lia update
```

Oder manuell: neues ZIP herunterladen, gleiche Schritte wie oben.

## Nach Container-Restart

Passiert automatisch — `reinstall.sh` stellt alles wieder her.

Falls `lia: command not found`:

```bash
bash /config/.lily-agent/reinstall.sh
```

## Read-Only Modus

Du willst LIA erstmal nur zum Analysieren nutzen, ohne dass etwas geschrieben wird?

```bash
lia setup --readonly
```

Im Read-Only Modus funktionieren alle Analyse-Tools (health, inventory, audit, review, scan, energy-check, diagnose, dashboard, battery, update-check) — aber kein Schreibbefehl kommt durch.

Zurück zum normalen Modus:

```bash
lia setup --readwrite
```

## Alternative: Online-Install (ein Befehl)

```bash
curl -fsSL __RAW_URL__/bootstrap.sh -o /tmp/bootstrap.sh && bash /tmp/bootstrap.sh
```

Lädt das neueste Release von GitLab, verifiziert SHA256, installiert.

## Logs

| Log | Pfad |
|-----|------|
| Installation | `/config/logs/lily-agent/install_*.log` |
| Setup | `/config/logs/lily-agent/setup_*.log` |
| Reinstall | `/config/logs/lily-agent/reinstall_*.log` |

Bei Problemen: Log-Datei prüfen — dort steht alles, auch was das Web-Terminal verschluckt.
