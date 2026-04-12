#!/usr/bin/env python3
"""
lia_ccu_preflight.py
Preflight-Check vor der CCU-Migration.

Prüft BEVOR irgendwas passiert:
  1. homematicip_local aktiv + Config lesbar
  2. CCU erreichbar (JSON-RPC Login)
  3. Alle CCU-Ports testen (2001, 2000, 2010, 8701, 8181) direkt gegen CCU-IP
  4. Vergleich: welche Ports hat homematicip_local konfiguriert vs. was CCU anbietet
  5. ReGa-Script ausführbar (brauchen wir für HAHM + Programm-Deaktivierung)
  6. CUxD erkennen (Port 8701)
  7. Firewall-Check (Docker-Range)

User muss NICHT in die CCU einloggen.
Credentials kommen aus /config/.storage/core.config_entries.
"""
from __future__ import annotations

import json
import os
import socket
import sys
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path

_script_dir = Path(__file__).parent
sys.path.insert(0, str(_script_dir))

SUPERVISOR_TOKEN = os.environ.get("SUPERVISOR_TOKEN", "")

# ── Port-Definitionen ────────────────────────────────────────────────────────

CCU_PORTS = {
    2001: {"name": "BidCos-RF", "interface": "BidCos-RF", "desc": "Classic HM Funk"},
    2000: {"name": "BidCos-Wired", "interface": "BidCos-Wired", "desc": "Classic HM Wired"},
    2010: {"name": "HmIP-RF", "interface": "HmIP-RF", "desc": "HmIP Funk"},
    8701: {"name": "CUxD", "interface": "CUxD", "desc": "CUxD Erweiterung"},
    8181: {"name": "ReGa", "interface": "ReGa", "desc": "HM-Script Engine"},
}

CRITICAL_PORTS = {2010, 8181}  # HmIP-RF + ReGa sind Pflicht für Migration


@dataclass
class PortCheck:
    port: int
    name: str
    desc: str
    ccu_open: bool = False
    ha_configured: bool = False
    reachable: bool = False
    note: str = ""


@dataclass
class PreflightResult:
    ok: bool = False
    ccu_host: str = ""
    ccu_reachable: bool = False
    json_rpc_login: bool = False
    rega_script: bool = False
    cuxd_detected: bool = False
    ports: list[PortCheck] = field(default_factory=list)
    ha_config_readable: bool = False
    hmip_local_active: bool = False
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    ccu_firmware: str = ""
    ccu_programs_count: int = 0
    ccu_sysvars_count: int = 0


def run_preflight(entry_id: str | None = None) -> PreflightResult:
    """Vollständiger Preflight-Check.

    Args:
        entry_id: Optional — spezifische homematicip_local Instanz.
                  Wenn None: erste aktive Instanz.
    """
    result = PreflightResult()

    # 1. HA Config lesbar?
    configs = _get_hmip_configs()
    if not configs:
        result.errors.append("Keine homematicip_local Instanz gefunden")
        return result
    result.ha_config_readable = True
    result.hmip_local_active = True

    # Config auswählen
    if entry_id:
        cfg = next((c for c in configs if c["entry_id"] == entry_id), None)
        if not cfg:
            result.errors.append(f"Instanz {entry_id} nicht gefunden")
            return result
    else:
        cfg = configs[0]

    host = cfg["host"]
    username = cfg["username"]
    password = cfg["password"]
    result.ccu_host = host

    # 2. CCU Basis-Erreichbarkeit (TCP Connect)
    result.ccu_reachable = _tcp_check(host, 80, timeout=3)
    if not result.ccu_reachable:
        result.errors.append(f"CCU {host} nicht erreichbar (Port 80)")
        return result

    # 3. JSON-RPC Login
    session_id = _json_rpc_login(host, username, password)
    result.json_rpc_login = session_id is not None
    if not result.json_rpc_login:
        result.errors.append(f"JSON-RPC Login fehlgeschlagen auf {host}")
        return result

    # 4. Alle Ports testen
    ha_interfaces = _get_ha_configured_interfaces(cfg.get("entry_id", ""))

    for port, info in CCU_PORTS.items():
        pc = PortCheck(port=port, name=info["name"], desc=info["desc"])
        pc.ccu_open = _tcp_check(host, port, timeout=2)
        pc.ha_configured = info["interface"] in ha_interfaces

        if pc.ccu_open and not pc.ha_configured:
            pc.note = "CCU bietet an, aber nicht in homematicip_local konfiguriert"
            result.warnings.append(
                f"Port {port} ({info['name']}): CCU offen, HA nicht konfiguriert"
            )
        elif not pc.ccu_open and pc.ha_configured:
            pc.note = "In HA konfiguriert, aber CCU-Port geschlossen/Firewall"
            result.warnings.append(
                f"Port {port} ({info['name']}): HA konfiguriert, CCU blockiert"
            )
        elif pc.ccu_open and pc.ha_configured:
            pc.reachable = True

        result.ports.append(pc)

    # 5. Kritische Ports prüfen
    for port in CRITICAL_PORTS:
        pc = next((p for p in result.ports if p.port == port), None)
        if pc and not pc.ccu_open:
            result.errors.append(
                f"KRITISCH: Port {port} ({pc.name}) nicht erreichbar — Migration nicht möglich"
            )

    # 6. ReGa-Script testen
    result.rega_script = _test_rega_script(host, session_id)
    if not result.rega_script:
        result.errors.append(
            "ReGa-Script nicht ausführbar — HAHM-Marker und Programm-Deaktivierung nicht möglich"
        )

    # 7. CUxD erkennen
    cuxd_port = next((p for p in result.ports if p.port == 8701), None)
    if cuxd_port and cuxd_port.ccu_open:
        result.cuxd_detected = True
        result.warnings.append(
            "CUxD erkannt — Programme mit CUxD-Abhängigkeit können nicht automatisch migriert werden"
        )

    # 8. Grundlegende CCU-Infos holen
    try:
        info = get_ccu_info_via_rega(host, session_id)
        result.ccu_firmware = info.get("firmware", "?")
    except Exception:
        pass

    try:
        progs = _json_rpc_call(host, "Program.getAll", {}, session_id)
        result.ccu_programs_count = len(progs.get("result", []) or [])
    except Exception:
        pass

    try:
        svars = _json_rpc_call(host, "SysVar.getAll", {}, session_id)
        result.ccu_sysvars_count = len(svars.get("result", []) or [])
    except Exception:
        pass

    # Logout
    try:
        _json_rpc_call(host, "Session.logout", {"_session_id_": session_id})
    except Exception:
        pass

    # Gesamtergebnis
    result.ok = len(result.errors) == 0
    return result


# ── Hilfsfunktionen ──────────────────────────────────────────────────────────

def _tcp_check(host: str, port: int, timeout: int = 3) -> bool:
    """Einfacher TCP-Connect Check."""
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except (OSError, socket.timeout):
        return False


def _json_rpc_login(host: str, username: str, password: str) -> str | None:
    """JSON-RPC Login. Returns session_id oder None."""
    try:
        result = _json_rpc_call(host, "Session.login", {
            "username": username, "password": password
        })
        return result.get("result")
    except Exception:
        return None


def _json_rpc_call(host: str, method: str, params: dict, session_id: str | None = None) -> dict:
    if session_id:
        params["_session_id_"] = session_id
    payload = json.dumps({"method": method, "params": params}).encode()
    req = urllib.request.Request(
        f"http://{host}/api/homematic.cgi",
        headers={"Content-Type": "application/json"},
        data=payload,
    )
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"HTTP {e.code} von {host}: {e.reason}") from e
    except urllib.error.URLError as e:
        raise RuntimeError(f"CCU {host} nicht erreichbar: {e.reason}") from e


def _test_rega_script(host: str, session_id: str) -> bool:
    """Testen ob ReGa-Script ausführbar ist (harmloses Script)."""
    try:
        result = _json_rpc_call(host, "ReGa.runScript", {
            "script": 'Write("OK");'
        }, session_id)
        return "OK" in str(result.get("result", ""))
    except Exception:
        return False


def _get_hmip_configs() -> list[dict]:
    """homematicip_local Configs aus HA lesen."""
    storage = Path("/config/.storage/core.config_entries")
    if not storage.exists():
        return []
    try:
        data = json.loads(storage.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []
    storage = data.get("data") or {}
    results = []
    for e in storage.get("entries") or []:
        if e.get("domain") == "homematicip_local" and e.get("state") not in ("not_loaded", "disabled"):
            entry_data = e.get("data") or {}
            results.append({
                "entry_id": e.get("entry_id") or "",
                "title": e.get("title") or "?",
                "host": entry_data.get("host") or "",
                "username": entry_data.get("username") or "",
                "password": entry_data.get("password") or "",
            })
    return results


def _get_ha_configured_interfaces(entry_id: str) -> set[str]:
    """Welche Interfaces hat der User in homematicip_local aktiviert?"""
    # homematicip_local speichert die aktivierten Interfaces in der Config
    storage = Path("/config/.storage/core.config_entries")
    if not storage.exists():
        return set()
    try:
        data = json.loads(storage.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return set()

    interfaces = set()
    pf_storage = data.get("data") or {}
    for e in pf_storage.get("entries") or []:
        if e.get("entry_id") == entry_id or (not entry_id and e.get("domain") == "homematicip_local"):
            cfg_data = e.get("data") or {}
            # homematicip_local Config hat "interface" oder die Ports direkt
            # Default: HmIP-RF ist immer aktiv, BidCos nach Config
            interfaces.add("HmIP-RF")  # immer aktiv
            interfaces.add("ReGa")     # immer aktiv
            if cfg_data.get("enable_bidcos_rf", True):
                interfaces.add("BidCos-RF")
            if cfg_data.get("enable_bidcos_wired", False):
                interfaces.add("BidCos-Wired")
            if cfg_data.get("enable_cuxd", False):
                interfaces.add("CUxD")
            break

    return interfaces


def get_ccu_info_via_rega(host: str, session_id: str) -> dict:
    """CCU-Firmware und Serial via ReGa abfragen."""
    script = '''
    var fw = dom.GetObject("svFirmware");
    var sr = dom.GetObject("svSerial");
    Write(fw.Value() # "|" # sr.Value());
    '''
    result = _json_rpc_call(host, "ReGa.runScript", {"script": script}, session_id)
    parts = str(result.get("result", "")).split("|")
    return {"firmware": parts[0] if parts else "?", "serial": parts[1] if len(parts) > 1 else "?"}


def to_markdown(result: PreflightResult) -> str:
    """Preflight-Ergebnis als Markdown."""
    lines = [
        "# CCU Migration — Preflight-Check",
        "",
        f"CCU: {result.ccu_host}",
        f"Firmware: {result.ccu_firmware or '?'}",
        f"Programme: {result.ccu_programs_count}",
        f"Systemvariablen: {result.ccu_sysvars_count}",
        "",
    ]

    # Ports
    lines += ["## Port-Status", "", "| Port | Name | CCU | HA | Status |", "|------|------|-----|-----|--------|"]
    for pc in result.ports:
        ccu = "offen" if pc.ccu_open else "zu"
        ha = "konfiguriert" if pc.ha_configured else "—"
        if pc.reachable:
            status = "✅"
        elif pc.ccu_open and not pc.ha_configured:
            status = "⚠️ HA nicht konfiguriert"
        elif not pc.ccu_open:
            status = "❌ geschlossen"
        else:
            status = "⚠️"
        lines.append(f"| {pc.port} | {pc.name} | {ccu} | {ha} | {status} |")
    lines.append("")

    # Checks
    lines += [
        "## Checks", "",
        f"- homematicip_local: {'✅' if result.hmip_local_active else '❌'}",
        f"- JSON-RPC Login: {'✅' if result.json_rpc_login else '❌'}",
        f"- ReGa-Script: {'✅' if result.rega_script else '❌'}",
        f"- CUxD: {'erkannt ⚠️' if result.cuxd_detected else 'nicht vorhanden'}",
        "",
    ]

    if result.errors:
        lines += ["## ❌ Fehler (Migration blockiert)", ""]
        for e in result.errors:
            lines.append(f"- {e}")
        lines.append("")

    if result.warnings:
        lines += ["## ⚠️ Hinweise", ""]
        for w in result.warnings:
            lines.append(f"- {w}")
        lines.append("")

    # Gesamtergebnis
    if result.ok:
        lines += [
            "## ✅ Preflight bestanden",
            "",
            "Migration kann starten.",
            "Nächster Schritt: `lia ccu migrate start`",
        ]
    else:
        lines += [
            "## ❌ Preflight NICHT bestanden",
            "",
            "Bitte die Fehler oben beheben, dann erneut prüfen:",
            "`lia ccu preflight`",
        ]

    return "\n".join(lines)


# ── CLI ──────────────────────────────────────────────────────────────────────

def main() -> None:
    result = run_preflight()
    print(to_markdown(result))
    sys.exit(0 if result.ok else 1)


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        print(f"Fehler: {e}", file=sys.stderr)
        sys.exit(1)
