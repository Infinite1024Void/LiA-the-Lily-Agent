# Installation — lily-agent

## Requirements

- Home Assistant OS (HAOS) — tested with HA 2026.4.0
- [Advanced SSH & Web Terminal](https://github.com/hassio-addons/addon-ssh) add-on (installed + running)
- [Claude Terminal Pro](https://github.com/ESJavadex/claude-code-ha) add-on (installed + running)
- Claude access: Claude Pro, Claude Max or API key

---

## Path A — Online Installation (recommended)

One command in the SSH terminal:

```bash
curl -fsSL https://gitlab.com/smarthomelily/lia-the-lily-agent/-/raw/main/bootstrap.sh -o /tmp/bootstrap.sh && bash /tmp/bootstrap.sh
```

**Install a specific version:**
```bash
curl -fsSL https://gitlab.com/smarthomelily/lia-the-lily-agent/-/raw/main/bootstrap.sh -o /tmp/bootstrap.sh && bash /tmp/bootstrap.sh --version 0.7.3
```

The script downloads the latest release, verifies the SHA256 checksum, and starts the installation.

---

## Path B — Offline Installation

### Step 1 — Download ZIP

Download from [GitLab Releases](https://gitlab.com/smarthomelily/lia-the-lily-agent/-/releases) or [GitHub Releases](https://github.com/smarthomelily/LiA-the-Lily-Agent/releases):
- `lily-agent-v*.zip`
- `lily-agent-v*.zip.sha256`

### Step 2 — Copy to system

Via Samba share or SCP to `/config/`:
```bash
# Example with SCP:
scp lily-agent-v*.zip root@homeassistant.local:/config/
scp lily-agent-v*.zip.sha256 root@homeassistant.local:/config/
```

Or via Samba share: just drop the files into the `config` folder.

### Step 3 — Install

Open SSH terminal (Advanced SSH & Web Terminal) and run:

```bash
mkdir -p /tmp/lily-install && cd /tmp/lily-install
rm -rf *

cp /config/lily-agent-v*.zip /config/lily-agent-v*.zip.sha256 .
sha256sum -c lily-agent-v*.zip.sha256 || { echo "SHA256 ERROR"; exit 1; }

unzip -qo lily-agent-v*.zip
if [[ -f install.sh ]]; then
  bash install.sh
elif [[ -d deploy ]]; then
  cd deploy && bash install.sh
else
  cd lily-agent-* 2>/dev/null && bash install.sh
fi
```

You'll see green checkmarks for each step. At the end, the installer asks about Telegram configuration (optional).

---

## Setup

If not already done during install:
```bash
lia setup
```

Configures:
- System name (e.g. "My-Home")
- Language (Deutsch/English)
- Telegram notifications (optional)

## Get Started

Start Claude Terminal Pro and type `lia`:

```
You:   lia
LIA:   LIA v0.7.3 running. HA 2026.4.0, 1938 entities, 107 automations.
       What's up?

You:   Show me what's installed on my system
```

First steps are described in **[GETTING_STARTED_EN.md](GETTING_STARTED_EN.md)**.

---

## Update

**Online (recommended):**
```bash
lia update
```
Checks for new versions and installs after confirmation.

**Manual (ZIP):**

Copy new ZIP to `/config/`, then:
```bash
bash /config/.lily-agent/update.sh
```

If multiple ZIPs are in `/config/`, the script shows available versions and asks which one to install.

**Reinstall:**

Same as first install — extract ZIP and run `bash install.sh`.

---

## Uninstall

```bash
rm -rf /config/.lily-agent
rm -f /usr/local/bin/lily-agent
rm -rf /usr/local/bin/lily-agent.d
rm -f /config/CLAUDE.md
```

---

## Troubleshooting

**bootstrap.sh: GitLab not reachable**
→ Check network connection. Alternative: offline installation (Path B).

**install.sh: command not found**
→ ZIP was extracted directly to `/config/`. Always extract in `/tmp/lily-install/`.

**SHA256 ERROR**
→ ZIP is corrupted or incomplete. Download again.

**python3 not found**
→ Only HAOS is supported. Docker/Supervised installations don't have Python.

**Telegram not reachable**
→ Check bot token and chat ID. Setup can be repeated anytime: `lia setup`

---

*lily-agent — SmarthomeLily — GPL-3.0*
