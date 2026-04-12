# lia can-edit — Writability Check

> **Note:** You don't type these commands yourself. Just tell Claude what you need — Claude uses these tools automatically in the background. This page documents the technical reference.


`lia can-edit` checks before any write whether a path is actually writable according to the active `settings.json` policy. It evaluates both deny rules and Write/Edit allow rules.

---

## Result Status

| Status | Meaning |
|--------|---------|
| `OK` | Path is covered by explicit `Write(...)` or `Edit(...)` |
| `CAUTION (bash_surface)` | No explicit Write/Edit allow, but `Bash(*)` reaches the path indirectly |
| `BLOCKED (deny)` | Explicitly blocked — do not modify |
| `BLOCKED (no_write_allow)` | No Write/Edit allow and no Bash surface for this path |
| `BLOCKED (policy check failed)` | Error evaluating settings.json — P-01 fail-closed |

---

## Usage

```bash
lia can-edit /config/automations.yaml
lia can-edit /config/secrets.yaml
lia can-edit packages/living_room.yaml   # relative paths are expanded
```

---

## Known BLOCKED Paths

| Path | Reason | Next step |
|------|--------|-----------|
| `/config/secrets.yaml` | Deny | Edit manually in File Editor |
| `/config/CLAUDE.md` | Deny | Only update via install.sh |
| `/config/.storage/**` | Deny | Via HA services, not directly |
| `/config/custom_components/**` | Deny | Updates via HACS or File Editor |
| `/config/home-assistant_v2.db` | Deny | Never modify directly |

---

## Customizing the Policy

```json
{
  "permissions": {
    "allow": [
      "Write(/config/my_directory/**)"
    ]
  }
}
```

`settings.local.json` is layered over `settings.json.default` and not overwritten on install.

---

*lily-agent · smarthomelily · GPL v3*
