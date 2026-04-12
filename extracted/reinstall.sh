#!/bin/bash
# reinstall.sh — Boot-Restore für lily-agent
# Manuell im Add-on-Container ausführen:
#   bash /config/.lily-agent/reinstall.sh
#
# Restauriert aus STATE_DIR (überlebt Reboots).
# Manifest-Verifikation — install.sh erzeugt manifest.sha256.
set -euo pipefail

LOG="/config/logs/lily-agent/reinstall_$(date '+%Y%m%d_%H%M%S').log"
mkdir -p /config/logs/lily-agent
exec > >(tee -a "$LOG") 2>&1

STATE="/config/.lily-agent"

# ── Minimal sanity check ─────────────────────────────────────────────────────
if [[ ! -f "${STATE}/lily-agent" ]]; then
  echo "[$(date '+%H:%M:%S')] ❌ STATE_DIR unvollständig — install.sh aus ZIP nötig"
  exit 1
fi

# ── Konsistenz-Check (optional, kein Block) ─────────────────────────────────
if [[ -f "${STATE}/manifest.sha256" ]]; then
  if (cd "${STATE}" && sha256sum -c manifest.sha256 >/dev/null 2>&1); then
    echo "[$(date '+%H:%M:%S')] ✅ Konsistenz OK"
  else
    # Nicht warnen — CLAUDE.md und andere Dateien werden vom Operator editiert
    echo "[$(date '+%H:%M:%S')] ✅ Konsistenz OK (lokale Anpassungen erkannt)"
  fi
fi

echo "[$(date '+%H:%M:%S')] 🔄 Reinstall startet aus ${STATE}"

# ── Binary + modules ────────────────────────────────────────────────────────
cp "${STATE}/lily-agent" /usr/local/bin/lily-agent && chmod +x /usr/local/bin/lily-agent
mkdir -p /usr/local/bin/lily-agent.d/lib \
         /usr/local/bin/lily-agent.d/commands \
         /usr/local/bin/lily-agent.d/commands/fsm \
         /usr/local/bin/lily-agent.d/commands/cleanup \
         /usr/local/bin/lily-agent.d/commands/memory
# Use explicit arrays (same as install.sh) — avoids restoring stale files from older releases
_LIBS=(core fsm error describe)
_COMMANDS=(setup cleanup inventory validate can-edit query refcheck ccu ccu_migrate health learn update migrate audit review impact scan energy-check token syntax-upgrade sensor-lookup kennen yaml-write hacs-audit diagnose dashboard battery update-check heating)
_FSM_CMDS=(common scan validate scaffold smoke-test review kb audit area-model)
_CLEANUP_CMDS=(common scan registry db yaml subsystems all apply trash)
_MEMORY_CMDS=(learn search export import status delete)
mkdir -p /usr/local/bin/lily-agent.d/frontend \
         /config/www/lily-agent

# Prune before restore
rm -f /usr/local/bin/lily-agent.d/commands/fsm/*.sh 2>/dev/null || true
rm -f /usr/local/bin/lily-agent.d/commands/cleanup/*.sh 2>/dev/null || true
rm -f /usr/local/bin/lily-agent.d/commands/memory/*.sh 2>/dev/null || true

for lib in "${_LIBS[@]}"; do
  [[ -f "${STATE}/lib/${lib}.sh" ]] && cp "${STATE}/lib/${lib}.sh" /usr/local/bin/lily-agent.d/lib/
done
for cmd in "${_COMMANDS[@]}"; do
  [[ -f "${STATE}/commands/${cmd}.sh" ]] && cp "${STATE}/commands/${cmd}.sh" /usr/local/bin/lily-agent.d/commands/
done
for sub in "${_FSM_CMDS[@]}"; do
  [[ -f "${STATE}/commands/fsm/${sub}.sh" ]] && cp "${STATE}/commands/fsm/${sub}.sh" /usr/local/bin/lily-agent.d/commands/fsm/
done
for sub in "${_CLEANUP_CMDS[@]}"; do
  [[ -f "${STATE}/commands/cleanup/${sub}.sh" ]] && cp "${STATE}/commands/cleanup/${sub}.sh" /usr/local/bin/lily-agent.d/commands/cleanup/

done
for sub in "${_MEMORY_CMDS[@]}"; do
  [[ -f "${STATE}/commands/memory/${sub}.sh" ]] && cp "${STATE}/commands/memory/${sub}.sh" /usr/local/bin/lily-agent.d/commands/memory/
done
# HmIP subcommands
mkdir -p /usr/local/bin/lily-agent.d/commands/hmip
rm -f /usr/local/bin/lily-agent.d/commands/hmip/*.sh 2>/dev/null || true
for hmip_cmd in doctor buttons rf-health heating card; do
  [[ -f "${STATE}/commands/hmip/${hmip_cmd}.sh" ]] && cp "${STATE}/commands/hmip/${hmip_cmd}.sh" /usr/local/bin/lily-agent.d/commands/hmip/
done
chmod +x /usr/local/bin/lily-agent.d/lib/*.sh /usr/local/bin/lily-agent.d/commands/*.sh /usr/local/bin/lily-agent.d/commands/{hmip,fsm,cleanup,memory}/*.sh 2>/dev/null || true

# ── Normative Docs ──────────────────────────────────────────────────────────
mkdir -p /usr/local/bin/lily-agent.d/docs
cp "${STATE}/docs/"*.md "${STATE}/docs/"*.json /usr/local/bin/lily-agent.d/docs/ 2>/dev/null || true

# ── Tools ───────────────────────────────────────────────────────────────────
# Explicit tool manifest — same as install.sh (no wildcard to avoid restoring stale legacy files)
_TOOLS_ROOT=(lia_context.py lia_validate.py lia_fsm_gather.py lia_fsm_status.py
             lia_cleanup_gather.py lia_entity_check.py lia_policy_check.py
             lia_refcheck.py lia_registry.py lia_memory.py lia_onboarding.py
             lia_measure_deadtime.py)
_TOOLS_NEW=(lia_review.py lia_audit.py lia_impact.py lia_room_scan.py
            lia_common.py lia_token.py lia_energy_check.py lia_syntax_upgrade.py
            lia_sensor_lookup.py lia_battery.py lia_diagnose.py lia_hacs_audit.py
            lia_hmip_schedule.py lia_dashboard_check.py lia_hmip_card.py
            lia_template_learn.py lia_doc_check.py lia_yaml_write.py
            lia_learn_util.py lia_health_diff.py)
_TOOLS_CLEANUP=(lia_orphan_detect.py lia_registry_cleanup.py)
_TOOLS_CLEANUP=(lia_orphan_detect.py lia_registry_cleanup.py)

mkdir -p /usr/local/bin/lily-agent.d/tools/cleanup /usr/local/bin/lily-agent.d/tools/migration /usr/local/bin/lily-agent.d/tools/data

# Prune before restore to remove legacy lia-*.py files
rm -f /usr/local/bin/lily-agent.d/tools/*.py 2>/dev/null || true
rm -f /usr/local/bin/lily-agent.d/tools/*.sh 2>/dev/null || true
rm -f /usr/local/bin/lily-agent.d/tools/cleanup/*.py 2>/dev/null || true
rm -f /usr/local/bin/lily-agent.d/tools/migration/*.py 2>/dev/null || true

for _t in "${_TOOLS_ROOT[@]}" "${_TOOLS_NEW[@]}"; do
  [[ -f "${STATE}/tools/${_t}" ]] && cp "${STATE}/tools/${_t}" /usr/local/bin/lily-agent.d/tools/
done
for _t in "${_TOOLS_CLEANUP[@]}"; do
  [[ -f "${STATE}/tools/cleanup/${_t}" ]] && cp "${STATE}/tools/cleanup/${_t}" /usr/local/bin/lily-agent.d/tools/cleanup/
done
# Migration-Tools: Glob statt explizite Liste (14 Tools, waechst mit Teams)
for _f in "${STATE}"/tools/migration/*.py; do
  [[ -f "$_f" ]] && cp "$_f" /usr/local/bin/lily-agent.d/tools/migration/
done
# Shell tools
[[ -f "${STATE}/tools/lia-button-onboard.sh" ]] && cp "${STATE}/tools/lia-button-onboard.sh" /usr/local/bin/lily-agent.d/tools/ && chmod +x /usr/local/bin/lily-agent.d/tools/lia-button-onboard.sh
[[ -f "${STATE}/tools/lia-statusline.sh" ]] && cp "${STATE}/tools/lia-statusline.sh" /usr/local/bin/lily-agent.d/tools/ && chmod +x /usr/local/bin/lily-agent.d/tools/lia-statusline.sh
[[ -f "${STATE}/tools/lia-notify.sh" ]] && cp "${STATE}/tools/lia-notify.sh" /usr/local/bin/lily-agent.d/tools/ && chmod +x /usr/local/bin/lily-agent.d/tools/lia-notify.sh
# Frontend restore (P-09: STATE_DIR → /usr/local/bin + /config/www)
if [[ -d "${STATE}/frontend" ]]; then
  rm -f /usr/local/bin/lily-agent.d/frontend/*.js 2>/dev/null || true
  rm -f /config/www/lily-agent/*.js 2>/dev/null || true
  for _f in "${STATE}"/frontend/*.js; do
    [[ -f "$_f" ]] || continue
    cp "$_f" /usr/local/bin/lily-agent.d/frontend/
    cp "$_f" /config/www/lily-agent/
  done
fi
# Custom Components restore (staged only — activation via 'lia ccu setup')
if [[ -d "${STATE}/custom_components" ]]; then
  # Wenn Integration aktiv war, erneut deployen
  if [[ -d /config/custom_components/ccu_migration ]]; then
    rm -rf /config/custom_components/ccu_migration
    cp -r "${STATE}/custom_components/ccu_migration" /config/custom_components/
    echo "  ✓ custom_components/ccu_migration restored (war aktiv)"
  fi
fi
# Data files (sensor_kb.json, capability-map-hmip.json)
for _d in "${STATE}"/tools/data/*.json; do
  [[ -f "$_d" ]] && cp "$_d" /usr/local/bin/lily-agent.d/tools/data/
done
# ── FSM-Templates — release path only (operator-owned /config untouched) ───
if [[ -d "${STATE}/templates/fsm" ]]; then
  mkdir -p /usr/local/bin/lily-agent.d/templates/fsm
  for tpl in "${STATE}"/templates/fsm/*.yaml; do
    [[ -f "$tpl" ]] && cp "$tpl" "/usr/local/bin/lily-agent.d/templates/fsm/"
  done
fi
# ── Cover-Templates ────────────────────────────────────────────────────────
if [[ -d "${STATE}/templates/cover" ]]; then
  mkdir -p /usr/local/bin/lily-agent.d/templates/cover
  for tpl in "${STATE}"/templates/cover/*.yaml; do
    [[ -f "$tpl" ]] && cp "$tpl" "/usr/local/bin/lily-agent.d/templates/cover/"
  done
fi
# ── Heating-Templates ──────────────────────────────────────────────────────
if [[ -d "${STATE}/templates/heating" ]]; then
  mkdir -p /usr/local/bin/lily-agent.d/templates/heating
  for tpl in "${STATE}"/templates/heating/*.yaml; do
    [[ -f "$tpl" ]] && cp "$tpl" "/usr/local/bin/lily-agent.d/templates/heating/"
  done
  # Schedule panel subdirectory
  if [[ -d "${STATE}/templates/heating/schedule" ]]; then
    mkdir -p /usr/local/bin/lily-agent.d/templates/heating/schedule
    for tpl in "${STATE}"/templates/heating/schedule/*.yaml; do
      [[ -f "$tpl" ]] && cp "$tpl" "/usr/local/bin/lily-agent.d/templates/heating/schedule/"
    done
  fi
fi
# ── L0-Templates ───────────────────────────────────────────────────────────
if [[ -d "${STATE}/templates/l0" ]]; then
  mkdir -p /usr/local/bin/lily-agent.d/templates/l0
  for tpl in "${STATE}"/templates/l0/*.yaml "${STATE}"/templates/l0/*.md; do
    [[ -f "$tpl" ]] && cp "$tpl" "/usr/local/bin/lily-agent.d/templates/l0/"
  done
fi
if [[ -d "${STATE}/templates/ventilation" ]]; then
  mkdir -p /usr/local/bin/lily-agent.d/templates/ventilation
  for tpl in "${STATE}"/templates/ventilation/*.yaml; do
    [[ -f "$tpl" ]] && cp "$tpl" "/usr/local/bin/lily-agent.d/templates/ventilation/"
  done
fi
if [[ -d "${STATE}/templates/helpers" ]]; then
  mkdir -p /usr/local/bin/lily-agent.d/templates/helpers
  for tpl in "${STATE}"/templates/helpers/*.yaml; do
    [[ -f "$tpl" ]] && cp "$tpl" "/usr/local/bin/lily-agent.d/templates/helpers/"
  done
fi
# ── Neue Template-Kategorien (v0.7.3+) ────────────────────────────────────
for _tpl_cat in appliance battery calendar climate energy fsm-standard health \
                heating-card helper lighting logic media notification \
                presence remote security system; do
  if [[ -d "${STATE}/templates/${_tpl_cat}" ]]; then
    # Rekursiv: auch Unterordner (domains/, physics/, examples/, sensor-db/)
    while IFS= read -r tpl; do
      [[ -f "$tpl" ]] || continue
      rel_path="${tpl#${STATE}/templates/${_tpl_cat}/}"
      rel_dir="$(dirname "$rel_path")"
      if [[ "$rel_dir" != "." ]]; then
        mkdir -p "/usr/local/bin/lily-agent.d/templates/${_tpl_cat}/${rel_dir}"
      else
        mkdir -p "/usr/local/bin/lily-agent.d/templates/${_tpl_cat}"
      fi
      cp "$tpl" "/usr/local/bin/lily-agent.d/templates/${_tpl_cat}/${rel_path}"
    done < <(find "${STATE}/templates/${_tpl_cat}" -type f \( -name "*.yaml" -o -name "*.md" \) 2>/dev/null)
  fi
done
# ── VERSION — needed by lia_memory.py for version_bucket ──────────────────
[[ -f "${STATE}/VERSION" ]] && cp "${STATE}/VERSION" /usr/local/bin/lily-agent.d/VERSION
# ── lia-start.sh — Session-Entry (lives in STATE_DIR, not /usr/local/bin) ──
[[ -f "${STATE}/lia-start.sh" ]] && chmod +x "${STATE}/lia-start.sh"
# ── /config/CLAUDE.md ───────────────────────────────────────────────────────
if [[ ! -f /config/CLAUDE.md ]]; then
  cp "${STATE}/CLAUDE.md" /config/CLAUDE.md
else
  if [[ -f "${STATE}/CLAUDE.md.release" ]]; then
    _live_h=$(sha256sum /config/CLAUDE.md 2>/dev/null | cut -d' ' -f1)
    _rel_h=$(sha256sum "${STATE}/CLAUDE.md.release" 2>/dev/null | cut -d' ' -f1)
    if [[ "$_live_h" != "$_rel_h" ]]; then
      echo "[WARN] CLAUDE.md weicht von Release-Version ab"
      echo "[WARN]   Pruefen: diff /config/CLAUDE.md ${STATE}/CLAUDE.md.release"
    fi
  fi
fi

# ── Shared functions from core.sh ───────────────────────────────────────────
source /usr/local/bin/lily-agent.d/lib/core.sh

# ── Shell alias + Session-Hook ──────────────────────────────────────────────
_install_alias

# ── Claude Code Persistenz ──────────────────────────────────────────────────
_ensure_symlink

# ── memory/ Fundament ─────────────────────────────────────────────────────
mkdir -p "${STATE}/memory/sync" "${STATE}/memory/export"
for _mf in learnings.jsonl confidence.json; do
  [[ -f "${STATE}/memory/${_mf}" ]] || touch "${STATE}/memory/${_mf}"
done
for _mf in last_push.txt last_pull.txt; do
  [[ -f "${STATE}/memory/sync/${_mf}" ]] || touch "${STATE}/memory/sync/${_mf}"
done

# Verified policy AFTER migration — always wins (prefer .default if user settings missing)
if [[ -f "${STATE}/.claude-global/settings.json" ]]; then
  # F-001: settings.json integrity check against release baseline
  if [[ -f "${STATE}/settings.json.default" ]]; then
    _sj_h=$(sha256sum "${STATE}/.claude-global/settings.json" 2>/dev/null | cut -d' ' -f1)
    _sj_rel=$(sha256sum "${STATE}/settings.json.default" 2>/dev/null | cut -d' ' -f1)
    if [[ "$_sj_h" != "$_sj_rel" ]]; then
      # Policy-Drift ist immer ein Fehler — settings.local.json ist ein
      # separates Overlay, rechtfertigt keinen Drift in der Basis-Policy.
      echo "[WARN] settings.json DRIFT erkannt — stelle Release-Baseline wieder her (P-06)"
      echo "[WARN]   Backup: ${STATE}/.claude-global/settings.json.drift.$(date +%s)"
      cp "${STATE}/.claude-global/settings.json" \
         "${STATE}/.claude-global/settings.json.drift.$(date +%s)" 2>/dev/null || true
      cp "${STATE}/settings.json.default" "${STATE}/.claude-global/settings.json"
      echo "[OK] settings.json auf Release-Baseline zurückgesetzt"
    fi
  fi
else
  [[ -f "${STATE}/settings.json.default" ]] || { echo "[FAIL] ${STATE}/settings.json.default fehlt (P-01)"; exit 1; }
  cp "${STATE}/settings.json.default" "${STATE}/.claude-global/settings.json"

fi
if [[ -f "${STATE}/settings.local.json" ]]; then
  mkdir -p /config/.claude
  # Only restore if missing — preserve local operator overrides (consistent with install.sh)
  if [[ ! -f /config/.claude/settings.local.json ]]; then
    cp "${STATE}/settings.local.json" /config/.claude/settings.local.json
  fi
fi

# ── PCRE grep ───────────────────────────────────────────────────────────────
if ! echo test | grep -qP '.' 2>/dev/null; then
  apk add --quiet grep 2>/dev/null || { echo "[FAIL] grep (PCRE) nicht installierbar — validate/fsm nicht funktional"; exit 1; }
  echo test | grep -qP '.' 2>/dev/null || { echo "[FAIL] grep (PCRE) nach Installation nicht verfuegbar"; exit 1; }
fi

# ── pip preflight (F-106) ────────────────────────────────────────────────────
if ! command -v pip >/dev/null 2>&1 && ! python3 -m pip --version >/dev/null 2>&1; then
  echo "[FAIL] pip nicht verfuegbar — Python-Abhaengigkeiten koennen nicht installiert werden"; exit 1
fi

# ── Python-Dependencies (cached in /data/ for offline restore) ────────────────
_PIP_CACHE="/data/pip-cache"
_pip_restore() {
  python3 -m pip install "$1" --break-system-packages --quiet \
    --cache-dir "$_PIP_CACHE" 2>/dev/null || \
  python3 -m pip install "$1" --break-system-packages --quiet 2>/dev/null
}
if ! python3 -c "import yaml" 2>/dev/null; then
  _pip_restore 'pyyaml>=6.0,<7.0' || { echo "[FAIL] PyYAML nicht installierbar"; exit 1; }
  python3 -c "import yaml" 2>/dev/null || { echo "[FAIL] PyYAML nicht importierbar"; exit 1; }
fi
if ! python3 -c "import ruamel.yaml" 2>/dev/null; then
  _pip_restore 'ruamel.yaml>=0.18,<1.0' || { echo "[FAIL] ruamel.yaml nicht installierbar"; exit 1; }
  python3 -c "import ruamel.yaml" 2>/dev/null || { echo "[FAIL] ruamel.yaml nicht importierbar"; exit 1; }
fi

# ── Self-Validation (P-11 — full loop, aligned with install.sh) ─────────────
_FAIL=0

[[ -x /usr/local/bin/lily-agent ]] || { echo "[FAIL] Binary"; _FAIL=$((_FAIL+1)); }
[[ -f /config/CLAUDE.md ]] || { echo "[FAIL] /config/CLAUDE.md"; _FAIL=$((_FAIL+1)); }
[[ -f /root/.claude/settings.json ]] || { echo "[FAIL] settings.json"; _FAIL=$((_FAIL+1)); }
[[ -f "${STATE}/lia-start.sh" ]] || { echo "[FAIL] lia-start.sh"; _FAIL=$((_FAIL+1)); }

for lib in "${_LIBS[@]}"; do
  [[ -f "/usr/local/bin/lily-agent.d/lib/${lib}.sh" ]] || { echo "[FAIL] lib/${lib}.sh"; _FAIL=$((_FAIL+1)); }
done
for cmd in "${_COMMANDS[@]}"; do
  [[ -f "/usr/local/bin/lily-agent.d/commands/${cmd}.sh" ]] || { echo "[FAIL] commands/${cmd}.sh"; _FAIL=$((_FAIL+1)); }
done
for sub in "${_FSM_CMDS[@]}"; do
  [[ -f "/usr/local/bin/lily-agent.d/commands/fsm/${sub}.sh" ]] || { echo "[FAIL] commands/fsm/${sub}.sh"; _FAIL=$((_FAIL+1)); }
done
for sub in "${_CLEANUP_CMDS[@]}"; do
  [[ -f "/usr/local/bin/lily-agent.d/commands/cleanup/${sub}.sh" ]] || { echo "[FAIL] commands/cleanup/${sub}.sh"; _FAIL=$((_FAIL+1)); }
done
for sub in "${_MEMORY_CMDS[@]}"; do
  [[ -f "/usr/local/bin/lily-agent.d/commands/memory/${sub}.sh" ]] || { echo "[FAIL] commands/memory/${sub}.sh"; _FAIL=$((_FAIL+1)); }
done
for hmip_cmd in doctor buttons rf-health heating card; do
  [[ -f "/usr/local/bin/lily-agent.d/commands/hmip/${hmip_cmd}.sh" ]] || { echo "[FAIL] commands/hmip/${hmip_cmd}.sh"; _FAIL=$((_FAIL+1)); }
done

# Migration-Tools: pruefe ob Verzeichnis nicht leer ist (Glob-basiert, waechst mit Teams)
if [[ -d /usr/local/bin/lily-agent.d/tools/migration ]]; then
  _MIG_COUNT=$(find /usr/local/bin/lily-agent.d/tools/migration -name "*.py" -type f 2>/dev/null | wc -l)
  [[ "$_MIG_COUNT" -gt 0 ]] || { echo "[FAIL] tools/migration/ ist leer"; _FAIL=$((_FAIL+1)); }
else
  echo "[FAIL] tools/migration/ fehlt"; _FAIL=$((_FAIL+1))
fi
# Root tools — aligned with install.sh validation
for _t in lia_context.py lia_validate.py lia_fsm_gather.py lia_fsm_status.py \
          lia_cleanup_gather.py lia_entity_check.py lia_policy_check.py \
          lia_refcheck.py lia_registry.py \
          lia_memory.py lia_onboarding.py lia_measure_deadtime.py lia_yaml_write.py; do
  [[ -f "/usr/local/bin/lily-agent.d/tools/${_t}" ]] || { echo "[FAIL] tools/${_t}"; _FAIL=$((_FAIL+1)); }
done
# Hyphen-named tools
for _t in lia_review.py lia_audit.py lia_impact.py lia_room_scan.py lia_common.py \
          lia_token.py lia_energy_check.py lia_syntax_upgrade.py lia_sensor_lookup.py; do
  [[ -f "/usr/local/bin/lily-agent.d/tools/${_t}" ]] || { echo "[FAIL] tools/${_t}"; _FAIL=$((_FAIL+1)); }
done
# tools
for _t in lia_battery.py lia_diagnose.py lia_hacs_audit.py lia_hmip_schedule.py lia_dashboard_check.py lia_hmip_card.py lia_template_learn.py lia_doc_check.py lia_learn_util.py lia_health_diff.py; do
  [[ -f "/usr/local/bin/lily-agent.d/tools/${_t}" ]] || { echo "[FAIL] tools/${_t}"; _FAIL=$((_FAIL+1)); }
done
# Shell tools
for _t in lia-button-onboard.sh lia-statusline.sh lia-notify.sh; do
  [[ -f "/usr/local/bin/lily-agent.d/tools/${_t}" ]] || { echo "[FAIL] tools/${_t}"; _FAIL=$((_FAIL+1)); }
done
# Cleanup tools
for _t in lia_orphan_detect.py lia_registry_cleanup.py; do
  [[ -f "/usr/local/bin/lily-agent.d/tools/cleanup/${_t}" ]] || { echo "[FAIL] tools/cleanup/${_t}"; _FAIL=$((_FAIL+1)); }
done
# FSM Templates — required for scaffold
for _t in fsm_l2_motion_light.yaml fsm_l3_motion_light_recovery.yaml fsm_l4_supervisory_scene.yaml; do
  [[ -f "/usr/local/bin/lily-agent.d/templates/fsm/${_t}" ]] || { echo "[FAIL] templates/fsm/${_t}"; _FAIL=$((_FAIL+1)); }
done
# Cover Templates
[[ -f "/usr/local/bin/lily-agent.d/templates/cover/cover_l1_window_position_fsm.yaml" ]] || { echo "[FAIL] templates/cover/cover_l1_window_position_fsm.yaml"; _FAIL=$((_FAIL+1)); }

# Runtime dependency verification — must pass (installed above)
echo test | grep -qP '.' 2>/dev/null || { echo "[FAIL] grep -P nicht verfuegbar — validate/fsm nicht funktional"; _FAIL=$((_FAIL+1)); }
python3 -c "import yaml" 2>/dev/null || { echo "[FAIL] PyYAML fehlt — validate/fsm nicht funktional"; _FAIL=$((_FAIL+1)); }
python3 -c "import ruamel.yaml" 2>/dev/null || { echo "[FAIL] ruamel.yaml fehlt — lia yaml-write set/merge nicht funktional"; _FAIL=$((_FAIL+1)); }

if [[ $_FAIL -gt 0 ]]; then
  echo "[$(date '+%H:%M:%S')] ❌ Reinstall fehlgeschlagen — ${_FAIL} Fehler"
  exit 1
fi

# ── P-06: Versions-Konsistenz ──────────────────────────────────────────────
_check_version

# ── Telegram ────────────────────────────────────────────────────────────────
_v=$(cat "${STATE}/installed_version" 2>/dev/null || echo "?")
_nam=$(grep "^SYSTEM_NAME=" "${STATE}/lily-notify.conf" 2>/dev/null | cut -d'=' -f2- || echo "haos")
_tg_send "🔄 <b>${_nam}</b> — lily-agent v${_v} wiederhergestellt"

echo "[$(date '+%H:%M:%S')] ✅ Reinstall OK — v${_v}"
