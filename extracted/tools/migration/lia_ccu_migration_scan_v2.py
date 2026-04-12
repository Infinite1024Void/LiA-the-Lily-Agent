#!/usr/bin/env python3
"""
lia_ccu_migration_scan.py v2.0
CCU → HA Migration Scanner — Phase 0: Discovery KOMPLETT.

Neu in v2.0:
  - Serial-basiertes Entity-Matching (CCU Serial → HA Entity)
  - Match-Rate Berechnung + Stop bei < 90%
  - HA-Inventar (Automations, Helpers, utility_meter)
  - Shared Klassifizierung (lia_ccu_classify)
  - Partial-Report bei Teilfehlern (XML-RPC down → trotzdem Report)
  - Summary-Block oben mit Empfehlung
  - Neue Kategorien: ALREADY_IN_HA, STAYS_CCU, OBSOLET

Usage: python3 lia_ccu_migration_scan.py
Requires: SUPERVISOR_TOKEN in environment
"""
from __future__ import annotations

import json
import os
import re
import sys
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

# ── Imports: Shared Modules ──────────────────────────────────────────────────
# Im HAOS-Container liegen diese neben dem Scanner.
# Für Entwicklung: work/ Verzeichnis.
_script_dir = Path(__file__).parent
sys.path.insert(0, str(_script_dir))

try:
    from lia_ccu_classify import classify_program, classify_sysvar, _extract_serials_from_program
    from lia_ccu_entity_match import EntityMatcher
    from lia_ccu_plan import MigrationPlan
except ImportError:
    for p in [_script_dir, _script_dir / "migration", Path("/config/.lily-agent/tools/migration")]:
        if str(p) not in sys.path:
            sys.path.insert(0, str(p))
    from lia_ccu_classify import classify_program, classify_sysvar, _extract_serials_from_program
    from lia_ccu_entity_match import EntityMatcher
    from lia_ccu_plan import MigrationPlan

# ── Config ────────────────────────────────────────────────────────────────────
SUPERVISOR_TOKEN = os.environ.get("SUPERVISOR_TOKEN", "")
HA_API = "http://supervisor/core/api"
OUTPUT_DIR = Path("/config/logs")
TIMESTAMP = datetime.now(timezone.utc).strftime("%Y-%m-%d_%H-%M")
OUTPUT_FILE = OUTPUT_DIR / f"lia-migration-{TIMESTAMP}.md"
# Timeout für CCU JSON-RPC — bei großen Installationen (500+ Programme) hochsetzen
CCU_RPC_TIMEOUT = int(os.environ.get("LIA_CCU_TIMEOUT", "120"))

# ── HA API ────────────────────────────────────────────────────────────────────

def ha_get(path: str) -> dict | list:
    req = urllib.request.Request(
        f"{HA_API}{path}",
        headers={"Authorization": f"Bearer {SUPERVISOR_TOKEN}"}
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read())


def ha_post(path: str, data: dict) -> dict | list:
    payload = json.dumps(data).encode()
    req = urllib.request.Request(
        f"{HA_API}{path}",
        headers={
            "Authorization": f"Bearer {SUPERVISOR_TOKEN}",
            "Content-Type": "application/json",
        },
        data=payload,
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read())


# ── CCU JSON-RPC ──────────────────────────────────────────────────────────────

def ccu_rpc(host: str, method: str, params: dict, session_id: str | None = None,
            timeout: int = 30) -> dict:
    if session_id:
        params["_session_id_"] = session_id
    payload = json.dumps({"method": method, "params": params}).encode()
    req = urllib.request.Request(
        f"http://{host}/api/homematic.cgi",
        headers={"Content-Type": "application/json"},
        data=payload,
    )
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read())


def ccu_login(host: str, username: str, password: str) -> str | None:
    result = ccu_rpc(host, "Session.login", {"username": username, "password": password})
    return result.get("result")


def ccu_logout(host: str, session_id: str) -> None:
    try:
        ccu_rpc(host, "Session.logout", {"_session_id_": session_id}, timeout=5)
    except Exception:
        pass


# ── CCU XML-RPC ───────────────────────────────────────────────────────────────

def _redact_url(text: str) -> str:
    import re
    return re.sub(r'http://[^:]+:[^@]+@', 'http://***:***@', str(text))


def xmlrpc_call(host: str, port: int, method: str, *args,
                username: str = "", password: str = "",
                timeout: int = 30) -> list | dict:
    import xmlrpc.client
    import http.client
    import base64

    class AuthTransport(xmlrpc.client.Transport):
        """XML-RPC Transport mit Basic-Auth Header statt Credentials in URL."""
        def __init__(self, auth_header: str | None = None, timeout: int = 30):
            super().__init__()
            self._auth_header = auth_header
            self._timeout = timeout

        def make_connection(self, host):
            conn = super().make_connection(host)
            conn.timeout = self._timeout
            return conn

        def send_headers(self, connection, headers):
            super().send_headers(connection, headers)
            if self._auth_header:
                connection.putheader("Authorization", self._auth_header)

    url = f"http://{host}:{port}/"
    auth_header = None
    if username and password:
        creds = base64.b64encode(f"{username}:{password}".encode()).decode()
        auth_header = f"Basic {creds}"

    # Versuch mit Auth, dann ohne
    attempts = [auth_header, None] if auth_header else [None]
    last_err = None
    for auth in attempts:
        try:
            transport = AuthTransport(auth_header=auth, timeout=timeout)
            proxy = xmlrpc.client.ServerProxy(url, transport=transport)
            return getattr(proxy, method)(*args)
        except Exception as e:
            last_err = e
    return {"error": str(last_err)}


# ── Integration Config ────────────────────────────────────────────────────────

def get_hmip_config() -> list[dict]:
    storage = Path("/config/.storage/core.config_entries")
    if not storage.exists():
        print("  FEHLER: core.config_entries nicht gefunden")
        sys.exit(1)
    try:
        with open(storage) as f:
            data = json.load(f)
    except (OSError, json.JSONDecodeError) as err:
        print(f"  FEHLER: config_entries nicht lesbar: {err}")
        sys.exit(1)
    entries = []
    storage = data.get("data") or {}
    for e in storage.get("entries") or []:
        if e.get("domain") == "homematicip_local" and e.get("state") not in ("not_loaded", "disabled"):
            entry_data = e.get("data") or {}
            entries.append({
                "entry_id": e.get("entry_id") or "",
                "title": e.get("title") or "unknown",
                "host": entry_data.get("host") or "",
                "username": entry_data.get("username") or "",
                "password": entry_data.get("password") or "",
            })
    return entries


# ── HA Inventory ──────────────────────────────────────────────────────────────

def get_ha_inventory() -> dict:
    """Was hat HA schon? Automations, Helpers, utility_meters."""
    inventory = {
        "automations": [],
        "helpers": {
            "input_boolean": [],
            "input_number": [],
            "input_text": [],
            "input_select": [],
            "timer": [],
            "counter": [],
        },
        "utility_meters": [],
        "errors": [],
    }

    try:
        states = ha_get("/states")
        for s in states:
            eid = s.get("entity_id", "")
            attrs = s.get("attributes", {})

            # Automations
            if eid.startswith("automation."):
                inventory["automations"].append({
                    "entity_id": eid,
                    "friendly_name": attrs.get("friendly_name", ""),
                    "state": s.get("state", ""),
                    "last_triggered": attrs.get("last_triggered", ""),
                })

            # Helpers
            for prefix in ["input_boolean", "input_number", "input_text", "input_select", "timer", "counter"]:
                if eid.startswith(f"{prefix}."):
                    inventory["helpers"][prefix].append({
                        "entity_id": eid,
                        "friendly_name": attrs.get("friendly_name", ""),
                        "state": s.get("state", ""),
                    })

            # utility_meter
            if eid.startswith("sensor.") and attrs.get("source") and attrs.get("status") == "collecting":
                inventory["utility_meters"].append({
                    "entity_id": eid,
                    "source": attrs.get("source", ""),
                    "cycle": attrs.get("meter_period", ""),
                })

    except Exception as e:
        inventory["errors"].append(f"HA States API: {e}")

    return inventory


# ── Main Scan ─────────────────────────────────────────────────────────────────

def main() -> None:
    if not SUPERVISOR_TOKEN:
        print("ERROR: SUPERVISOR_TOKEN not set")
        sys.exit(1)

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    print("════════════════════════════════════════════════")
    print("  LIA CCU Migration Scanner v2.0")
    print(f"  {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S')}")
    print("════════════════════════════════════════════════")

    # ── 1. HA Integration Configs ────────────────────────────────────────────
    print("\n── CCU-Verbindungen lesen...")
    hmip_configs = get_hmip_config()
    if not hmip_configs:
        print("  Keine aktiven homematicip_local Instanzen gefunden.")
        sys.exit(1)
    for c in hmip_configs:
        print(f"  → {c['title']} ({c['host']})")

    # ── 2. Entity Matching aufbauen ──────────────────────────────────────────
    print("\n── Entity-Matching aufbauen...")
    matcher = EntityMatcher()
    ha_inv_entities = matcher.ha_inventory()
    print(f"  → {ha_inv_entities['total_devices']} HmIP-Geräte in HA")
    print(f"  → {ha_inv_entities['total_entities']} Entities")
    for domain, count in ha_inv_entities["by_domain"].items():
        print(f"     {domain}: {count}")

    # ── 3. HA Inventory ──────────────────────────────────────────────────────
    print("\n── HA-Bestandsaufnahme...")
    ha_inv = get_ha_inventory()
    print(f"  → {len(ha_inv['automations'])} Automationen")
    for helper_type, helpers in ha_inv["helpers"].items():
        if helpers:
            print(f"  → {len(helpers)} {helper_type}")
    if ha_inv["utility_meters"]:
        print(f"  → {len(ha_inv['utility_meters'])} utility_meter")

    # ── 4. CCU Scan pro Anlage ───────────────────────────────────────────────
    all_results = []

    for cfg in hmip_configs:
        host = cfg["host"]
        title = cfg["title"]
        print(f"\n── Scanne {title} ({host})...")

        result = {
            "title": title,
            "host": host,
            "entry_id": cfg["entry_id"],
            "programs": [],
            "sysvars": [],
            "direct_links": {},
            "errors": [],
            "warnings": [],
            "entity_matching": {},
        }

        # ── Login ────────────────────────────────────────────────────────────
        session_id = None
        try:
            session_id = ccu_login(host, cfg["username"], cfg["password"])
        except Exception as e:
            msg = f"CCU Login fehlgeschlagen für {host}: {_redact_url(e)}"
            print(f"  ERROR: {msg}")
            result["errors"].append(msg)
            all_results.append(result)
            continue

        if not session_id:
            msg = f"CCU Login fehlgeschlagen für {host} (kein Session-Token)"
            print(f"  ERROR: {msg}")
            result["errors"].append(msg)
            all_results.append(result)
            continue

        # ── Programme (JSON-RPC) — erst lesen, später klassifizieren ────────
        programs_raw = []
        try:
            print("  → Programme...")
            prog_result = ccu_rpc(host, "Program.getAll", {}, session_id, timeout=CCU_RPC_TIMEOUT)
            programs_raw = prog_result.get("result", []) or []
            print(f"     {len(programs_raw)} Programme gefunden")
        except Exception as e:
            msg = f"Programme lesen fehlgeschlagen: {_redact_url(e)}"
            print(f"  WARN: {msg}")
            result["warnings"].append(msg)

        # ── Systemvariablen (JSON-RPC) ───────────────────────────────────────
        try:
            print("  → Systemvariablen...")
            sv_result = ccu_rpc(host, "SysVar.getAll", {}, session_id, timeout=CCU_RPC_TIMEOUT)
            svars_raw = sv_result.get("result", []) or []
            for sv in svars_raw:
                cls = classify_sysvar(sv)
                result["sysvars"].append({
                    "id": sv.get("id"),
                    "name": sv.get("name", ""),
                    "type": sv.get("type", ""),
                    "description": sv.get("description") or "",
                    "value": sv.get("value"),
                    "value_list": sv.get("valueList", ""),
                    **cls,
                })
            print(f"     {len(svars_raw)} Systemvariablen gefunden")
        except Exception as e:
            msg = f"Systemvariablen lesen fehlgeschlagen: {_redact_url(e)}"
            print(f"  WARN: {msg}")
            result["warnings"].append(msg)

        # ── Direkt-Links (XML-RPC) — OPTIONAL, partial report bei Fehler ────
        print("  → Direkt-Links...")
        interfaces = [
            ("BidCos-RF", 2001),
            ("BidCos-Wired", 2000),
            ("HmIP-RF", 2010),
        ]
        for iface_name, port in interfaces:
            try:
                devices = xmlrpc_call(
                    host, port, "listDevices",
                    username=cfg["username"], password=cfg["password"],
                    timeout=30,
                )
                if isinstance(devices, dict) and "error" in devices:
                    result["direct_links"][iface_name] = {"error": str(devices["error"])}
                    result["warnings"].append(f"Direkt-Links {iface_name}: {devices['error']}")
                    continue
                if not isinstance(devices, list):
                    result["warnings"].append(f"Direkt-Links {iface_name}: unerwarteter Typ {type(devices).__name__}")
                    continue

                links = []
                seen = set()
                for dev in devices:
                    addr = dev.get("ADDRESS") or ""
                    if ":" not in addr:
                        continue
                    if addr in seen:
                        continue
                    seen.add(addr)
                    try:
                        peers = xmlrpc_call(
                            host, port, "getLinkPeers", addr,
                            username=cfg["username"], password=cfg["password"],
                            timeout=10,
                        )
                        if isinstance(peers, dict) and "error" in peers:
                            result["warnings"].append(f"getLinkPeers {addr}: {peers['error']}")
                        elif isinstance(peers, list) and peers:
                            for peer in peers:
                                if peer and peer != "BidCoS-RF" and peer != addr:
                                    links.append({
                                        "sender": addr,
                                        "receiver": peer,
                                        "sender_type": dev.get("TYPE", ""),
                                    })
                    except Exception as link_err:
                        result["warnings"].append(f"getLinkPeers {addr}: {_redact_url(link_err)}")

                result["direct_links"][iface_name] = {
                    "device_count": len([d for d in devices if ":" not in d.get("ADDRESS", "")]),
                    "channel_count": len([d for d in devices if ":" in d.get("ADDRESS", "")]),
                    "link_count": len(links),
                    "links": links[:200],
                }
                print(f"     {iface_name}: {len(links)} Links")

            except Exception as e:
                result["direct_links"][iface_name] = {"error": _redact_url(e)}
                result["warnings"].append(f"Direkt-Links {iface_name}: Fehler — {_redact_url(e)}")
                print(f"     {iface_name}: ⚠️ Nicht erreichbar (Partial Report)")

        # ── Entity Matching ──────────────────────────────────────────────────
        print("  → Entity-Matching...")
        ccu_serials: set[str] = set()
        # Serials aus Programmen — gleiche Funktion wie classify
        for p in programs_raw:
            ccu_serials.update(_extract_serials_from_program(p))
        # Serials aus Direkt-Links
        for iface_data in result["direct_links"].values():
            if isinstance(iface_data, dict) and "links" in iface_data:
                for lnk in iface_data["links"]:
                    for addr in [lnk.get("sender", ""), lnk.get("receiver", "")]:
                        if ":" in addr:
                            ccu_serials.add(addr.split(":")[0].upper())

        if ccu_serials:
            match_result = matcher.match_rate(list(ccu_serials))
            result["entity_matching"] = match_result
            print(f"     Match-Rate: {match_result['rate']:.0%} ({match_result['matched']}/{match_result['total']})")
            if match_result["unmatched_serials"]:
                print(f"     ⚠️ Nicht gematcht: {', '.join(match_result['unmatched_serials'][:5])}")
        else:
            result["entity_matching"] = {"total": 0, "matched": 0, "unmatched": 0, "rate": 0.0}
            print("     Keine CCU-Serials in Programmen gefunden")

        # ── Serials die in HA-Automations referenziert werden ────────────────
        ha_referenced_serials: set[str] = set()
        for s in ccu_serials:
            if matcher.ha_automations_referencing(s):
                ha_referenced_serials.add(s)

        # ── Programme klassifizieren (JETZT, mit HA-Kontext) ─────────────────
        print("  → Programme klassifizieren...")
        for p in programs_raw:
            cls = classify_program(p, ha_referenced_serials=ha_referenced_serials)
            result["programs"].append({
                "id": p.get("id"),
                "name": p.get("name", ""),
                "active": p.get("active", False),
                "last_exec": p.get("lastExecutionTime", ""),
                "script_lines": len([
                    l for l in (p.get("scriptSrc") or "").split("\n")
                    if l.strip() and not l.strip().startswith("!")
                ]),
                "script_src": p.get("scriptSrc", ""),
                "info": p.get("info", ""),
                **cls,
            })

        # ── Logout ───────────────────────────────────────────────────────────
        if session_id:
            ccu_logout(host, session_id)

        all_results.append(result)

    # ── Report schreiben ─────────────────────────────────────────────────────
    print(f"\n── Schreibe Report nach {OUTPUT_FILE}...")
    write_report(all_results, ha_inv, matcher)
    print(f"  ✅ Report: {OUTPUT_FILE}")

    # ── Migrationsplan generieren ────────────────────────────────────────────
    for r in all_results:
        if not r["programs"] and not r["sysvars"]:
            continue
        print(f"\n── Migrationsplan für {r['title']}...")
        plan = MigrationPlan(r, matcher=matcher)
        plan.generate()
        s = plan.summary()

        safe_title = re.sub(r'[^a-z0-9\-]', '-', r['title'].lower()).strip('-')
        plan_file = OUTPUT_DIR / f"lia-migration-plan-{safe_title}-{TIMESTAMP}.md"
        plan_file.write_text(plan.to_markdown(), encoding="utf-8")
        print(f"  ✅ Plan: {plan_file}")
        print(f"     {s['total_items']} Schritte, {s['by_risk'].get('high', 0)} High-Risk")

        # Plan auch als JSON für programmatischen Zugriff
        plan_json = plan_file.with_suffix(".json")
        plan_json.write_text(plan.to_json(), encoding="utf-8")
        print(f"  ✅ JSON: {plan_json}")


# ══════════════════════════════════════════════════════════════════════════════
# REPORT WRITER
# ══════════════════════════════════════════════════════════════════════════════

def write_report(all_results: list[dict], ha_inv: dict, matcher: EntityMatcher) -> None:
    lines = []
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M")

    lines += [
        f"# LIA CCU Migration Report v2.0",
        f"<!-- Erstellt: {now} | lia_ccu_migration_scan.py v2.0 -->",
        f"",
    ]

    # ══════════════════════════════════════════════════════════════════════════
    # SUMMARY — Das Erste was der User sieht
    # ══════════════════════════════════════════════════════════════════════════
    for r in all_results:
        progs = r["programs"]
        p_active = [p for p in progs if p.get("category") != "SKIP" and p.get("level") != "SKIP"]
        p_migrate = [p for p in p_active if p.get("category") == "MIGRATE"]
        p_migrate_p1 = [p for p in p_migrate if p.get("phase") == 1]
        p_migrate_p2 = [p for p in p_migrate if p.get("phase") == 2]
        p_review = [p for p in p_active if p.get("category") == "REVIEW"]
        p_stays = [p for p in p_active if p.get("category") == "STAYS_CCU"]
        p_already = [p for p in p_active if p.get("category") == "ALREADY_IN_HA"]
        p_obsolet = [p for p in p_active if p.get("category") == "OBSOLET"]
        p_skip = [p for p in progs if p.get("level") == "SKIP"]

        svars = r["sysvars"]
        sv_writable = [s for s in svars if s.get("writable")]
        sv_hahm_missing = [s for s in sv_writable if not s.get("has_hahm")]
        sv_counter = [s for s in svars if s.get("is_counter_sysvar")]

        match_data = r.get("entity_matching", {})
        match_rate = match_data.get("rate", 0)

        total_links = sum(
            v.get("link_count", 0) for v in r["direct_links"].values()
            if isinstance(v, dict) and "link_count" in v
        )

        lines += [
            f"## {r['title']} — Zusammenfassung",
            f"",
        ]

        # Warnings/Errors oben
        if r["errors"]:
            for e in r["errors"]:
                lines.append(f"> **FEHLER:** {e}")
            lines.append("")
        if r["warnings"]:
            for w in r["warnings"]:
                lines.append(f"> ⚠️ {w}")
            lines.append("")

        # Match-Rate Box
        if match_rate >= 0.9:
            lines.append(f"> **Entity Match-Rate: {match_rate:.0%}** — Gut, Migration kann starten.")
        elif match_rate >= 0.7:
            lines.append(f"> **Entity Match-Rate: {match_rate:.0%}** — Einige Geräte ohne HA-Entity. Prüfen.")
        elif match_data.get("total", 0) > 0:
            lines.append(f"> **Entity Match-Rate: {match_rate:.0%}** — Zu niedrig. homematicip_local Config prüfen!")
        lines.append("")

        # Empfehlung
        lines += [
            f"### Was zu tun ist",
            f"",
        ]

        if p_already:
            lines.append(f"- **{len(p_already)} Programme bereits in HA** — nur CCU deaktivieren")
        if p_obsolet:
            lines.append(f"- **{len(p_obsolet)} Programme obsolet** — direkt deaktivieren")
        if p_migrate_p1:
            l0 = [p for p in p_migrate_p1 if p["level"] == "L0"]
            l1 = [p for p in p_migrate_p1 if p["level"] == "L1"]
            lines.append(f"- **{len(p_migrate_p1)} Programme migrierbar** (Phase 1): {len(l0)} Auto + {len(l1)} LIA-gestützt")
        if p_migrate_p2:
            lines.append(f"- **{len(p_migrate_p2)} Zähler-Programme** → utility_meter für Tages-/Monats-Entities")
        if p_review:
            lines.append(f"- **{len(p_review)} Programme Review nötig** — manuell prüfen")
        if p_stays:
            lines.append(f"- **{len(p_stays)} Programme bleiben auf CCU** (System/Monitoring)")
        if sv_hahm_missing:
            lines.append(f"- **{len(sv_hahm_missing)} Sysvars brauchen HAHM-Marker** vor Migration")
        if total_links:
            lines.append(f"- **{total_links} Direktverknüpfungen** — bleiben auf CCU (kein Handlungsbedarf)")
        lines.append("")

        # Zahlen-Tabelle
        lines += [
            f"### Zahlen",
            f"",
            f"| | Anzahl |",
            f"|---|---:|",
            f"| Programme gesamt | {len(progs)} |",
            f"| davon aktiv | {len(p_active)} |",
            f"| → Migrierbar (Phase 1) | {len(p_migrate_p1)} |",
            f"| → Zähler (Phase 2) | {len(p_migrate_p2)} |",
            f"| → Review | {len(p_review)} |",
            f"| → Bereits in HA | {len(p_already)} |",
            f"| → Obsolet | {len(p_obsolet)} |",
            f"| → Bleibt CCU | {len(p_stays)} |",
            f"| → Deaktiviert | {len(p_skip)} |",
            f"| Systemvariablen | {len(svars)} |",
            f"| → davon beschreibbar | {len(sv_writable)} |",
            f"| → HAHM fehlt | {len(sv_hahm_missing)} |",
            f"| → Zähler-Sysvars | {len(sv_counter)} |",
            f"| Direktverknüpfungen | {total_links} |",
            f"| Entity Match-Rate | {match_rate:.0%} |",
            f"| HA-Automationen vorhanden | {len(ha_inv['automations'])} |",
            f"",
        ]

    # ══════════════════════════════════════════════════════════════════════════
    # DETAIL: Programme pro Kategorie
    # ══════════════════════════════════════════════════════════════════════════
    for r in all_results:
        lines += [f"---", f"", f"## {r['title']} — Programme", f""]

        # Gruppen
        categories = [
            ("MIGRATE", "Migrierbar", "🟢"),
            ("ALREADY_IN_HA", "Bereits in HA", "✅"),
            ("OBSOLET", "Obsolet", "🗑️"),
            ("REVIEW", "Review nötig", "🟠"),
            ("STAYS_CCU", "Bleibt auf CCU", "⚙️"),
            ("SKIP", "Deaktiviert", "⬜"),
        ]

        for cat, label, icon in categories:
            cat_progs = [p for p in r["programs"] if p.get("category") == cat]
            if not cat_progs:
                continue
            lines += [
                f"### {icon} {label} ({len(cat_progs)})",
                f"",
                f"| ID | Name | Level | Phase | Grund |",
                f"|---:|------|-------|------:|-------|",
            ]
            for p in sorted(cat_progs, key=lambda x: -x.get("priority", 0)):
                name = p["name"].replace("|", "\\|")
                reason = p.get("reason", "").replace("|", "\\|")
                phase = p.get("phase") or "—"
                lines.append(f"| {p['id']} | {name} | {p['level']} | {phase} | {reason} |")
            lines.append("")

        # Script-Inhalte für L0 (Auto-Migration Kandidaten)
        l0_progs = [p for p in r["programs"] if p["level"] == "L0"]
        if l0_progs:
            lines += [f"### L0 Script-Inhalte (Auto-Migration)", f""]
            for p in l0_progs[:20]:
                lines += [
                    f"#### [{p['id']}] {p['name']}",
                    f"```",
                    ((p.get("script_src") or "").strip() or "(kein Script)"),
                    f"```",
                    f"",
                ]

        # Script-Inhalte für REVIEW/MANUAL
        review_progs = [p for p in r["programs"] if p["level"] in ("REVIEW", "MANUAL")]
        if review_progs:
            lines += [f"### Review/Manual Scripts", f""]
            for p in review_progs[:30]:
                lines += [
                    f"#### [{p['id']}] {p['name']} `{p['level']}`",
                    f"```",
                    ((p.get("script_src") or "").strip() or "(kein Script)"),
                    f"```",
                    f"",
                ]

    # ══════════════════════════════════════════════════════════════════════════
    # DETAIL: Systemvariablen
    # ══════════════════════════════════════════════════════════════════════════
    for r in all_results:
        lines += [f"---", f"", f"## {r['title']} — Systemvariablen", f""]

        # Beschreibbare zuerst (die brauchen Aktion)
        writable = [s for s in r["sysvars"] if s.get("writable")]
        readonly = [s for s in r["sysvars"] if not s.get("writable")]

        if writable:
            lines += [
                f"### Beschreibbar (brauchen ggf. HAHM-Marker)",
                f"",
                f"| ID | Name | HA-Typ | HAHM | Aktion |",
                f"|---:|------|--------|------|--------|",
            ]
            for sv in sorted(writable, key=lambda x: x["name"]):
                name = sv["name"].replace("|", "\\|")
                lines.append(f"| {sv['id']} | {name} | {sv['ha_type']} | {sv['hahm_status']} | {sv.get('action', '')} |")
            lines.append("")

        if readonly:
            lines += [
                f"### Read-Only (kein HAHM nötig)",
                f"",
                f"| ID | Name | HA-Typ |",
                f"|---:|------|--------|",
            ]
            for sv in sorted(readonly, key=lambda x: x["name"]):
                name = sv["name"].replace("|", "\\|")
                lines.append(f"| {sv['id']} | {name} | {sv['ha_type']} |")
            lines.append("")

    # ══════════════════════════════════════════════════════════════════════════
    # DETAIL: Entity-Matching
    # ══════════════════════════════════════════════════════════════════════════
    for r in all_results:
        match_data = r.get("entity_matching", {})
        if not match_data.get("total"):
            continue

        lines += [f"---", f"", f"## {r['title']} — Entity-Matching", f""]
        lines += [
            f"| | |",
            f"|---|---|",
            f"| CCU-Geräte gefunden | {match_data['total']} |",
            f"| In HA gematcht | {match_data['matched']} |",
            f"| Nicht gematcht | {match_data['unmatched']} |",
            f"| **Match-Rate** | **{match_data['rate']:.0%}** |",
            f"",
        ]
        if match_data.get("unmatched_serials"):
            lines += [f"### Nicht gematchte Geräte", f""]
            for s in match_data["unmatched_serials"]:
                lines.append(f"- `{s}` — nicht in HA device_registry gefunden")
            lines.append("")

    # ══════════════════════════════════════════════════════════════════════════
    # DETAIL: Direktverknüpfungen
    # ══════════════════════════════════════════════════════════════════════════
    for r in all_results:
        lines += [
            f"---", f"",
            f"## {r['title']} — Direktverknüpfungen",
            f"",
            f"> Laufen ohne CCU-Prozessor. Kein Handlungsbedarf.",
            f"",
        ]
        for iface, data in r["direct_links"].items():
            if isinstance(data, dict) and "error" in data:
                lines += [f"### {iface} — ⚠️ Nicht lesbar", f"> {data['error']}", f""]
                continue
            link_count = data.get("link_count", 0)
            lines += [f"### {iface} ({link_count} Links)", f""]
            if link_count > 0:
                lines += [f"| Sender | Empfänger | Typ |", f"|--------|-----------|-----|"]
                for lnk in data.get("links", [])[:50]:
                    lines.append(f"| {lnk['sender']} | {lnk['receiver']} | {lnk['sender_type']} |")
                if link_count > 50:
                    lines.append(f"| ... | ({link_count - 50} weitere) | |")
                lines.append("")

    # ══════════════════════════════════════════════════════════════════════════
    # HA-BESTANDSAUFNAHME
    # ══════════════════════════════════════════════════════════════════════════
    lines += [
        f"---", f"",
        f"## HA-Bestandsaufnahme",
        f"",
        f"| | Anzahl |",
        f"|---|---:|",
        f"| Automationen | {len(ha_inv['automations'])} |",
    ]
    for helper_type, helpers in ha_inv["helpers"].items():
        if helpers:
            lines.append(f"| {helper_type} | {len(helpers)} |")
    if ha_inv["utility_meters"]:
        lines.append(f"| utility_meter | {len(ha_inv['utility_meters'])} |")
    lines.append("")

    # ══════════════════════════════════════════════════════════════════════════
    # NÄCHSTE SCHRITTE
    # ══════════════════════════════════════════════════════════════════════════
    lines += [
        f"---", f"",
        f"## Nächste Schritte",
        f"",
        f"Migrationsplan wurde automatisch generiert (siehe `lia-migration-plan-*.md`).",
        f"",
        f'- **"Phase 1 starten"** — alle einfachen Automationen erstellen (deaktiviert)',
        f'- **"Phase 2 starten"** — utility_meter für Tages-/Monats-Entities',
        f'- **"Migriere Programm <ID>"** — einzelnes Programm portieren',
        f'- **"Zeig mir die Review-Programme"** — komplexe Fälle erklären',
        f"",
        f"<!-- Ende Report v2.0 -->",
    ]

    with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.exit(130)
    except SystemExit:
        raise
    except Exception as _e:
        print(f"❌ Interner Fehler: {_e}", file=sys.stderr)
        import traceback
        traceback.print_exc(file=sys.stderr)
        sys.exit(1)
