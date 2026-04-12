#!/usr/bin/env python3
"""lia_yaml_write.py — Transactional comment-preserving YAML modifications.

Write process (all modes except dry-run):
  1. Backup original to pre-change/ (unique name: path-hash + nanoseconds)
  2. Write to temp file
  3. lia validate (YAML syntax + entity refs — rc=2 advisory, only rc=1 blocks)
  4. os.replace() temp → target  (atomic promote)
  5. ha core check against NEW state (validates actual HA config)
  6. On any failure: restore backup from step 1, exit 1

Modes:
  patch   — text-level search/replace (preserves everything, no YAML parsing)
  set     — set a specific key path to a value (round-trip, preserves comments)
  merge   — merge a YAML block into an existing file (round-trip)
  check   — verify ruamel.yaml availability

Usage:
  python3 lia_yaml_write.py patch <file> --search "old" --replace "new" [--dry-run]
  python3 lia_yaml_write.py set <file> --key "path.to.key" --value "val" [--dry-run]
  python3 lia_yaml_write.py merge <file> --block "yaml: block" [--dry-run]
  python3 lia_yaml_write.py check
"""
from __future__ import annotations
import os, sys, shutil, subprocess, time
from pathlib import Path

STATE_DIR = Path(os.environ.get("LIA_STATE_DIR", "/config/.lily-agent"))
BACKUP_DIR = STATE_DIR / "pre-change"
CONFIG_DIR = Path("/config")


def _git_stage(filepath: str) -> None:
    """Stage geänderte Datei für Session-Commit bei lia bye."""
    try:
        fpath = Path(filepath)
        if not str(fpath).startswith("/config/"):
            return
        rel = fpath.relative_to(CONFIG_DIR)

        # git init wenn noch kein Repo
        if not (CONFIG_DIR / ".git").is_dir():
            subprocess.run(["git", "init"],
                cwd=str(CONFIG_DIR), capture_output=True, timeout=5)
            subprocess.run(["git", "config", "user.name", "lily-agent"],
                cwd=str(CONFIG_DIR), capture_output=True, timeout=5)
            subprocess.run(["git", "config", "user.email", "lia@local"],
                cwd=str(CONFIG_DIR), capture_output=True, timeout=5)
            gi = CONFIG_DIR / ".gitignore"
            if not gi.exists():
                gi.write_text(
                    "*.db\n*.db-shm\n*.db-wal\n"
                    "secrets.yaml\n.storage/\n.cloud/\n"
                    "deps/\ntts/\nbackups/\n"
                    "home-assistant.log*\n"
                    ".lily-agent/\n.claude/\n"
                    "custom_components/\nwww/\nimage/\n"
                )

        # Nur stagen — Commit macht lia bye am Session-Ende
        subprocess.run(["git", "add", str(rel)],
            cwd=str(CONFIG_DIR), capture_output=True, timeout=5)
    except Exception:
        pass

_HAS_RUAMEL = False
try:
    from ruamel.yaml import YAML
    _HAS_RUAMEL = True
except ImportError:
    pass

# Path containment: only allow writes within /config (F-105)
_ALLOWED_ROOTS = [Path("/config"), Path("/tmp")]

def _check_path(filepath: str) -> None:
    """Validate filepath is within allowed roots. Raises SystemExit on violation."""
    p = Path(filepath)
    resolved = p.resolve()
    if not any(resolved == a or resolved.is_relative_to(a) for a in _ALLOWED_ROOTS):
        print(f"❌ Pfad ausserhalb erlaubter Verzeichnisse: {resolved}", file=sys.stderr)
        sys.exit(1)


def _backup(filepath: str) -> str:
    """Create uniquely-named backup before modification (F-006: path-hash + nanoseconds)."""
    src = Path(filepath)
    if not src.exists():
        return ""
    try:
        BACKUP_DIR.mkdir(parents=True, exist_ok=True)
        # Unique name: sanitized path prefix + nanosecond timestamp
        path_tag = str(src).replace("/", "_").lstrip("_")[-40:]
        ts = str(time.time_ns())
        dst = BACKUP_DIR / f"{path_tag}.{ts}"
        shutil.copy2(str(src), str(dst))
        return str(dst)
    except OSError as exc:
        print(f"❌ Backup fehlgeschlagen: {exc}", file=sys.stderr)
        sys.exit(1)


def _validate(filepath: str) -> tuple[bool, str]:
    """Run lia validate on file. Returns (ok, message).
    rc=0: pass, rc=1: BLOCKER (fail), rc=2: WARNING/INFO (advisory, pass).
    Fail-closed (P-01): tool not found or exception → fail unless LIA_ALLOW_NO_HA_CLI=1."""
    validate_tool = _find_tool("lia_validate.py")
    if not validate_tool:
        if os.environ.get("LIA_ALLOW_NO_HA_CLI") == "1":
            return True, "validate tool not found — explicitly allowed"
        return False, "validate tool not found — fail-closed (P-01)"
    try:
        result = subprocess.run(
            ["python3", validate_tool, filepath],
            capture_output=True, text=True, timeout=30
        )
        if result.returncode == 0:
            return True, "validate OK"
        if result.returncode == 2:
            # F-004: rc=2 = WARNING/INFO — advisory, do not block
            return True, f"validate advisory: {result.stdout.strip() or result.stderr.strip()}"
        return False, f"validate FAIL: {result.stdout.strip() or result.stderr.strip()}"
    except Exception as e:
        if os.environ.get("LIA_ALLOW_NO_HA_CLI") == "1":
            return True, f"validate skipped: {e}"
        return False, f"validate error — fail-closed (P-01): {e}"


def _ha_core_check() -> tuple[bool, str]:
    """Run ha core check. Returns (ok, message)."""
    try:
        result = subprocess.run(
            ["ha", "core", "check"],
            capture_output=True, text=True, timeout=60
        )
        if result.returncode == 0:
            return True, "ha core check OK"
        return False, f"ha core check FAIL: {result.stdout.strip() or result.stderr.strip()}"
    except FileNotFoundError:
        if os.environ.get("LIA_ALLOW_NO_HA_CLI") == "1":
            return True, "ha CLI not found — explicitly allowed"
        return False, "ha CLI not found"
    except Exception as e:
        if os.environ.get("LIA_ALLOW_NO_HA_CLI") == "1":
            return True, f"ha core check skipped: {e}"
        return False, f"ha core check unavailable: {e}"


def _find_tool(name: str) -> str | None:
    """Locate a lily-agent tool by name."""
    candidates = [
        Path("/usr/local/bin/lily-agent.d/tools") / name,
        STATE_DIR / "tools" / name,
        Path(__file__).parent / name,
    ]
    for p in candidates:
        if p.exists():
            return str(p)
    return None


def _transactional_write(filepath: str, new_content: str,
                         skip_validate: bool = False, skip_ha_check: bool = False,
                         mode: str = "write") -> dict:
    """
    Transactional write with staged validation:
    1. Backup original
    2. Write to temp file
    3. Validate temp (syntax/entity — F-004: rc=2 advisory, only rc=1 blocks)
    4. Promote temp → target (atomic)
    5. ha core check against NEW state (F-003 fix)
    6. Rollback from backup on failure
    """
    src = Path(filepath)
    backup = _backup(filepath)

    # Write to temp (unpredictable name)
    import tempfile
    fd, tmp_name = tempfile.mkstemp(dir=src.parent, suffix=".lia_tmp")
    tmp = Path(tmp_name)
    try:
        os.close(fd)
        tmp.write_text(new_content, encoding="utf-8")
    except Exception as e:
        return {"status": "error", "message": f"Temp write failed: {e}"}

    # Validate temp (syntax/entity check — rc=2 is advisory, only rc=1 blocks)
    if not skip_validate:
        ok, msg = _validate(str(tmp))
        if not ok:
            tmp.unlink(missing_ok=True)
            if backup:
                shutil.copy2(backup, filepath)
            return {"status": "error", "message": f"Validation failed: {msg}",
                    "backup": backup, "rolled_back": True}

    # Atomic promote FIRST — so ha core check validates the NEW state
    try:
        os.replace(str(tmp), filepath)
    except Exception as e:
        tmp.unlink(missing_ok=True)
        if backup:
            shutil.copy2(backup, filepath)
        return {"status": "error", "message": f"Promote failed: {e}",
                "backup": backup, "rolled_back": True}

    # ha core check against the now-live new content (F-003)
    # --force skips this: pre-existing HA config errors (e.g. missing scripts.yaml)
    # would block all writes even though the change itself is correct
    if not skip_ha_check:
        ok, msg = _ha_core_check()
        if not ok:
            if backup:
                shutil.copy2(backup, filepath)
            return {"status": "error", "message": f"ha core check failed — rolled back: {msg}",
                    "backup": backup, "rolled_back": True}

    # Stage für Session-Commit (lia bye committed gesammelt)
    _git_stage(filepath)
    return {"status": "ok", "backup": backup}


def patch_file(filepath: str, search: str, replace: str,
               dry_run: bool = False, force: bool = False) -> dict:
    """Text-level search/replace. Preserves all comments, formatting, order."""
    _check_path(filepath)
    path = Path(filepath)
    if not path.exists():
        return {"status": "error", "message": f"File not found: {filepath}"}

    content = path.read_text(encoding="utf-8", errors="replace")

    if search not in content:
        return {"status": "not_found", "message": f"Suchtext nicht gefunden in {filepath}"}

    count = content.count(search)
    new_content = content.replace(search, replace)

    if dry_run:
        return {"status": "dry_run", "changes": count,
                "preview": _diff_preview(search, replace)}

    result = _transactional_write(filepath, new_content, skip_ha_check=force, mode="patch")
    if result["status"] == "ok":
        result["changes"] = count
    return result


def set_key(filepath: str, key_path: str, value: str,
            dry_run: bool = False, force: bool = False) -> dict:
    """Set a specific YAML key using ruamel.yaml round-trip (preserves comments)."""
    _check_path(filepath)
    if not _HAS_RUAMEL:
        return {"status": "no_ruamel",
                "message": "ruamel.yaml not installed. Install: pip install ruamel.yaml --break-system-packages"}

    path = Path(filepath)
    if not path.exists():
        return {"status": "error", "message": f"File not found: {filepath}"}

    yaml = YAML()
    yaml.preserve_quotes = True

    try:
        with open(filepath, "r") as f:
            data = yaml.load(f)
    except Exception as e:
        return {"status": "error", "message": f"YAML parse error: {e}"}

    if data is None:
        return {"status": "error", "message": "Empty YAML file"}

    keys = key_path.split(".")
    target = data
    for k in keys[:-1]:
        if isinstance(target, list):
            try:
                target = target[int(k)]
            except (ValueError, IndexError):
                return {"status": "error", "message": f"List index '{k}' invalid"}
        elif isinstance(target, dict):
            if k not in target:
                return {"status": "error", "message": f"Key '{k}' not found"}
            target = target[k]
        else:
            return {"status": "error", "message": f"Cannot navigate into {type(target)} at '{k}'"}

    final_key = keys[-1]
    typed_value = _auto_type(value)

    if isinstance(target, list):
        try:
            idx = int(final_key)
            old_value = target[idx]
        except (ValueError, IndexError):
            return {"status": "error", "message": f"List index '{final_key}' invalid"}
    elif isinstance(target, dict):
        old_value = target.get(final_key, "<MISSING>")
    else:
        return {"status": "error", "message": f"Cannot set key on {type(target)}"}

    if dry_run:
        return {"status": "dry_run", "key": key_path,
                "old_value": str(old_value), "new_value": str(typed_value)}

    if isinstance(target, list):
        target[int(final_key)] = typed_value
    else:
        target[final_key] = typed_value

    from io import StringIO
    buf = StringIO()
    yaml.dump(data, buf)
    new_content = buf.getvalue()

    result = _transactional_write(filepath, new_content, skip_ha_check=force, mode="set")
    if result["status"] == "ok":
        result.update({"key": key_path, "old_value": str(old_value),
                       "new_value": str(typed_value)})
    return result


def merge_block(filepath: str, block_yaml: str,
                dry_run: bool = False, force: bool = False) -> dict:
    """Merge a YAML block into an existing file using ruamel.yaml round-trip."""
    _check_path(filepath)
    if not _HAS_RUAMEL:
        return {"status": "no_ruamel",
                "message": "ruamel.yaml not installed. Install: pip install ruamel.yaml --break-system-packages"}

    path = Path(filepath)
    if not path.exists():
        return {"status": "error", "message": f"File not found: {filepath}"}

    yaml = YAML()
    yaml.preserve_quotes = True

    try:
        with open(filepath, "r") as f:
            data = yaml.load(f) or {}
        from io import StringIO
        new_data = yaml.load(StringIO(block_yaml))
        if not isinstance(new_data, dict):
            return {"status": "error", "message": "Block must be a YAML mapping"}
    except Exception as e:
        return {"status": "error", "message": f"YAML parse error: {e}"}

    added = []
    for k, v in new_data.items():
        if k not in data:
            data[k] = v
            added.append(k)

    if dry_run:
        return {"status": "dry_run", "keys_to_add": added,
                "keys_existing": [k for k in new_data if k in data and k not in added]}

    if not added:
        return {"status": "no_change", "message": "All keys already exist"}

    buf = StringIO()
    yaml.dump(data, buf)
    new_content = buf.getvalue()

    result = _transactional_write(filepath, new_content, skip_ha_check=force, mode="merge")
    if result["status"] == "ok":
        result["keys_added"] = added
    return result


def _auto_type(value: str):
    if value.lower() in ("true", "yes", "on"): return True
    if value.lower() in ("false", "no", "off"): return False
    if value.lower() in ("null", "none", "~"): return None
    try: return int(value)
    except ValueError: pass
    try: return float(value)
    except ValueError: pass
    return value


def _diff_preview(search: str, replace: str) -> str:
    lines = [f"- {l}" for l in search.splitlines()]
    lines += [f"+ {l}" for l in replace.splitlines()]
    return "\n".join(lines)


def _log_activity(cmd: str, rc: int, **detail) -> None:
    """Write structured activity entry (inline — no common dependency)."""
    import json as _j, datetime as _dt
    _log = Path(os.environ.get("LIA_LOG_DIR", "/config/logs/lily-agent")) / "lia-activity.jsonl"
    try:
        _log.parent.mkdir(parents=True, exist_ok=True)
        with open(_log, "a") as f:
            f.write(_j.dumps({"ts": _dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                              "cmd": cmd, "rc": rc, "detail": detail}, ensure_ascii=False) + "\n")
    except OSError:
        pass


def main():
    import json
    args = sys.argv[1:]

    if not args or args[0] in ("--help", "-h", "help"):
        print(__doc__)
        sys.exit(0)

    if args[0] == "check":
        if _HAS_RUAMEL:
            from ruamel.yaml import version_info
            print(f"ruamel.yaml: OK (v{'.'.join(str(x) for x in version_info)})")
            print("  Round-trip editing: available")
            print("  Comment preservation: available")
        else:
            print("ruamel.yaml: NOT INSTALLED")
            print("  Install: pip install ruamel.yaml --break-system-packages")
        sys.exit(0)

    mode = args[0]
    dry_run = "--dry-run" in args
    json_mode = "--json" in args
    force = "--force" in args
    filepath = args[1] if len(args) > 1 and not args[1].startswith("--") else None

    if not filepath or not mode:
        print("Usage: lia yaml-write <patch|set|merge|check> <file> [options]")
        sys.exit(1)

    if mode == "patch":
        search = replace = None
        for i, a in enumerate(args):
            if a == "--search" and i + 1 < len(args): search = args[i+1].replace("\\n", "\n")
            if a == "--replace" and i + 1 < len(args): replace = args[i+1].replace("\\n", "\n")
        if not search or replace is None:
            print("patch requires --search and --replace"); sys.exit(1)
        result = patch_file(filepath, search, replace, dry_run=dry_run, force=force)

    elif mode == "set":
        key = value = None
        for i, a in enumerate(args):
            if a == "--key" and i + 1 < len(args): key = args[i+1]
            if a == "--value" and i + 1 < len(args): value = args[i+1]
        if not key or value is None:
            print("set requires --key and --value"); sys.exit(1)
        result = set_key(filepath, key, value, dry_run=dry_run, force=force)

    elif mode == "merge":
        block = None
        for i, a in enumerate(args):
            if a == "--block" and i + 1 < len(args): block = args[i+1].replace("\\n", "\n")
        if not block:
            print("merge requires --block"); sys.exit(1)
        result = merge_block(filepath, block, dry_run=dry_run, force=force)

    else:
        print(f"Unbekannter Modus: {mode}"); sys.exit(1)

    # Activity log
    _log_activity(f"yaml-write.{mode}", 0 if result.get("status") == "ok" else 1,
                  status=result.get("status", "?"),
                  rolled_back=str(result.get("rolled_back", False)),
                  dry_run=str(dry_run))

    if json_mode:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        status = result.get("status", "?")
        if status == "ok":
            print(f"  ✅ {mode}: {filepath}")
            if "changes" in result: print(f"     {result['changes']} Ersetzung(en)")
            if "key" in result: print(f"     {result['key']}: {result.get('old_value')} → {result.get('new_value')}")
            if "keys_added" in result: print(f"     Hinzugefuegt: {', '.join(result['keys_added'])}")
            if "backup" in result: print(f"     Backup: {result['backup']}")
        elif status == "dry_run":
            print(f"  🔍 {mode} (dry-run): {filepath}")
            if "preview" in result: print(result["preview"])
            if "key" in result: print(f"     {result['key']}: {result.get('old_value')} → {result.get('new_value')}")
            if "keys_to_add" in result: print(f"     Wuerde hinzufuegen: {', '.join(result['keys_to_add'])}")
        elif status == "not_found":
            print(f"  ⚠️  Suchtext nicht gefunden in {filepath}")
            sys.exit(1)
        elif status == "no_change":
            print(f"  ✅ {mode}: {filepath} — keine Aenderung noetig (alle Keys vorhanden)")
        elif status == "no_ruamel":
            print(f"  ❌ ruamel.yaml nicht installiert")
            print(f"     Install: pip install ruamel.yaml --break-system-packages")
            sys.exit(1)
        elif result.get("rolled_back"):
            print(f"  ❌ {result.get('message', 'Fehler')}")
            print(f"     Rollback durchgefuehrt — Datei unveraendert")
            sys.exit(1)
        else:
            print(f"  ❌ {result.get('message', 'Unbekannter Fehler')}")
            sys.exit(1)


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
