# FAQ / Troubleshooting

## Frequently Asked Questions

### Do I need to learn commands?

No. Just tell Claude what you want. Claude picks the right tools automatically. The [command reference](Commands) is for the technically curious.

### Does LIA just write to my config?

No. LIA asks for permission before every write operation. You can check what's writable with `lia can-edit`.

### What do the levels (L0-L4) mean?

That's the FIL system (Finite Integration Level) for automations:
- **L0**: Simple (1 trigger → 1 action)
- **L1**: Multi-trigger or conditions
- **L2**: State machine with input_select
- **L3**: Recovery + degraded states
- **L4**: Supervisory (monitors other FSMs)

### Do I need a CCU3 for LIA?

No. CCU migration is optional. LIA works with any Home Assistant setup.

### What happens on HA restart?

LIA's memory (`/config/.lily-agent/`) is persistent. Nothing is lost.

---

## Troubleshooting

### LIA won't start

1. Check add-on log (Supervisor → Add-ons → lily-agent → Log)
2. Run `lia health`
3. Try restarting the add-on

### "Tool not found"

LIA can't find a Python script. Possible causes:
- Incomplete installation → run `lia setup`
- File deleted → run `reinstall.sh`

### CCU connection fails

1. Run `lia ccu preflight`
2. Check ports: JSON-RPC (2001), ReGa (8181)
3. Check `homematicip_local` integration in HA
4. Check firewall rules

### Heating dashboard missing

1. Run `lia heating card setup`
2. Clear browser cache (Ctrl+Shift+R)
3. Check HA dashboard list (Settings → Dashboards)

### Automation not working as expected

1. `lia fsm review <file>` — 6-phase analysis
2. `lia fsm scan <file>` — anti-pattern check
3. Developer Tools → States → check input_select

### Battery warning despite full battery

Some devices report battery status unreliably. `lia battery` shows the last reported value.

---

## Getting Help

- Ask Claude: "Help me with [problem]"
- [GitLab Issues](__REPO_URL__/-/issues)

---

*lily-agent · smarthomelily · GPL v3*
