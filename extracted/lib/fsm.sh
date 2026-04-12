#!/bin/bash
# lib/fsm.sh — FSM dispatcher (slim router)
# — Functions split into commands/fsm/*.sh
# Sub-commands lazy-loaded on first use

cmd_fsm() {
  FSM_CMD="${2:-help}"
  FSM_FILE="${3:-}"
  TEMPLATES_DIR="/usr/local/bin/lily-agent.d/templates/fsm"

  # DE→EN Subcommand-Aliasse
  case "$FSM_CMD" in
    liste)      FSM_CMD="list" ;;
    scannen)    FSM_CMD="scan" ;;
    pruefen)    FSM_CMD="validate" ;;
    anlegen)    FSM_CMD="scaffold" ;;
    einstufen)  FSM_CMD="classify" ;;
    testen)     FSM_CMD="smoke-test" ;;
    analyse)    FSM_CMD="review" ;;
    raummodell) FSM_CMD="area-model" ;;
    wissen)     FSM_CMD="kb" ;;
    uebersicht) FSM_CMD="status" ;;
    sammlung)   FSM_CMD="gather" ;;
    hilfe)      FSM_CMD="help" ;;
  esac

  # PyYAML availability (LIA-006 — AP-10 checks need it)
  _HAS_PYYAML=1
  python3 -c "import yaml" 2>/dev/null || { _HAS_PYYAML=0; echo "⚠️  PyYAML nicht installiert — AP-10 Checks deaktiviert (pip install pyyaml --break-system-packages)" >&2; }

  # PCRE warning (only shown once per FSM session, not at startup)
  if [[ "${_LIA_HAS_PCRE:-0}" -eq 0 ]]; then
    echo "[WARN] grep -P (PCRE) not available — fsm scan/classify limited" >&2
  fi

  # P-05: scaffold/smoke-test schreiben in /config — nur im Terminal
  if in_claude_code && [[ "$FSM_CMD" =~ ^(scaffold|smoke-test)$ ]]; then
    echo "⛔ lia fsm $FSM_CMD ist innerhalb Claude Code nicht erlaubt — nur im SSH-Terminal."
    echo "   → Separates Terminal öffnen: lia fsm $FSM_CMD"
    return 1
  fi

  # ── lia fsm gather ────────────────────────────────────────────
  # Fat Tool: ALLES fuer ein FSM-Review in EINEM Aufruf

  # ── Sub-command files (lazy-loaded) ─────────────────────────────────────
  [[ -z "${_LILY_DIR:-}" ]] && \
    _LILY_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
  _FSM_DIR="${_LILY_DIR}/lily-agent.d/commands/fsm"

  # Load shared helpers (colors, _fsm_header, _ok, _err, _wrn)
  source "${_FSM_DIR}/common.sh" || { echo "❌ fsm common.sh fehlt" >&2; return 1; }

  # Dispatch to sub-command file
  case "$FSM_CMD" in
    gather|status|list|scan|classify)
      [[ -f "${_FSM_DIR}/scan.sh" ]] || { echo "❌ FSM sub-module fehlt: scan.sh" >&2; return 1; }
      source "${_FSM_DIR}/scan.sh"
      case "$FSM_CMD" in
        gather)    _fsm_gather "$@" ;;
        status)    _fsm_status "$@" ;;
        list)      _fsm_list "$@" ;;
        scan)      _fsm_scan "$@" ;;
        classify)  _fsm_classify "$@" ;;
      esac
      ;;
    validate)
      [[ -f "${_FSM_DIR}/validate.sh" ]] || { echo "❌ FSM sub-module fehlt: validate.sh" >&2; return 1; }
      source "${_FSM_DIR}/validate.sh"; _fsm_validate "$@"
      ;;
    scaffold)
      [[ -f "${_FSM_DIR}/scaffold.sh" ]] || { echo "❌ FSM sub-module fehlt: scaffold.sh" >&2; return 1; }
      source "${_FSM_DIR}/scaffold.sh"; _fsm_scaffold "$@"
      ;;
    smoke-test)
      [[ -f "${_FSM_DIR}/smoke-test.sh" ]] || { echo "❌ FSM sub-module fehlt: smoke-test.sh" >&2; return 1; }
      source "${_FSM_DIR}/smoke-test.sh"; _fsm_smoke_test "$@"
      ;;
    review)
      [[ -f "${_FSM_DIR}/review.sh" ]] || { echo "❌ FSM sub-module fehlt: review.sh" >&2; return 1; }
      source "${_FSM_DIR}/review.sh"; _fsm_review "$@"
      ;;
    kb|kb-check)
      [[ -f "${_FSM_DIR}/kb.sh" ]] || { echo "❌ FSM sub-module fehlt: kb.sh" >&2; return 1; }
      source "${_FSM_DIR}/kb.sh"; _fsm_kb "$@"
      ;;
    audit)
      [[ -f "${_FSM_DIR}/audit.sh" ]] || { echo "❌ FSM sub-module fehlt: audit.sh" >&2; return 1; }
      source "${_FSM_DIR}/audit.sh"; _fsm_audit "$@"
      ;;
    area-model)
      [[ -f "${_FSM_DIR}/area-model.sh" ]] || { echo "❌ FSM sub-module fehlt: area-model.sh" >&2; return 1; }
      source "${_FSM_DIR}/area-model.sh"; _fsm_area_model "$@"
      ;;
    *)
  echo "  lia fsm — FSM Werkzeuge"
  echo "  DE: lia fsm [subcommand auf Deutsch]"
  echo ""
  echo "  Subcommands (EN → DE):"
  echo "    lia fsm status                               FSM-Schnellblick (Tabelle)        (DE: uebersicht)"
  echo "    lia fsm gather <raum>                        ALLES fuer Review in 1 Call       (DE: sammlung)"
  echo "    lia fsm list                                 Aktive FSMs + Live-States         (DE: liste)"
  echo "    lia fsm scan <datei.yaml>                    Anti-Pattern-Scan                 (DE: scannen)"
  echo "    lia fsm validate <datei.yaml>                Validator + ha core check         (DE: pruefen)"
  echo "    lia fsm classify <datei.yaml>                FIL-Level bestimmen               (DE: einstufen)"
  echo "    lia fsm scaffold --level L2|L3|L4            FSM anlegen aus Template          (DE: anlegen)"
  echo "                     --room XX_Raum              z.B. --room 01_flur"
  echo "    lia fsm smoke-test --room XX_Raum            Automatisierter API-Test          (DE: testen)"
  echo "    lia fsm review <datei.yaml>                  Vollstaendige 6-Phasen-Analyse    (DE: analyse)"
  echo ""
  echo "  Cluster-Audit + Geraete-Analyse (Area-basiert):"
  echo "    lia fsm audit --all                          Alle Areas + Cluster (Portfolio)"
  echo "    lia fsm audit --area <n>                     Area-Audit (z.B. --area 01_flur)"
  echo "    lia fsm audit --area <n> --cluster <typ>     Cluster-Audit"
  echo "    lia fsm audit --all --include-devices        + Geraete-Achse (DO-01..DO-05)"
  echo "    lia fsm audit --area <n> --include-devices   + Sollbild-Pruefung fuer den Raum"
  echo "    lia fsm area-model --area <n>                Live-Inventar + Architektur-Empfehlung  (DE: raummodell)"
  echo "    Regel: Use-Case-Cluster ist primaerer Bewertungsgegenstand (nicht Einzeldatei)"
  echo "    AP-14: AN/AUS-Split -> gemeinsame FSM-Konsolidierung empfohlen"
  echo "    DO-05: BW/PM+Lux+Licht+Taster -> Praesenzlicht-FSM mit MANUAL_ON/OFF"
  echo ""
  echo "  FSM-KB Verwaltung (lokal gepinnt + remote geprüft + manuell importiert):"
  echo "    lia fsm kb status                            Lokale KB-Version, SHA256, Import-Datum"
  echo "    lia fsm kb check                             Remote-Version pruefen (GitLab main)  (DE: wissen)"
  echo "    lia fsm kb diff                              Normative Änderungen zusammenfassen"
  echo "    lia fsm kb import                            ⛔ Deaktiviert (nur via lia update)"
  echo "    lia fsm kb-check                             (Legacy → Alias für 'kb check')"
  echo ""
  echo "  Templates: /config/templates/fsm/"
  echo "  Playbook:  /usr/local/bin/lily-agent.d/docs/LIA_FSM_PLAYBOOK.md"
  echo "  KB:        /usr/local/bin/lily-agent.d/docs/FSM-Engineering-Standard-HA-OS-LLM-KB.md"
  echo "  KB-Quelle: https://gitlab.com/smarthomelily/HA-FSM-Engineering-Standard"
  echo ""
  return 0
      ;;
  esac
}
