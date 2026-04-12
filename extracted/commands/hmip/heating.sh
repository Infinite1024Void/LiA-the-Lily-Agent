#!/bin/bash
# commands/hmip/heating.sh — lia hmip heating
# HmIP Heating: Status, Schedules, Profile-Editor, Audit
# Read-only summary + schedule read via inline Python
# Write operations (set-profile, apply, copy) via lia_hmip_schedule.py
set -euo pipefail

cmd_hmip_heating() {
  shift 2 2>/dev/null || true
  local MODE="${1:-summary}"

  if [[ -z "${SUPERVISOR_TOKEN:-}" ]]; then
    echo "  ⚠️  Kein SUPERVISOR_TOKEN — Heating-Check braucht Supervisor API"
    return 1
  fi

  case "$MODE" in
    # ── Read-only commands (inline) ─────────────────────────────────
    summary|--schedules)
      _hmip_heating_read "$MODE"
      ;;

    # ── Schedule editor: read-only subcommands ──────────────────────
    show|diff|audit)
      local _tool
      _tool=$(_find_tool "lia_hmip_schedule.py") || {
        echo "❌ lia_hmip_schedule.py nicht gefunden"
        return 1
      }
      shift 2>/dev/null || true
      python3 "$_tool" "$MODE" "$@"
      ;;

    # ── Schedule editor: write subcommands (P-04/P-05 guard) ──────
    export|set-profile|apply|copy|scaffold-panel)
      # P-04/P-05: write subcommands blocked in Claude Code
      if in_claude_code && [[ "$MODE" =~ ^(set-profile|apply|copy|scaffold-panel)$ ]]; then
        echo "⛔ lia hmip heating $MODE ist innerhalb Claude Code nicht erlaubt (P-04/P-05 — schreibt auf Geraete/Config)."
        echo "   → Separates Terminal oeffnen: lia hmip heating $MODE"
        return 1
      fi
      # P-04: export --file writes arbitrary path — block in Claude Code
      if in_claude_code && [[ "$MODE" == "export" && " $* " == *" --file "* ]]; then
        echo "⛔ lia hmip heating export --file ist innerhalb Claude Code nicht erlaubt (P-04)."
        echo "   → Ohne --file: export gibt auf stdout aus (read-only, erlaubt)"
        return 1
      fi
      local _tool
      _tool=$(_find_tool "lia_hmip_schedule.py") || {
        echo "�� lia_hmip_schedule.py nicht gefunden"
        echo "   Reinstall: bash /config/.lily-agent/reinstall.sh"
        return 1
      }
      shift 2>/dev/null || true
      python3 "$_tool" "$MODE" "$@"
      ;;

    # ── Help ────────────────────────────────────────────────────────
    help)
      cat <<'EOF'
lia hmip heating: HmIP Heizungs- & Schedule-Editor

  Read-only:
  lia hmip heating                                TRV-Status (Ist/Soll/Ventil/Profil)
  lia hmip heating --schedules                    Wochenprogramme aller TRVs anzeigen
  lia hmip heating show <entity>                  Einzelnes TRV detailliert
  lia hmip heating diff <entity1> <entity2>       Schedules vergleichen
  lia hmip heating audit [--json]                 Alle TRVs auf Auffaelligkeiten pruefen

  Export:
  lia hmip heating export <entity>                Schedule auf stdout
  lia hmip heating export <entity> --file out.yaml  Schedule in Datei

  Schreibend (P-04: benoetigt Operator-Bestaetigung):
  lia hmip heating set-profile <entity> <P1-P6>   Aktives Profil wechseln
  lia hmip heating apply <entity> --file s.yaml    Schedule auf TRV schreiben
  lia hmip heating apply <entity> --file s.yaml --dry-run  Vorschau
  lia hmip heating copy <quelle> <ziel>            Schedule kopieren (alle Profile)
  lia hmip heating copy <quelle> <ziel> --profile P1  Einzelnes Profil kopieren
  lia hmip heating copy <quelle> <ziel> --dry-run  Vorschau (zeigt Diff)

  Dashboard:
  lia hmip heating scaffold-panel <entity>         Schedule-Panel scaffolden (Package + Card)
  lia hmip heating scaffold-panel <entity> --dry-run  Nur Vorschau

  Hinweise:
    Source of Truth: homematicip_local / CCU
    Exzessives Schreiben auf MASTER-Paramset kann Geraetespeicher beschaedigen
    set-profile / apply / copy sind physische Aenderungen am TRV
EOF
      ;;

    *)
      echo "lia hmip heating: unbekannter Modus '$MODE'"
      echo "  → lia hmip heating help"
      return 1
      ;;
  esac
}

# ── Inline read-only implementation (summary + --schedules) ───────────────────

_hmip_heating_read() {
  local _mode="$1"
  python3 - "$_mode" <<'PY'
import json, urllib.request, os, sys
mode = sys.argv[1]
token = os.environ.get('SUPERVISOR_TOKEN', '')
req = urllib.request.Request(
    'http://supervisor/core/api/states',
    headers={'Authorization': f'Bearer {token}', 'Content-Type': 'application/json'},
)
try:
    with urllib.request.urlopen(req, timeout=10) as resp:
        states = json.load(resp)
except Exception as e:
    print(f'  ❌ API-Fehler: {e}')
    raise SystemExit(1)

HMIP_MARKERS = (
    'schedule_data', 'available_profiles', 'schedule_api_version',
    'config_entry_id', 'address', 'interface_id'
)

def is_hmip_climate(state):
    entity_id = state.get('entity_id', '')
    if not entity_id.startswith('climate.'):
        return False
    attrs = state.get('attributes', {}) or {}
    integration = str(attrs.get('integration', '')).lower()
    manufacturer = str(attrs.get('manufacturer', '')).lower()
    model = str(attrs.get('model', '')).lower()
    entity_id_l = entity_id.lower()
    return (
        'hmip' in entity_id_l
        or 'homematic' in entity_id_l
        or any(marker in attrs for marker in HMIP_MARKERS)
        or any(token in integration for token in ('homematicip_local', 'homematicip', 'homematic'))
        or any(token in manufacturer for token in ('eq-3', 'homematic'))
        or any(token in model for token in ('hmip', 'homematic'))
    )

climates = [s for s in states if is_hmip_climate(s)]
if not climates:
    print('  ℹ️  Keine HmIP-Climate-Entities gefunden.')
    raise SystemExit(0)

print('')
print('  ══════════════════════════════════════════════')
print('  🌡️  HmIP Heating — Heizungs- & Schedule-Check')
print('  ══════════════════════════════════════════════')
print('')

for c in climates:
    eid = c['entity_id']
    attrs = c.get('attributes', {})
    fn = attrs.get('friendly_name', eid)
    state = c.get('state', '?')
    temp_current = attrs.get('current_temperature', '?')
    temp_target = attrs.get('temperature', '?')
    preset = attrs.get('preset_mode', '-')
    print(f'  • {fn}')
    print(f'    Entity: {eid}')
    print(f'    Modus: {state} | Ist: {temp_current}°C | Soll: {temp_target}°C | Preset: {preset}')
    config_entry_id = attrs.get('config_entry_id', '-')
    address = attrs.get('address', '-')
    interface_id = attrs.get('interface_id', '-')
    api_version = attrs.get('schedule_api_version', '-')
    print(f'    Meta: config_entry_id={config_entry_id} | address={address} | interface_id={interface_id} | schedule_api_version={api_version}')
    if attrs.get('schedule_data'):
        current_profile = attrs.get('current_schedule_profile') or attrs.get('preset_mode') or '?'
        print(f'    Wochenprogramm: ja | Profil: {current_profile}')
        if mode == '--schedules':
            sched = attrs.get('schedule_data') or {}
            for day in ('MONDAY','TUESDAY','WEDNESDAY','THURSDAY','FRIDAY','SATURDAY','SUNDAY'):
                daydata = sched.get(day)
                if not isinstance(daydata, dict):
                    continue
                base = daydata.get('base_temperature', '?')
                print(f'      {day.title():<10} Basis {base}°C')
                for period in daydata.get('periods', [])[:8]:
                    print(f"        {period.get('starttime','??:??')}–{period.get('endtime','??:??')}  {period.get('temperature','?')}°C")
    else:
        print('    Wochenprogramm: nein / nicht exponiert')
    print('')

print('  Hinweise:')
print('    → Heizgruppen / VirtualDevices sind die wichtigere Wahrheit als Einzel-TRVs.')
print('    → Source of Truth bleibt homematicip_local / CCU, nicht HA-Helper.')
print('    → Schedule-Editor: lia hmip heating help')
PY
}
