#!/bin/bash
# F10 lane — the ocean overlay, proven by real CDP clicks, in two
# configurations: WITH retail art (8663) and WITHOUT (8664, the retail
# dir pointed at an empty directory so every art fetch 404s — the
# public-build situation; the view must degrade to the labeled view).
set -u
cd "$(dirname "$0")/.."
source tests/lib/fixture.sh
fixture_scrub_env
export IMPERIALISM_CHECKPOINT_DIR=$(mktemp -d /var/tmp/imp-ckpt-XXXXXX)
fixture_acquire 8663 8664
A=0
SHOTS=/tmp/f10-shots-$$
mkdir -p "$SHOTS"
OUT=$(mktemp /tmp/f10.$$.XXXXXX) || exit 1
trap 'rm -f "$OUT"; fixture_cleanup' EXIT
fixture_spawn timeout 2400 python3 agents/python/test_f10_browser.py 8663 8664 "$SHOTS" > "$OUT" 2>&1
wait "$FIXTURE_PID" || A=$?
fixture_cleanup
echo "SHOTS_DIR=$SHOTS"
tail -20 "$OUT"
if [ "$A" -ne 0 ] || ! grep -q "F10 BROWSER PASS" "$OUT"; then
  echo "F10 BROWSER TEST FAIL (exit $A)"; exit 1
fi
echo "F10 BROWSER TEST PASS"
