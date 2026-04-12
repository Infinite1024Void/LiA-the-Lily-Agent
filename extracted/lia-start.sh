#!/bin/bash
# lia-start.sh — Session-Start mit Auto-Recovery + Erststart-Erkennung
# Persistent in /config/.lily-agent/ — ueberlebt Container-Restart
set -euo pipefail
if ! type lia &>/dev/null; then
  bash /config/.lily-agent/reinstall.sh || { echo "❌ Reinstall fehlgeschlagen — install.sh aus ZIP noetig" >&2; exit 1; }
  type lia &>/dev/null || { echo "❌ lia nach Reinstall nicht verfuegbar" >&2; exit 1; }
fi

# Source core.sh for send_telegram, log_activity, SYSTEM_NAME
_LIB="/usr/local/bin/lily-agent.d/lib/core.sh"
[[ -f "$_LIB" ]] || _LIB="/config/.lily-agent/lib/core.sh"
if [[ -f "$_LIB" ]]; then
  source "$_LIB"
fi

# Warnung wenn vorherige Session nicht sauber beendet wurde
_ACTIVITY="/config/logs/lily-agent/lia-activity.jsonl"
if [[ -f "$_ACTIVITY" ]]; then
  _last_cmd=$(tail -1 "$_ACTIVITY" 2>/dev/null | python3 -c "import json,sys; print(json.load(sys.stdin).get('cmd',''))" 2>/dev/null || echo "")
  if [[ -n "$_last_cmd" && "$_last_cmd" != "session_end" && "$_last_cmd" != "session_exit" ]]; then
    echo ""
    echo "  ℹ️  Letzte Session wurde nicht sauber beendet."
    echo "     Tipp: 'exit' eingeben oder 'lia bye', dann Add-on stoppen."
    echo ""
  fi
fi
# Erststart-Erkennung wird vom Dispatcher (lily-agent context) durchgeführt —
# nicht hier duplizieren, sonst doppelte Setup-Meldungen.

# Schicht 1: Vorherige Session-Mitschriften persistent sichern
# Claude Code speichert Conversations in ~/.claude/ (Container-volatile).
# Kopie nach /config/logs/lily-agent/sessions/ ueberlebt Restarts.
# Wird auch im Dispatcher bei jedem lia-Aufruf gesichert (Crash-Schutz).
_SESS_SRC="${HOME:-.}/.claude"
_SESS_DST="/config/logs/lily-agent/sessions"
if [[ -d "$_SESS_SRC" ]]; then
  mkdir -p "$_SESS_DST"
  # Erststart: .last_sync mit Epoch-0 anlegen damit find alle Dateien findet
  [[ -f "$_SESS_DST/.last_sync" ]] || touch -t 197001010000 "$_SESS_DST/.last_sync" 2>/dev/null || true
  find "$_SESS_SRC" -path "*/conversations/*" -type f -newer "$_SESS_DST/.last_sync" 2>/dev/null | while read -r _cf; do
    _name="$(date '+%Y%m%d_%H%M%S')_$(basename "$_cf")"
    cp -n "$_cf" "$_SESS_DST/$_name" 2>/dev/null || true
  done || true
  touch "$_SESS_DST/.last_sync" 2>/dev/null || true
fi

# Session-Start: Telegram kommt jetzt vom HA Package (lia_monitoring.yaml)
# Activity-Log bleibt hier — wird fuer Idle-Watchdog gebraucht
log_activity "session_start" 0 2>/dev/null || true

# HmIP Heating Auto-Check: Dashboard anbieten wenn Heizgruppen da aber kein Dashboard
if [[ -n "${SUPERVISOR_TOKEN:-}" ]]; then
  _has_heating=$(python3 -c "
import json, os, urllib.request
token = os.environ.get('SUPERVISOR_TOKEN','')
req = urllib.request.Request('http://supervisor/core/api/states', headers={'Authorization': f'Bearer {token}'})
states = json.loads(urllib.request.urlopen(req, timeout=10).read())
groups = [s for s in states if s['entity_id'].startswith('climate.') and s.get('attributes',{}).get('schedule_data')]
print(len(groups))
" 2>/dev/null) || _has_heating="0"
  _has_dashboard="false"
  [[ -f /config/.storage/lovelace.heizung_wochenprogramme ]] && _has_dashboard="true"
  if [[ "$_has_heating" -gt 0 && "$_has_dashboard" == "false" ]]; then
    echo ""
    echo "  ℹ️  ${_has_heating} HmIP-Heizgruppen gefunden, aber kein Wochenprogramm-Dashboard."
    echo "     Sag 'Heizung einrichten' oder 'Wochenprogramm-Dashboard bauen'."
    echo ""
  elif [[ "$_has_heating" -gt 0 && "$_has_dashboard" == "true" ]]; then
    # Card-Update pruefen: Source vs. deployed
    _src="/config/.lily-agent/frontend/lily-hmip-schedule-card.js"
    _dst="/config/www/lily-agent/lily-hmip-schedule-card.js"
    if [[ -f "$_src" && -f "$_dst" ]]; then
      _src_hash=$(sha256sum "$_src" 2>/dev/null | cut -d' ' -f1)
      _dst_hash=$(sha256sum "$_dst" 2>/dev/null | cut -d' ' -f1)
      if [[ "$_src_hash" != "$_dst_hash" ]]; then
        echo ""
        echo "  ℹ️  Wochenprogramm-Card hat ein Update."
        echo "     Sag 'Heizungskarte aktualisieren'."
        echo ""
      fi
    fi
  fi
fi

exec lia context "$@"
