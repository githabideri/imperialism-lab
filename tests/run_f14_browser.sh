#!/bin/bash
# F14 lane — strategic military control via the browser: the army attack
# path (random fixture) and the fleet path (retail scenario s1).
# Lane-portable: F14_ARMY_PORT / F14_NAVY_PORT (gateways), F14_ARMY_CDP /
# F14_NAVY_CDP (chromium debug ports). Defaults keep the original ports.
set -u
cd "$(dirname "$0")/.."
source tests/lib/fixture.sh
fixture_scrub_env
export IMPERIALISM_CHECKPOINT_DIR=$(mktemp -d /var/tmp/imp-ckpt-XXXXXX)
ARMY_PORT="${F14_ARMY_PORT:-8666}"
NAVY_PORT="${F14_NAVY_PORT:-8667}"
export F14_ARMY_CDP="${F14_ARMY_CDP:-9343}"
export F14_NAVY_CDP="${F14_NAVY_CDP:-9344}"
fixture_acquire "$ARMY_PORT" "$NAVY_PORT"
A=0
SHOTS=/var/tmp/f14-shots-$$
mkdir -p "$SHOTS"
OUT=$(mktemp /var/tmp/f14.$$.$$.XXXXXX) || exit 1
trap 'rm -f "$OUT"; fixture_cleanup' EXIT
fixture_spawn timeout 3000 python3 agents/python/test_f14_browser.py "$ARMY_PORT" "$NAVY_PORT" "$SHOTS" > "$OUT" 2>&1
wait "$FIXTURE_PID" || A=$?
fixture_cleanup
echo "SHOTS_DIR=$SHOTS"
tail -30 "$OUT"
if [ "$A" -ne 0 ] || ! grep -q "F14 BROWSER PASS" "$OUT"; then
  echo "F14 BROWSER TEST FAIL (exit $A)"; exit 1
fi
echo "F14 BROWSER TEST PASS"
