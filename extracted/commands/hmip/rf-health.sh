#!/bin/bash
# commands/hmip/rf-health.sh — lia hmip rf-health
# Funk-/RF-Diagnose: DutyCycle, HAP-Topologie, RSSI, Servicemeldungen
# lily-agent — Stub für späteren Ausbau
set -euo pipefail

cmd_hmip_rf_health() {
  shift 2>/dev/null || true

  echo ""
  echo "  ══════════════════════════════════════════════"
  echo "  📡 HmIP RF Health — Funk-Diagnose (Basis)"
  echo "  ══════════════════════════════════════════════"
  echo "  Status: Basis-Checks (DutyCycle, RSSI, Servicemeldungen)"
  echo ""

  if [[ -z "${SUPERVISOR_TOKEN:-}" ]]; then
    echo "  ⚠️  Kein SUPERVISOR_TOKEN — RF-Check braucht Supervisor API"
    echo "     → Im Claude Terminal Add-on ausführen"
    return 1
  fi

  # Basis: Entities mit duty_cycle, rssi, sabotage im Namen finden
  python3 -c "
import json, urllib.request, os
token = os.environ.get('SUPERVISOR_TOKEN', '')
req = urllib.request.Request('http://supervisor/core/api/states',
    headers={'Authorization': f'Bearer {token}', 'Content-Type': 'application/json'})
try:
    with urllib.request.urlopen(req, timeout=10) as resp:
        states = json.load(resp)
except Exception as e:
    print(f'  ❌ API-Fehler: {e}')
    exit(0)

# DutyCycle
dc = [s for s in states if 'duty_cycle' in s.get('entity_id', '').lower()]
if dc:
    print('  ── DutyCycle ──')
    for s in dc:
        val = s.get('state', '?')
        fn = s.get('attributes', {}).get('friendly_name', s['entity_id'])
        icon = '✅' if val not in ('unavailable', 'unknown') and float(val or 0) < 80 else '⚠️'
        print(f'  {icon} {fn}: {val}%')
    print()

# RSSI / Signalstärke
rssi = [s for s in states if 'rssi' in s.get('entity_id', '').lower()
        and s.get('state') not in ('unavailable', 'unknown', '')]
if rssi:
    print('  ── Signalstärke (RSSI) ──')
    # Sort by signal strength (weakest first)
    rssi_sorted = []
    for s in rssi:
        try:
            val = float(s['state'])
            rssi_sorted.append((val, s))
        except (ValueError, TypeError):
            pass
    rssi_sorted.sort(key=lambda x: x[0])
    for val, s in rssi_sorted[:10]:
        fn = s.get('attributes', {}).get('friendly_name', s['entity_id'])
        icon = '✅' if val > -80 else ('⚠️' if val > -90 else '❌')
        print(f'  {icon} {fn}: {val} dBm')
    if len(rssi_sorted) > 10:
        print(f'  ... {len(rssi_sorted)-10} weitere Geräte')
    print()

# Sabotage / Low-Battery / Servicemeldungen
service_msgs = [s for s in states if any(kw in s.get('entity_id', '').lower()
    for kw in ('sabotage', 'config_pending', 'update_pending'))
    and s.get('state') not in ('unavailable', 'unknown', 'off', 'False', '0')]
if service_msgs:
    print('  ── Servicemeldungen ──')
    for s in service_msgs:
        fn = s.get('attributes', {}).get('friendly_name', s['entity_id'])
        print(f'  ⚠️  {fn}: {s[\"state\"]}')
    print()

if not dc and not rssi and not service_msgs:
    print('  ℹ️  Keine RF-spezifischen Entities gefunden.')
    print('     → homematicip_local muss aktiv sein')
    print('     → DutyCycle-/RSSI-Entities werden von der Integration bereitgestellt')
    print()

print('  → Detaildiagnose: docs/CLAUDE_HMIP.md laden')
" 2>/dev/null
}
