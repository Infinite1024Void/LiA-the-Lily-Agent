#!/usr/bin/env python3
"""
lia-orphan-detect.py v2.2
Full-spectrum orphan detection for Home Assistant systems.

Phases:
  0. Structural filter — exclude HmIP virtual channels, Hue scenes, RSSI peers, update entities
  1. Entity Registry — unavailable + restored entities by domain
  2. Automation Leichen — not in automations.yaml
  3. Recorder-DB 3-class — never valid / stale / alive
  4. Device Orphans — devices without entities (hci0 filtered)
  5. Filesystem — __pycache__, Z2M logs, Bambu cache, pre-change backups
  6. Stale Helpers — defined in packages but never referenced anywhere (L-ER-56)

Output: /tmp/lia_cleanup_list.json (safe-to-delete entity_ids)
        /tmp/lia_cleanup_report.txt (human-readable report)
        /tmp/lia_stale_helpers.json (stale helper details)

Requirements: keine (nur stdlib). Fuer lia-registry-cleanup.py: pip install websocket-client --break-system-packages
Usage: python3 /config/.lily-agent/tools/cleanup/lia-orphan-detect.py
"""
from __future__ import annotations
import json, os, sys, sqlite3, re
from pathlib import Path
from datetime import datetime, timezone

TOKEN = os.environ.get("SUPERVISOR_TOKEN", "")
if not TOKEN:
    print("ERROR: SUPERVISOR_TOKEN nicht gesetzt")
    sys.exit(1)

REPORT: list[str] = []
CLEANUP: list[str] = []  # entity_ids safe to delete

def ha_get(path: str):
    import urllib.request
    req = urllib.request.Request(
        f"http://supervisor/core/api{path}",
        headers={"Authorization": f"Bearer {TOKEN}"}
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read())

def rp(line: str = ""):
    print(line)
    REPORT.append(line)

def section(title: str):
    rp(f"\n{'=' * 60}")
    rp(f"  {title}")
    rp(f"{'=' * 60}")

# ── Phase 0: Structural Filter ────────────────────────────────────────────────
#
# L-ER-33: HmIP virtual channels (RCV-50, A630, Glasdisplay) are structurally
#           unavailable — not orphans. 150+ RCV buttons, 32 A630 channels, 41 display channels.
# L-ER-35: Hue scenes with state=unknown are normal — scenes have no classic state.
# L-ER-36: HmIP *_rssi_peer sensors are unavailable without peer link — structural.
# L-ER-34: update.* entities (Zigbee FW, etc.) are often unavailable — not cleanup candidates.

# HmIP model patterns that create mass virtual channels
HMIP_VIRTUAL_PATTERNS = [
    "rcv",          # RCV-50 virtual receiver (50+ channels)
    "abstellkammer", # common name for RCV-50 placement
    "hmipw-drap",   # Access Point with virtual channels
    "hmip-hap",     # Access Point
]

def is_structural_unavailable(state: dict) -> str | None:
    """Return reason string if entity is structurally unavailable, else None."""
    eid = state["entity_id"]
    attrs = state.get("attributes") or {}
    domain = eid.split(".")[0]
    friendly = (attrs.get("friendly_name") or "").lower()
    device_class = attrs.get("device_class") or ""

    # L-ER-35: Hue scenes (state=unknown, not unavailable, but exclude from cleanup)
    if domain == "scene":
        return "scene_no_state"

    # L-ER-36: HmIP RSSI peer sensors without peer link
    if "_rssi_peer" in eid:
        return "hmip_rssi_peer"

    # L-ER-34: update.* entities — Zigbee FW, HACS, etc.
    if domain == "update":
        return "update_entity"

    # L-ER-33: HmIP virtual channels — high channel count devices
    # These create 30-150 button/event entities that are always unavailable
    if domain in ("event", "button", "number", "sensor"):
        eid_lower = eid.lower()
        for pattern in HMIP_VIRTUAL_PATTERNS:
            if pattern in eid_lower:
                return f"hmip_virtual_{pattern}"

        # HmIP channel patterns: entity_id contains channel numbers like _ch_017_
        # or high numbered channels like _032_ indicating multi-channel device
        ch_match = re.search(r'_ch?_?(\d{2,3})_', eid_lower)
        if ch_match:
            ch_num = int(ch_match.group(1))
            if ch_num > 16:
                return f"hmip_high_channel_{ch_num}"

        # HmIP event entities with "press" in name on multi-channel devices
        if domain == "event" and ("press" in eid_lower or "keypress" in eid_lower):
            # Check if this looks like a virtual channel entity (numbered suffix pattern)
            if re.search(r'_\d{4}$', eid):  # e.g. _0017
                return "hmip_virtual_event"

    # HmIP Fussbodenheizung numbers without thermostat partner
    if domain == "number" and ("verknuepfungspartner" in eid.lower() or "linking_partner" in eid.lower()):
        return "hmip_linking_partner"

    return None


# ── Phase 1: Entity Registry ─────────────────────────────────────────────────

def phase1(states: list[dict]) -> dict[str, list[str]]:
    section("Phase 1 — Unavailable Entities")

    # L-ER-09: restored=true = Leiche aus DB-Cache
    unavail_raw = [s for s in states if s["state"] == "unavailable"]

    # Phase 0: Filter structural unavailables
    structural = []
    unavail = []
    for s in unavail_raw:
        reason = is_structural_unavailable(s)
        if reason:
            structural.append((s["entity_id"], reason))
        else:
            unavail.append(s)

    # Also include state=unknown scenes in structural count
    unknown_scenes = [s for s in states if s["state"] == "unknown" and s["entity_id"].startswith("scene.")]
    structural.extend([(s["entity_id"], "scene_unknown") for s in unknown_scenes])

    restored = [s for s in unavail if (s.get("attributes") or {}).get("restored")]

    by_domain: dict[str, list[str]] = {}
    for s in unavail:
        d = s["entity_id"].split(".")[0]
        by_domain.setdefault(d, []).append(s["entity_id"])

    total = sum(len(v) for v in by_domain.values())

    # Structural breakdown
    struct_reasons: dict[str, int] = {}
    for _, reason in structural:
        struct_reasons[reason] = struct_reasons.get(reason, 0) + 1

    rp(f"\n  Unavailable gesamt (roh): {len(unavail_raw)}")
    rp(f"  Strukturell ausgeschlossen: {len(structural)}")
    if struct_reasons:
        for reason, count in sorted(struct_reasons.items(), key=lambda x: -x[1]):
            rp(f"    {reason:<35} {count}")
    rp(f"  Echte Orphan-Kandidaten: {total}")
    rp(f"  davon restored=true: {len(restored)} (Leichen aus DB-Cache)")
    rp(f"\n  Domain-Uebersicht (nach Filter):")
    for d, ents in sorted(by_domain.items(), key=lambda x: -len(x[1])):
        rp(f"    {d:<30} {len(ents)}")

    return by_domain

# ── Phase 2: Automation Leichen ──────────────────────────────────────────────

def phase2(by_domain: dict[str, list[str]]) -> list[str]:
    section("Phase 2 — Automation-Leichen")

    autos = by_domain.get("automation", [])
    if not autos:
        rp("\n  Keine unavailable Automations.")
        return []

    yaml_path = Path("/config/automations.yaml")
    yaml_content = yaml_path.read_text() if yaml_path.exists() else ""

    # Also search packages/*.yaml (LIA-011)
    pkg_dir = Path("/config/packages")
    pkg_content = ""
    if pkg_dir.is_dir():
        for pkg in pkg_dir.rglob("*.yaml"):
            try:
                pkg_content += pkg.read_text()
            except Exception:
                pass
    all_yaml = yaml_content + pkg_content

    leichen = []
    for eid in autos:
        short = eid.replace("automation.", "")
        if short not in all_yaml and eid not in all_yaml:
            leichen.append(eid)

    rp(f"\n  Unavailable Automations: {len(autos)}")
    rp(f"  Nicht in automations.yaml/packages: {len(leichen)} → sicher loeschbar")

    for eid in sorted(leichen)[:20]:
        rp(f"    DEL  {eid}")
    if len(leichen) > 20:
        rp(f"    ... und {len(leichen) - 20} weitere")

    CLEANUP.extend(leichen)
    return leichen

# ── Phase 3: Recorder-DB 3-Klassen ──────────────────────────────────────────

def phase3(by_domain: dict[str, list[str]], auto_leichen: list[str]) -> dict:
    section("Phase 3 — Recorder-DB Drei-Klassen-Check")

    # L-ER-03: last_changed ist wertlos, nur Recorder-DB zaehlt
    check = []
    for d, ents in by_domain.items():
        if d == "automation":
            continue
        check.extend(ents)

    if not check:
        rp("\n  Keine Nicht-Automation-Entities zu pruefen.")
        return {}

    db_path = Path("/config/home-assistant_v2.db")
    if not db_path.exists():
        rp("\n  WARNING: Recorder-DB nicht gefunden")
        return {}

    rp(f"\n  Pruefe {len(check)} Entities gegen Recorder-DB...")

    now = datetime.now(timezone.utc)
    never = []
    stale = []  # >7d
    alive = []  # <7d

    try:
        conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
        try:
            cur = conn.cursor()

            for eid in check:
                cur.execute("""
                    SELECT s.state, s.last_updated_ts
                    FROM states s
                    JOIN states_meta sm ON s.metadata_id = sm.metadata_id
                    WHERE sm.entity_id = ?
                      AND s.state NOT IN ('unavailable', 'unknown')
                    ORDER BY s.last_updated_ts DESC
                    LIMIT 1
                """, (eid,))
                row = cur.fetchone()

                if not row:
                    never.append(eid)
                else:
                    last_ts = datetime.fromtimestamp(row[1], tz=timezone.utc)
                    days = (now - last_ts).days
                    entry = {"entity_id": eid, "days": days, "last_state": row[0]}
                    if days < 7:
                        alive.append(entry)
                    else:
                        stale.append(entry)
        finally:
            conn.close()
    except Exception as e:
        rp(f"\n  ERROR: DB-Abfrage: {e}")
        return {}

    rp(f"\n  NIE gueltig (sicher loeschbar):  {len(never)}")
    rp(f"  Stale >7d (Grauzone):            {len(stale)}")
    rp(f"  Kuerzlich aktiv <7d (behalten):   {len(alive)}")

    if never:
        rp(f"\n  NIE gueltig (Top 15):")
        for eid in sorted(never)[:15]:
            rp(f"    DEL  {eid}")
        if len(never) > 15:
            rp(f"    ... und {len(never) - 15} weitere")

    if stale:
        rp(f"\n  Grauzone (manuell pruefen):")
        for item in sorted(stale, key=lambda x: -x["days"]):
            rp(f"    ???  {item['entity_id']} ({item['days']}d, last: {item['last_state']})")

    if alive:
        rp(f"\n  Kuerzlich aktiv (nicht anfassen):")
        for item in sorted(alive, key=lambda x: x["days"]):
            rp(f"    OK   {item['entity_id']} ({item['days']}d)")

    CLEANUP.extend(never)
    return {"never": never, "stale": stale, "alive": alive}

# ── Phase 4: Device Orphans ──────────────────────────────────────────────────

def phase4() -> list[dict]:
    section("Phase 4 — Verwaiste Devices")

    ent_path = Path("/config/.storage/core.entity_registry")
    dev_path = Path("/config/.storage/core.device_registry")

    if not ent_path.exists() or not dev_path.exists():
        rp("\n  WARNING: Registry-Dateien fehlen")
        return []

    with open(ent_path) as f:
        ed = json.load(f)
    with open(dev_path) as f:
        dd = json.load(f)

    entities = (ed.get("data") or {}).get("entities") or []
    devices = (dd.get("data") or {}).get("devices") or []

    has_entities = {e.get("device_id") for e in entities if e.get("device_id")}

    orphans = []
    for dev in devices:
        did = dev.get("id") or ""
        name = dev.get("name_by_user") or dev.get("name") or "?"
        model = (dev.get("model") or "").lower()
        mfr = (dev.get("manufacturer") or "").lower()

        # L-ER-22: hci0 / Bluetooth Radio filtern
        if "hci" in model or "bluetooth" in mfr:
            continue

        if did not in has_entities:
            orphans.append({
                "device_id": did,
                "name": name,
                "model": dev.get("model") or "",
                "manufacturer": dev.get("manufacturer") or "",
            })

    rp(f"\n  Devices gesamt: {len(devices)}")
    rp(f"  Mit Entities: {len(has_entities)}")
    rp(f"  Verwaist: {len(orphans)} (BT/hci0 gefiltert)")

    # L-ER-20: manche nur ueber UI loeschbar
    rp(f"\n  HINWEIS: Fritz/ZHA/ESPHome-Devices nur ueber HA-UI loeschbar!")
    for dev in orphans[:20]:
        rp(f"    DEV  {dev['name']} ({dev['manufacturer']} {dev['model']})")
    if len(orphans) > 20:
        rp(f"    ... und {len(orphans) - 20} weitere")

    return orphans

# ── Phase 5: Filesystem ──────────────────────────────────────────────────────

def phase5() -> list[dict]:
    section("Phase 5 — Dateisystem")

    findings = []

    # __pycache__ (L-ER-12)
    pc_size = 0
    pc_count = 0
    for root, dirs, files in os.walk("/config/custom_components"):
        if "__pycache__" in root:
            for f in files:
                try:
                    pc_size += os.path.getsize(os.path.join(root, f))
                    pc_count += 1
                except OSError:
                    pass
    if pc_count:
        findings.append(("__pycache__", pc_count, round(pc_size/1048576, 1), True))

    # Z2M Logs (L-ER-14)
    z2m = Path("/config/zigbee2mqtt/log")
    if z2m.exists():
        dirs = sorted(z2m.iterdir())
        old = dirs[:-1] if len(dirs) > 1 else []
        if old:
            findings.append(("z2m_old_logs", len(old), 0, True))

    # Bambu Cache (L-ER-13/25)
    bambu = Path("/config/www/media/ha-bambulab")
    if bambu.exists():
        sz = sum(f.stat().st_size for f in bambu.rglob("*") if f.is_file())
        if sz > 10485760:
            findings.append(("bambu_cache", 0, round(sz/1048576, 1), True))

    # Pre-change Backups
    pc_dir = Path("/config/.lily-agent/pre-change")
    if pc_dir.exists():
        files = list(pc_dir.iterdir())
        sz = sum(f.stat().st_size for f in files if f.is_file())
        if files:
            findings.append(("pre_change", len(files), round(sz/1048576, 1), True))

    # Deploy Artifacts (L-ER-26)
    artifacts = list(Path("/config").glob("lily-agent-v*"))
    artifacts += [p for p in Path("/config").iterdir() if p.is_dir() and p.name.startswith("lily-agent-v")]
    if artifacts:
        findings.append(("deploy_artifacts", len(set(artifacts)), 0, True))

    # Backup YAMLs (L-ER-27), exclude coordinator_backup (L-ER-24)
    baks = [f for f in list(Path("/config").glob("*.bak*")) + list(Path("/config").glob("*.backup"))
            if "coordinator_backup" not in f.name]
    if baks:
        findings.append(("yaml_backups", len(baks), 0, True))

    # Recorder DB (L-ER-15: nur Info)
    db = Path("/config/home-assistant_v2.db")
    if db.exists():
        findings.append(("recorder_db", 0, round(db.stat().st_size/1073741824, 1), False))

    total_mb = 0
    for name, count, size, safe in findings:
        unit = "GB" if name == "recorder_db" else "MB"
        sz_str = f" ({size} {unit})" if size else ""
        cnt_str = f" [{count} Dateien]" if count else ""
        tag = "SAFE" if safe else "INFO"
        rp(f"\n  [{tag}] {name}{sz_str}{cnt_str}")
        if safe and unit == "MB":
            total_mb += size

    rp(f"\n  Gesamt sicher loeschbar: ~{round(total_mb)} MB")
    return findings

# ── Phase 6: Stale Helpers (L-ER-56) ─────────────────────────────────────────

HELPER_DOMAINS = {"input_boolean", "input_number", "input_select", "input_text",
                  "input_datetime", "timer", "counter"}

def phase6() -> list[dict]:
    section("Phase 6 — Stale Helpers (definiert aber nirgends referenziert)")

    config_dir = Path("/config")
    packages_dir = config_dir / "packages"

    if not packages_dir.exists():
        rp("\n  Kein packages/ Verzeichnis — ueberspringe")
        return []

    # 1. Collect all helper definitions from packages
    helpers: list[dict] = []  # {entity_id, domain, key, defined_in}

    for yaml_file in packages_dir.rglob("*.yaml"):
        try:
            content = yaml_file.read_text()
        except Exception:
            continue

        # Simple YAML parsing: top-level keys that match helper domains
        # e.g. "input_boolean:\n  my_toggle:\n    name: ..."
        current_domain = None
        for line in content.split("\n"):
            stripped = line.strip()
            if not stripped or stripped.startswith("#"):
                continue

            # Top-level key (no indentation)
            if not line.startswith(" ") and not line.startswith("\t") and ":" in stripped:
                key = stripped.split(":")[0].strip()
                if key in HELPER_DOMAINS:
                    current_domain = key
                else:
                    current_domain = None
                continue

            # Second-level key (2-space indent = helper name)
            if current_domain and (line.startswith("  ") and not line.startswith("    ")):
                helper_key = stripped.split(":")[0].strip()
                if helper_key and not helper_key.startswith("#"):
                    entity_id = f"{current_domain}.{helper_key}"
                    helpers.append({
                        "entity_id": entity_id,
                        "domain": current_domain,
                        "key": helper_key,
                        "defined_in": str(yaml_file.relative_to(config_dir)),
                    })

    if not helpers:
        rp("\n  Keine Helper-Definitionen in packages/ gefunden.")
        return []

    rp(f"\n  {len(helpers)} Helper in packages/ definiert")

    # 2. Collect ALL yaml content to search against (excluding the definition itself)
    search_files: list[tuple[str, str]] = []  # (relative_path, content)

    # automations.yaml
    auto_path = config_dir / "automations.yaml"
    if auto_path.exists():
        search_files.append(("automations.yaml", auto_path.read_text()))

    # scripts.yaml
    script_path = config_dir / "scripts.yaml"
    if script_path.exists():
        search_files.append(("scripts.yaml", script_path.read_text()))

    # configuration.yaml (templates, customize, etc.)
    conf_path = config_dir / "configuration.yaml"
    if conf_path.exists():
        search_files.append(("configuration.yaml", conf_path.read_text()))

    # All packages (for cross-references)
    for yaml_file in packages_dir.rglob("*.yaml"):
        try:
            rel = str(yaml_file.relative_to(config_dir))
            search_files.append((rel, yaml_file.read_text()))
        except Exception:
            pass

    # Dashboards in .storage
    storage_dir = config_dir / ".storage"
    if storage_dir.exists():
        for dash_file in storage_dir.glob("lovelace*"):
            try:
                search_files.append((str(dash_file.name), dash_file.read_text()))
            except Exception:
                pass

    # 3. For each helper, check if referenced outside its own definition
    stale: list[dict] = []
    referenced: list[dict] = []

    for helper in helpers:
        eid = helper["entity_id"]
        key = helper["key"]
        defined_in = helper["defined_in"]

        found_in: list[str] = []
        for file_path, content in search_files:
            # Skip the file where the helper is defined (self-reference)
            # But only skip the definition block, not cross-references in same file
            # Simple approach: check if entity_id or key appears in this file
            if eid in content or key in content:
                # If this IS the definition file, check if it appears more than
                # just in the definition (i.e. also in an automation/template in same package)
                if file_path == defined_in:
                    # Count occurrences — definition is at least 1, reference would be 2+
                    count = content.count(key)
                    if count > 1:
                        found_in.append(f"{file_path} (x{count})")
                else:
                    found_in.append(file_path)

        if found_in:
            helper["referenced_in"] = found_in
            referenced.append(helper)
        else:
            stale.append(helper)

    rp(f"  Referenziert (OK): {len(referenced)}")
    rp(f"  Stale (nirgends referenziert): {len(stale)}")

    if stale:
        rp(f"\n  Stale Helpers:")
        for h in sorted(stale, key=lambda x: x["entity_id"]):
            rp(f"    STALE  {h['entity_id']}")
            rp(f"           definiert in: {h['defined_in']}")

        # Write detailed stale helpers list
        with open("/tmp/lia_stale_helpers.json", "w") as f:
            json.dump(stale, f, indent=2)
        rp(f"\n  Details: /tmp/lia_stale_helpers.json")
        rp(f"\n  HINWEIS: Vor dem Loeschen pruefen ob Helper in Jinja2-Templates")
        rp(f"  oder Dashboard-YAML (custom cards) verwendet wird — diese Suche")
        rp(f"  erkennt nicht alle dynamischen Referenzen.")

    return stale

# ── Main ─────────────────────────────────────────────────────────────────────

def main():
    rp("=" * 60)
    rp("  LIA Orphan Detector v2.2")
    rp(f"  {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S')} UTC")
    rp("=" * 60)

    rp("\n  Lade HA States...")
    states = ha_get("/states")
    rp(f"  {len(states)} Entities geladen")

    by_domain = phase1(states)
    auto_leichen = phase2(by_domain)
    rec = phase3(by_domain, auto_leichen)
    dev_orphans = phase4()
    fs = phase5()
    stale_helpers = phase6()

    # Summary
    section("ZUSAMMENFASSUNG")
    n_auto = len(auto_leichen)
    n_never = len(rec.get("never", []))
    n_safe = n_auto + n_never
    n_stale = len(rec.get("stale", []))
    n_alive = len(rec.get("alive", []))
    n_dev = len(dev_orphans)
    n_helpers = len(stale_helpers)

    rp(f"\n  Sicher loeschbar (Entities):   {n_safe}")
    rp(f"    Automation-Leichen:          {n_auto}")
    rp(f"    Nie-gueltig (Recorder):      {n_never}")
    rp(f"  Grauzone (manuell pruefen):    {n_stale}")
    rp(f"  Kuerzlich aktiv (behalten):    {n_alive}")
    rp(f"  Verwaiste Devices:             {n_dev}")
    rp(f"  Stale Helpers:                 {n_helpers}")

    if n_safe > 0:
        rp(f"\n  → python3 /tmp/lia-registry-cleanup.py  ({n_safe} Entities)")
    if n_dev > 0:
        rp(f"  → Devices: HA-UI loeschen ({n_dev} Stueck)")
    if n_helpers > 0:
        rp(f"  → Stale Helpers: Package-Definition + Entity loeschen ({n_helpers} Stueck)")

    # Write outputs
    with open("/tmp/lia_cleanup_list.json", "w") as f:
        json.dump(sorted(set(CLEANUP)), f, indent=2)
    rp(f"\n  /tmp/lia_cleanup_list.json ({len(set(CLEANUP))} Entities)")

    with open("/tmp/lia_cleanup_report.txt", "w") as f:
        f.write("\n".join(REPORT))
    rp(f"  /tmp/lia_cleanup_report.txt")

    rp(f"\n{'=' * 60}")

if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.exit(130)
    except SystemExit:
        raise
    except Exception as _e:
        print(f"\u274c Interner Fehler: {_e}", file=sys.stderr)
        print(f"   Bitte melden: gitlab.com/smarthomelily/lily-agent/-/issues", file=sys.stderr)
        sys.exit(1)
