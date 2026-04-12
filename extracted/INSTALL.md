# Installation — lily-agent

## Voraussetzungen

- Home Assistant OS (HAOS) — getestet mit HA 2026.4.0
- [Advanced SSH & Web Terminal](https://github.com/hassio-addons/addon-ssh) Add-on (installiert + gestartet)
- [Claude Terminal Pro](https://github.com/ESJavadex/claude-code-ha) Add-on (installiert + gestartet)
- Claude-Zugang: Claude Pro, Claude Max oder API-Key

---

## Weg A — Online-Installation (empfohlen)

Ein Befehl im SSH-Terminal:

```bash
curl -fsSL https://gitlab.com/smarthomelily/lia-the-lily-agent/-/raw/main/bootstrap.sh -o /tmp/bootstrap.sh && bash /tmp/bootstrap.sh
```

**Bestimmte Version installieren:**
```bash
curl -fsSL https://gitlab.com/smarthomelily/lia-the-lily-agent/-/raw/main/bootstrap.sh -o /tmp/bootstrap.sh && bash /tmp/bootstrap.sh --version 0.7.3
```

Das Script laedt das neueste Release, prueft die SHA256-Pruefsumme und startet die Installation.

---

## Weg B — Offline-Installation

### Schritt 1 — ZIP herunterladen

Lade von [GitLab Releases](https://gitlab.com/smarthomelily/lia-the-lily-agent/-/releases) oder [GitHub Releases](https://github.com/smarthomelily/LiA-the-Lily-Agent/releases) herunter:
- `lily-agent-v*.zip`
- `lily-agent-v*.zip.sha256`

### Schritt 2 — ZIP auf das System kopieren

Per Samba-Share oder SCP nach `/config/`:
```bash
# Beispiel mit SCP:
scp lily-agent-v*.zip root@homeassistant.local:/config/
scp lily-agent-v*.zip.sha256 root@homeassistant.local:/config/
```

Oder ueber den Samba-Share: die Dateien einfach in den `config`-Ordner legen.

### Schritt 3 — Installieren

SSH-Terminal oeffnen (Advanced SSH & Web Terminal) und diese Befehle ausfuehren:

```bash
mkdir -p /tmp/lily-install && cd /tmp/lily-install
rm -rf *

cp /config/lily-agent-v*.zip /config/lily-agent-v*.zip.sha256 .
sha256sum -c lily-agent-v*.zip.sha256 || { echo "SHA256 FEHLER"; exit 1; }

unzip -qo lily-agent-v*.zip
if [[ -f install.sh ]]; then
  bash install.sh
elif [[ -d deploy ]]; then
  cd deploy && bash install.sh
else
  cd lily-agent-* 2>/dev/null && bash install.sh
fi
```

Du siehst gruene Haken fuer jeden Schritt. Am Ende fragt der Installer nach Telegram-Konfiguration (optional).

---

## Setup

Falls nicht schon im Installer erledigt:
```bash
lia setup
```

Konfiguriert:
- Systemname (z.B. "Mein-Zuhause")
- Sprache (Deutsch/English)
- Telegram-Benachrichtigungen (optional)

## Loslegen

Claude Terminal Pro starten und `lia` eingeben:

```
Du:    lia
LIA:   LIA v0.7.3 laeuft. HA 2026.4.0, 1938 Entities, 107 Automationen.
       Was steht an?

Du:    Zeig mir was auf meinem System installiert ist
```

Die ersten Schritte sind in **[GETTING_STARTED.md](GETTING_STARTED.md)** beschrieben.

---

## Update

**Online (empfohlen):**
```bash
lia update
```
Prueft auf neue Versionen und installiert nach Bestaetigung.

**Manuell (ZIP):**

Neues ZIP nach `/config/` kopieren, dann:
```bash
bash /config/.lily-agent/update.sh
```

Bei mehreren ZIPs in `/config/` zeigt das Script die verfuegbaren Versionen und fragt welche installiert werden soll.

**Neuinstallation:**

Wie bei der Erstinstallation — ZIP entpacken und `bash install.sh`.

---

## Deinstallation

```bash
rm -rf /config/.lily-agent
rm -f /usr/local/bin/lily-agent
rm -rf /usr/local/bin/lily-agent.d
rm -f /config/CLAUDE.md
```

---

## Troubleshooting

**bootstrap.sh: GitLab nicht erreichbar**
→ Netzwerkverbindung pruefen. Alternativ: Offline-Installation (Weg B).

**install.sh: command not found**
→ ZIP wurde direkt nach `/config/` entpackt. Immer in `/tmp/lily-install/` entpacken.

**SHA256 FEHLER**
→ ZIP ist beschaedigt oder wurde nicht vollstaendig kopiert. Erneut herunterladen.

**python3 nicht gefunden**
→ Nur HAOS wird unterstuetzt. Docker/Supervised-Installationen haben kein Python.

**Telegram nicht erreichbar**
→ Bot-Token und Chat-ID pruefen. Setup kann jederzeit wiederholt werden: `lia setup`

---

*lily-agent — SmarthomeLily — GPL-3.0*
