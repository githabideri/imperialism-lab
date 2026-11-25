#!/bin/bash
# Transport-development cycle: two identical boots (same seed/actions) must
# produce identical outcome digests; each run asserts the depot+port
# effects and zero TownNaming.
set -u
cd "$(dirname "$0")/.."
for port in 8594 8595; do
  pid=$(ss -tlnp 2>/dev/null | grep ":$port " | grep -o "pid=[0-9]*" | head -1 | cut -d= -f2)
  [ -n "$pid" ] && kill "$pid" 2>/dev/null && sleep 1
done
timeout 900 python3 agents/python/test_transport.py 8598 > /tmp/tp_a.out 2>&1; A=$?
timeout 900 python3 agents/python/test_transport.py 8599 > /tmp/tp_b.out 2>&1; B=$?
tail -2 /tmp/tp_a.out; echo "---"; tail -2 /tmp/tp_b.out
DA=$(grep -o "digest: [0-9a-f]*" /tmp/tp_a.out | head -1)
DB=$(grep -o "digest: [0-9a-f]*" /tmp/tp_b.out | head -1)
if [ "$A" -ne 0 ] || [ "$B" -ne 0 ] || [ -z "$DA" ] || [ "$DA" != "$DB" ]; then
  echo "TRANSPORT TEST FAIL (exit $A/$B; digests: '$DA' vs '$DB')"; exit 1
fi
echo "TRANSPORT TEST PASS (identical digests: $DA)"
