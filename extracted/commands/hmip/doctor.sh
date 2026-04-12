#!/bin/bash
# commands/hmip/doctor.sh — lia hmip doctor
# HmIP-Integration Diagnose: Config-Entry, Auth, Entities, unavailable
# lily-agent
set -euo pipefail

cmd_hmip_doctor() {
  shift 2>/dev/null || true  # remove 'doctor'

  echo ""
  echo "  ══════════════════════════════════════════════"
  echo "  🏥 HmIP Doctor — Integrations-Diagnose"
  echo "  ══════════════════════════════════════════════"
  echo ""

  # ── 1. Config Entry Check ──────────────────────────────────────────────
  echo "  ── Integration Config Entry ──"

  local _entries_file="/config/.storage/core.config_entries"
  if [[ ! -f "$_entries_file" ]]; then
    echo "  ❌ core.config_entries nicht gefunden"
    return 1
  fi

  local _hmip_entries
  _hmip_entries=$(python3 -c "
import json, sys
with open('$_entries_file') as f:
    data = json.load(f)
entries = data.get('data', {}).get('entries', [])
hmip = [e for e in entries if e.get('domain') in ('homematicip_local', 'homematic', 'homematicip_cloud')]
if not hmip:
    print('NONE')
    sys.exit(0)
for e in hmip:
    state = e.get('disabled_by', 'active') or 'active'
    print(f\"{e['domain']}|{e.get('title', '?')}|{state}|{e.get('entry_id', '?')}\")
" 2>/dev/null)

  if [[ "$_hmip_entries" == "NONE" ]]; then
    echo "  ❌ Keine Homematic-Integration gefunden"
    echo ""
    echo "  Erwartet: homematicip_local (HACS) oder homematic"
    echo "  → HACS → Suche 'Homematic(IP) Local' → Installieren"
    echo "  → Einstellungen → Geräte & Dienste → Integration hinzufügen"
    return 1
  fi

  while IFS='|' read -r _domain _title _state _entry_id; do
    local _icon="✅"
    [[ "$_state" != "active" ]] && _icon="⚠️"
    echo "  $_icon $_domain: $_title (Status: $_state)"
    echo "     Entry-ID: $_entry_id"
  done <<< "$_hmip_entries"

  # ── 2. Entity Summary ─────────────────────────────────────────────────
  echo ""
  echo "  ── Entity-Übersicht ──"

  if [[ -z "${SUPERVISOR_TOKEN:-}" ]]; then
    echo "  ⚠️  Kein SUPERVISOR_TOKEN — Entity-Check übersprungen"
    echo "     → Im Claude Terminal Add-on ausführen"
  else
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

HMIP_MARKERS = (
    'schedule_data', 'available_profiles', 'schedule_api_version',
    'config_entry_id', 'address', 'interface_id'
)

def is_hmip_state(state):
    entity_id = state.get('entity_id', '').lower()
    attrs = state.get('attributes', {}) or {}
    integration = str(attrs.get('integration', '')).lower()
    manufacturer = str(attrs.get('manufacturer', '')).lower()
    model = str(attrs.get('model', '')).lower()
    if 'hmip' in entity_id or 'homematic' in entity_id:
        return True
    if any(marker in attrs for marker in HMIP_MARKERS):
        return True
    if any(token in integration for token in ('homematicip_local', 'homematicip', 'homematic')):
        return True
    if any(token in manufacturer for token in ('eq-3', 'homematic')):
        return True
    if any(token in model for token in ('hmip', 'homematic')):
        return True
    return False

hmip_entities = [s for s in states if is_hmip_state(s)]
unavail = [s for s in hmip_entities if s['state'] in ('unavailable', 'unknown')]
domains = {}
for s in hmip_entities:
    d = s['entity_id'].split('.')[0]
    domains[d] = domains.get(d, 0) + 1

total = len(hmip_entities)
print(f'  Entities gesamt: {total}')
for d, c in sorted(domains.items(), key=lambda x: -x[1]):
    print(f'    {d}: {c}')
print()
if unavail:
    print(f'  ⚠️  {len(unavail)} Entities unavailable/unknown:')
    for s in unavail[:10]:
        fn = s.get('attributes', {}).get('friendly_name', s['entity_id'])
        print(f'    ❌ {fn} ({s[\"entity_id\"]}): {s[\"state\"]}')
    if len(unavail) > 10:
        print(f'    ... und {len(unavail)-10} weitere')
else:
    print('  ✅ Keine unavailable Entities')
" 2>/dev/null
  fi

  # ── 3. Quick Fixes ────────────────────────────────────────────────────
  echo ""
  echo "  ── Häufige Probleme ──"
  echo ""
  echo "  Geräte nicht sichtbar?"
  echo "    → Einstellungen → Geräte → Integration filtern"
  echo "    → homematicip_local: Reload versuchen"
  echo "    → Cache: /config/.storage/homematicip_local.* prüfen"
  echo ""
  echo "  Auth-Probleme?"
  echo "    → CCU-IP/Hostname korrekt? Firewall?"
  echo "    → Benutzer mit ausreichend Rechten?"
  echo "    → Callback-IP: HA muss von CCU erreichbar sein"
  echo ""
  echo "  Virtuelle Geräte fehlen?"
  echo "    → Virtuelle Kanäle: erst ab custom_homematic sichtbar"
  echo "    → Central Links: über lia hmip buttons prüfen"
  echo ""
  echo "  → Detailliertes Wissen: docs/CLAUDE_HMIP.md laden"
  echo ""
}
