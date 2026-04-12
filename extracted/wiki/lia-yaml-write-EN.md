# lia yaml-write — Comment-Preserving YAML Modifications

> **Note:** You don't type these commands yourself. Just tell Claude what you need — Claude uses these tools automatically in the background. This page documents the technical reference.

`lia yaml-write` is the safe tool for all YAML modifications. Comments, blank lines and indentation are preserved exactly.

---

## Modes

| Mode | Description | Requires ruamel.yaml |
|------|------------|---------------------|
| `patch` | Text-based search/replace | No |
| `set` | Change single key via round-trip | Yes |
| `merge` | Insert YAML block via round-trip | Yes |
| `check` | Check ruamel.yaml availability | No |

---

## lia yaml-write patch

```bash
lia yaml-write patch /config/automations.yaml \
  --search "service: scene.turn_on" \
  --replace "action: scene.turn_on"
```

## lia yaml-write set

```bash
lia yaml-write set /config/packages/living_room.yaml \
  --key "timer.timer_lr_active_grace.duration" \
  --value "00:01:30"
```

## lia yaml-write merge

```bash
lia yaml-write merge /config/packages/living_room.yaml \
  --block "input_number:
  fsm_lr_lux_threshold:
    name: Living Room Lux Threshold
    min: 0
    max: 500"
```

## lia yaml-write check

```bash
lia yaml-write check
```

---

## Flags

| Flag | Function |
|------|---------|
| `--dry-run` | Show planned change without writing |
| `--json` | Machine-readable output |

Backup is automatically created on every writing call.

---

*lily-agent · smarthomelily · GPL v3*
