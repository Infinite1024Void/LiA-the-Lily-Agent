#!/usr/bin/env python3
"""lia health --diff — Compare system-snapshot.json against live state.

Phase 1 features:
- Domain-summary for >20 entity changes (compact output)
- Custom-components version diff
- Unavailable headline count
- Snapshot age warning (>24h)
- Release notes link on core version change
- Duplicate entity detection (_2/_3 with base entity check)
"""
import json, os, sys, urllib.request
from datetime import datetime

SNAPSHOT_PATH = os.environ.get("LIA_SNAPSHOT", "/config/.lily-agent/system-snapshot.json")
API_BASE = "http://supervisor"
TOKEN = os.environ.get("SUPERVISOR_TOKEN", "")
COMPACT_THRESHOLD = 20  # domain-summary instead of per-entity listing

def api(path, timeout=10):
    try:
        req = urllib.request.Request(
            f"{API_BASE}/{path}",
            headers={"Authorization": f"Bearer {TOKEN}"}
        )
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode())
    except Exception:
        return {}

def load_snapshot():
    try:
        with open(SNAPSHOT_PATH) as f:
            return json.load(f)
    except Exception as e:
        print(f"ERROR: Cannot read snapshot: {e}", file=sys.stderr)
        sys.exit(1)

def section(title):
    print(f"\n{'=' * 60}")
    print(f"  {title}")
    print(f"{'=' * 60}")

A = "  + "
R = "  - "
C = "  ~ "

def _by_domain(entity_ids):
    """Group entity_ids by domain, return sorted dict."""
    by_dom = {}
    for eid in entity_ids:
        d = eid.split(".")[0] if "." in eid else "?"
        by_dom.setdefault(d, []).append(eid)
    return dict(sorted(by_dom.items()))

# ── Diff: Versions ──────────────────────────────────────────────────────────

def diff_versions(snap):
    section("VERSIONEN")
    snap_sys = snap.get("system", {})
    if not snap_sys:
        print("  (snapshot has no 'system' key — skipped)")
        return 0, False

    changes = 0
    core_changed = False
    version_map = {
        "ha_core":    ("core/info",       lambda d: d.get("data", {}).get("version", "?")),
        "haos":       ("os/info",         lambda d: d.get("data", {}).get("version", "?")),
        "supervisor": ("supervisor/info",  lambda d: d.get("data", {}).get("version", d.get("data", {}).get("supervisor", "?"))),
    }
    for key, (endpoint, extract) in version_map.items():
        old = snap_sys.get(key)
        if old is None or old == "\u2014":
            continue
        new = extract(api(endpoint))
        if old != new:
            print(f"{C}{key}: {old} -> {new}")
            changes += 1
            if key == "ha_core":
                core_changed = True

    if changes == 0:
        print("  (keine Aenderungen)")
    return changes, core_changed

# ── Diff: Add-ons ───────────────────────────────────────────────────────────

def diff_addons(snap):
    section("ADD-ONS")
    snap_addons = snap.get("addons")
    if snap_addons is None:
        print("  (snapshot has no 'addons' key — skipped)")
        return 0

    old_map = {}
    for a in snap_addons:
        slug = a.get("slug", a.get("name", ""))
        old_map[slug] = {"name": a.get("name", slug), "version": a.get("version", "?"), "state": a.get("state", "?")}

    live_data = api("addons")
    new_map = {}
    for a in live_data.get("data", {}).get("addons", []):
        if not a.get("installed"):
            continue
        slug = a.get("slug", a.get("name", ""))
        new_map[slug] = {"name": a.get("name", slug), "version": a.get("version", "?"), "state": a.get("state", "?")}

    changes = 0
    for slug in sorted(set(list(old_map) + list(new_map))):
        old = old_map.get(slug)
        new = new_map.get(slug)
        name = (new or old or {}).get("name", slug)
        if old and not new:
            print(f"{R}{name} (v{old['version']})")
            changes += 1
        elif new and not old:
            print(f"{A}{name} v{new['version']} [{new['state']}]")
            changes += 1
        else:
            diffs = []
            if old["version"] != new["version"]:
                diffs.append(f"v{old['version']} -> v{new['version']}")
            if old["state"] != new["state"]:
                diffs.append(f"{old['state']} -> {new['state']}")
            if diffs:
                print(f"{C}{name}: {', '.join(diffs)}")
                changes += 1

    if changes == 0:
        print("  (keine Aenderungen)")
    return changes

# ── Diff: Custom Components ─────────────────────────────────────────────────

def diff_custom_components(snap):
    section("CUSTOM COMPONENTS")
    snap_cc = snap.get("custom_components")
    if snap_cc is None:
        print("  (snapshot has no 'custom_components' key — skipped)")
        return 0

    old_map = {c["name"]: c.get("version", "?") for c in snap_cc}

    new_map = {}
    cc_dir = "/config/custom_components"
    if os.path.isdir(cc_dir):
        for name in sorted(os.listdir(cc_dir)):
            mf = os.path.join(cc_dir, name, "manifest.json")
            ver = "?"
            try:
                ver = json.load(open(mf)).get("version", "?")
            except Exception:
                pass
            new_map[name] = ver

    changes = 0
    for name in sorted(set(list(old_map) + list(new_map))):
        old_v = old_map.get(name)
        new_v = new_map.get(name)
        if old_v and not new_v:
            print(f"{R}{name} (v{old_v})")
            changes += 1
        elif new_v and not old_v:
            print(f"{A}{name} v{new_v}")
            changes += 1
        elif old_v != new_v:
            print(f"{C}{name}: v{old_v} -> v{new_v}")
            changes += 1

    if changes == 0:
        print("  (keine Aenderungen)")
    return changes

# ── Diff: Entities ──────────────────────────────────────────────────────────

def diff_entities(snap):
    section("ENTITIES")
    snap_entities = snap.get("entities")
    if snap_entities is None:
        print("  (snapshot has no 'entities' key — skipped)")
        return 0, 0

    old_ids = set()
    old_states = {}
    for e in snap_entities:
        eid = e.get("entity_id", "")
        if eid:
            old_ids.add(eid)
            old_states[eid] = e.get("state", "?")

    live_data = api("core/api/states", timeout=15)
    live_list = live_data if isinstance(live_data, list) else []
    new_ids = set()
    new_states = {}
    for e in live_list:
        eid = e.get("entity_id", "")
        if eid:
            new_ids.add(eid)
            new_states[eid] = e.get("state", "?")

    added = sorted(new_ids - old_ids)
    removed = sorted(old_ids - new_ids)
    changes = 0

    # Compact vs. detailed output
    compact = (len(added) + len(removed)) > COMPACT_THRESHOLD

    if removed:
        if compact:
            by_dom = _by_domain(removed)
            parts = [f"-{len(v)} {d}" for d, v in by_dom.items()]
            print(f"\n  Entfernt ({len(removed)}): {', '.join(parts)}")
        else:
            print(f"\n  Entfernt ({len(removed)}):")
            for eid in removed:
                print(f"{R}{eid}")
        changes += len(removed)

    if added:
        if compact:
            by_dom = _by_domain(added)
            parts = [f"+{len(v)} {d}" for d, v in by_dom.items()]
            print(f"\n  Neu ({len(added)}): {', '.join(parts)}")
        else:
            print(f"\n  Neu ({len(added)}):")
            for eid in added:
                print(f"{A}{eid} = {new_states.get(eid, '?')}")
        changes += len(added)

    # Duplicate detection: new entities ending in _2/_3 where base also exists
    dupes = []
    for eid in added:
        for suffix in ("_2", "_3", "_4"):
            if eid.endswith(suffix):
                base = eid[:-len(suffix)]
                if base in new_ids:
                    dupes.append((eid, base))
                break
    if dupes:
        print(f"\n  ⚠️  Moegliche Duplikate ({len(dupes)}):")
        for dup, base in dupes:
            print(f"  ~ {dup} ← Basis: {base}")

    # Unavailable transitions
    became_unavail = []
    recovered = []
    for eid in sorted(old_ids & new_ids):
        os_ = old_states.get(eid, "")
        ns_ = new_states.get(eid, "")
        if os_ != "unavailable" and ns_ == "unavailable":
            became_unavail.append(eid)
        elif os_ == "unavailable" and ns_ != "unavailable":
            recovered.append(eid)

    if became_unavail:
        if len(became_unavail) > COMPACT_THRESHOLD:
            by_dom = _by_domain(became_unavail)
            parts = [f"{len(v)} {d}" for d, v in by_dom.items()]
            print(f"\n  Unavailable ({len(became_unavail)}): {', '.join(parts)}")
        else:
            print(f"\n  Unavailable ({len(became_unavail)}):")
            for eid in became_unavail:
                print(f"{C}{eid}: {old_states[eid]} -> unavailable")
        changes += len(became_unavail)

    if recovered:
        if len(recovered) > COMPACT_THRESHOLD:
            by_dom = _by_domain(recovered)
            parts = [f"{len(v)} {d}" for d, v in by_dom.items()]
            print(f"\n  Recovered ({len(recovered)}): {', '.join(parts)}")
        else:
            print(f"\n  Recovered ({len(recovered)}):")
            for eid in recovered:
                print(f"{C}{eid}: unavailable -> {new_states[eid]}")
        changes += len(recovered)

    print(f"\n  Summary: {len(old_ids)} baseline -> {len(new_ids)} live"
          f" (+{len(added)} -{len(removed)}"
          f" /{len(became_unavail)} unavail"
          f" /{len(recovered)} recovered)")

    if changes == 0:
        print("  (keine Aenderungen)")
    return changes, len(became_unavail)

# ── Diff: Automations ───────────────────────────────────────────────────────

def diff_automations(snap):
    section("AUTOMATIONS")
    snap_autos = snap.get("automations")
    if snap_autos is None:
        print("  (snapshot has no 'automations' key — skipped)")
        return 0

    old_map = {}
    for a in snap_autos:
        aid = a.get("id", a.get("entity_id", ""))
        old_map[aid] = {"name": a.get("friendly_name", a.get("alias", aid)), "state": a.get("state", "?")}

    live_data = api("core/api/states", timeout=15)
    live_list = live_data if isinstance(live_data, list) else []
    new_map = {}
    for e in live_list:
        eid = e.get("entity_id", "")
        if eid.startswith("automation."):
            attrs = e.get("attributes", {})
            aid = attrs.get("id", eid)
            new_map[aid] = {"name": attrs.get("friendly_name", aid), "state": e.get("state", "?")}

    changes = 0
    for aid in sorted(set(list(old_map) + list(new_map))):
        old = old_map.get(aid)
        new = new_map.get(aid)
        name = (new or old or {}).get("name", aid)
        if old and not new:
            print(f"{R}{name}")
            changes += 1
        elif new and not old:
            print(f"{A}{name} [{new['state']}]")
            changes += 1
        else:
            if old["state"] != new["state"]:
                print(f"{C}{name}: {old['state']} -> {new['state']}")
                changes += 1

    if changes == 0:
        print("  (keine Aenderungen)")
    return changes

# ── Diff: Integrations ──────────────────────────────────────────────────────

def diff_integrations(snap):
    section("INTEGRATIONS")
    snap_integ = snap.get("integrations")
    if snap_integ is None:
        print("  (snapshot has no 'integrations' key — skipped)")
        return 0

    old_set = {}
    for i in snap_integ:
        key = f"{i.get('domain','')}:{i.get('entry_id','')}"
        old_set[key] = i.get("title", i.get("domain", ""))

    live_data = api("core/api/config/config_entries")
    live_list = live_data if isinstance(live_data, list) else []
    new_set = {}
    for i in live_list:
        key = f"{i.get('domain','')}:{i.get('entry_id','')}"
        new_set[key] = i.get("title", i.get("domain", ""))

    changes = 0
    for key in sorted(set(old_set) - set(new_set)):
        print(f"{R}{old_set[key]}")
        changes += 1
    for key in sorted(set(new_set) - set(old_set)):
        print(f"{A}{new_set[key]}")
        changes += 1

    if changes == 0:
        print("  (keine Aenderungen)")
    return changes

# ── Main ─────────────────────────────────────────────────────────────────────

def main():
    if not TOKEN:
        print("ERROR: SUPERVISOR_TOKEN not set", file=sys.stderr)
        sys.exit(1)

    snap = load_snapshot()
    ts = snap.get("timestamp", "?")

    # Phase 1: Snapshot age warning
    snap_age_hours = -1
    try:
        snap_dt = datetime.strptime(ts, "%Y-%m-%dT%H:%M:%S")
        snap_age_hours = (datetime.now(datetime.timezone.utc).replace(tzinfo=None) - snap_dt).total_seconds() / 3600
    except Exception:
        pass

    print("=" * 60)
    print(f"  lia health --diff")
    print(f"  Baseline: {SNAPSHOT_PATH}")
    print(f"  Snapshot:  {ts}")
    if snap_age_hours > 24:
        days = int(snap_age_hours // 24)
        print(f"  ⚠️  Snapshot ist {days} Tag(e) alt — lia context fuer frischen Snapshot")
    print(f"  Live:      now")
    print("=" * 60)

    total = 0
    ver_changes, core_changed = diff_versions(snap)
    total += ver_changes
    total += diff_addons(snap)
    total += diff_custom_components(snap)
    ent_changes, unavail_count = diff_entities(snap)
    total += ent_changes
    total += diff_automations(snap)
    total += diff_integrations(snap)

    # Phase 1: Headline summary
    print(f"\n{'=' * 60}")
    if total == 0:
        print("  Keine Aenderungen seit Baseline-Snapshot.")
    else:
        print(f"  {total} Aenderung(en) seit Baseline-Snapshot.")
        if unavail_count > 0:
            print(f"  ⚠️  {unavail_count} Entities sind unavailable geworden")

    # Phase 1: Release notes link on core version change
    if core_changed:
        print(f"\n  → Release Notes: https://www.home-assistant.io/blog/")

    print("=" * 60)

if __name__ == "__main__":
    main()
