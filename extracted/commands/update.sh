# commands/update.sh — lia update
# Check GitLab for latest release, confirm, install via bootstrap.sh (P-04)

GITLAB_PROJECT="smarthomelily%2Flily-agent"
GITLAB_API="https://gitlab.com/api/v4/projects/${GITLAB_PROJECT}/releases/permalink/latest"

cmd_update() {
  local installed latest release_name description

  installed=$(cat "${STATE_DIR}/installed_version" 2>/dev/null || echo "unknown")

  echo ""
  echo "  🔍 Pruefe GitLab Release..."

  # ── Fetch latest release ──────────────────────────────────────────────────
  local response
  response=$(curl -fsSL --max-time 15 "$GITLAB_API" 2>/dev/null) || {
    echo "  ❌ GitLab API nicht erreichbar"
    echo "     URL: https://gitlab.com/smarthomelily/lily-agent/-/releases"
    return 1
  }

  # ── Parse response ────────────────────────────────────────────────────────
  latest=$(echo "$response" | python3 -c "
import sys, json
r = json.load(sys.stdin)
print(r.get('tag_name', '').lstrip('v'))
" 2>/dev/null) || {
    echo "  ❌ Release-Daten nicht lesbar"
    return 1
  }

  if [[ -z "$latest" ]]; then
    echo "  ❌ Kein Release auf GitLab gefunden"
    return 1
  fi

  # ── Compare ───────────────────────────────────────────────────────────────
  if [[ "$installed" == "$latest" ]]; then
    echo "  ✅ lily-agent v${installed} ist aktuell"
    echo ""
    return 0
  fi

  # ── Update available — show info ──────────────────────────────────────────
  release_name=$(echo "$response" | python3 -c "
import sys, json
r = json.load(sys.stdin)
print(r.get('name', r.get('tag_name', '')))
" 2>/dev/null || true)

  echo ""
  echo "  🆕 Update verfuegbar!"
  echo ""
  echo "     Installiert:  v${installed}"
  echo "     Verfuegbar:   v${latest}  (${release_name})"
  echo ""

  # Show CHANGELOG excerpt from release description
  description=$(echo "$response" | python3 -c "
import sys, json
desc = json.load(sys.stdin).get('description') or ''
if len(desc) > 400:
    desc = desc[:400].rsplit('\n', 1)[0] + '\n     ...'
print(desc)
" 2>/dev/null || true)

  if [[ -n "$description" ]]; then
    echo "     Aenderungen:"
    printf '%s\n' "$description" | sed 's/^/     /'
    echo ""
  fi

  # ── P-04: Human-in-the-Loop — Confirm before install ─────────────────────
  # No TTY (Claude Code / non-interactive): info-only, no install
  if [[ ! -t 0 ]]; then
    echo "  ℹ️  Kein TTY — Update nur im SSH-Terminal möglich: lia update"
    _tg_send "🆕 <b>${SYSTEM_NAME}</b> — Update v${latest} verfügbar. Im Terminal: lia update" 2>/dev/null || true
    return 0
  fi
  echo -n "  Update auf v${latest} installieren? [j/N] "
  local confirm
  read -r confirm || confirm="n"
  case "$confirm" in
    j|J|ja|Ja|JA|y|Y|yes|Yes|YES)
      echo ""
      echo "  ⬇️  Starte Update via bootstrap.sh..."
      echo ""
      # Nur lokales bootstrap.sh verwenden (mit Release persistiert, SHA256-verifiziert via manifest)
      # Kein Remote-Download-Fallback — P-01/P-08 fail-closed
      local _local_bs="${STATE_DIR}/bootstrap.sh"
      local rc=0
      if [[ -f "$_local_bs" ]]; then
        bash "$_local_bs" --version "$latest" || rc=$?
      else
        echo "  ❌ bootstrap.sh fehlt in ${STATE_DIR}/"
        echo "     Manuelles Update: Release-ZIP von GitLab herunterladen, SHA256 prüfen, install.sh ausführen"
        return 1
      fi
      if [[ $rc -eq 0 ]]; then
        _tg_send "✅ <b>${SYSTEM_NAME}</b> — Update v${installed} → v${latest} installiert" 2>/dev/null || true
      else
        echo "  ❌ Update fehlgeschlagen (exit $rc)"
        _tg_send "❌ <b>${SYSTEM_NAME}</b> — Update v${installed} → v${latest} fehlgeschlagen" 2>/dev/null || true
        return $rc
      fi
      ;;
    *)
      echo "  ⏭️  Abgebrochen"
      _tg_send "🆕 <b>${SYSTEM_NAME}</b> — Update verfuegbar: v${installed} → v${latest}" 2>/dev/null || true
      ;;
  esac

  return 0
}
