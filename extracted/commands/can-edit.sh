# commands/can-edit.sh — lia can-edit
# Schreibbarkeits-Aussage fuer einen Pfad.
# Nutzt tools/lia_policy_check.py als Source of Truth (settings.json Deny-Regeln).
# Fail-closed: bei Policy-Fehler → BLOCKED (P-01).
#
# Usage:
#   lia can-edit <pfad>
#
# Output: STATUS (OK/BLOCKED) · GRUND · NAECHSTER SCHRITT

cmd_can_edit() {
  shift  # remove 'can-edit'

  local TARGET="${1:-}"
  if [[ -z "$TARGET" ]]; then
    echo "Usage: lia can-edit <pfad>"
    echo "  Prueft ob ein Pfad per Claude Code bearbeitbar ist."
    echo "  Source of Truth: settings.json Deny-Regeln."
    return 1
  fi

  # Normalize path + canonicalize (H-1: prevent ../ traversal)
  [[ "$TARGET" != /* ]] && TARGET="/config/$TARGET"
  TARGET=$(realpath -m "$TARGET" 2>/dev/null || echo "$TARGET")

  # Reject paths outside /config and /tmp immediately
  if [[ "$TARGET" != /config/* && "$TARGET" != /config && "$TARGET" != /tmp/* ]]; then
    echo "lia can-edit: $TARGET"
    echo "  STATUS: BLOCKED"
    echo "  GRUND:  Pfad ausserhalb /config — kein Schreibzugriff"
    echo "  NAECHSTER SCHRITT: Nur Pfade unter /config/ oder /tmp/ sind bearbeitbar"
    return 1
  fi

  local STATUS="OK"
  local REASON=""
  local NEXT=""

  # ── Policy-Check via lia_policy_check.py (Source of Truth) ────────────────
  local POLICY_TOOL
  POLICY_TOOL=$(_find_tool "lia_policy_check.py" 2>/dev/null) || POLICY_TOOL=""

  if [[ -n "$POLICY_TOOL" ]]; then
    local POLICY_OUT
    local POLICY_RC=0
    POLICY_OUT=$(python3 "$POLICY_TOOL" "$TARGET" --json 2>&1) || POLICY_RC=$?

    local POLICY_STATUS POLICY_REASON
    POLICY_STATUS=$(echo "$POLICY_OUT" | python3 -c "import json,sys; print(json.load(sys.stdin).get('status',''))" 2>/dev/null || echo "")
    POLICY_REASON=$(echo "$POLICY_OUT" | python3 -c "import json,sys; print(json.load(sys.stdin).get('reason',''))" 2>/dev/null || echo "")

    # C-1: fail-closed — ERROR/empty/crash = BLOCKED
    if [[ "$POLICY_STATUS" == "BLOCKED" ]]; then
      STATUS="BLOCKED"
      local MATCHING_RULE
      MATCHING_RULE=$(echo "$POLICY_OUT" | python3 -c "import json,sys; print(json.load(sys.stdin).get('matching_rule',''))" 2>/dev/null || echo "")
      if [[ "$POLICY_REASON" == "no_write_allow" ]]; then
        REASON="Kein Write/Edit-Allow fuer diesen Pfad in aktiver Policy (settings.json + settings.local.json)"
        NEXT="settings.local.json: expliziten Write-Allow eintragen"
      else
        REASON="Per settings.json Deny-Regel blockiert: ${MATCHING_RULE}"
      fi
    elif [[ "$POLICY_STATUS" == "OK" ]]; then
      if [[ "$POLICY_REASON" == "bash_surface" ]]; then
        # Bash(*) aktiv — kein expliziter Write-Allow, nur Shell-Reichweite (F-103)
        STATUS="CAUTION"
        REASON="Bash(*) aktiv — kein expliziter Write-Allow, nur per Shell erreichbar"
        NEXT="Fuer belastbare Write-Freigabe: expliziten Write-Allow in settings.local.json eintragen"
      fi
    elif [[ "$POLICY_STATUS" != "OK" ]]; then
      STATUS="BLOCKED"
      REASON="Policy-Check fehlgeschlagen (P-01 fail-closed)"
      NEXT="settings.json oder lia_policy_check.py pruefen; reinstall.sh"
    fi
  else
    # H-2: Ohne Policy-Tool — nur enge Allowlist, alles andere BLOCKED
    case "$TARGET" in
      /config/automations.yaml|/config/scripts.yaml|/config/scenes.yaml)
        REASON="Standard HA-Konfigurationsdatei (Policy-Tool fehlt, Fallback)"
        NEXT="Schreiben mit Backup + ha core check"
        ;;
      /config/packages/*.yaml|/config/packages/*)
        REASON="Package-Verzeichnis (Policy-Tool fehlt, Fallback)"
        NEXT="Schreiben mit Backup + ha core check"
        ;;
      /config/configuration.yaml)
        REASON="Hauptkonfiguration (Policy-Tool fehlt, Fallback)"
        NEXT="Nur gezielte Aenderungen, Backup Pflicht, ha core check"
        ;;
      /tmp/*)
        REASON="Temp-Verzeichnis — frei nutzbar"
        NEXT="Direkt schreiben, kein Backup noetig"
        ;;
      *)
        STATUS="BLOCKED"
        REASON="Policy-Tool fehlt — nur Automationen, Packages, Scenes, Scripts, /tmp erlaubt"
        NEXT="reinstall.sh ausfuehren um Policy-Tool wiederherzustellen"
        ;;
    esac
  fi

  # ── Kontexthilfe: NEXT fuer bekannte blockierte Pfade ─────────────────────
  if [[ "$STATUS" == "BLOCKED" && -z "$NEXT" ]]; then
    case "$TARGET" in
      /config/.storage/*)       NEXT="Entity-Aenderungen ueber HA Services, nicht direkt in .storage/" ;;
      /config/secrets.yaml)     NEXT="Secrets manuell im File Editor bearbeiten" ;;
      /config/.cloud*|/config/.google*|/config/.alexa*) NEXT="Cloud-Integration ueber HA UI konfigurieren" ;;
      /config/.lily-agent/reinstall.sh|/config/.lily-agent/install*.sh) NEXT="install.sh nur aus verifiziertem ZIP ausfuehren" ;;
      /config/custom_components/*) NEXT="Updates ueber HACS oder manuell im File Editor" ;;
      /config/CLAUDE.md)        NEXT="CLAUDE.md nur via install.sh aktualisieren" ;;
    esac
  fi

  # ── Kontexthilfe: REASON/NEXT fuer erlaubte Pfade ─────────────────────────
  if [[ "$STATUS" == "OK" && -z "$REASON" ]]; then
    case "$TARGET" in
      /config/automations.yaml|/config/scripts.yaml|/config/scenes.yaml)
        REASON="Standard HA-Konfigurationsdatei"; NEXT="Schreiben mit Backup + ha core check" ;;
      /config/packages/*.yaml|/config/packages/*)
        REASON="Package-Verzeichnis (FSM-Arbeitsbereich)"; NEXT="Schreiben mit Backup + ha core check" ;;
      /config/configuration.yaml)
        REASON="Hauptkonfiguration — vorsichtig bearbeiten"; NEXT="Nur gezielte Aenderungen, Backup Pflicht, ha core check" ;;
      /tmp/*)
        REASON="Temp-Verzeichnis — frei nutzbar"; NEXT="Direkt schreiben, kein Backup noetig" ;;
      /config/*)
        REASON="Unter /config — grundsaetzlich erlaubt"; NEXT="Schreiben mit Backup + ha core check" ;;
    esac
  fi

  # ── Output ────────────────────────────────────────────────────────────────
  echo "lia can-edit: $TARGET"
  echo "  STATUS: $STATUS"
  [[ -n "$REASON" ]] && echo "  GRUND:  $REASON"
  [[ -n "$NEXT" ]]   && echo "  NAECHSTER SCHRITT: $NEXT"

  # Exit codes: 0=OK (explizit erlaubt), 1=BLOCKED, 2=CAUTION (nur Bash-Surface)
  case "$STATUS" in
    OK)      return 0 ;;
    CAUTION) return 2 ;;
    *)       return 1 ;;
  esac
}
