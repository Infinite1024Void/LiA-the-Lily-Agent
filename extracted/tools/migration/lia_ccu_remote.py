#!/usr/bin/env python3
"""
lia_ccu_remote.py
Remote-Steuerung der CCU über JSON-RPC + ReGa-Script.

Der User muss sich NICHT in die CCU einloggen.
Alles läuft über die bestehende homematicip_local Verbindung.

Aktionen:
  - HAHM-Marker setzen (Sysvar-Beschreibung → "HAHM")
  - CCU-Programme deaktivieren (active = false)
  - CCU-Programme aktivieren (Rollback)
  - Systemvariablen-Wert lesen/schreiben
  - CCU-Info abfragen (Firmware, Geräte-Anzahl)

WICHTIG: Jede schreibende Aktion braucht vorher User-Bestätigung.
Transparenz → Fragen → Machen.
"""
from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path


def _json_rpc(host: str, method: str, params: dict, session_id: str | None = None,
              timeout: int = 15) -> dict:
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


def _rega_script(host: str, script: str, session_id: str, timeout: int = 15) -> str:
    """ReGa-Script auf der CCU ausführen. Returns Ergebnis-String."""
    result = _json_rpc(host, "ReGa.runScript", {"script": script}, session_id, timeout)
    return str(result.get("result", ""))


def login(host: str, username: str, password: str) -> str | None:
    """CCU Login. Returns session_id oder None bei Fehler."""
    try:
        result = _json_rpc(host, "Session.login", {"username": username, "password": password})
        sid = result.get("result")
        return sid if sid and sid != "" else None
    except (OSError, urllib.error.URLError, json.JSONDecodeError):
        return None


def logout(host: str, session_id: str) -> None:
    try:
        _json_rpc(host, "Session.logout", {"_session_id_": session_id}, timeout=5)
    except Exception:
        pass


# ── HAHM-Marker ─────────────────────────────────────────────────────────────

def set_hahm_marker(host: str, session_id: str, sysvar_name: str) -> tuple[bool, str]:
    """HAHM-Marker in der Beschreibung einer Systemvariable setzen.

    Setzt "HAHM" in die Beschreibung, ohne bestehende Beschreibung zu überschreiben.
    Returns: (success, message)
    """
    # Erst aktuelle Beschreibung lesen
    script = f'''
    var sv = dom.GetObject("{_escape_rega(sysvar_name)}");
    if (sv) {{
        var desc = sv.DPInfo();
        if (desc.Contains("HAHM")) {{
            Write("ALREADY");
        }} else {{
            if (desc.Length() > 0) {{
                sv.DPInfo(desc # " HAHM");
            }} else {{
                sv.DPInfo("HAHM");
            }}
            Write("SET");
        }}
    }} else {{
        Write("NOT_FOUND");
    }}
    '''
    try:
        result = _rega_script(host, script, session_id)
        if "ALREADY" in result:
            return True, f"HAHM bereits gesetzt bei '{sysvar_name}'"
        elif "SET" in result:
            return True, f"HAHM gesetzt bei '{sysvar_name}'"
        elif "NOT_FOUND" in result:
            return False, f"Systemvariable '{sysvar_name}' nicht gefunden"
        else:
            return False, f"Unerwartetes Ergebnis: {result}"
    except Exception as e:
        return False, f"Fehler bei HAHM-Marker für '{sysvar_name}': {e}"


def check_hahm_marker(host: str, session_id: str, sysvar_name: str) -> bool | None:
    """Prüfen ob HAHM-Marker gesetzt ist. None bei Fehler."""
    script = f'''
    var sv = dom.GetObject("{_escape_rega(sysvar_name)}");
    if (sv) {{
        if (sv.DPInfo().Contains("HAHM")) {{
            Write("YES");
        }} else {{
            Write("NO");
        }}
    }} else {{
        Write("NOT_FOUND");
    }}
    '''
    try:
        result = _rega_script(host, script, session_id)
        if "YES" in result:
            return True
        elif "NO" in result:
            return False
        return None
    except Exception:
        return None


def set_hahm_bulk(host: str, session_id: str, sysvar_names: list[str]) -> dict:
    """HAHM-Marker für mehrere Sysvars setzen.

    Returns: {set: [], already: [], failed: []}
    """
    results: dict = {"set": [], "already": [], "failed": []}
    for name in sysvar_names:
        ok, msg = set_hahm_marker(host, session_id, name)
        if ok and "bereits" in msg.lower():
            results["already"].append(name)
        elif ok:
            results["set"].append(name)
        else:
            results["failed"].append({"name": name, "error": msg})
    return results


# ── Programme Deaktivieren/Aktivieren ────────────────────────────────────────

def deactivate_program(host: str, session_id: str, program_name: str) -> tuple[bool, str]:
    """CCU-Programm deaktivieren (NICHT löschen).

    Returns: (success, message)
    """
    script = f'''
    var prg = dom.GetObject("{_escape_rega(program_name)}");
    if (prg) {{
        if (prg.Active()) {{
            prg.Active(false);
            Write("DEACTIVATED");
        }} else {{
            Write("ALREADY_INACTIVE");
        }}
    }} else {{
        Write("NOT_FOUND");
    }}
    '''
    try:
        result = _rega_script(host, script, session_id)
        if "DEACTIVATED" in result:
            return True, f"'{program_name}' deaktiviert"
        elif "ALREADY_INACTIVE" in result:
            return True, f"'{program_name}' war bereits inaktiv"
        elif "NOT_FOUND" in result:
            return False, f"Programm '{program_name}' nicht gefunden"
        else:
            return False, f"Unerwartetes Ergebnis: {result}"
    except Exception as e:
        return False, f"Fehler: {e}"


def activate_program(host: str, session_id: str, program_name: str) -> tuple[bool, str]:
    """CCU-Programm aktivieren (Rollback).

    Returns: (success, message)
    """
    script = f'''
    var prg = dom.GetObject("{_escape_rega(program_name)}");
    if (prg) {{
        prg.Active(true);
        Write("ACTIVATED");
    }} else {{
        Write("NOT_FOUND");
    }}
    '''
    try:
        result = _rega_script(host, script, session_id)
        if "ACTIVATED" in result:
            return True, f"'{program_name}' aktiviert (Rollback)"
        elif "NOT_FOUND" in result:
            return False, f"Programm '{program_name}' nicht gefunden"
        else:
            return False, f"Unerwartetes Ergebnis: {result}"
    except Exception as e:
        return False, f"Fehler: {e}"


def deactivate_programs_bulk(host: str, session_id: str, program_names: list[str]) -> dict:
    """Mehrere Programme deaktivieren.

    Returns: {deactivated: [], already: [], failed: []}
    """
    results: dict = {"deactivated": [], "already": [], "failed": []}
    for name in program_names:
        ok, msg = deactivate_program(host, session_id, name)
        if ok and "bereits" in msg.lower():
            results["already"].append(name)
        elif ok:
            results["deactivated"].append(name)
        else:
            results["failed"].append({"name": name, "error": msg})
    return results


# ── Hilfsfunktionen ──────────────────────────────────────────────────────────

def _escape_rega(s: str) -> str:
    """String für ReGa-Script escapen (Injection verhindern).

    Entfernt Control-Chars, escaped Quotes und Backslashes.
    Für maximale Sicherheit: IDs statt Namen verwenden wenn möglich.
    """
    # Alle Control-Chars < 0x20 entfernen
    cleaned = "".join(c for c in s if ord(c) >= 0x20)
    return cleaned.replace('\\', '\\\\').replace('"', '\\"')


def get_ccu_info(host: str, session_id: str) -> dict:
    """Grundlegende CCU-Infos abfragen."""
    info: dict = {}
    try:
        script = '''
        var sr = dom.GetObject("svSerial");
        var fw = dom.GetObject("svFirmware");
        Write(sr.Value() # "|" # fw.Value());
        '''
        result = _rega_script(host, script, session_id)
        parts = result.split("|")
        if len(parts) >= 2:
            info["serial"] = parts[0]
            info["firmware"] = parts[1]
    except Exception:
        pass
    return info


def clear_cache_and_restart_hint() -> str:
    """Hinweis für den User nach HAHM-Änderung."""
    return """HAHM-Marker wurden gesetzt. Damit HA die Änderungen sieht:

1. homematicip_local Cache leeren:
   → HA → Einstellungen → Integrationen → homematicip_local → Optionen → Cache leeren

2. Home Assistant neustarten:
   → HA → Einstellungen → System → Neustart

⚠️ Das bedeutet ~2 Minuten Downtime.

Soll ich das jetzt machen?
1. Ja, Cache leeren + Neustart
2. Nein, ich mache das später selbst"""
