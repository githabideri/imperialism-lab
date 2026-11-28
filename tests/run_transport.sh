#!/bin/bash
# Transport-development cycle: two identical boots (same seed/actions) must
# produce identical outcome digests; each run asserts the depot+port
# effects and zero TownNaming.
# Port note (F17): the old scrub loop cleared 8594/8595, but the driver
# binds 8598/8599 — the old kill protected the wrong ports. The acquire
# now covers the union: everything this runner touches.
# The fixture goes through tests/lib/fixture.sh (F17): the reserved
# port(s) are acquired (REFUSE if occupied or held by a live runner; never
# kill a stranger), the driver runs as a setsid process group (any gateway
# it spawns stays inside the group), and cleanup signals only that group.
set -u
cd "$(dirname "$0")/.."
source tests/lib/fixture.sh
fixture_scrub_env
export IMPERIALISM_CHECKPOINT_DIR=$(mktemp -d /var/tmp/imp-ckpt-XXXXXX)  # test checkpoints never touch the production dir
fixture_acquire 8594 8595 8598 8599
OUT_A=$(mktemp /tmp/tp_a.$$.XXXXXX) || exit 1
OUT_B=$(mktemp /tmp/tp_b.$$.XXXXXX) || exit 1
trap 'rm -f "$OUT_A" "$OUT_B"; fixture_cleanup' EXIT
fixture_spawn timeout 900 python3 agents/python/test_transport.py 8598 > "$OUT_A" 2>&1
A=0
wait "$FIXTURE_PID" || A=$?
fixture_spawn timeout 900 python3 agents/python/test_transport.py 8599 > "$OUT_B" 2>&1
B=0
wait "$FIXTURE_PID" || B=$?
fixture_cleanup
tail -2 "$OUT_A"; echo "---"; tail -2 "$OUT_B"
DA=$(grep -o "digest: [0-9a-f]*" "$OUT_A" | head -1)
DB=$(grep -o "digest: [0-9a-f]*" "$OUT_B" | head -1)
if [ "$A" -ne 0 ] || [ "$B" -ne 0 ] || [ -z "$DA" ] || [ "$DA" != "$DB" ]; then
  echo "TRANSPORT TEST FAIL (exit $A/$B; digests: '$DA' vs '$DB')" >&2
  exit 1
fi
echo "TRANSPORT TEST PASS (identical digests: $DA)"
