#!/bin/bash
# P6 lane — read-only invariance proof.
# Declared port(s): 8656 (read-batched session), 8657 (control session) —
# inside the P6 range 8656-8666 (P5 used 8637-8655).
# The fixture goes through tests/lib/fixture.sh (F17): the reserved
# port(s) are acquired (REFUSE if occupied or held by a live runner; never
# kill a stranger), the driver runs as a setsid process group (any gateway
# it spawns stays inside the group), and cleanup signals only that group.
set -u
cd "$(dirname "$0")/.."
source tests/lib/fixture.sh
fixture_scrub_env
export IMPERIALISM_CHECKPOINT_DIR=$(mktemp -d /var/tmp/imp-ckpt-XXXXXX)  # test checkpoints never touch the production dir
fixture_acquire 8656 8657
OUT=$(mktemp /tmp/p6_p6_readonly.$$.XXXXXX) || exit 1
trap 'rm -f "$OUT"; fixture_cleanup' EXIT
fixture_spawn timeout 3600 python3 agents/python/test_p6_readonly.py > "$OUT" 2>&1
A=0
wait "$FIXTURE_PID" || A=$?
fixture_cleanup
tail -8 "$OUT"
if [ "$A" -ne 0 ] || ! grep -q "read-only invariance holds" "$OUT"; then
  echo "P6 READONLY TEST FAIL (exit $A)" >&2
  exit 1
fi
echo "P6 READONLY TEST PASS"
