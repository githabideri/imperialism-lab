#!/bin/bash
# P4 browser verification. Declared port: 8636 (P4 range extended for the UI
# lane; P3 took 8624-8631, the P4 command lanes took 8632-8635). Never 8587
# (production) or 8601 (the test service).
# The fixture goes through tests/lib/fixture.sh (F17): the reserved port is
# acquired (REFUSE if occupied or held by a live runner; never kill a
# stranger), the driver runs as a setsid process group, and cleanup signals
# only that group.
set -u
cd "$(dirname "$0")/.."
source tests/lib/fixture.sh
fixture_scrub_env
export IMPERIALISM_CHECKPOINT_DIR=$(mktemp -d /var/tmp/imp-ckpt-XXXXXX)  # test checkpoints never touch the production dir
fixture_acquire 8636
SHOTS=/tmp/p4browser-$$
mkdir -p "$SHOTS"
OUT=$(mktemp /tmp/p4_browser.$$.XXXXXX) || exit 1
trap 'rm -f "$OUT"; fixture_cleanup' EXIT
fixture_spawn timeout 2400 python3 agents/python/test_p4_browser.py 8636 "$SHOTS" > "$OUT" 2>&1
A=0
wait "$FIXTURE_PID" || A=$?
fixture_cleanup
tail -10 "$OUT"
echo "SHOTS_DIR=$SHOTS"
if [ "$A" -ne 0 ] || ! grep -q "BROWSER PASS" "$OUT"; then
  echo "P4 BROWSER TEST FAIL (exit $A)"; exit 1
fi
echo "P4 BROWSER TEST PASS"
