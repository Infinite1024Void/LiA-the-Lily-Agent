#!/bin/bash
# lia-notify.sh — Telegram notification helper for HA shell_command
# Reads credentials from lily-notify.conf (token stays out of YAML)
_CONF="/config/.lily-agent/lily-notify.conf"
[[ -f "$_CONF" ]] || exit 0
_TOKEN=$(grep "^TELEGRAM_BOT_TOKEN=" "$_CONF" | cut -d= -f2-)
_CHAT=$(grep "^TELEGRAM_CHAT_ID=" "$_CONF" | cut -d= -f2-)
_SYS=$(grep "^SYSTEM_NAME=" "$_CONF" | cut -d= -f2-)
[[ -z "$_TOKEN" || -z "$_CHAT" ]] && exit 0
_MSG="${1:-Benachrichtigung}"
_MSG="${_MSG//\{SYS\}/${_SYS:-haos}}"
curl -sf -X POST "https://api.telegram.org/bot${_TOKEN}/sendMessage" \
  --data-urlencode "chat_id=${_CHAT}" --data-urlencode "text=${_MSG}" -d parse_mode="HTML" >/dev/null 2>&1 || true
