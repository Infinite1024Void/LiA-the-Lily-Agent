# lia update-check — Update Risk Assessment

> **Note:** You don't type these commands yourself. Just tell Claude what you need — Claude uses these tools automatically in the background. This page documents the technical reference.

`lia update-check` aggregates syntax deprecations, HACS risks and known breaking-change patterns under a single entry point. Fully read-only.

---

## Usage

```
lia update-check              Full check (syntax + HACS + patterns)
```

For JSON output and patches use the individual tools:
```
lia syntax-upgrade scan --json       JSON output
lia syntax-upgrade scan --patches    Concrete patch blocks
```

---

## What is Checked

### 1. YAML Syntax Deprecations

| Deprecated | Correct |
|-----------|---------|
| `platform: state` | `trigger: state` |
| `service: light.turn_on` | `action: light.turn_on` |
| `data_template:` | `data:` |

### 2. HACS Integration Risks

No `config_flow`, no HACS manifest, known breaking-change history.

### 3. Deprecation Patterns

5 grep-based patterns for common HA breaking changes.

---

## Workflow Before HA Update

```bash
lia update-check                       # 1. Check risks
lia syntax-upgrade scan --patches      # 2. Show fixes
lia syntax-upgrade scan --fix          # 3. Auto-patch
lia validate /config/automations.yaml  # 4. Validate
```

---

*lily-agent · smarthomelily · GPL v3*
