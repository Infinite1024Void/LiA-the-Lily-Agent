#!/bin/bash
set -euo pipefail
# lia-statusline.sh — Claude Code statusline hook for lily-agent
#
# Claude Code ruft dieses Script bei jedem Turn auf.
# Input (stdin): JSON mit cost + context_window Daten
# Output (stdout): Statuszeile fuer das Terminal
#
# Nebenwirkung: Appended Token-Daten nach TOKEN_LOG fuer lia token
#
# Deployment: /config/.lily-agent/tools/lia-statusline.sh
# settings.json: { "statuslineCommand": "/config/.lily-agent/tools/lia-statusline.sh" }

export LIA_TOKEN_LOG="${LIA_TOKEN_LOG:-/config/.lily-agent/token-usage.jsonl}"

# Watchdog-Heartbeat: Claude Code ruft den Statusline-Hook bei jedem Turn auf.
# Das ist der robusteste Idle-Timer-Reset — greift auch wenn der User
# mit Claude chattet ohne lia-Befehle auszufuehren.
if [[ -n "${SUPERVISOR_TOKEN:-}" ]]; then
  curl -sf -X POST -H "Authorization: Bearer ${SUPERVISOR_TOKEN}" \
    -H "Content-Type: application/json" \
    -d '{"entity_id":"timer.lia_idle_watchdog"}' \
    http://supervisor/core/api/services/timer/start >/dev/null 2>&1 || true
fi

# JSON von stdin lesen — EINMAL, dann via Env an Python uebergeben.
# (pipe + heredoc konkurrieren um stdin — heredoc gewinnt, pipe-Daten verloren)
_LIA_STATUS_JSON=$(cat)
export _LIA_STATUS_JSON

# Statuszeile ausgeben (model + context % + session cost)
OUTPUT=$(python3 -c '
import json, os

try:
    d = json.loads(os.environ.get("_LIA_STATUS_JSON", "{}"))
except Exception:
    print("lia")
    raise SystemExit(0)

model_id = d.get("model", {}).get("display_name", "?")
ctx      = d.get("context_window", {})
cost     = d.get("cost", {})

used_pct    = ctx.get("used_percentage", 0)
total_cost  = cost.get("total_cost_usd", 0.0)

if used_pct >= 80:
    ctx_color = "\033[0;31m"
elif used_pct >= 60:
    ctx_color = "\033[1;33m"
else:
    ctx_color = "\033[0;32m"
nc = "\033[0m"

cost_str = f"${total_cost:.4f}" if total_cost < 0.01 else f"${total_cost:.3f}"
print(f"{model_id}  {ctx_color}{used_pct}%{nc}  {cost_str}")
' 2>/dev/null) || true
echo "${OUTPUT:-lia}"

# Token-Daten loggen (Append-Only, nicht blockierend)
python3 -c '
import json, os, datetime

log_path = os.environ.get("LIA_TOKEN_LOG", "/config/.lily-agent/token-usage.jsonl")
try:
    d = json.loads(os.environ.get("_LIA_STATUS_JSON", "{}"))
    ctx  = d.get("context_window", {})
    cost = d.get("cost", {})
    if not ctx or not cost:
        raise SystemExit(0)

    entry = {
        "ts":            datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "session_id":    d.get("session_id", ""),
        "model":         d.get("model", {}).get("id", ""),
        "input_tokens":  ctx.get("total_input_tokens", 0),
        "output_tokens": ctx.get("total_output_tokens", 0),
        "cost_usd":      cost.get("total_cost_usd", 0.0),
        "ctx_pct":       ctx.get("used_percentage", 0),
    }

    with open(log_path, "a") as f:
        f.write(json.dumps(entry) + "\n")
except Exception:
    pass
' 2>/dev/null &
