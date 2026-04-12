# commands/heating.sh — lia heating
# HmIP Heizungssteuerung: Card (Frontend) + Control (Backend)
# lily-agent
#
# Usage:
#   lia heating card setup    Komplettes Card-Setup (Scan, Dashboard, Raum-Cards)
#   lia heating card update   Card + Dashboard aktualisieren
#   lia heating card scan     Heizgruppen scannen (kein Write)
#   lia heating control ...   Heizungssteuerung (eTRV, FBH) — zukuenftig
#   lia heating               Zeigt Hilfe

cmd_heating() {
  shift 2>/dev/null || true  # remove 'heating'
  local SUB="${1:-help}"

  case "$SUB" in
    card)
      shift 2>/dev/null || true  # remove 'card'
      local ACTION="${1:-help}"
      case "$ACTION" in
        setup|update|scan)
          local _tool
          _tool=$(_find_tool "lia_heating_card_setup.py") || {
            echo "❌ lia_heating_card_setup.py nicht gefunden"
            echo "   Reinstall: bash /config/.lily-agent/reinstall.sh"
            return 1
          }
          python3 "$_tool" "$ACTION" "${@:2}" || return 1
          ;;
        help|*)
          echo "lia heating card: HmIP Wochenprogramm-Card"
          echo ""
          echo "  setup    Komplettes Setup (Scan → Dashboard → Raum-Cards)"
          echo "  update   Card/Dashboard aktualisieren wenn neue Version vorhanden"
          echo "  scan     Heizgruppen scannen (kein Write)"
          echo ""
          echo "  Regeln:"
          echo "    - climate.* mit schedule_data (HmIP-HEATING, SCTHD, WTH)"
          echo "    - Alle Sensoren vom selben Climate-Geraet"
          echo "    - P1-P6 gleichberechtigt, Default P1"
          echo "    - Diff-Check vor jedem Write (Dutycycle schonen)"
          ;;
      esac
      ;;

    control)
      echo "lia heating control: Heizungssteuerung (eTRV, FBH)"
      echo ""
      echo "  Noch nicht implementiert — wird vom Team Heating-Control gebaut."
      echo "  Geplant: Optimum Start/Stop, Vacation Mode, Saisonale Profile"
      ;;

    help|*)
      echo "lia heating: HmIP Heizung"
      echo ""
      echo "  card       Wochenprogramm-Card + Dashboard-Setup"
      echo "  control    Heizungssteuerung (eTRV, FBH) — zukuenftig"
      echo ""
      echo "  Beispiele:"
      echo "    lia heating card setup     Heizungs-Dashboard einrichten"
      echo "    lia heating card update    Card/Dashboard aktualisieren"
      echo "    lia heating card scan      Heizgruppen scannen"
      ;;
  esac
}
