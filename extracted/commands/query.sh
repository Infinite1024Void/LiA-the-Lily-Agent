# commands/query.sh — lia query
# Schnelle HA-API-Abfragen. Nur lesend — kein call (LL-05).
# Argumente per Environment statt Shell-Interpolation (LL-06).
#
# Usage:
#   lia query states [filter]     Alle Entities (optional Filter)
#   lia query state <entity_id>   Einzelner State
#   lia query attr <entity_id>    State + Attribute
#   lia query devices <class>     States nach device_class Attribut
#   lia query search <pattern>    Entity-IDs + friendly_name durchsuchen
#   lia query domains             Entity-Counts pro Domain

cmd_query() {
  shift  # remove 'query'

  local SUB="${1:-}"
  if [[ -z "$SUB" ]]; then
    echo "Usage: lia query <subcommand> [args]    (DE: lia abfrage)"
    echo ""
    echo "  states [filter]     Alle Entities (optional Filter)     (DE: alle)"
    echo "  state <entity_id>   Einzelner State                     (DE: zustand)"
    echo "  attr <entity_id>    State + Attribute                   (DE: details)"
    echo "  devices <class>     Nach device_class filtern           (DE: geraete)"
    echo "  search <pattern>    Freitext-Suche                      (DE: suche)"
    echo "  domains             Entity-Counts pro Domain            (DE: bereiche)"
    echo ""
    echo "  Nur lesend. Fuer Service-Calls: ha service call <domain>.<service>"
    return 1
  fi

  # DE→EN Subcommand-Aliasse
  case "$SUB" in
    alle)     SUB="states" ;;
    zustand)  SUB="state" ;;
    details)  SUB="attr" ;;
    geraete)  SUB="devices" ;;
    suche)    SUB="search" ;;
    bereiche) SUB="domains" ;;
  esac
  shift

  local API="http://supervisor/core/api"
  local AUTH="Authorization: Bearer ${SUPERVISOR_TOKEN:-}"

  if [[ -z "${SUPERVISOR_TOKEN:-}" ]]; then
    echo "ERR: SUPERVISOR_TOKEN nicht gesetzt — laeuft nicht ausserhalb HAOS Add-on" >&2
    return 1
  fi

  case "$SUB" in
    states)
      local FILTER="${1:-}"
      export LIA_QUERY_FILTER="$FILTER"
      curl -sf -H "$AUTH" "${API}/states" | python3 -c "
import json, sys, os
flt = os.environ.get('LIA_QUERY_FILTER', '')
data = json.load(sys.stdin)
matches = []
for s in sorted(data, key=lambda x: x['entity_id']):
    eid = s['entity_id']
    if flt and flt not in eid:
        continue
    fn = s.get('attributes', {}).get('friendly_name', '')
    matches.append(f'{eid:50s} {s[\"state\"]:20s} {fn}')
# Limit: ohne Filter max 50 Zeilen (Token-effizient)
limit = 50 if not flt else len(matches)
for line in matches[:limit]:
    print(line)
if len(matches) > limit:
    print(f'... und {len(matches) - limit} weitere (Filter mit: lia query states <suchbegriff>)')
"
      ;;

    state)
      local ENTITY="${1:-}"
      if [[ -z "$ENTITY" ]]; then
        echo "Usage: lia query state <entity_id>" >&2
        return 1
      fi
      if [[ ! "$ENTITY" =~ ^[a-z_]+\.[a-z0-9_]+$ ]]; then
        echo "ERR: Ungueltige Entity-ID: ${ENTITY}" >&2
        return 1
      fi
      export LIA_QUERY_ENTITY="$ENTITY"
      local _out
      _out=$(curl -sf -H "$AUTH" "${API}/states/${ENTITY}" 2>/dev/null) || { echo "ERR: Entity nicht gefunden oder API-Fehler: ${ENTITY}" >&2; return 1; }
      echo "$_out" | python3 -c "
import json, sys
data = json.load(sys.stdin)
print(f'{data[\"entity_id\"]}: {data[\"state\"]}')
" 2>/dev/null || { echo "ERR: Antwort nicht parsebar fuer: ${ENTITY}" >&2; return 1; }
      ;;

    attr)
      local ENTITY="${1:-}"
      if [[ -z "$ENTITY" ]]; then
        echo "Usage: lia query attr <entity_id>" >&2
        return 1
      fi
      if [[ ! "$ENTITY" =~ ^[a-z_]+\.[a-z0-9_]+$ ]]; then
        echo "ERR: Ungueltige Entity-ID: ${ENTITY}" >&2
        return 1
      fi
      export LIA_QUERY_ENTITY="$ENTITY"
      local _out
      _out=$(curl -sf -H "$AUTH" "${API}/states/${ENTITY}" 2>/dev/null) || { echo "ERR: Entity nicht gefunden oder API-Fehler: ${ENTITY}" >&2; return 1; }
      echo "$_out" | python3 -c "
import json, sys
data = json.load(sys.stdin)
print(f'entity_id: {data[\"entity_id\"]}')
print(f'state:     {data[\"state\"]}')
print(f'updated:   {data.get(\"last_updated\", \"?\")}')
attrs = data.get('attributes', {})
if attrs:
    print('attributes:')
    for k, v in sorted(attrs.items()):
        print(f'  {k}: {v}')
" 2>/dev/null || { echo "ERR: Antwort nicht parsebar fuer: ${ENTITY}" >&2; return 1; }
      ;;

    devices)
      local CLASS="${1:-}"
      if [[ -z "$CLASS" ]]; then
        echo "Usage: lia query devices <device_class>" >&2
        echo "  Filtert States nach device_class Attribut, nicht Device Registry." >&2
        return 1
      fi
      export LIA_QUERY_CLASS="$CLASS"
      curl -sf -H "$AUTH" "${API}/states" | python3 -c "
import json, sys, os
dc = os.environ.get('LIA_QUERY_CLASS', '')
data = json.load(sys.stdin)
found = 0
for s in sorted(data, key=lambda x: x['entity_id']):
    attrs = s.get('attributes', {})
    if attrs.get('device_class', '') == dc:
        fn = attrs.get('friendly_name', '')
        print(f'{s[\"entity_id\"]:50s} {s[\"state\"]:20s} {fn}')
        found += 1
if found == 0:
    print(f'Keine Entities mit device_class={dc} gefunden')
"
      ;;

    search)
      local PATTERN="${1:-}"
      if [[ -z "$PATTERN" ]]; then
        echo "Usage: lia query search <pattern>" >&2
        return 1
      fi
      export LIA_QUERY_PATTERN="$PATTERN"
      curl -sf -H "$AUTH" "${API}/states" | python3 -c "
import json, sys, os
pat = os.environ.get('LIA_QUERY_PATTERN', '').lower()
data = json.load(sys.stdin)
found = 0
for s in sorted(data, key=lambda x: x['entity_id']):
    eid = s['entity_id']
    fn = s.get('attributes', {}).get('friendly_name', '')
    if pat in eid.lower() or pat in fn.lower():
        print(f'{eid:50s} {s[\"state\"]:20s} {fn}')
        found += 1
if found == 0:
    print(f'Keine Treffer fuer: {pat}')
"
      ;;

    domains)
      curl -sf -H "$AUTH" "${API}/states" | python3 -c "
import json, sys
from collections import Counter
data = json.load(sys.stdin)
counts = Counter(s['entity_id'].split('.')[0] for s in data)
for domain, count in sorted(counts.items(), key=lambda x: -x[1]):
    print(f'{domain:25s} {count:5d}')
print(f'{\"TOTAL\":25s} {len(data):5d}')
"
      ;;

    *)
      echo "Unbekannter Subcommand: $SUB" >&2
      echo "Usage: lia query [states|state|attr|devices|search|domains]" >&2
      return 1
      ;;
  esac
}
