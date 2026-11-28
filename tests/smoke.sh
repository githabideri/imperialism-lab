#!/usr/bin/env bash
# Smoke test: boots the gateway on a test port against the retail tree and
# exercises health, auth, observation, a capital-site command and a turn walk.
# The fixture goes through tests/lib/fixture.sh (F17): the reserved port is
# acquired (REFUSE if occupied or held by a live runner; never kill a
# stranger), the gateway runs as a setsid process group (cleanup signals
# only that group), and the fixture identity is asserted before the first
# command.
set -euo pipefail
cd "$(dirname "$0")/.."
source tests/lib/fixture.sh
fixture_scrub_env
# The runner declares its fixture explicitly (the scrub cleared the
# inherited values; a caller cannot redirect the fixture behind its back).
export IMPERIALISM_RETAIL_DIR="${IMPERIALISM_RETAIL_DIR:-/srv/imperialism/retail}"
# Test-only bind: never the production port (8587) — the service owns it.
export IMPERIALISM_BIND="127.0.0.1:8593"
export IMPERIALISM_SCENARIO_INDEX=0
export IMPERIALISM_LAB_TOKEN="smoke-test-token"
export IMPERIALISM_SEED=42
BASE="http://${IMPERIALISM_BIND}"

fixture_acquire 8593

LOG=$(mktemp /tmp/imp-smoke.XXXXXX) || exit 1
BIN="${IMPERIALISM_GW_BIN:-gateway/target/release/imperialism-lab-gateway}"
[ -x "$BIN" ] || { echo "build first: cargo build --release (workspace root)"; exit 1; }

trap 'fixture_cleanup; rm -f "$LOG"' EXIT
fixture_spawn "$BIN" > "$LOG" 2>&1
fixture_wait_boot 8593 30 || { echo "FATAL: smoke fixture did not boot on :8593:" >&2; cat "$LOG" >&2; exit 1; }
# Identity before the first command: scenario fixture (a scenario_map is
# present, not the random fixture), stopped at the capital-site gate.
fixture_assert_identity 8593 "$IMPERIALISM_LAB_TOKEN" '{"phase":"CapitalSelection","scenario_map":"*"}' \
  || { echo "FATAL: smoke fixture identity mismatch (expected scenario boot at CapitalSelection)" >&2; exit 1; }

pass=0; fail=0
check() { # name expected actual
  if [ "$2" = "$3" ]; then echo "PASS: $1"; pass=$((pass+1));
  else echo "FAIL: $1 (expected $2, got $3)"; fail=$((fail+1)); fi
}

# 1. health is public and carries the pinned commit
h=$(curl -sf "$BASE/v1/health")
check "health.ok"      "true"  "$(echo "$h" | python3 -c 'import sys,json;print(str(json.load(sys.stdin)["ok"]).lower())')"
check "health.commit"  "a46830297f984167c4e0bfb9633030b284476e19" "$(echo "$h" | python3 -c 'import sys,json;print(json.load(sys.stdin)["upstream_commit"])')"

# 2. observation is 401 without a token
code=$(curl -s -o /dev/null -w '%{http_code}' "$BASE/v1/games/local/observation")
check "observation unauth" "401" "$code"

# 3. observation with token: phase + revision fields
obs=$(curl -sf -H "Authorization: Bearer $IMPERIALISM_LAB_TOKEN" "$BASE/v1/games/local/observation")
check "obs.phase"   "CapitalSelection" "$(echo "$obs" | python3 -c 'import sys,json;print(json.load(sys.stdin)["turn"]["phase"])')"
check "obs.rev0"    "0" "$(echo "$obs" | python3 -c 'import sys,json;print(json.load(sys.stdin)["revision"])')"
check "obs.legal"   "yes" "$(echo "$obs" | python3 -c 'import sys,json;a=json.load(sys.stdin)["legal_actions"];print("yes" if any(x["action"] in ("confirm_capital_site","name_pending_town") for x in a) else "no")')"

# 4. map shape
map=$(curl -sf -H "Authorization: Bearer $IMPERIALISM_LAB_TOKEN" "$BASE/v1/games/local/map")
check "map.tiles" "6480" "$(echo "$map" | python3 -c 'import sys,json;print(len(json.load(sys.stdin)["tiles"]))')"

# 5. stale revision is rejected
r=$(curl -s -o /dev/null -w '%{http_code}' -X POST -H "Authorization: Bearer $IMPERIALISM_LAB_TOKEN" -H 'content-type: application/json' \
  -d '{"action":"close_newspaper","args":{},"expected_revision":99,"request_id":"smoke-stale"}' \
  "$BASE/v1/games/local/commands")
check "stale revision 409" "409" "$r"
# 6. confirm a capital site on a tile owned by the human nation
TILE=$(echo "$map" | python3 -c '
import sys, json
m = json.load(sys.stdin)
me = '"$(echo "$obs" | python3 -c 'import sys,json;print(json.load(sys.stdin)["turn"]["active_nation"])')"'
print(next(t["i"] for t in m["tiles"] if t["owner"] == me))')
r=$(curl -sf -X POST -H "Authorization: Bearer $IMPERIALISM_LAB_TOKEN" -H 'content-type: application/json' \
  -d "{\"action\":\"confirm_capital_site\",\"args\":{\"tile\":$TILE},\"request_id\":\"smoke-capital\"}" \
  "$BASE/v1/games/local/commands")
check "capital accepted" "accepted" "$(echo "$r" | python3 -c 'import sys,json;print(json.load(sys.stdin)["status"])')"
check "capital rev1" "1" "$(echo "$r" | python3 -c 'import sys,json;print(json.load(sys.stdin)["revision"])')"

# 7. idempotent replay: same request id + payload -> same answer
r2=$(curl -sf -X POST -H "Authorization: Bearer $IMPERIALISM_LAB_TOKEN" -H 'content-type: application/json' \
  -d "{\"action\":\"confirm_capital_site\",\"args\":{\"tile\":$TILE},\"request_id\":\"smoke-capital\"}" \
  "$BASE/v1/games/local/commands")
check "replay same" "1" "$(echo "$r2" | python3 -c 'import sys,json;print(json.load(sys.stdin)["revision"])')"

# 8. same id, different payload -> 409
r3=$(curl -s -o /dev/null -w '%{http_code}' -X POST -H "Authorization: Bearer $IMPERIALISM_LAB_TOKEN" -H 'content-type: application/json' \
  -d '{"action":"close_newspaper","args":{},"request_id":"smoke-capital"}' \
  "$BASE/v1/games/local/commands")
check "id conflict 409" "409" "$r3"

# 9. wrong phase: finish_player_orders while in Newspaper (after the walk) is 409 if we're not on the map
obs2=$(curl -sf -H "Authorization: Bearer $IMPERIALISM_LAB_TOKEN" "$BASE/v1/games/local/observation")
p2=$(echo "$obs2" | python3 -c 'import sys,json;print(json.load(sys.stdin)["turn"]["phase"])')
if [ "$p2" != "PlayerOrders" ]; then
  r4=$(curl -s -o /dev/null -w '%{http_code}' -X POST -H "Authorization: Bearer $IMPERIALISM_LAB_TOKEN" -H 'content-type: application/json' \
    -d '{"action":"finish_player_orders","args":{},"request_id":"smoke-wrongphase"}' \
    "$BASE/v1/games/local/commands")
  check "wrong phase 409" "409" "$r4"
else
  echo "SKIP: already on PlayerOrders after capital confirm (scenario-dependent)"
fi

# 10. observation carries the home city's order levers
obs3=$(curl -sf -H "Authorization: Bearer $IMPERIALISM_LAB_TOKEN" "$BASE/v1/games/local/observation")
nco=$(echo "$obs3" | python3 -c 'import sys,json;print(len(json.load(sys.stdin).get("city_orders") or []))')
check "observation city_orders" "13" "$nco"

# 11. deal-book report endpoint (P2: carries the player-language deals block)
rdb=$(curl -sf -H "Authorization: Bearer $IMPERIALISM_LAB_TOKEN" "$BASE/v1/observation/deal-book")
has_t=$(echo "$rdb" | python3 -c 'import sys,json;d=json.load(sys.stdin);print(1 if "totals" in d and "sold_groups" in d and "deals" in d and "sold" in d["deals"] and "bought" in d["deals"] and "totals" in d["deals"] else 0)')
check "deal-book report" "1" "$has_t"

# 12. city-economy report endpoint (P2: pure player-language view)
reco=$(curl -sf -H "Authorization: Bearer $IMPERIALISM_LAB_TOKEN" "$BASE/v1/games/local/city-economy")
has_e=$(echo "$reco" | python3 -c 'import sys,json;d=json.load(sys.stdin);print(1 if d.get("population") and d.get("food") and d.get("warehouse") and d.get("money") and d.get("production_plan") is not None else 0)')
check "city-economy report" "1" "$has_e"

# 13. battle resolvers are phase-gated (409 outside battle phases)
pnow=$(echo "$obs3" | python3 -c 'import sys,json;print(json.load(sys.stdin)["turn"]["phase"])')
case "$pnow" in
  Military|CombatMoves|MilitaryCleanup) echo "SKIP: in a battle phase, cannot test the gate" ;;
  *)
    r5=$(curl -s -o /dev/null -w '%{http_code}' -X POST -H "Authorization: Bearer $IMPERIALISM_LAB_TOKEN" -H 'content-type: application/json' \
    -d '{"action":"auto_resolve_land_battle","args":{},"request_id":"smoke-battle"}' \
    "$BASE/v1/games/local/commands")
    check "auto-resolve phase gate 409" "409" "$r5" ;;
esac

# 13. city orders are phase-gated (409 outside the city phases)
case "$pnow" in
  CityAndTransport|Civilians) echo "SKIP: in a city phase, cannot test the gate" ;;
  *)
    r6=$(curl -s -o /dev/null -w '%{http_code}' -X POST -H "Authorization: Bearer $IMPERIALISM_LAB_TOKEN" -H 'content-type: application/json' \
    -d '{"action":"set_city_order","args":{"order":"transport_capacity","quantity":1},"request_id":"smoke-cityorder"}' \
    "$BASE/v1/games/local/commands")
    check "set_city_order phase gate 409" "409" "$r6" ;;
esac

# 14. full city-order vocabulary read model (47 rows: quantity + limit + constraint)
co=$(curl -sf -H "Authorization: Bearer $IMPERIALISM_LAB_TOKEN" "$BASE/v1/games/local/city-orders")
nco2=$(echo "$co" | python3 -c 'import sys,json;print(len(json.load(sys.stdin)["orders"]))')
check "city-orders rows" "47" "$nco2"
haslimit=$(echo "$co" | python3 -c 'import sys,json;d=json.load(sys.stdin);print(1 if all(set(o)>= {"order","quantity","limit","constraint"} for o in json.load(sys.stdin)["orders"]) else 0)')
check "city-orders fields" "1" "$haslimit"

# 15. roster read model (civilian / military / ships families)
ro=$(curl -sf -H "Authorization: Bearer $IMPERIALISM_LAB_TOKEN" "$BASE/v1/games/local/roster")
rokeys=$(echo "$ro" | python3 -c 'import sys,json;d=json.load(sys.stdin);print(1 if set(d)=={"civilian","military","ships","ship_fleet"} else 0)')
check "roster families" "1" "$rokeys"

# 16. towns read model (at least the human nation's home city marker)
tw=$(curl -sf -H "Authorization: Bearer $IMPERIALISM_LAB_TOKEN" "$BASE/v1/games/local/towns")
twc=$(echo "$tw" | python3 -c 'import sys,json;print(json.load(sys.stdin)["count"])')
check "towns >= 1" "1" "$([ "$twc" -ge 1 ] && echo 1 || echo 0)"

# 17. port-zones read model (well-formed array)
pz=$(curl -sf -H "Authorization: Bearer $IMPERIALISM_LAB_TOKEN" "$BASE/v1/games/local/port-zones")
pzk=$(echo "$pz" | python3 -c 'import sys,json;d=json.load(sys.stdin);print(1 if isinstance(d.get("port_zones"),list) and "count" in d else 0)')
check "port-zones well-formed" "1" "$pzk"

# 18. provinces read model (city tile binding + fort level per province)
pv=$(curl -sf -H "Authorization: Bearer $IMPERIALISM_LAB_TOKEN" "$BASE/v1/games/local/provinces")
pvk=$(echo "$pv" | python3 -c 'import sys,json;d=json.load(sys.stdin);print(1 if d["count"]>0 and all(set(p)>= {"province","city_tile","fort_level"} for p in d["provinces"]) else 0)')
check "provinces well-formed" "1" "$pvk"

echo "----------------------------------------"
echo "smoke: $pass passed, $fail failed"
[ "$fail" = 0 ] || exit 1
