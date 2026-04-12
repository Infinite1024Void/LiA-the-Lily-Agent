#!/usr/bin/env python3
"""lia_refcheck.py — Entity consumer search for lily-agent

Finds all files that reference a given entity_id. Used for AP-11
consumer-check before rename/delete operations.

Usage:
  python3 lia_refcheck.py <entity_id>           # human output
  python3 lia_refcheck.py <entity_id> --json     # machine output

Exit 0 = no references. Exit 1 = references found (good — means entity is used).
"""
import json, os, sys, glob, re

CONFIG = "/config"

SEARCH_PATHS = [
    f"{CONFIG}/automations.yaml",
    f"{CONFIG}/scripts.yaml",
    f"{CONFIG}/scenes.yaml",
    f"{CONFIG}/configuration.yaml",
]
SEARCH_GLOBS = [
    f"{CONFIG}/packages/*.yaml",
    f"{CONFIG}/packages/**/*.yaml",
    f"{CONFIG}/automations/**/*.yaml",
    f"{CONFIG}/scripts/**/*.yaml",
    f"{CONFIG}/scenes/**/*.yaml",
    f"{CONFIG}/include/**/*.yaml",
    f"{CONFIG}/entities/**/*.yaml",
]


def find_references(entity_id):
    """Search for entity_id in all config files. Returns list of {file, lines}.

    Uses word-boundary matching to avoid false positives
    (e.g. light.kitchen must not match light.kitchen_sink).
    """
    results = []
    files = list(SEARCH_PATHS)
    for g in SEARCH_GLOBS:
        files.extend(glob.glob(g, recursive=True))

    # Deduplicate
    files = list(dict.fromkeys(f for f in files if os.path.isfile(f)))
    pattern = re.compile(r'(?<![a-zA-Z0-9_])' + re.escape(entity_id) + r'(?![a-zA-Z0-9_])')

    for filepath in files:
        try:
            matching_lines = []
            with open(filepath) as f:
                for i, line in enumerate(f, 1):
                    if pattern.search(line):
                        matching_lines.append(i)
            if matching_lines:
                results.append({
                    "file": filepath,
                    "lines": matching_lines,
                })
        except Exception as e:
            print(f"ERR: Datei nicht lesbar: {filepath} — {e}", file=sys.stderr)
            sys.exit(1)

    return results


def main():
    if len(sys.argv) < 2 or sys.argv[1] in ("-h", "--help"):
        print(__doc__)
        sys.exit(0)

    entity_id = sys.argv[1]
    json_output = "--json" in sys.argv
    refs = find_references(entity_id)

    if json_output:
        print(json.dumps({
            "entity_id": entity_id,
            "references": refs,
            "count": sum(len(r["lines"]) for r in refs),
        }, indent=2, ensure_ascii=False))
    else:
        total = sum(len(r["lines"]) for r in refs)
        print(f"lia refcheck: {entity_id}")
        if refs:
            print(f"  {total} Referenzen in {len(refs)} Dateien:\n")
            for r in refs:
                rel = r["file"].replace(CONFIG + "/", "")
                print(f"    {rel}: Zeile {', '.join(map(str, r['lines']))}")
            print(f"\n  ACHTUNG: Vor Rename/Loeschen alle Stellen aktualisieren!")
        else:
            print("  Keine Referenzen gefunden — Entity wird nirgends verwendet.")

    sys.exit(1 if refs else 0)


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
        # Activity Log
        try:
            import json as _j, datetime as _dt
            from pathlib import Path as _P
            _log = _P(os.environ.get("LIA_LOG_DIR", "/config/logs/lily-agent")) / "lia-activity.jsonl"
            _log.parent.mkdir(parents=True, exist_ok=True)
            with open(_log, "a") as _f:
                _f.write(_j.dumps({"ts": _dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                    "cmd": os.path.basename(__file__), "rc": 1,
                    "detail": {"error": str(_e)[:200]}}, ensure_ascii=False) + "\n")
        except Exception:
            pass
        sys.exit(1)
