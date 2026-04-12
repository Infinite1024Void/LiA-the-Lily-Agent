#!/usr/bin/env python3
"""
lia-registry-cleanup.py v2.0
Deletes entities from HA Entity Registry via WebSocket.
Input: /tmp/lia_cleanup_list.json (from lia-orphan-detect.py v2)

WARNUNG: Aenderungen sofort wirksam — kein Undo ohne Backup!
Auto-Backup: erstellt Kopie von core.entity_registry vor Loeschung.

Requirements: pip install websocket-client --break-system-packages
Usage: python3 /tmp/lia-registry-cleanup.py [--dry-run]
"""
from __future__ import annotations
import json, os, sys, shutil, time
from pathlib import Path

TOKEN = os.environ.get("SUPERVISOR_TOKEN", "")
if not TOKEN:
    print("ERROR: SUPERVISOR_TOKEN nicht gesetzt")
    sys.exit(1)

DRY_RUN = "--dry-run" in sys.argv
CANDIDATES = Path("/tmp/lia_cleanup_list.json")
RESULTS = Path("/tmp/lia_cleanup_results.json")

def main():
    print("=" * 60)
    print("  lia-registry-cleanup v2.0")
    if DRY_RUN:
        print("  MODE: DRY-RUN")
    print("=" * 60)

    if not CANDIDATES.exists():
        print(f"\n  ERROR: {CANDIDATES} nicht gefunden.")
        print(f"  → Erst: python3 /tmp/lia-orphan-detect.py")
        sys.exit(1)

    entity_ids = json.loads(CANDIDATES.read_text())
    if not isinstance(entity_ids, list):
        print(f"\n  ERROR: {CANDIDATES} enthaelt keine Liste.")
        sys.exit(1)
    # Handle both formats: list of strings or list of dicts
    if entity_ids and isinstance(entity_ids[0], dict):
        entity_ids = [e["entity_id"] for e in entity_ids]
    entity_ids = sorted(set(entity_ids))

    print(f"\n  {len(entity_ids)} Entities zu loeschen")
    if not entity_ids:
        print("  Nichts zu tun.")
        return

    # Preview
    print(f"\n  Vorschau (Top 10):")
    for eid in entity_ids[:10]:
        print(f"    DEL  {eid}")
    if len(entity_ids) > 10:
        print(f"    ... und {len(entity_ids) - 10} weitere")

    if DRY_RUN:
        print(f"\n  DRY-RUN: {len(entity_ids)} wuerden geloescht.")
        return

    # Confirm
    print(f"\n  {len(entity_ids)} Entities werden aus der Registry entfernt.")
    confirm = input("  Fortfahren? (ja/nein): ").strip().lower()
    if confirm not in ("ja", "j", "yes", "y"):
        print("  Abgebrochen.")
        return

    # Auto-Backup (L-ER-08 compliant)
    backup_dir = Path("/config/.lily-agent/pre-change")
    backup_dir.mkdir(parents=True, exist_ok=True)
    src = Path("/config/.storage/core.entity_registry")
    if src.exists():
        dst = backup_dir / f"core.entity_registry.{int(time.time())}"
        shutil.copy2(src, dst)
        print(f"\n  Backup: {dst}")

    # WebSocket connect
    try:
        import websocket
    except ImportError:
        print("\n  ERROR: websocket-client fehlt")
        print("  → pip install websocket-client --break-system-packages")
        sys.exit(1)

    print("\n  WebSocket verbinden...")
    ws = websocket.create_connection("ws://supervisor/core/websocket", timeout=30)
    try:
        msg = json.loads(ws.recv())
        if msg.get("type") != "auth_required":
            print(f"  ERROR: Expected auth_required, got {msg.get('type')}")
            sys.exit(1)

        ws.send(json.dumps({"type": "auth", "access_token": TOKEN}))
        msg = json.loads(ws.recv())
        if msg.get("type") != "auth_ok":
            print(f"  FEHLER: Authentifizierung fehlgeschlagen: {msg}")
            sys.exit(1)
        print("  Verbunden + authentifiziert")

        # Delete
        print(f"\n  Loesche {len(entity_ids)} Entities...")
        results = {"deleted": [], "failed": []}
        msg_id = 1

        for i, eid in enumerate(entity_ids):
            msg_id += 1
            ws.send(json.dumps({
                "id": msg_id,
                "type": "config/entity_registry/remove",
                "entity_id": eid,
            }))

            resp = json.loads(ws.recv())
            retries = 0
            while resp.get("id") != msg_id and retries < 5:
                resp = json.loads(ws.recv())
                retries += 1

            if resp.get("id") != msg_id:
                results["failed"].append({"entity_id": eid, "error": "no matching response after retries"})
                print(f"    FAIL  {eid}: no matching response after retries")
            elif resp.get("success"):
                results["deleted"].append(eid)
            else:
                err_obj = resp.get("error") or {}
                err = err_obj.get("message") or "unknown"
                results["failed"].append({"entity_id": eid, "error": err})
                print(f"    FAIL  {eid}: {err}")

            if (i + 1) % 50 == 0:
                print(f"    [{i+1}/{len(entity_ids)}] ...")
    finally:
        ws.close()

    # Summary
    print(f"\n  Ergebnis:")
    print(f"    Geloescht: {len(results['deleted'])}")
    print(f"    Fehler:    {len(results['failed'])}")

    RESULTS.write_text(json.dumps(results, indent=2))
    print(f"    Details: {RESULTS}")

    if results["deleted"]:
        print(f"\n  → ha automation reload (empfohlen)")

    print(f"\n{'=' * 60}")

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
