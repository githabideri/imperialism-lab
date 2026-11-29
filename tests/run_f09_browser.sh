#!/bin/bash
# F09 lane — the tactical battlefield played with real CDP clicks: each
# viewport (phone 390x844, desktop 1440x900) plays its OWN battle, on its
# own fixture. Declared ports: 8665 (phone fixture) + 8666 (desktop
# fixture; reused by the F14 army lane, which runs after this one).
set -u
cd "$(dirname "$0")/.."
source tests/lib/fixture.sh
fixture_scrub_env
export IMPERIALISM_CHECKPOINT_DIR=$(mktemp -d /var/tmp/imp-ckpt-XXXXXX)
fixture_acquire 8665 8666
A=0
SHOTS=/tmp/f09-shots-$$
mkdir -p "$SHOTS"
OUT=$(mktemp /tmp/f09.$$.XXXXXX) || exit 1
trap 'rm -f "$OUT"; fixture_cleanup' EXIT
fixture_spawn timeout 3000 python3 agents/python/test_f09_browser.py "$SHOTS" > "$OUT" 2>&1
wait "$FIXTURE_PID" || A=$?
fixture_cleanup
echo "SHOTS_DIR=$SHOTS"
tail -30 "$OUT"
if [ "$A" -ne 0 ] || ! grep -q "F09 BROWSER PASS" "$OUT"; then
  echo "F09 BROWSER TEST FAIL (exit $A)"; exit 1
fi
echo "F09 BROWSER TEST PASS"
