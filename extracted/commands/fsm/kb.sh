#!/bin/bash
# commands/fsm/kb.sh — lily-agent FSM sub-command



_fsm_kb() {
    _fsm_header
    KB_LOCAL="/usr/local/bin/lily-agent.d/docs/FSM-Engineering-Standard-HA-OS-LLM-KB.md"
    KB_REMOTE_URL="https://gitlab.com/smarthomelily/HA-FSM-Engineering-Standard/-/raw/main/FSM-Engineering-Standard-HA-OS-LLM-KB.md"
    KB_BACKUP="${KB_LOCAL}.bak"
    KB_META="/config/.lily-agent/kb-meta.json"
    KB_SUB="${3:-status}"  # Subcommand: status | check | diff | import
    # Legacy: kb-check → check
    [[ "$FSM_CMD" == "kb-check" ]] && KB_SUB="check"

    _kb_local_version() {
      head -2 "$KB_LOCAL" 2>/dev/null | grep -oE 'v[0-9]+\.[0-9]+\.[0-9]+' | head -1
    }
    _kb_local_date() {
      head -2 "$KB_LOCAL" 2>/dev/null | grep -oE '[0-9]{4}-[0-9]{2}-[0-9]{2}' | head -1
    }
    _kb_local_sha() {
      sha256sum "$KB_LOCAL" 2>/dev/null | awk '{print $1}' | head -c 16
    }
    _kb_remote_header() {
      { curl -sf --max-time 10 "$KB_REMOTE_URL" 2>/dev/null || true; } | head -3
    }
    _kb_remote_version() {
      printf '%s\n' "$1" | grep -oE 'v[0-9]+\.[0-9]+\.[0-9]+' | head -1
    }
    _kb_remote_date() {
      printf '%s\n' "$1" | grep -oE '[0-9]{4}-[0-9]{2}-[0-9]{2}' | head -1
    }
    _kb_import_date() {
      [[ -f "$KB_META" ]] && python3 - "$KB_META" <<'PY' 2>/dev/null || echo "—"
import sys, json
try: print(json.load(open(sys.argv[1])).get('import_date','—'))
except: print('—')
PY
    }

    # ── lia fsm kb status ──────────────────────────────────────
    if [[ "$KB_SUB" == "status" ]]; then
      echo ""
      echo "  ── FSM-KB Lokaler Stand ───────────────────────────────"
      if [[ ! -f "$KB_LOCAL" ]]; then
        _err "KB nicht gefunden: $KB_LOCAL"; return 1
      fi
      echo "  Version    : $(_kb_local_version)"
      echo "  Datum      : $(_kb_local_date)"
      echo "  SHA256     : $(_kb_local_sha)…"
      echo "  Importiert : $(_kb_import_date)"
      echo "  Pfad       : $KB_LOCAL"
      echo "  Quelle     : $KB_REMOTE_URL"
      echo ""
      echo "  Hinweis: Remote-Vergleich → lia fsm kb check"
      echo ""
      return 0
    fi

    # ── lia fsm kb check ──────────────────────────────────────
    if [[ "$KB_SUB" == "check" ]]; then
      echo ""
      [[ ! -f "$KB_LOCAL" ]] && { _err "KB nicht gefunden: $KB_LOCAL"; return 1; }

      LOCAL_VER=$(_kb_local_version)
      LOCAL_DATE=$(_kb_local_date)
      echo "  Lokal:  ${LOCAL_VER:-unbekannt} (${LOCAL_DATE:-?}) SHA256: $(_kb_local_sha)…"
      echo "  Prüfe Remote …"

      REMOTE_HEADER=$(_kb_remote_header)
      if [[ -z "$REMOTE_HEADER" ]]; then
        _err "Remote nicht erreichbar: $KB_REMOTE_URL"
        echo "  Netzwerk prüfen. Weiterarbeiten mit lokaler KB ${LOCAL_VER}."
        return 1
      fi
      REMOTE_VER=$(_kb_remote_version "$REMOTE_HEADER")
      REMOTE_DATE=$(_kb_remote_date "$REMOTE_HEADER")
      echo "  Remote: ${REMOTE_VER:-unbekannt} (${REMOTE_DATE:-?})"
      echo ""

      if [[ "$LOCAL_VER" == "$REMOTE_VER" ]]; then
        _ok "KB ist aktuell (${LOCAL_VER})."
        return 0
      fi

      _wrn "Update verfügbar: ${LOCAL_VER} → ${REMOTE_VER}"
      echo ""
      echo "  Naechster Schritt:"
      echo "    lia fsm kb diff    — Normative Aenderungen zusammenfassen"
      echo "    lia update         — Gesamtes Update inkl. KB"
      echo ""
      return 0
    fi

    # ── lia fsm kb diff ───────────────────────────────────────
    if [[ "$KB_SUB" == "diff" ]]; then
      echo ""
      REMOTE_HEADER=$(_kb_remote_header)
      if [[ -z "$REMOTE_HEADER" ]]; then
        _err "Remote nicht erreichbar"; return 1
      fi
      REMOTE_VER=$(_kb_remote_version "$REMOTE_HEADER")
      LOCAL_VER=$(_kb_local_version)

      if [[ "$LOCAL_VER" == "$REMOTE_VER" ]]; then
        _ok "Kein Diff — KB ist identisch (${LOCAL_VER})."; echo ""; return 0
      fi

      echo "  ── KB Diff: ${LOCAL_VER} → ${REMOTE_VER} ───────────────────"
      echo ""
      # Remote vollständig laden für Vergleich
      TMP_REMOTE=$(mktemp)
      curl -sf --max-time 30 "$KB_REMOTE_URL" > "$TMP_REMOTE" 2>/dev/null || true
      if [[ ! -s "$TMP_REMOTE" ]]; then
        rm -f "$TMP_REMOTE"; _err "Download fehlgeschlagen"; return 1
      fi

      # Abschnittsüberschriften vergleichen (## Abschnitt X)
      echo "  Neue/geänderte Abschnitte (Überschriften-Diff):"
      { diff <(grep -E '^## ' "$KB_LOCAL") <(grep -E '^## ' "$TMP_REMOTE") || true; } | grep '^[<>]' | while IFS= read -r line; do
        [[ "$line" == \>* ]] && echo "  + ${line#> }"
        [[ "$line" == \<* ]] && echo "  - ${line#< }"
      done
      echo ""
      echo "  Zeilenzählung:"
      echo "    Lokal : $(wc -l < "$KB_LOCAL") Zeilen"
      echo "    Remote: $(wc -l < "$TMP_REMOTE") Zeilen"
      echo "    Delta : $(( $(wc -l < "$TMP_REMOTE") - $(wc -l < "$KB_LOCAL") )) Zeilen"
      rm -f "$TMP_REMOTE"
      echo ""
      echo "  Import deaktiviert — KB kommt nur via lia update"
      echo ""
      return 0
    fi

    # ── lia fsm kb import ─────────────────────────────────────
    # EXPERIMENTAL: importiert aus main-Branch, nicht release-pinned.
    # Aktualisiert weder STATE_DIR/docs noch Manifest.
    # Nur für manuelle KB-Updates zwischen Releases verwenden.
    if [[ "$KB_SUB" == "import" ]]; then
      echo ""
      echo "  ⛔ KB-Import aus dem main-Branch ist deaktiviert."
      echo ""
      echo "  Die FSM Knowledge Base wird mit lily-agent ausgeliefert"
      echo "  und nur über neue Releases aktualisiert."
      echo ""
      echo "  So erhältst du die neueste KB:"
      echo "    lia update          (prüft auf neue lily-agent Version)"
      echo "    lia fsm kb check    (zeigt was sich geändert hat)"
      echo ""
      echo "  Grund: Reproduzierbarkeit. Nach einem Import von main"
      echo "  wäre unklar, welchen KB-Stand das System hat."
      echo ""
      return 0
    fi

    # ── lia fsm kb help ────────────────────────────────────────
    echo ""
    echo "  lia fsm kb — FSM Knowledge Base"
    echo ""
    echo "  Subcommands:"
    echo "    lia fsm kb status              Lokale KB: Version, SHA256, Datum"
    echo "    lia fsm kb check               Upstream-Vergleich (unverbindlich, GitLab main)"
    echo "    lia fsm kb diff                Normative Aenderungen zusammenfassen"
    echo ""
    echo "  KB ist release-gepinnt. Updates kommen nur via lia update."
    echo ""
    return 0

}

