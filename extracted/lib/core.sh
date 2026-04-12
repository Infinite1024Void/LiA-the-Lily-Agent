#!/bin/bash
# lib/core.sh — Runtime Layer + Shared Install Functions
# Sourced by lily-agent (always) and install.sh/reinstall.sh (shared functions)

# ── PCRE check (once per session, silent during reinstall) ────────────────────
if [[ -z "${_LIA_PCRE_CHECKED:-}" ]]; then
  if echo "test" | grep -qP "." 2>/dev/null; then
    export _LIA_HAS_PCRE=1
  else
    export _LIA_HAS_PCRE=0
  fi
  export _LIA_PCRE_CHECKED=1
fi

# ── Configuration ─────────────────────────────────────────────────────────────
STATE_DIR="/config/.lily-agent"
LOG_DIR="/config/logs/lily-agent"
export LIA_STATE_DIR="${STATE_DIR}"

# ── Terminal colors ────────────────────────────────────────────────────────
GREEN='\033[0;32m'; RED='\033[0;31m'; YELLOW='\033[1;33m'
CYAN='\033[0;36m'; BOLD='\033[1m'; NC='\033[0m'

# ── Output helpers (shared with lily-agent session-start) ─────────────────
wrn() { echo -e "${YELLOW}  ⚠️  $1${NC}"; }

# ── Logging (minimal — file + stdout) ────────────────────────────────────────
log() {
  local _lvl="${1:-INFO}" _msg="${2:-}"
  mkdir -p "$LOG_DIR"
  printf '[%s] %s %s\n' "$(date '+%H:%M:%S')" "$_lvl" "$_msg" >> "${LOG_DIR}/lia.log" 2>/dev/null || true
}

# ── Structured Activity Log (JSONL — for product learning) ───────────────────
# Machine-readable log of what LIA did, results, duration.
# No entity values, no secrets — only command metadata.
# File: /config/logs/lily-agent/lia-activity.jsonl
# Max 5000 lines — rotated automatically.
ACTIVITY_LOG="${LOG_DIR}/lia-activity.jsonl"

log_activity() {
  # Usage: log_activity <cmd> <rc> [key=value ...]
  local _cmd="${1:-?}" _rc="${2:-0}"
  shift 2 || true
  mkdir -p "$LOG_DIR"
  python3 -c "
import json, sys
cmd, rc = sys.argv[1], int(sys.argv[2])
detail = {}
for kv in sys.argv[3:]:
    k, _, v = kv.partition('=')
    try: detail[k] = int(v)
    except ValueError:
        try: detail[k] = float(v)
        except ValueError: detail[k] = v
import datetime
ts = datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
print(json.dumps({'ts': ts, 'cmd': cmd, 'rc': rc, 'detail': detail}, ensure_ascii=False))
" "$_cmd" "$_rc" "$@" >> "$ACTIVITY_LOG" 2>/dev/null || true
  # Rotate: keep last 5000 lines
  if [[ -f "$ACTIVITY_LOG" ]] && (( $(wc -l < "$ACTIVITY_LOG" 2>/dev/null || echo 0) > 5500 )); then
    tail -5000 "$ACTIVITY_LOG" > "${ACTIVITY_LOG}.tmp" 2>/dev/null && \
      mv "${ACTIVITY_LOG}.tmp" "$ACTIVITY_LOG" 2>/dev/null || true
  fi
}

# ── Credentials + System Name from STATE_DIR ─────────────────────────────────
TELEGRAM_BOT_TOKEN=""
TELEGRAM_CHAT_ID=""
SYSTEM_NAME=""
if [[ -f "${STATE_DIR}/lily-notify.conf" ]]; then
  TELEGRAM_BOT_TOKEN=$(sed -n 's/^TELEGRAM_BOT_TOKEN=//p' "${STATE_DIR}/lily-notify.conf" 2>/dev/null || :)
  TELEGRAM_CHAT_ID=$(sed -n 's/^TELEGRAM_CHAT_ID=//p' "${STATE_DIR}/lily-notify.conf" 2>/dev/null || :)
  SYSTEM_NAME=$(sed -n 's/^SYSTEM_NAME=//p' "${STATE_DIR}/lily-notify.conf" 2>/dev/null || :)
fi
[[ -z "$SYSTEM_NAME" ]] && SYSTEM_NAME="haos"

# ── Claude Code Detection ─────────────────────────────────────────────────────
# Cached result: 1 = running inside Claude Code CLI, 0 = standalone terminal
_LIA_IN_CLAUDE=""
in_claude_code() {
  if [[ -z "$_LIA_IN_CLAUDE" ]]; then
    _LIA_IN_CLAUDE=0
    [[ -n "${CLAUDECODE:-}" ]] && _LIA_IN_CLAUDE=1
    [[ -n "${CLAUDE_CODE_ENTRYPOINT:-}" ]] && _LIA_IN_CLAUDE=1
    if [[ $_LIA_IN_CLAUDE -eq 0 ]]; then
      local _pp; _pp=$(ps -o comm= -p $PPID 2>/dev/null || true)
      [[ "$_pp" == "claude" || "$_pp" == "node" ]] && _LIA_IN_CLAUDE=1
    fi
  fi
  [[ $_LIA_IN_CLAUDE -eq 1 ]]
}

# ── Helpers ───────────────────────────────────────────────────────────────────
html_esc() {
  printf '%s' "$1" | sed 's/&/\&amp;/g;s/</\&lt;/g;s/>/\&gt;/g'
}

send_telegram() {
  # Callers pass pre-formatted HTML (e.g. <b>bold</b>) with dynamic values
  # already escaped via html_esc(). Do NOT re-escape the whole message here
  # — that would turn <b> into &lt;b&gt; and break Telegram formatting.
  if [[ -n "${TELEGRAM_BOT_TOKEN}" && -n "${TELEGRAM_CHAT_ID}" ]]; then
    curl -sf -X POST "https://api.telegram.org/bot${TELEGRAM_BOT_TOKEN}/sendMessage" \
      --data-urlencode "chat_id=${TELEGRAM_CHAT_ID}" \
      --data-urlencode "text=${1}" \
      -d parse_mode="HTML" >/dev/null 2>&1 || true
  fi
}

# ── Semantic version comparison (a > b) ────────────────────────────────────────
_ver_gt() {
  # Returns 0 (true) if $1 > $2 using semantic dot-separated comparison
  local IFS=.
  local i a=() b=()
  read -r -a a <<< "$1"
  read -r -a b <<< "$2"
  for ((i=0; i<${#a[@]} || i<${#b[@]}; i++)); do
    local ai=${a[i]:-0} bi=${b[i]:-0}
    # Strip non-numeric suffixes (e.g. "8-rc1" → "8")
    ai=${ai%%[!0-9]*}; ai=${ai:-0}
    bi=${bi%%[!0-9]*}; bi=${bi:-0}
    if (( ai > bi )); then return 0; fi
    if (( ai < bi )); then return 1; fi
  done
  return 1  # equal → not greater
}

# ── Update-Check (24h Cache, non-blocking) ────────────────────────────────────
_update_hint() {
  local _cache="${STATE_DIR}/.update-check"
  local _now _last _installed _latest
  _now=$(date +%s)
  _last=$(cat "$_cache" 2>/dev/null || echo "0")
  _installed=$(cat "${STATE_DIR}/installed_version" 2>/dev/null || echo "")
  [[ -z "$_installed" ]] && return 0

  if (( _now - _last > 86400 )); then
    _latest=$(curl -fsSL --connect-timeout 3 --max-time 5 \
      "https://gitlab.com/api/v4/projects/smarthomelily%2Flily-agent/releases/permalink/latest" 2>/dev/null \
      | python3 -c "import sys,json; print(json.load(sys.stdin).get('tag_name','').lstrip('v'))" 2>/dev/null || true)
    echo "$_now" > "$_cache"
    if [[ -n "$_latest" && "$_latest" != "$_installed" ]] && _ver_gt "$_latest" "$_installed"; then
      echo "$_latest" > "${_cache}.version"
      echo ""
      echo "  ============================================================"
      echo "  🆕 lily-agent Update verfuegbar: v${_installed} → v${_latest}"
      echo "  ============================================================"
      echo ""
      echo "  So gehts:"
      echo ""
      echo "  1. Gehe zu: HA → Einstellungen → Add-ons"
      echo "     → Advanced SSH & Web Terminal → Terminal oeffnen"
      echo ""
      echo "  2. Diesen Befehl kopieren und einfuegen:"
      echo ""
      echo "     lia update"
      echo "     # oder: Release-ZIP von GitLab herunterladen, SHA256 pruefen, bash install.sh"
      echo ""
      echo "  3. Warten bis 'installiert' erscheint — fertig!"
      echo ""
      echo "  ============================================================"
      echo ""
    else
      rm -f "${_cache}.version"
    fi
  elif [[ -f "${_cache}.version" ]]; then
    _latest=$(cat "${_cache}.version" 2>/dev/null || echo "")
    if [[ -n "$_latest" && "$_latest" != "$_installed" ]] && _ver_gt "$_latest" "$_installed"; then
      echo ""
      echo "  🆕 Update verfuegbar: v${_installed} → v${_latest}"
      echo "     Im SSH-Terminal: lia update"
      echo ""
    fi
  fi
}

# ══════════════════════════════════════════════════════════════════════════════
# Shared Install Functions (used by install.sh + reinstall.sh)
# ══════════════════════════════════════════════════════════════════════════════

# ── Shell Alias + Language → /etc/profile.d/ ─────────────────────────────────
# Telegram session lifecycle is handled by the dispatcher (lia context → start,
# lia bye → stop), NOT by profile.d. Profile.d runs in every bash process that
# Claude Code spawns — using EXIT traps here causes false "session ended 0m 0s"
# messages because each Bash() tool call is a separate short-lived shell.
_install_alias() {
  # Symlink for non-interactive shells (Claude Code CLI)
  ln -sf /usr/local/bin/lily-agent /usr/local/bin/lia
  cat > /etc/profile.d/lily-agent.sh << 'PROFILE'
alias lia='lily-agent'
# CLAUDECODE wird von Claude Terminal Pro gesetzt, nicht global
# in_claude_code() erkennt Claude via CLAUDE_CODE_ENTRYPOINT oder Parent-Prozess

_LIA_CONF="/config/.lily-agent/lily-notify.conf"
if [[ -f "$_LIA_CONF" ]]; then
  # Language: read from conf, auto-detect from $LANG if not set
  _LIA_LANG_RAW=$(sed -n 's/^LIA_LANG=//p' "$_LIA_CONF" 2>/dev/null || :)
  if [[ -z "$_LIA_LANG_RAW" ]]; then
    case "${LANG:-}" in de_*) _LIA_LANG_RAW="de" ;; *) _LIA_LANG_RAW="en" ;; esac
  fi
  export LIA_LANG="${_LIA_LANG_RAW:-de}"
fi
PROFILE
  chmod +x /etc/profile.d/lily-agent.sh
  grep -q "alias lia=" /root/.bashrc 2>/dev/null || echo "alias lia='lily-agent'" >> /root/.bashrc
}

# ── /root/.claude → persistent symlink ────────────────────────────────────────
_ensure_symlink() {
  local _persist="${STATE_DIR}/.claude-global"
  mkdir -p "$_persist"

  # Migrate real directory to persistent storage
  if [[ -d /root/.claude && ! -L /root/.claude ]]; then
    if cp -a /root/.claude/. "$_persist/" 2>/dev/null; then
      rm -rf /root/.claude
    else
      echo "❌ Migration /root/.claude → ${_persist} fehlgeschlagen"; exit 1
    fi
  fi

  # Create or fix symlink
  if [[ -L /root/.claude ]]; then
    [[ "$(readlink /root/.claude)" == "$_persist" ]] || { rm -f /root/.claude; ln -sfn "$_persist" /root/.claude; }
  else
    [[ -d /root/.claude ]] && rm -rf /root/.claude
    ln -sfn "$_persist" /root/.claude
  fi

  # Verify (P-01 fail-closed)
  if [[ ! -L /root/.claude ]] || [[ "$(readlink /root/.claude)" != "$_persist" ]]; then
    echo "❌ /root/.claude Symlink fehlgeschlagen"; exit 1
  fi
}

# ── Telegram best-effort notify ───────────────────────────────────────────────
_tg_send() {
  local _msg="$1"
  local _tok _cid
  _tok=$(grep "^TELEGRAM_BOT_TOKEN=" "${STATE_DIR}/lily-notify.conf" 2>/dev/null | sed 's/^TELEGRAM_BOT_TOKEN=//' || echo "")
  _cid=$(grep "^TELEGRAM_CHAT_ID=" "${STATE_DIR}/lily-notify.conf" 2>/dev/null | sed 's/^TELEGRAM_CHAT_ID=//' || echo "")
  if [[ -n "$_tok" && -n "$_cid" ]]; then
    curl -sf -X POST "https://api.telegram.org/bot${_tok}/sendMessage" \
      --data-urlencode "chat_id=${_cid}" --data-urlencode "text=${_msg}" -d parse_mode="HTML" >/dev/null 2>&1 || true
  fi
}

# ── Versions-Check (eine Quelle: Binary) ─────────────────────────────────────
_get_version() {
  # Zentrale VERSION-Funktion — einzige Stelle die VERSION liest
  local _v="unknown"
  for _vf in /usr/local/bin/lily-agent.d/VERSION "${STATE_DIR}/VERSION"; do
    [[ -f "$_vf" && -s "$_vf" ]] && { _v=$(<"$_vf"); break; }
  done
  echo "$_v"
}

_check_version() {
  local _v_bin
  _v_bin=$(_get_version)
  local _v_inst
  _v_inst=$(cat "${STATE_DIR}/installed_version" 2>/dev/null || echo "?")
  if [[ "$_v_inst" != "?" && "$_v_bin" != "$_v_inst" ]]; then
    echo "⚠️  Version: binary=${_v_bin} installed=${_v_inst} — reinstall.sh empfohlen"
  fi
}

# ── Tool lookup (DRY: verified path first, STATE_DIR fallback) ─────────────
_find_tool() {
  local _name="$1"
  # Support both hyphen and underscore tool naming
  local _name_new="${_name//-/_}"
  local _base_live="/usr/local/bin/lily-agent.d/tools"
  local _base_state="${STATE_DIR}/tools"
  local _sub
  for _sub in "" "cleanup/" "migration/"; do
    for _p in \
      "${_base_live}/${_sub}${_name_new}" \
      "${_base_live}/${_sub}${_name}" \
      "${_base_state}/${_sub}${_name_new}" \
      "${_base_state}/${_sub}${_name}"; do
      [[ -f "$_p" ]] && echo "$_p" && return 0
    done
  done
  echo "❌ Tool nicht gefunden: ${_name}" >&2; return 1
}

# ── Lazy loader ───────────────────────────────────────────────────────────────
_load() {
  [[ -f "$1" ]] || { echo "❌ Modul fehlt: $1" >&2; echo "   Reinstall: bash /config/.lily-agent/reinstall.sh" >&2; exit 1; }
  source "$1"
}
