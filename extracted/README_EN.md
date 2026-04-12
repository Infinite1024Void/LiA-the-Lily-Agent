# lily-agent

**The lightweight Swiss Army knife for Home Assistant + AI.**

lily-agent gives Claude Code knowledge about your system — so mistakes are prevented before they happen.

## How it works

You open [Claude Terminal Pro](https://github.com/ESJavadex/claude-code-ha) (Home Assistant add-on), type `lia` once — and then just write what you need:

```
You:     "Show me what's installed in the bathroom"
Claude:  (checks the system and shows you devices, entities, sensors in the bathroom)

You:     "The hallway automation turns off too early"
Claude:  (analyzes the automation, finds the issue, suggests a fix)

You:     "Clean up dead entities"
Claude:  (scans the system, shows what can go, cleans up after confirmation)
```

**You don't need to know any commands.** Just write what you need — Claude picks the right tools automatically.

## Installation

You need:
- Home Assistant OS (HAOS)
- [Advanced SSH & Web Terminal](https://github.com/hassio-addons/addon-ssh) add-on
- [Claude Terminal Pro](https://github.com/ESJavadex/claude-code-ha) add-on
- Claude access (Claude Pro, Claude Max or API key)

lily-agent is free and open source (GPL-3.0).

**Online install (recommended — one command):**
```bash
curl -fsSL https://gitlab.com/smarthomelily/lia-the-lily-agent/-/raw/main/bootstrap.sh -o /tmp/bootstrap.sh && bash /tmp/bootstrap.sh
```

**Offline install (upload ZIP):**
```bash
mkdir -p /tmp/lily-install && cd /tmp/lily-install
rm -rf *
cp /config/lily-agent-v*.zip .
unzip -qo *.zip
bash install.sh
```

Download ZIP: [GitLab Releases](https://gitlab.com/smarthomelily/lia-the-lily-agent/-/releases) · [GitHub Releases](https://github.com/smarthomelily/LiA-the-Lily-Agent/releases)

**Update (if already installed):**
```bash
lia update
```

Detailed instructions in **[INSTALL_EN.md](INSTALL_EN.md)**, first workflow in **[GETTING_STARTED_EN.md](GETTING_STARTED_EN.md)**.

## What can lily-agent do?

**Daily use:**
- System overview: what's installed, current state of everything
- Validate YAML before writing
- Check if a file is editable
- Find all references to an entity (before renaming/deleting)
- Persist knowledge between sessions (learnings, workarounds, design decisions)

**Heating (HmIP):**
- Weekly schedule dashboard with custom card (SVG graph + editor)
- Heating group detection via schedule_data, automatic setup
- Profile management (P1-P6), duty cycle protection, actual/target curve comparison
- Setup: `lia heating card setup`

**CCU Migration (NEW):**
- Guided workflow: `lia ccu migrate` — preflight, scan, plan, execute, deploy, verify
- Dashboard with progress tracking and checkboxes
- Automatic entity matching (CCU serial → HA entity)
- Deploy with rollback on errors
- Requires `homematicip_local` v2.5.0+

**Automations:**
- 97 automation patterns (light, heating, shading, security, energy, resilience)
- Finite state machines for light control (motion sensor + switches, L0-L4)
- FSM anti-pattern detection (31 known anti-patterns)
- Automation review and bulk audit

**Cleanup:**
- Find and remove orphaned entities
- Energy dashboard validation
- YAML modernization
- HACS audit

## Supported integrations

lily-agent works with any HA integration. Special support for:
- HomeMatic IP (homematicip_local) — heating, buttons, CCU migration
- Philips Hue
- Shelly
- MQTT
- ESPHome
- ZigBee (ZHA/Z2M)

## Documentation

| Document | Content |
|----------|---------|
| [INSTALL_EN.md](INSTALL_EN.md) | Step-by-step installation |
| [GETTING_STARTED_EN.md](GETTING_STARTED_EN.md) | First workflow after installation |
| [CHANGELOG.md](CHANGELOG.md) | Version history |

## Requirements

- Home Assistant OS (tested with HA 2026.4.0)
- Python 3.12+ (included in HAOS)
- Alpine 3.21+ (included in HAOS)
- Claude Terminal Pro add-on
- Advanced SSH & Web Terminal add-on

## License

GPL-3.0 — see [LICENSE](LICENSE)

---

*lily-agent — SmarthomeLily*
