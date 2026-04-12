#!/usr/bin/env python3
"""lia-policy-check.py — Runtime Policy-Matcher fuer settings.json Deny-Regeln.

Parst die echte settings.json und prueft ob ein Pfad durch Deny-Regeln blockiert ist.
fnmatch-basiert fuer Glob-Matching (**, *).

Exit 0 = allowed. Exit 1 = blocked. Exit 2 = error.

Usage:
  python3 lia-policy-check.py <pfad>
  python3 lia-policy-check.py <pfad> --json
"""

import json
import sys
import os
from fnmatch import fnmatch
from pathlib import Path


def find_settings():
    """Find settings.json in known locations (priority order)."""
    candidates = [
        Path("/config/.lily-agent/.claude-global/settings.json"),
        Path("/root/.claude/settings.json"),
        Path("/config/.lily-agent/settings.json"),
    ]
    state_dir = os.environ.get("LIA_STATE_DIR", "/config/.lily-agent")
    candidates.insert(0, Path(state_dir) / ".claude-global" / "settings.json")
    for p in candidates:
        if p.is_file():
            return p
    return None


def load_deny_rules(settings_path):
    """Extract Deny rules from settings.json."""
    try:
        with open(settings_path) as f:
            data = json.load(f)
        permissions = data.get("permissions", {})
        deny_list = permissions.get("deny", [])
        return deny_list
    except (OSError, PermissionError, json.JSONDecodeError) as e:
        print(json.dumps({"status": "ERROR", "reason": f"settings.json nicht lesbar: {e}"}))
        sys.exit(2)


def find_settings_local():
    """Find settings.local.json — effective overlay over settings.json."""
    candidates = [
        Path("/config/.claude/settings.local.json"),
        Path("/root/.claude/settings.local.json"),
    ]
    state_dir = os.environ.get("LIA_STATE_DIR", "/config/.lily-agent")
    candidates.insert(0, Path(state_dir) / ".claude-global" / "settings.local.json")
    for p in candidates:
        if p.is_file():
            return p
    return None


def load_allow_rules(settings_path):
    """Extract effective Write/Edit/Bash Allow rules from settings.json + settings.local.json.

    Includes settings.local.json overlay (F-003: effektive Policy statt Teilmodell).
    Bash(*) = broad write surface — paths under /config covered by Bash are also writable.
    """
    rules = []
    paths_to_check = [settings_path]
    local = find_settings_local()
    if local:
        paths_to_check.append(local)

    for p in paths_to_check:
        try:
            with open(p) as f:
                data = json.load(f)
            allow_list = data.get("permissions", {}).get("allow", [])
            for r in allow_list:
                if not isinstance(r, str):
                    continue
                if r.startswith("Write(") or r.startswith("Edit("):
                    rules.append(r)
                elif r == "Bash(*)" or r.startswith("Bash("):
                    # Bash(*) means broad execution — treat /config/** as reachable
                    # but not as an unconditional Write-Allow; flag it separately
                    rules.append(r)
        except (OSError, PermissionError, json.JSONDecodeError):
            pass
    return rules


def glob_match(pattern, path):
    """Match path against glob pattern with ** support.

    Handles Claude Code style patterns:
    - Write(/config/.storage/**) -> blocks /config/.storage/anything
    - Edit(secrets.yaml) -> blocks any path ending in secrets.yaml
    """
    # Extract the path pattern from permission syntax like Write(/path/**)
    if "(" in pattern and pattern.endswith(")"):
        pattern = pattern.split("(", 1)[1][:-1]

    # ** matches any number of path segments
    if "**" in pattern:
        # Convert ** glob to work with fnmatch
        # /config/.storage/** should match /config/.storage/anything/deep
        base = pattern.replace("/**", "")
        if path == base or path.startswith(base + "/"):
            return True

    # Direct fnmatch
    if fnmatch(path, pattern):
        return True

    # Check if pattern matches the basename (for patterns without /)
    if "/" not in pattern and fnmatch(os.path.basename(path), pattern):
        return True

    return False


def check_path(path, deny_rules, allow_rules=None):
    """Check if path is blocked by deny rules or not covered by write allow rules.

    Returns (blocked: bool, matching_rule: str or None, reason: str)
    reason: deny | allow | bash_surface | no_write_allow | not_blocked
    """
    # Step 1: Deny check — takes precedence
    for rule in deny_rules:
        if isinstance(rule, str):
            for prefix in ("Read", "Write", "Edit", "Bash"):
                if rule.startswith(prefix + "("):
                    if glob_match(rule, path):
                        return True, rule, "deny"
            if not any(rule.startswith(p + "(") for p in ("Read", "Write", "Edit", "Bash")):
                if glob_match(rule, path):
                    return True, rule, "deny"

    # Step 2: Allow check — explicit Write/Edit first, then Bash surface
    if allow_rules is not None:
        has_bash_surface = False
        for rule in allow_rules:
            if rule.startswith("Write(") or rule.startswith("Edit("):
                if glob_match(rule, path):
                    return False, rule, "allow"
            elif rule == "Bash(*)" or (rule.startswith("Bash(") and glob_match(rule, path)):
                has_bash_surface = True
        if has_bash_surface:
            # Bash(*) in allow — path reachable via shell, but no explicit Write allow
            return False, "Bash(*)", "bash_surface"
        return True, None, "no_write_allow"

    return False, None, "not_blocked"


def main():
    if len(sys.argv) < 2 or sys.argv[1] in ("-h", "--help"):
        print("Usage: python3 lia-policy-check.py <pfad> [--json]")
        print("  Exit 0 = allowed | Exit 1 = blocked | Exit 2 = error")
        sys.exit(2)

    target = sys.argv[1]
    json_mode = "--json" in sys.argv

    settings_path = find_settings()
    if not settings_path:
        if json_mode:
            print(json.dumps({"status": "ERROR", "reason": "settings.json not found"}))
        else:
            print("ERR: settings.json nicht gefunden", file=sys.stderr)
        sys.exit(2)

    try:
        deny_rules = load_deny_rules(settings_path)
        allow_rules = load_allow_rules(settings_path)
    except (json.JSONDecodeError, KeyError) as e:
        if json_mode:
            print(json.dumps({"status": "ERROR", "reason": str(e)}))
        else:
            print(f"ERR: settings.json parse error: {e}", file=sys.stderr)
        sys.exit(2)

    blocked, rule, reason = check_path(target, deny_rules, allow_rules)

    if json_mode:
        result = {
            "path": target,
            "status": "BLOCKED" if blocked else "OK",
            "settings": str(settings_path),
            "reason": reason,
        }
        if reason == "bash_surface":
            result["warning"] = "Bash(*) in allow — path reachable via shell but no explicit Write/Edit allow"
        if rule:
            result["matching_rule"] = rule
        local = find_settings_local()
        if local:
            result["settings_local"] = str(local)
        print(json.dumps(result, indent=2))
    else:
        if blocked:
            print(f"BLOCKED: {target}")
            if reason == "deny":
                print(f"  Regel: {rule}")
            elif reason == "no_write_allow":
                print(f"  GRUND: Kein Write/Edit-Allow fuer diesen Pfad in aktiver Policy")
                print(f"  HINWEIS: settings.local.json pruefen oder Write-Allow eintragen")
        else:
            print(f"OK: {target}")
            if reason == "bash_surface":
                print(f"  HINWEIS: Kein expliziter Write-Allow, aber Bash(*) aktiv")
                print(f"  EMPFEHLUNG: Expliziten Write-Allow in settings.local.json eintragen")
            elif rule:
                print(f"  Allow-Regel: {rule}")

    sys.exit(1 if blocked else 0)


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
