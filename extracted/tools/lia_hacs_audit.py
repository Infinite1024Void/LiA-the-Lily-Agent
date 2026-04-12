#!/usr/bin/env python3
"""lia_hacs_audit.py — read-only audit for custom integrations / HACS-style components."""
from __future__ import annotations
import argparse, json, re, sys
from pathlib import Path

SEARCH_PATHS = [
    Path('/config/custom_components'),
    Path('custom_components'),
]
DEPRECATED_PATTERNS = {
    'async_forward_entry_setup': r'async_forward_entry_setup\(',
    'discovery_load_platform': r'helpers\.discovery\.load_platform',
}


def iter_components(paths):
    for base in paths:
        if not base.is_dir():
            continue
        for item in sorted(base.iterdir()):
            if item.is_dir() and (item / 'manifest.json').is_file():
                yield item


def scan_code(component_dir: Path):
    text = '\n'.join(p.read_text(encoding='utf-8', errors='replace') for p in component_dir.rglob('*.py'))
    found = [name for name, pat in DEPRECATED_PATTERNS.items() if re.search(pat, text)]
    return found


def classify(manifest):
    iot_class = manifest.get('iot_class', 'unknown')
    if iot_class in ('local_push', 'local_polling'):
        return 'local'
    if iot_class == 'calculated':
        return 'calculated'
    if 'cloud' in iot_class:
        return 'cloud'
    return 'unknown'


def audit_component(component_dir: Path):
    manifest = json.loads((component_dir / 'manifest.json').read_text(encoding='utf-8'))
    findings = []
    for key in ('documentation', 'issue_tracker', 'version', 'iot_class'):
        if not manifest.get(key):
            findings.append(f'missing_manifest_field:{key}')
    if not manifest.get('config_flow', False):
        findings.append('no_config_flow')
    after_deps = manifest.get('after_dependencies', [])
    if len(after_deps) >= 8:
        findings.append('large_after_dependencies_surface')
    findings.extend(f'deprecated_pattern:{p}' for p in scan_code(component_dir))
    return {
        'domain': manifest.get('domain', component_dir.name),
        'name': manifest.get('name', component_dir.name),
        'path': str(component_dir),
        'version': manifest.get('version'),
        'iot_class': manifest.get('iot_class', 'unknown'),
        'class_group': classify(manifest),
        'config_flow': bool(manifest.get('config_flow', False)),
        'dependencies': manifest.get('dependencies', []),
        'after_dependencies': after_deps,
        'integration_type': manifest.get('integration_type'),
        'documentation': manifest.get('documentation'),
        'issue_tracker': manifest.get('issue_tracker'),
        'findings': findings,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--json', action='store_true')
    ap.add_argument('--path', action='append', default=[])
    args = ap.parse_args()
    paths = [Path(p) for p in args.path] if args.path else SEARCH_PATHS
    components = [audit_component(c) for c in iter_components(paths)]
    if args.json:
        print(json.dumps({'components': components}, indent=2, ensure_ascii=False))
        return 0
    if not components:
        print('Keine custom_components mit manifest.json gefunden')
        return 1
    print('Custom Integration Audit\n')
    for comp in components:
        print(f"- {comp['domain']} ({comp['version'] or 'no-version'}) [{comp['class_group']}/{comp['iot_class']}]")
        if comp['integration_type']:
            print(f"  type: {comp['integration_type']}")
        if comp['dependencies']:
            print(f"  dependencies: {', '.join(comp['dependencies'])}")
        if comp['after_dependencies']:
            print(f"  after_dependencies: {', '.join(comp['after_dependencies'])}")
        if comp['findings']:
            for f in comp['findings']:
                print(f"  finding: {f}")
        else:
            print('  finding: none')
    return 0


if __name__ == '__main__':
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(130)
    except SystemExit:
        raise
    except Exception as _e:
        print(f"\u274c Interner Fehler: {_e}", file=sys.stderr)
        print(f"   Bitte melden: gitlab.com/smarthomelily/lily-agent/-/issues", file=sys.stderr)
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
