# lia dashboard — Dashboard Checking

> **Note:** You don't type these commands yourself. Just tell Claude what you need — Claude uses these tools automatically in the background. This page documents the technical reference.


`lia dashboard check` checks all dashboards for dead entities, missing resources and structural issues.

---

## Basic Check

```
lia dashboard check             Dead/unavailable entities + duplicates
lia dashboard check --json      JSON for Claude
```

## Deep Check (D1-D5)

```
lia dashboard check --deep              Full structural analysis
lia dashboard check --deep --json       JSON for Claude
lia dashboard check --deep --dashboard <n>   Single dashboard only
lia dashboard check --deep --file <path>     Single file only
```

### What Deep Check Covers

**D1** Structure inventory | **D2** Recursive reference extraction | **D3** Live validation against HA | **D4** Resource/Custom Card check | **D5** Plausibility (empty views, dead conditionals, duplicate cards)

### Rule Catalog

17 rules from D-REF-01 (entity missing, CRITICAL) through D-IO-02 (unparseable, CRITICAL).

### Exit Codes

0=clean, 1=critical/high, 2=parse error, 3=API unavailable

---

*lily-agent · smarthomelily · GPL v3*
