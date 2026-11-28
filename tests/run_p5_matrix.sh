#!/bin/bash
# P5 Matrix lane. Declared port(s): 8641 8642 8643 8644 8645 (P5 range 8637-8647).
# The fixture goes through tests/lib/fixture.sh (F17): the reserved
# port(s) are acquired (REFUSE if occupied or held by a live runner; never
# kill a stranger), the driver runs as a setsid process group (any gateway
# it spawns stays inside the group), and cleanup signals only that group.
set -u
cd "$(dirname "$0")/.."
source tests/lib/fixture.sh
fixture_scrub_env
export IMPERIALISM_CHECKPOINT_DIR=$(mktemp -d /var/tmp/imp-ckpt-XXXXXX)  # test checkpoints never touch the production dir
fixture_acquire 8641 8642 8643 8644 8645
OUT=$(mktemp /tmp/p5_p5_matrix.$$.XXXXXX) || exit 1
trap 'rm -f "$OUT"; fixture_cleanup' EXIT
fixture_spawn timeout 3600 python3 agents/python/test_p5_matrix.py 8641 8642 8643 8644 8645 > "$OUT" 2>&1
A=0
wait "$FIXTURE_PID" || A=$?
fixture_cleanup
tail -6 "$OUT"
if [ "$A" -ne 0 ] || ! grep -q "no poison, no drift" "$OUT"; then
  echo "P5 MATRIX TEST FAIL (exit $A)" >&2
  exit 1
fi
echo "P5 MATRIX TEST PASS"
