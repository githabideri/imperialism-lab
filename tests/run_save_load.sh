#!/bin/bash
# M08 save/load regression: checkpoint round-trip (byte-identical state),
# restored-vs-uninterrupted continuation, pending-decision refusal,
# production 403, invalid-name 422s.
# The fixture goes through tests/lib/fixture.sh (F17): the reserved
# port(s) are acquired (REFUSE if occupied or held by a live runner; never
# kill a stranger), the driver runs as a setsid process group (any gateway
# it spawns stays inside the group), and cleanup signals only that group.
set -u
cd "$(dirname "$0")/.."
source tests/lib/fixture.sh
fixture_scrub_env
export IMPERIALISM_CHECKPOINT_DIR=$(mktemp -d /var/tmp/imp-ckpt-XXXXXX)  # test checkpoints never touch the production dir
fixture_acquire 8599 8600
rm -rf /var/tmp/imperialism-lab-checkpoints-test
OUT=$(mktemp /tmp/saveload.$$.XXXXXX) || exit 1
trap 'rm -f "$OUT"; fixture_cleanup' EXIT
fixture_spawn timeout 1800 python3 agents/python/test_save_load.py 8599 > "$OUT" 2>&1
A=0
wait "$FIXTURE_PID" || A=$?
fixture_cleanup
tail -4 "$OUT"
if [ "$A" -ne 0 ] || ! grep -q "SAVE/LOAD PASS" "$OUT"; then
  echo "SAVE/LOAD TEST FAIL (exit $A)" >&2
  exit 1
fi
echo "SAVE/LOAD TEST PASS"
