#!/usr/bin/env python3
"""lia_heating_card_setup.py — Deterministisches Heizungs-Setup fuer lily-agent.
Gleicher Input → gleiches Ergebnis auf allen Systemen.
Spec: HEATING_SETUP_SPEC.md v1.1
"""

import json
import os
import sys
import hashlib
import shutil
import time
import urllib.request
from pathlib import Path

# ── Konstanten ──────────────────────────────────────────────

SUPERVISOR_TOKEN = os.environ.get("SUPERVISOR_TOKEN", "")
API_BASE = "http://supervisor/core/api"
CARD_SOURCE = "/config/.lily-agent/frontend/lily-hmip-schedule-card.js"
CARD_DEST = "/config/www/custom-cards/lily-hmip-schedule-card.js"
RESOURCE_PATH = "/local/custom-cards/lily-hmip-schedule-card.js"
DASHBOARD_SLUG = "heizung-wochenprogramme"
DASHBOARD_TITLE = "Heizung Wochenprogramme"
IGNORED_FILE = "/config/.lily-agent/heating_ignored.json"
LIA_MANAGED_DASHBOARD = "heating_v1"
LIA_MANAGED_CARD = "heizung_preview"
WS_TIMEOUT = 30


# ── API Helpers ─────────────────────────────────────────────

def api_get(path):
    """GET request to HA API."""
    req = urllib.request.Request(
        f"{API_BASE}/{path}",
        headers={"Authorization": f"Bearer {SUPERVISOR_TOKEN}", "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=WS_TIMEOUT) as resp:
        return json.load(resp)


# ── WebSocket Helper ────────────────────────────────────────

import asyncio

_ws_msg_id = 0

async def _ws_session(calls):
    """Oeffne eine WS-Session, fuehre alle Calls aus, schliesse.
    calls = Liste von dicts mit {type: ..., ...}
    Gibt Liste von Ergebnissen zurueck."""
    global _ws_msg_id
    try:
        import aiohttp
    except ImportError:
        print("  FEHLER: aiohttp nicht verfuegbar.")
        print("  In HAOS ist aiohttp vorinstalliert — falls nicht: pip install aiohttp")
        raise RuntimeError("aiohttp nicht verfuegbar")

    results = []
    async with aiohttp.ClientSession() as session:
        async with session.ws_connect("ws://supervisor/core/websocket") as ws:
            # Auth
            await ws.receive_json()  # auth_required
            await ws.send_json({"type": "auth", "access_token": SUPERVISOR_TOKEN})
            auth = await ws.receive_json()
            if auth.get("type") != "auth_ok":
                raise RuntimeError(f"WS Auth failed: {auth}")

            for call in calls:
                _ws_msg_id += 1
                call["id"] = _ws_msg_id
                await ws.send_json(call)
                resp = await asyncio.wait_for(ws.receive_json(), timeout=WS_TIMEOUT)
                results.append(resp)
    return results


def ws_call_single(msg_type, **kwargs):
    """Einzelner synchroner WebSocket-Call."""
    payload = {"type": msg_type, **kwargs}
    results = asyncio.run(_ws_session([payload]))
    return results[0] if results else None


def ws_call_batch(calls):
    """Mehrere WebSocket-Calls in einer Session."""
    return asyncio.run(_ws_session(calls))


# ── Konkrete WS-Funktionen ─────────────────────────────────

def ws_list_dashboards():
    """Alle Dashboards auflisten."""
    resp = ws_call_single("lovelace/dashboards/list")
    return resp.get("result", []) if resp and resp.get("success") else []


def ws_get_dashboard_config(url_path):
    """Dashboard-Config lesen."""
    resp = ws_call_single("lovelace/config", url_path=url_path)
    if resp and resp.get("success"):
        return resp.get("result", {})
    return None


def ws_create_dashboard(url_path, title, icon="mdi:radiator"):
    """Neues Dashboard erstellen."""
    resp = ws_call_single("lovelace/dashboards/create",
                          url_path=url_path, title=title, icon=icon,
                          mode="storage", require_admin=False, show_in_sidebar=True)
    return resp and resp.get("success", False)


def ws_delete_dashboard(url_path):
    """Dashboard loeschen (per Dashboard-ID)."""
    dashboards = ws_list_dashboards()
    for d in dashboards:
        if d.get("url_path") == url_path:
            resp = ws_call_single("lovelace/dashboards/delete", dashboard_id=d["id"])
            return resp and resp.get("success", False)
    return False


def ws_save_dashboard_config(url_path, config):
    """Dashboard-Config speichern."""
    resp = ws_call_single("lovelace/config/save", url_path=url_path, config=config)
    return resp and resp.get("success", False)


def ws_list_resources():
    """Lovelace Resources auflisten."""
    resp = ws_call_single("lovelace/resources")
    return resp.get("result", []) if resp and resp.get("success") else []


def ws_create_resource(url, res_type="module"):
    """Resource erstellen."""
    resp = ws_call_single("lovelace/resources/create", url=url, res_type=res_type)
    return resp and resp.get("success", False)


def ws_update_resource(resource_id, url):
    """Resource URL updaten."""
    resp = ws_call_single("lovelace/resources/update", resource_id=resource_id, url=url)
    return resp and resp.get("success", False)


def ws_update_device_area(device_id, area_id):
    """Device einer Area zuordnen."""
    resp = ws_call_single("config/device_registry/update", device_id=device_id, area_id=area_id)
    return resp and resp.get("success", False)


def ws_create_area(name):
    """Neue Area erstellen, gibt area_id zurueck."""
    resp = ws_call_single("config/area_registry/create", name=name)
    if resp and resp.get("success"):
        return resp.get("result", {}).get("area_id")
    return None


def normalize_resource_url(url):
    """URL normalisieren fuer Vergleiche."""
    url = url.strip()
    url = url.split("?")[0]  # Query-String abtrennen
    url = url.replace("\\", "/")
    while "//" in url[1:]:  # Doppel-Slashes (aber nicht am Anfang)
        url = url[0] + url[1:].replace("//", "/")
    if not url.startswith("/"):
        url = "/" + url
    return url


# ── Phase 0: Preflight ─────────────────────────────────────

def preflight():
    """Pruefe Voraussetzungen."""
    if not SUPERVISOR_TOKEN:
        print("FEHLER: Kein SUPERVISOR_TOKEN. Dieser Befehl muss im HA Add-on laufen.")
        return False

    # HA Running?
    for attempt in range(12):  # max 60s
        try:
            result = api_get("")
            if result and result.get("message") == "API running.":
                break
        except Exception:
            pass
        if attempt < 11:
            time.sleep(5)
    else:
        print("FEHLER: HA API nicht erreichbar nach 60s.")
        return False

    # Lovelace-Mode pruefen (Storage statt YAML)
    try:
        resp = ws_call_single("lovelace/dashboards/list")
        if not resp or not resp.get("success"):
            err_code = resp.get("error", {}).get("code", "") if resp else ""
            print(f"FEHLER: Lovelace Dashboard API nicht verfuegbar (Code: {err_code}).")
            print("  Moeglicherweise YAML-Mode aktiv. Setup braucht Storage-Mode.")
            return False
    except Exception as e:
        print(f"FEHLER: WebSocket nicht erreichbar: {e}")
        return False

    # Verzeichnisse
    os.makedirs("/config/www/custom-cards", exist_ok=True)

    print("  Preflight OK")
    return True


# ── Phase 1: Scan ──────────────────────────────────────────

def scan_entities():
    """Finde alle climate.* mit schedule_data von homematicip_local."""
    states = api_get("states")
    if not isinstance(states, list):
        print("  FEHLER: HA API lieferte kein gültiges States-Array.")
        return []
    candidates = []

    # Entity Registry laden fuer Integration-Filter
    try:
        ent_reg = _load_registry("/config/.storage/core.entity_registry")
        hmip_entities = set()
        for ent in ent_reg.get("data", {}).get("entities", []):
            if ent.get("platform") == "homematicip_local":
                hmip_entities.add(ent.get("entity_id", ""))
        if not hmip_entities:
            print("  WARNUNG: Keine homematicip_local Entities in der Registry.")
    except Exception as e:
        print(f"  FEHLER: Entity Registry nicht lesbar: {e}")
        print("  Abbruch — ohne Registry kein sicherer Scan.")
        return []

    for s in states:
        eid = s.get("entity_id", "")
        if not eid.startswith("climate."):
            continue
        attrs = s.get("attributes", {}) or {}
        if "schedule_data" not in attrs:
            continue
        # Integration-Filter: nur homematicip_local
        if hmip_entities is not None and eid not in hmip_entities:
            continue

        candidates.append({
            "entity_id": eid,
            "state": s.get("state", "?"),
            "friendly_name": attrs.get("friendly_name", eid),
            "model": attrs.get("model", "?"),
            "current_temperature": attrs.get("current_temperature"),
            "temperature": attrs.get("temperature"),
            "current_schedule_profile": attrs.get("current_schedule_profile", "?"),
            "address": attrs.get("address", ""),
            "schedule_data": attrs.get("schedule_data"),
        })

    if not candidates:
        print("  Keine climate Entities mit schedule_data gefunden.")
        return []

    print(f"  {len(candidates)} climate Entities mit schedule_data gefunden.")
    return candidates


# ── Phase 1: Filter ────────────────────────────────────────

def filter_entities(candidates):
    """Filtere disabled, unavailable, Kuehlschrank-Verdacht."""
    filtered = []

    for c in candidates:
        # Unavailable warnen
        if c["state"] in ("unavailable", "unknown"):
            print(f"\n  {c['friendly_name']} ist nicht erreichbar (state: {c['state']}).")
            choice = ask_user("Trotzdem aufnehmen?", [
                "Ja — wird spaeter verfuegbar",
                "Nein — ueberspringen",
            ])
            if choice == 2:
                continue

        # Kuehlschrank-Verdacht
        temp = c.get("current_temperature")
        if temp is not None and isinstance(temp, (int, float)) and temp < 10:
            print(f"\n  {c['friendly_name']} zeigt {temp}°C.")
            choice = ask_user("Ist das ein Kuehlschrank/Sensor?", [
                "Ja — rausfiltern",
                "Nein — ist eine Heizung",
            ])
            if choice == 1:
                continue

        filtered.append(c)

    print(f"  {len(filtered)} Entities nach Filter.")
    return filtered


# ── Phase 1: Area Check ────────────────────────────────────

def area_check(candidates):
    """Pruefe Area-Zuordnung, sammle fehlende (kein Write!)."""
    # Lade Device + Area Registry
    try:
        dev_reg = _load_registry("/config/.storage/core.device_registry")
        area_reg = _load_registry("/config/.storage/core.area_registry")
        ent_reg = _load_registry("/config/.storage/core.entity_registry")
    except Exception as e:
        print(f"  WARNUNG: Registry nicht lesbar: {e}")
        return candidates, []

    # Area-ID → Name Mapping
    areas = {a["id"]: a["name"] for a in area_reg.get("data", {}).get("areas", [])}

    # Entity → Device → Area Mapping
    ent_to_device = {}
    for ent in ent_reg.get("data", {}).get("entities", []):
        if ent.get("entity_id"):
            ent_to_device[ent["entity_id"]] = {
                "device_id": ent.get("device_id"),
                "area_id": ent.get("area_id"),
                "disabled_by": ent.get("disabled_by"),
            }

    dev_to_area = {}
    for dev in dev_reg.get("data", {}).get("devices", []):
        dev_to_area[dev["id"]] = dev.get("area_id")

    area_assignments = []  # (entity_id, device_id, area_id) — fuer spaeteres Write

    for c in candidates:
        eid = c["entity_id"]
        ent_info = ent_to_device.get(eid, {})

        # Skip disabled
        if ent_info.get("disabled_by"):
            continue

        # Entity-Area > Device-Area
        area_id = ent_info.get("area_id")
        if not area_id:
            device_id = ent_info.get("device_id")
            if device_id:
                area_id = dev_to_area.get(device_id)

        if area_id and area_id in areas:
            c["area_name"] = areas[area_id]
            c["area_id"] = area_id
        else:
            # Keine Area — User fragen
            print(f"\n  {c['friendly_name']} ist keinem Raum zugeordnet.")
            area_list = sorted(areas.values())
            options = area_list + ["Neuen Raum anlegen", "Ueberspringen"]
            choice = ask_user("Welcher Raum?", options)

            if choice == len(options):  # Ueberspringen
                c["_skip"] = True
                continue
            elif choice == len(options) - 1:  # Neuer Raum
                name = input("  Raumname eingeben: ").strip()
                if not name or len(name) > 50:
                    c["_skip"] = True
                    continue
                c["area_name"] = name
                c["_new_area"] = True
                area_assignments.append({
                    "entity_id": eid,
                    "device_id": ent_info.get("device_id"),
                    "area_name": name,
                    "action": "create_and_assign",
                })
            else:
                selected_area = area_list[choice - 1]
                c["area_name"] = selected_area
                # Finde area_id
                for aid, aname in areas.items():
                    if aname == selected_area:
                        c["area_id"] = aid
                        break
                area_assignments.append({
                    "entity_id": eid,
                    "device_id": ent_info.get("device_id"),
                    "area_id": c.get("area_id"),
                    "action": "assign",
                })

    # Entferne uebersprungene
    candidates = [c for c in candidates if not c.get("_skip")]
    return candidates, area_assignments


# ── Phase 1: Classify ──────────────────────────────────────

def classify_entities(candidates):
    """Klassifiziere: Heizgruppe, SCTHD, WTH standalone."""
    for c in candidates:
        model = (c.get("model") or "").upper()
        if "HEATING" in model or "INT000" in c["entity_id"].upper():
            c["type"] = "heating_group"
        elif "SCTHD" in model:
            c["type"] = "scthd"
        elif "WTH" in model or "STH" in model:
            c["type"] = "wth"
        else:
            c["type"] = "unknown"

    # Dedupe pro Area: Prioritaet Heizgruppe > SCTHD > WTH
    area_map = {}
    prio = {"heating_group": 3, "scthd": 2, "wth": 1, "unknown": 0}
    for c in candidates:
        area = c.get("area_name", c["entity_id"])
        existing = area_map.get(area)
        if not existing or prio.get(c["type"], 0) > prio.get(existing["type"], 0):
            area_map[area] = c

    deduped = sorted(area_map.values(), key=lambda c: c.get("area_name", ""))
    if len(deduped) < len(candidates):
        print(f"  Dedupe: {len(candidates)} → {len(deduped)} (pro Raum nur ein Schedule-Objekt)")

    return deduped


# ── Phase 2: Prepare ───────────────────────────────────────

def prepare_dashboard(entities):
    """Baue Dashboard-Config im Speicher."""
    schedule_cards = []
    for e in entities:
        schedule_cards.append({
            "type": "custom:lily-hmip-schedule-card",
            "entity": e["entity_id"],
            "title": e.get("area_name", e["friendly_name"]),
        })

    # View 2: Raumuebersicht (Thermostat + Sensoren pro Raum)
    room_cards = []
    for e in entities:
        eid = e["entity_id"]
        prefix = eid.replace("climate.", "sensor.") if eid.startswith("climate.") else eid
        room_cards.append({"type": "heading", "heading": e.get("area_name", e["friendly_name"]), "heading_style": "title"})
        room_cards.append({
            "type": "thermostat", "entity": eid, "name": "Heizung",
            "show_current_as_primary": True,
            "features": [{"type": "climate-hvac-modes"}],
            "grid_options": {"columns": "full"},
        })
        # Sensoren (Feuchtigkeit, Taupunkt, Ventil) — Suffix-basiert
        for suffix, name in [("_luftfeuchtigkeit", "Luftfeuchtigkeit"), ("_taupunkt", "Taupunkt"), ("_ventil_offnungsgrad", "Ventil-Oeffnungsgrad")]:
            sensor_id = f"{prefix}{suffix}"
            room_cards.append({
                "type": "tile", "entity": sensor_id, "name": name,
                "features_position": "bottom", "vertical": False,
            })

    config = {
        "views": [
            {
                "title": "Wochenprogramme",
                "path": "wochenprogramme",
                "icon": "mdi:calendar-clock",
                "cards": schedule_cards,
            },
            {
                "title": "Raumuebersicht",
                "path": "raeume",
                "icon": "mdi:radiator",
                "cards": room_cards,
            },
        ],
        "lia_managed": LIA_MANAGED_DASHBOARD,
    }

    return config


# ── Phase 3: Deploy Card ───────────────────────────────────

def deploy_card():
    """Kopiere Card nach www/custom-cards/."""
    if not os.path.exists(CARD_SOURCE):
        print(f"  FEHLER: Card-Quelle nicht gefunden: {CARD_SOURCE}")
        return False

    os.makedirs(os.path.dirname(CARD_DEST), exist_ok=True)
    shutil.copy2(CARD_SOURCE, CARD_DEST)
    print(f"  Card deployed: {CARD_DEST}")
    return True


# ── Phase 3: Verify Card ──────────────────────────────────

def verify_card():
    """Pruefe Card auf Syntax und Klasse."""
    if not os.path.exists(CARD_DEST):
        return False, "Datei fehlt"

    size = os.path.getsize(CARD_DEST)
    if size == 0:
        return False, "Datei ist leer"

    with open(CARD_DEST, "r", encoding="utf-8") as f:
        content = f.read()
    if "customElements.define" not in content:
        return False, "customElements.define fehlt"
    if "LilyHmipScheduleCard" not in content:
        return False, "Klasse LilyHmipScheduleCard fehlt"

    print(f"  Card verifiziert: {size} Bytes, OK")
    return True, "OK"


def card_md5():
    """MD5 der deployed Card."""
    if not os.path.exists(CARD_DEST):
        return ""
    with open(CARD_DEST, "rb") as f:
        h = hashlib.md5(f.read()).hexdigest()[:8]
    return h


# ── Helpers ────────────────────────────────────────────────

def ask_user(question, options):
    """Zeige nummerierte Optionen, akzeptiere Nummer oder Freitext."""
    print(f"\n  {question}")
    for i, opt in enumerate(options, 1):
        print(f"    {i}. {opt}")
    while True:
        answer = input("  > ").strip()
        # Nummer?
        try:
            num = int(answer)
            if 1 <= num <= len(options):
                return num
        except ValueError:
            pass
        # Freitext → versuche zu matchen (leerer Input wird abgelehnt)
        if answer:
            for i, opt in enumerate(options, 1):
                if answer.lower() in opt.lower():
                    return i
        print(f"    Bitte 1-{len(options)} eingeben.")


def _load_registry(path):
    """Lade eine HA .storage Registry-Datei."""
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def load_ignored():
    """Lade Ignore-Liste."""
    if os.path.exists(IGNORED_FILE):
        with open(IGNORED_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    return {"ignored_entities": [], "ignored_areas": []}


def save_ignored(data):
    """Speichere Ignore-Liste."""
    os.makedirs(os.path.dirname(IGNORED_FILE), exist_ok=True)
    with open(IGNORED_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)


# ── Main: setup ────────────────────────────────────────────

def cmd_setup():
    """Komplettes Heating Setup."""
    print("\n=== HmIP Heating Setup ===\n")

    # Phase 0
    if not preflight():
        return 1

    # Phase 1: Scan
    print("\n--- Phase 1: Scan ---")
    candidates = scan_entities()
    if not candidates:
        return 0

    # Phase 1: Filter
    print("\n--- Phase 1: Filter ---")
    candidates = filter_entities(candidates)
    if not candidates:
        print("  Keine Entities nach Filter.")
        return 0

    # Phase 1: Area Check
    print("\n--- Phase 1: Area Check ---")
    candidates, area_assignments = area_check(candidates)
    if not candidates:
        print("  Keine Entities nach Area Check.")
        return 0

    # Phase 1: Classify
    print("\n--- Phase 1: Classify ---")
    candidates = classify_entities(candidates)

    # Zusammenfassung vor Write
    print("\n--- Zusammenfassung ---")
    print(f"  {len(candidates)} Raeume werden eingerichtet:")
    for c in candidates:
        print(f"    {c.get('area_name', '?'):20s} | {c['entity_id'][:50]:50s} | {c['type']}")

    if area_assignments:
        print(f"\n  {len(area_assignments)} Area-Zuordnungen werden geschrieben.")

    # Phase 2: Prepare
    print("\n--- Phase 2: Prepare ---")
    dashboard_config = prepare_dashboard(candidates)
    print(f"  Dashboard: {len(dashboard_config['views'][0]['cards'])} Cards")

    # Phase 3: Deploy
    print("\n--- Phase 3: Deploy ---")

    # Area-Writes
    if area_assignments:
        print(f"  Schreibe {len(area_assignments)} Area-Zuordnungen...")
        for a in area_assignments:
            try:
                if a["action"] == "create_and_assign":
                    new_area_id = ws_create_area(a["area_name"])
                    if new_area_id and a.get("device_id"):
                        if ws_update_device_area(a["device_id"], new_area_id):
                            print(f"    Raum '{a['area_name']}' erstellt + zugeordnet")
                        else:
                            print(f"    WARNUNG: Raum '{a['area_name']}' erstellt, Zuordnung fehlgeschlagen")
                    else:
                        print(f"    WARNUNG: Raum '{a['area_name']}' konnte nicht erstellt werden")
                elif a["action"] == "assign" and a.get("device_id") and a.get("area_id"):
                    if ws_update_device_area(a["device_id"], a["area_id"]):
                        print(f"    Zugeordnet: {a.get('area_id')}")
                    else:
                        print(f"    WARNUNG: Zuordnung fehlgeschlagen: {a.get('area_id')}")
            except Exception as e:
                print(f"    WARNUNG: Area-Zuordnung fehlgeschlagen: {e}")

    # Deploy Card
    if not deploy_card():
        return 1

    # Verify Card
    ok, msg = verify_card()
    if not ok:
        print(f"  Card defekt: {msg}. Versuche Reparatur...")
        deploy_card()
        ok, msg = verify_card()
        if not ok:
            print(f"  ABBRUCH: Card konnte nicht repariert werden: {msg}")
            return 1

    # Register Resource
    md5 = card_md5()
    resource_url = f"{RESOURCE_PATH}?v={md5}"
    print(f"  Resource-URL: {resource_url}")
    resources = ws_list_resources()
    existing = None
    for r in resources:
        if normalize_resource_url(r.get("url", "")) == normalize_resource_url(RESOURCE_PATH):
            existing = r
            break
    if existing:
        if not ws_update_resource(existing["id"], resource_url):
            print("  FEHLER: Resource konnte nicht aktualisiert werden.")
            return 1
        print(f"  Resource aktualisiert (ID: {existing['id']})")
    else:
        if not ws_create_resource(resource_url, "module"):
            print("  FEHLER: Resource konnte nicht registriert werden.")
            return 1
        print(f"  Resource registriert")

    # Save Dashboard
    print(f"  Dashboard '{DASHBOARD_SLUG}' wird erstellt...")
    dashboards = ws_list_dashboards()
    existing_db = None
    for d in dashboards:
        if d.get("url_path") == DASHBOARD_SLUG:
            existing_db = d
            break

    if existing_db:
        # Pruefen ob lia_managed
        old_config = ws_get_dashboard_config(DASHBOARD_SLUG)
        if old_config and old_config.get("lia_managed") == LIA_MANAGED_DASHBOARD:
            ws_delete_dashboard(DASHBOARD_SLUG)
            print(f"  Altes Dashboard geloescht (lia_managed)")
        else:
            choice = ask_user(f"Dashboard '{DASHBOARD_SLUG}' existiert aber wurde nicht von LIA erstellt.", [
                "Ueberschreiben",
                "Abbrechen",
            ])
            if choice == 2:
                print("  Abgebrochen.")
                return 0
            ws_delete_dashboard(DASHBOARD_SLUG)

    if not ws_create_dashboard(DASHBOARD_SLUG, DASHBOARD_TITLE, "mdi:radiator"):
        print("  FEHLER: Dashboard konnte nicht erstellt werden.")
        return 1
    if not ws_save_dashboard_config(DASHBOARD_SLUG, dashboard_config):
        print("  FEHLER: Dashboard-Config konnte nicht gespeichert werden.")
        return 1
    print(f"  Dashboard erstellt: /{DASHBOARD_SLUG}/wochenprogramme")

    # Phase 4: Summary
    print("\n--- Ergebnis ---")
    print(f"  Dashboard: /{DASHBOARD_SLUG}/wochenprogramme")
    print(f"  {len(candidates)} Raeume eingerichtet")
    print(f"  Browser: Ctrl+Shift+R fuer Cache-Refresh")

    if area_assignments:
        print(f"\n  Areas geaendert:")
        for a in area_assignments:
            print(f"    {a.get('area_name', '?')}")

    return 0


# ── Main: update ───────────────────────────────────────────

def cmd_update():
    """Card/Dashboard aktualisieren."""
    print("\n=== HmIP Heating Update ===\n")

    if not preflight():
        return 1

    changed = False

    # Card-Version pruefen
    if os.path.exists(CARD_SOURCE) and os.path.exists(CARD_DEST):
        with open(CARD_SOURCE, "rb") as f:
            src_md5 = hashlib.md5(f.read()).hexdigest()[:8]
        with open(CARD_DEST, "rb") as f:
            dst_md5 = hashlib.md5(f.read()).hexdigest()[:8]
        if src_md5 != dst_md5:
            print(f"  Card-Update: {dst_md5} → {src_md5}")
            deploy_card()
            ok, msg = verify_card()
            if ok:
                md5 = card_md5()
                resource_url = f"{RESOURCE_PATH}?v={md5}"
                resources = ws_list_resources()
                for r in resources:
                    if normalize_resource_url(r.get("url", "")) == normalize_resource_url(RESOURCE_PATH):
                        ws_update_resource(r["id"], resource_url)
                        print(f"  Resource aktualisiert: {resource_url}")
                        break
                changed = True
            else:
                print(f"  WARNUNG: Neue Card defekt: {msg}")
        else:
            print("  Card ist aktuell.")
    elif os.path.exists(CARD_SOURCE):
        print("  Card nicht deployed. Starte Deploy...")
        deploy_card()
        changed = True

    # Neue Entities pruefen
    candidates = scan_entities()
    if candidates:
        dashboard_config = ws_get_dashboard_config(DASHBOARD_SLUG)
        if dashboard_config:
            # Entities im Dashboard zaehlen
            existing_entities = set()
            for view in dashboard_config.get("views", []):
                for card in view.get("cards", []):
                    if card.get("entity"):
                        existing_entities.add(card["entity"])
            # Neue Entities?
            new_entities = [c for c in candidates if c["entity_id"] not in existing_entities]
            if new_entities:
                ignored = load_ignored()
                new_unignored = [c for c in new_entities
                                 if c["entity_id"] not in ignored.get("ignored_entities", [])]
                if new_unignored:
                    print(f"\n  {len(new_unignored)} neue Heizgruppe(n) erkannt:")
                    for c in new_unignored:
                        print(f"    {c['friendly_name']} ({c['entity_id'][:50]})")
                    choice = ask_user("Dashboard aktualisieren?", [
                        "Ja — Dashboard neu aufbauen",
                        "Nicht jetzt",
                        "Diese Entities dauerhaft ignorieren",
                    ])
                    if choice == 1:
                        changed = True
                    elif choice == 3:
                        for c in new_unignored:
                            ignored.setdefault("ignored_entities", []).append(c["entity_id"])
                        save_ignored(ignored)
                        print("  Ignoriert.")
            else:
                print("  Keine neuen Entities.")
        else:
            print("  Kein bestehendes Dashboard — bitte 'lia heating setup' ausfuehren.")

    if changed:
        print("\n  Dashboard wird neu aufgebaut...")
        # Clean rebuild
        candidates = filter_entities(candidates)
        candidates, _ = area_check(candidates)
        candidates = classify_entities(candidates)
        dashboard_config = prepare_dashboard(candidates)
        ws_delete_dashboard(DASHBOARD_SLUG)
        if not ws_create_dashboard(DASHBOARD_SLUG, DASHBOARD_TITLE, "mdi:radiator"):
            print("  FEHLER: Dashboard konnte nicht erstellt werden.")
            return 1
        if not ws_save_dashboard_config(DASHBOARD_SLUG, dashboard_config):
            print("  FEHLER: Dashboard-Config konnte nicht gespeichert werden.")
            return 1
        print(f"  Dashboard neu erstellt: /{DASHBOARD_SLUG}/wochenprogramme")
        print(f"  Browser: Ctrl+Shift+R fuer Cache-Refresh")
    else:
        print("\n  Alles aktuell. Keine Aenderungen.")

    return 0


# ── Main: scan ─────────────────────────────────────────────

def cmd_scan():
    """Nur scannen, kein Write."""
    print("\n=== HmIP Heating Scan ===\n")

    if not preflight():
        return 1

    candidates = scan_entities()
    if not candidates:
        return 0

    print(f"\n  {'Raum':<20s} | {'Entity':<50s} | {'Ist':>5s} | {'Soll':>5s} | {'Profil'}")
    print("  " + "-" * 95)
    for c in candidates:
        name = (c.get("friendly_name") or "?")[:20]
        eid = c["entity_id"][:50]
        ist = f"{c.get('current_temperature', '?')}°" if c.get("current_temperature") else "?"
        soll = f"{c.get('temperature', '?')}°" if c.get("temperature") else "?"
        profil = c.get("current_schedule_profile", "?")
        print(f"  {name:<20s} | {eid:<50s} | {ist:>5s} | {soll:>5s} | {profil}")

    return 0


# ── Entry Point ────────────────────────────────────────────

def main():
    if len(sys.argv) < 2:
        print("Usage: lia_heating_card_setup.py [setup|update|scan]")
        return 1

    cmd = sys.argv[1]
    if cmd == "setup":
        return cmd_setup()
    elif cmd == "update":
        return cmd_update()
    elif cmd == "scan":
        return cmd_scan()
    else:
        print(f"Unbekannter Befehl: {cmd}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
