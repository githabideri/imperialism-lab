#!/bin/bash
# P5 scenario save/load regression lane (patch 0007 work item).
# Declared ports: 8653, 8654, 8655.
# The fixture goes through tests/lib/fixture.sh (F17): the reserved
# port(s) are acquired (REFUSE if occupied or held by a live runner; never
# kill a stranger), the driver runs as a setsid process group (any gateway
# it spawns stays inside the group), and cleanup signals only that group.
set -u
cd "$(dirname "$0")/.."
source tests/lib/fixture.sh
fixture_scrub_env
export IMPERIALISM_CHECKPOINT_DIR=$(mktemp -d /var/tmp/imp-ckpt-XXXXXX)  # test checkpoints never touch the production dir
fixture_acquire 8653 8654 8655
OUT=$(mktemp /tmp/p5_saveload.$$.XXXXXX) || exit 1
trap 'rm -f "$OUT"; fixture_cleanup' EXIT
fixture_spawn timeout 3600 python3 agents/python/test_p5_saveload.py > "$OUT" 2>&1
A=0
wait "$FIXTURE_PID" || A=$?
fixture_cleanup
tail -6 "$OUT"
if [ "$A" -ne 0 ] || ! grep -q "PASS: s0 scenario checkpoint restores" "$OUT"; then
  echo "P5 SAVE/LOAD TEST FAIL (exit $A)" >&2
  exit 1
fi
echo "P5 SAVE/LOAD TEST PASS"
