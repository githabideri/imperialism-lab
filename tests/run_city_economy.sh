#!/bin/bash
# City-economy test: recruitment / military / shipbuilding with real
# production outcomes. Two identical boots must pass and produce identical
# outcome digests (determinism check).
set -u
export IMPERIALISM_CHECKPOINT_DIR=$(mktemp -d /var/tmp/imp-ckpt-XXXXXX)  # test checkpoints never touch the production dir

cd "$(dirname "$0")/.."
OUT_CE_A=$(mktemp /tmp/ce_a.XXXXXX) || exit 1
OUT_CE_B=$(mktemp /tmp/ce_b.XXXXXX) || exit 1
trap 'rm -f "$OUT_CE_A" "$OUT_CE_B"' EXIT
# the test owns its fixture: never inherit the production env family
for _v in $(compgen -v IMPERIALISM_ 2>/dev/null); do unset "$_v"; done
for port in 8596 8597; do
  pid=$(ss -tlnp 2>/dev/null | grep ":$port " | grep -o "pid=[0-9]*" | head -1 | cut -d= -f2)
  [ -n "$pid" ] && kill "$pid" 2>/dev/null && sleep 1
done
timeout 900 python3 agents/python/test_city_economy.py 8596 > "$OUT_CE_A" 2>&1; A=$?
timeout 900 python3 agents/python/test_city_economy.py 8597 > "$OUT_CE_B" 2>&1; B=$?
tail -2 "$OUT_CE_A"; echo "---"; tail -2 "$OUT_CE_B"
DA=$(grep -o "digest: [0-9a-f]*" "$OUT_CE_A" | head -1)
DB=$(grep -o "digest: [0-9a-f]*" "$OUT_CE_B" | head -1)
if [ "$A" -ne 0 ] || [ "$B" -ne 0 ] || [ -z "$DA" ] || [ "$DA" != "$DB" ]; then
  echo "CITY-ECONOMY TEST FAIL (exit $A/$B; digests: '$DA' vs '$DB')"; exit 1
fi
echo "CITY-ECONOMY TEST PASS (identical digests: $DA)"
