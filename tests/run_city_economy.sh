#!/bin/bash
# City-economy test: recruitment / military / shipbuilding with real
# production outcomes. Two identical boots must pass and produce identical
# outcome digests (determinism check).
set -u
cd "$(dirname "$0")/.."
for port in 8596 8597; do
  pid=$(ss -tlnp 2>/dev/null | grep ":$port " | grep -o "pid=[0-9]*" | head -1 | cut -d= -f2)
  [ -n "$pid" ] && kill "$pid" 2>/dev/null && sleep 1
done
timeout 900 python3 agents/python/test_city_economy.py 8596 > /tmp/ce_a.out 2>&1; A=$?
timeout 900 python3 agents/python/test_city_economy.py 8597 > /tmp/ce_b.out 2>&1; B=$?
tail -2 /tmp/ce_a.out; echo "---"; tail -2 /tmp/ce_b.out
DA=$(grep -o "digest: [0-9a-f]*" /tmp/ce_a.out | head -1)
DB=$(grep -o "digest: [0-9a-f]*" /tmp/ce_b.out | head -1)
if [ "$A" -ne 0 ] || [ "$B" -ne 0 ] || [ -z "$DA" ] || [ "$DA" != "$DB" ]; then
  echo "CITY-ECONOMY TEST FAIL (exit $A/$B; digests: '$DA' vs '$DB')"; exit 1
fi
echo "CITY-ECONOMY TEST PASS (identical digests: $DA)"
