#!/usr/bin/env python3
"""
lia-ccu-migration-scan.py
CCU → HA Migration Scanner v1.0
Reads: CCU Programs, System Variables, Direct Links
Output: /config/logs/lia-migration-<date>.md

Usage: python3 /tmp/lia-ccu-migration-scan.py
Requires: SUPERVISOR_TOKEN in environment (Claude Terminal Pro)
"""

from __future__ import annotations

import json
import os
import sys
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

# ── Config ────────────────────────────────────────────────────────────────────
SUPERVISOR_TOKEN = os.environ.get("SUPERVISOR_TOKEN", "")
HA_API = "http://supervisor/core/api"
OUTPUT_DIR = Path("/config/logs")
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
TIMESTAMP = datetime.now(timezone.utc).strftime("%Y-%m-%d_%H-%M")
OUTPUT_FILE = OUTPUT_DIR / f"lia-migration-{TIMESTAMP}.md"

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

def ccu_rpc(host: str, method: str, params: dict, session_id: str | None = None) -> dict:
    if session_id:
        params["_session_id_"] = session_id
    payload = json.dumps({"method": method, "params": params}).encode()
    req = urllib.request.Request(
        f"http://{host}/api/homematic.cgi",
        headers={"Content-Type": "application/json"},
        data=payload,
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read())


def ccu_login(host: str, username: str, password: str) -> str | None:
    result = ccu_rpc(host, "Session.login", {"username": username, "password": password})
    return result.get("result")


def ccu_logout(host: str, session_id: str) -> None:
    ccu_rpc(host, "Session.logout", {"_session_id_": session_id})


# ── CCU XML-RPC ───────────────────────────────────────────────────────────────

def _redact_url(text: str) -> str:
    """Remove credentials from URLs in error messages."""
    import re
    return re.sub(r'http://[^:]+:[^@]+@', 'http://***:***@', str(text))


def xmlrpc_call(host: str, port: int, method: str, *args, username: str = "", password: str = "") -> list | dict:
    import xmlrpc.client
    import urllib.request
    url = f"http://{host}:{port}/"
    last_err = None
    # Try with Basic Auth transport if credentials provided
    transports = []
    if username and password:
        class _AuthTransport(xmlrpc.client.Transport):
            def send_request(self, connection, handler, request_body):
                super().send_request(connection, handler, request_body)
                import base64
                cred = base64.b64encode(f"{username}:{password}".encode()).decode()
                connection.putheader("Authorization", f"Basic {cred}")
        transports.append(_AuthTransport())
    transports.append(None)  # Default transport without auth
    for transport in transports:
        try:
            proxy = xmlrpc.client.ServerProxy(url, transport=transport)
            return getattr(proxy, method)(*args)
        except Exception as e:
            last_err = e
    return {"error": _redact_url(last_err)}


# ── Integration Config ────────────────────────────────────────────────────────

def get_hmip_config() -> list[dict]:
    """Read all homematicip_local config entries from HA storage."""
    storage = Path("/config/.storage/core.config_entries")
    if not storage.exists():
        print("  FEHLER: core.config_entries nicht gefunden")
        sys.exit(1)
    with open(storage) as f:
        data = json.load(f)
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


# ── Program Classification ────────────────────────────────────────────────────

REGA_PATTERNS = [
    "dom.GetObject", "HM_EXEC", "system.Exec", "WriteLine", "stderr",
    "object.ID(", ".setValue(", "var ", "string ", "foreach",
    "integer ", "boolean ", "real ", "list()", "CUxD",
]

SIMPLE_TRIGGER_WORDS = [
    "Kanal", "Gerät", "Systemzustand", "Zeitpunkt", "Zyklisch",
    "Bedingung", "Wochenprogramm", "Astro",
]


def classify_program(prog: dict) -> dict:
    """
    Classify a CCU program for migration.
    Returns: {level, reason, action, priority}
    """
    name = prog.get("name", "")
    _active_raw = prog.get("active", prog.get("isActive", False))
    active = bool(_active_raw) if not isinstance(_active_raw, str) else _active_raw.lower() in ("true", "1", "yes")
    script_src = prog.get("scriptSrc", prog.get("script", "")) or ""
    info = prog.get("info", "") or ""
    last_exec = prog.get("lastExecutionTime", prog.get("lastExecTime", ""))

    # Check for complex ReGa script
    has_rega = any(p in script_src for p in REGA_PATTERNS)

    # Count script lines (rough complexity)
    script_lines = [l.strip() for l in script_src.split("\n") if l.strip() and not l.strip().startswith("!")]
    line_count = len(script_lines)

    if not active:
        return {
            "level": "SKIP",
            "reason": "Deaktiviert",
            "action": "Ignorieren",
            "priority": 0,
        }

    if has_rega and line_count > 5:
        return {
            "level": "MANUAL",
            "reason": f"ReGa-Script ({line_count} Zeilen) — komplexe Logik",
            "action": "Manuell prüfen + portieren",
            "priority": 2,
        }

    if has_rega:
        return {
            "level": "REVIEW",
            "reason": f"Einfaches ReGa-Script ({line_count} Zeilen)",
            "action": "LIA prüft und schlägt HA-Equivalent vor",
            "priority": 3,
        }

    if line_count <= 3:
        return {
            "level": "L0",
            "reason": "Einfach: Trigger → Aktion",
            "action": "Auto-Migration möglich",
            "priority": 5,
        }

    return {
        "level": "L1",
        "reason": f"Mehrere Aktionen ({line_count} Zeilen)",
        "action": "LIA-gestützte Migration",
        "priority": 4,
    }


# ── Sysvar Classification ─────────────────────────────────────────────────────

def classify_sysvar(sv: dict) -> dict:
    """Classify a CCU system variable."""
    name = sv.get("name", "")
    sv_type = sv.get("type", "")
    value_list = sv.get("valueList", "")
    operations = sv.get("operations", 0)

    # operations: 1=read, 2=write, 3=read+write, 4=event
    readable = bool(operations & 1)
    writable = bool(operations & 2)

    # Check if HAHM marker already set
    description = sv.get("description") or "" or ""
    has_hahm = "HAHM" in description.upper()

    if sv_type == "2":  # Float
        ha_type = "input_number" if writable else "sensor"
    elif sv_type == "0":  # Logic/Boolean
        ha_type = "input_boolean" if writable else "binary_sensor"
    elif sv_type == "20":  # String
        ha_type = "input_text" if writable else "sensor"
    elif sv_type == "29":  # Enum/List
        ha_type = "input_select" if writable else "sensor"
        if value_list:
            ha_type += f" [{value_list}]"
    elif sv_type == "4":  # Alarm
        ha_type = "binary_sensor (alarm)"
    else:
        ha_type = f"sensor (type={sv_type})"

    status = "✅ HAHM gesetzt" if has_hahm else "⬜ HAHM fehlt → read-only in HA"

    return {
        "ha_type": ha_type,
        "writable": writable,
        "hahm_status": status,
        "has_hahm": has_hahm,
    }


# ── Main Scan ─────────────────────────────────────────────────────────────────

def _scan_direct_links_via_ha(entry_id: str) -> dict:
    """
    Scan direct links via HA homematicip_local.get_link_peers service.
    Avoids Docker network issues — HA already handles the XML-RPC auth.
    """
    results = {}

    # Get all devices for this entry from HA device registry
    storage = Path("/config/.storage/core.device_registry")
    if not storage.exists():
        return {"error": "core.device_registry not found"}

    with open(storage) as f:
        dev_reg = json.load(f)

    # Find all homematicip_local devices for this entry
    hm_devices = []
    for dev in dev_reg["data"]["devices"]:
        if entry_id not in dev.get("config_entries", []):
            continue
        # Extract address from identifiers
        for idf in dev.get("identifiers", []):
            if isinstance(idf, list) and len(idf) >= 2 and idf[0] == "homematicip_local":
                addr_iface = idf[1]  # format: "ADDRESS@INTERFACE_ID"
                if "@" in addr_iface:
                    addr, iface = addr_iface.split("@", 1)
                    hm_devices.append({
                        "device_id": dev["id"],
                        "name": dev.get("name_by_user") or dev.get("name", ""),
                        "address": addr,
                        "interface": iface,
                    })
                break

    if not hm_devices:
        return {"info": "Keine HmIP-Geräte in Device Registry gefunden"}

    print(f"     {len(hm_devices)} Geräte in Device Registry")

    # Call get_link_peers per device via HA service
    all_links = []
    errors = 0
    checked = 0

    for dev in hm_devices:
        try:
            resp = ha_post(
                "/services/homematicip_local/get_link_peers?return_response=true",
                {"device_id": dev["device_id"]},
            )
            # Response: {ADDRESS: [peer1, peer2, ...]}
            if isinstance(resp, dict):
                for chan_addr, peers in resp.items():
                    if isinstance(peers, list):
                        for peer in peers:
                            if peer and "BidCoS" not in peer and peer != chan_addr:
                                all_links.append({
                                    "sender": chan_addr,
                                    "receiver": peer,
                                    "sender_name": dev["name"],
                                    "interface": dev["interface"],
                                })
            checked += 1
        except Exception:
            errors += 1

    # Group by interface
    by_iface: dict = {}
    for lnk in all_links:
        iface = lnk["interface"].split("-")[0] if "-" in lnk["interface"] else lnk["interface"]
        if iface not in by_iface:
            by_iface[iface] = []
        by_iface[iface].append(lnk)

    summary = {
        "_total": {
            "devices_checked": checked,
            "devices_errors": errors,
            "link_count": len(all_links),
            "links": all_links[:300],
        }
    }
    for iface, links in by_iface.items():
        summary[iface] = {
            "link_count": len(links),
            "links": links,
        }

    return summary



def main() -> None:
    if not SUPERVISOR_TOKEN:
        print("ERROR: SUPERVISOR_TOKEN not set")
        sys.exit(1)

    print("════════════════════════════════════════════════")
    print("  LIA CCU Migration Scanner v1.0")
    print(f"  {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S')}")
    print("════════════════════════════════════════════════")

    # ── Read HA integration configs ──────────────────────────────────────────
    print("\n── CCU-Verbindungen lesen...")
    hmip_configs = get_hmip_config()
    if not hmip_configs:
        print("  Keine aktiven homematicip_local Instanzen gefunden.")
        sys.exit(1)
    for c in hmip_configs:
        print(f"  → {c['title']} ({c['host']})")

    # ── Scan each CCU ────────────────────────────────────────────────────────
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
        }

        # Login
        session_id = ccu_login(host, cfg["username"], cfg["password"])
        if not session_id:
            msg = f"CCU Login fehlgeschlagen für {host}"
            print(f"  ERROR: {msg}")
            result["errors"].append(msg)
            all_results.append(result)
            continue

        try:
            # ── Programs ────────────────────────────────────────────────────
            print("  → Programme...")
            prog_result = ccu_rpc(host, "Program.getAll", {}, session_id)
            programs_raw = prog_result.get("result", []) or []
            for p in programs_raw:
                cls = classify_program(p)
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
            print(f"     {len(programs_raw)} Programme gefunden")

            # ── System Variables ─────────────────────────────────────────────
            print("  → Systemvariablen...")
            sv_result = ccu_rpc(host, "SysVar.getAll", {}, session_id)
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

            # ── Direct Links via XML-RPC ─────────────────────────────────────
            print("  → Direkt-Links...")
            interfaces = [
                ("BidCos-RF", 2001),
                ("BidCos-Wired", 2000),
                ("HmIP-RF", 2010),
            ]
            for iface_name, port in interfaces:
                try:
                    devices = xmlrpc_call(host, port, "listDevices", username=cfg["username"], password=cfg["password"])
                    if isinstance(devices, dict) and "error" in devices:
                        result["direct_links"][iface_name] = {"error": devices["error"]}
                        continue
                    if not isinstance(devices, list):
                        result["errors"].append(f"Direkt-Links {iface_name}: unerwarteter Typ {type(devices).__name__}")
                        continue

                    links = []
                    seen = set()
                    for dev in devices:
                        addr = dev.get("ADDRESS", "")
                        if ":" not in addr:
                            continue  # Skip root devices, only channels
                        if addr in seen:
                            continue
                        seen.add(addr)
                        try:
                            peers = xmlrpc_call(host, port, "getLinkPeers", addr, username=cfg["username"], password=cfg["password"])
                            if isinstance(peers, list) and peers:
                                for peer in peers:
                                    if peer and peer != "BidCoS-RF" and peer != addr:
                                        links.append({
                                            "sender": addr,
                                            "receiver": peer,
                                            "sender_type": dev.get("TYPE", ""),
                                        })
                        except Exception:
                            pass

                    result["direct_links"][iface_name] = {
                        "device_count": len([d for d in devices if ":" not in d.get("ADDRESS", "")]),
                        "channel_count": len([d for d in devices if ":" in d.get("ADDRESS", "")]),
                        "link_count": len(links),
                        "links": links[:200],  # Cap at 200
                    }
                    print(f"     {iface_name}: {result['direct_links'][iface_name].get('link_count', 0)} Links")

                except Exception as e:
                    result["direct_links"][iface_name] = {"error": _redact_url(e)}
                    print(f"     {iface_name}: Fehler — {e}")

        finally:
            try:
                ccu_logout(host, session_id)
            except Exception as logout_err:
                import logging
                logging.getLogger(__name__).warning("CCU Logout fehlgeschlagen: %s", logout_err)

        all_results.append(result)

    # ── Generate Report ──────────────────────────────────────────────────────
    print(f"\n── Schreibe Report nach {OUTPUT_FILE}...")
    write_report(all_results)
    print(f"  ✅ Report: {OUTPUT_FILE}")
    print("\n  Nächster Schritt:")
    print("  LIA: 'lies /config/logs/lia-migration-<datum>.md und zeig mir die Prioritäten'")


def write_report(all_results: list[dict]) -> None:
    lines = []
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M")

    lines += [
        f"# LIA CCU Migration Report",
        f"<!-- Erstellt: {now} | lia-ccu-migration-scan.py v1.0 -->",
        f"",
        f"## Zusammenfassung",
        f"",
    ]

    # Summary table
    for r in all_results:
        progs = r["programs"]
        svars = r["sysvars"]
        p_active = [p for p in progs if p["active"]]
        p_l0 = [p for p in p_active if p["level"] == "L0"]
        p_l1 = [p for p in p_active if p["level"] == "L1"]
        p_review = [p for p in p_active if p["level"] == "REVIEW"]
        p_manual = [p for p in p_active if p["level"] == "MANUAL"]
        p_skip = [p for p in progs if p["level"] == "SKIP"]
        sv_hahm = [s for s in svars if s["has_hahm"]]
        sv_missing = [s for s in svars if not s["has_hahm"]]

        total_links = sum(
            v.get("link_count", 0) for v in r["direct_links"].values()
            if isinstance(v, dict) and "link_count" in v
        )

        lines += [
            f"### {r['title']} ({r['host']})",
            f"",
            f"| Kategorie | Anzahl |",
            f"|-----------|--------|",
            f"| Programme gesamt | {len(progs)} |",
            f"| Programme aktiv | {len(p_active)} |",
            f"| 🟢 L0 Auto-Migration | {len(p_l0)} |",
            f"| 🟡 L1 LIA-Unterstützung | {len(p_l1)} |",
            f"| 🟠 Review nötig | {len(p_review)} |",
            f"| 🔴 Manuell | {len(p_manual)} |",
            f"| ⬜ Deaktiviert (Skip) | {len(p_skip)} |",
            f"| Systemvariablen gesamt | {len(svars)} |",
            f"| Sysvars mit HAHM ✅ | {len(sv_hahm)} |",
            f"| Sysvars ohne HAHM ⬜ | {len(sv_missing)} |",
            f"| Direkt-Links gesamt | {total_links} |",
            f"",
        ]

    # ── Programs per CCU ────────────────────────────────────────────────────
    for r in all_results:
        lines += [
            f"---",
            f"",
            f"## {r['title']} — Programme",
            f"",
        ]

        if r["errors"]:
            for e in r["errors"]:
                lines.append(f"> ⚠️ FEHLER: {e}")
            lines.append("")

        # Group by level
        groups = {
            "L0": ("🟢 L0 — Auto-Migration", []),
            "L1": ("🟡 L1 — LIA-Unterstützung", []),
            "REVIEW": ("🟠 Review — Einfaches Script", []),
            "MANUAL": ("🔴 Manuell — Komplexes Script", []),
            "SKIP": ("⬜ Deaktiviert", []),
        }
        for p in sorted(r["programs"], key=lambda x: -x["priority"]):
            grp = groups.get(p["level"])
            if grp:
                grp[1].append(p)

        for level, (header, progs) in groups.items():
            if not progs:
                continue
            lines += [f"### {header}", f""]
            lines += [f"| ID | Name | Zeilen | Grund | Letzter Lauf |"]
            lines += [f"|----|------|--------|-------|--------------|"]
            for p in progs:
                name = p["name"].replace("|", "\\|")
                reason = p["reason"].replace("|", "\\|")
                last = p["last_exec"] or "—"
                lines.append(f"| {p['id']} | {name} | {p['script_lines']} | {reason} | {last} |")
            lines.append("")

        # L0 migration preview
        l0_progs = [p for p in r["programs"] if p["level"] == "L0"]
        if l0_progs:
            lines += [
                f"### L0 Script-Inhalte (Auto-Migration Kandidaten)",
                f"",
            ]
            for p in l0_progs[:20]:  # Max 20
                lines += [
                    f"#### [{p['id']}] {p['name']}",
                    f"",
                    f"```",
                    (p.get("script_src") or "").strip() or "(kein Script)",
                    f"```",
                    f"",
                ]

        # Review/Manual script content
        review_progs = [p for p in r["programs"] if p["level"] in ("REVIEW", "MANUAL")]
        if review_progs:
            lines += [
                f"### Review/Manual Script-Inhalte",
                f"",
            ]
            for p in review_progs[:30]:
                lines += [
                    f"#### [{p['id']}] {p['name']} `{p['level']}`",
                    f"",
                    f"```",
                    (p.get("script_src") or "").strip() or "(kein Script)",
                    f"```",
                    f"",
                ]

    # ── System Variables ────────────────────────────────────────────────────
    for r in all_results:
        lines += [
            f"---",
            f"",
            f"## {r['title']} — Systemvariablen",
            f"",
            f"| ID | Name | Typ | HA-Entity | HAHM-Status |",
            f"|----|------|-----|-----------|-------------|",
        ]
        for sv in sorted(r["sysvars"], key=lambda x: x["name"]):
            name = sv["name"].replace("|", "\\|")
            ha_type = sv["ha_type"].replace("|", "\\|")
            lines.append(
                f"| {sv['id']} | {name} | {sv['type']} | {ha_type} | {sv['hahm_status']} |"
            )
        lines += [
            f"",
            f"**Aktion:** Fehlende HAHM-Marker in CCU setzen → "
            f"`homematicip_local.clear_cache` → HA-Restart",
            f"",
        ]

    # ── Direct Links ────────────────────────────────────────────────────────
    for r in all_results:
        lines += [
            f"---",
            f"",
            f"## {r['title']} — Direkt-Links",
            f"",
            f"> Direkt-Links laufen ohne CCU-Prozessor (Funk-Stack direkt).",
            f"> Sie müssen NICHT migriert werden, aber inventarisiert sein.",
            f"",
        ]
        for iface, data in r["direct_links"].items():
            if isinstance(data, dict) and "error" in data:
                lines.append(f"### {iface} — Fehler: {data['error']}")
                lines.append("")
                continue

            link_count = data.get("link_count", 0)
            dev_count = data.get("device_count", 0)
            lines += [
                f"### {iface}",
                f"Geräte: {dev_count} | Links: {link_count}",
                f"",
            ]
            if link_count > 0:
                lines += [
                    f"| Sender | Empfänger | Sender-Typ |",
                    f"|--------|-----------|------------|",
                ]
                for lnk in data.get("links", [])[:50]:
                    lines.append(
                        f"| {lnk['sender']} | {lnk['receiver']} | {lnk['sender_type']} |"
                    )
                if link_count > 50:
                    lines.append(f"| ... | ({link_count - 50} weitere) | ... |")
                lines.append("")

    # ── Next Steps ──────────────────────────────────────────────────────────
    lines += [
        f"---",
        f"",
        f"## Nächste Schritte",
        f"",
        f"1. **Systemvariablen:** HAHM-Marker in CCU für beschreibbare Vars setzen",
        f"   → CCU WebUI: Systemzustand → Variable → Beschreibung: `HAHM`",
        f"   → Danach: `homematicip_local.clear_cache` + HA-Restart",
        f"",
        f'2. **L0-Programme:** LIA bitten: "Migriere CCU-Programm <ID> nach HA"',
        f"   → LIA liest Script, schreibt HA-Automation, deaktiviert CCU-Programm",
        f"",
        f'3. **L1-Programme:** LIA bitten: "Migriere CCU-Programm <ID> nach HA"',
        f"   → LIA erklärt Logik, schlägt FSM oder Automation vor, du entscheidest",
        f"",
        f"4. **Review/Manual:** manuell lesen + portieren",
        f'   → LIA bitten: "Erklaere CCU-Programm <ID>"',
        f"",
        f"5. **Direkt-Links:** dokumentiert, kein Handlungsbedarf",
        f"   → Falls doch HA-seitig replizieren nötig: Config Panel → Links",
        f"",
        f"<!-- Ende Report -->",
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
        print(f"\u274c Interner Fehler: {_e}", file=sys.stderr)
        print(f"   Bitte melden: gitlab.com/smarthomelily/lily-agent/-/issues", file=sys.stderr)
        sys.exit(1)
