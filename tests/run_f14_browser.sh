#!/bin/bash
# F14 lane — strategic military control via the browser: the army attack
# path (random fixture, 8666) and the fleet path (retail scenario s1,
# 8667).
set -u
cd "$(dirname "$0")/.."
source tests/lib/fixture.sh
fixture_scrub_env
export IMPERIALISM_CHECKPOINT_DIR=$(mktemp -d /var/tmp/imp-ckpt-XXXXXX)
fixture_acquire 8666 8667
A=0
SHOTS=/tmp/f14-shots-$$
mkdir -p "$SHOTS"
OUT=$(mktemp /tmp/f14.$$.XXXXXX) || exit 1
trap 'rm -f "$OUT"; fixture_cleanup' EXIT
fixture_spawn timeout 3000 python3 agents/python/test_f14_browser.py 8666 8667 "$SHOTS" > "$OUT" 2>&1
wait "$FIXTURE_PID" || A=$?
fixture_cleanup
echo "SHOTS_DIR=$SHOTS"
tail -25 "$OUT"
if [ "$A" -ne 0 ] || ! grep -q "F14 BROWSER PASS" "$OUT"; then
  echo "F14 BROWSER TEST FAIL (exit $A)"; exit 1
fi
echo "F14 BROWSER TEST PASS"
