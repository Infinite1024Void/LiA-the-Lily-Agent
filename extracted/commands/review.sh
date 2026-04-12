# commands/review.sh — lia review
# Senior Automation Engineer: Verstehen, Rueckfragen, Pruefen, Verbessern.
# Domain-agnostisch: Licht, Heizung, Rollladen, Notification, Geraete, ...
# Generiert: Ablaufdiagramm (Mermaid), Rueckfragen, Domain-Checks.
#
# Usage:
#   lia review <alias_or_id>             Automation analysieren
#   lia review <alias_or_id> --json      JSON fuer Claude
#   lia review --list                    Alle Automationen auflisten
#   lia review --file <path.yaml>        Automation aus Datei

cmd_review() {
  shift  # remove 'review'

  if [[ -z "${1:-}" ]]; then
    echo "Usage: lia review <alias_or_id> [--json]"
    echo "  Analysiert eine Automation — egal welche Domaene."
    echo ""
    echo "  lia review 01_Flur_Licht_AN           Einzelne Automation"
    echo "  lia review flur --json                 JSON fuer Claude"
    echo "  lia review flur --fix                  Deterministische Patches"
    echo "  lia review --list                      Alle Automationen"
    echo "  lia review --file /config/auto.yaml    Aus Datei"
    echo ""
    echo "  Verstehen → Rueckfragen → Pruefen → Verbessern → Fixen"
    return 1
  fi

  local TOOL
  TOOL=$(_find_tool "lia_review.py") || return 1

  python3 "$TOOL" "$@"
}
