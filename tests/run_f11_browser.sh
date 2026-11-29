#!/bin/bash
# F11 lane — one refresh coordinator, proven by a real browser (CDP).
# Declared port: 8662 (never 8587 production, never 8601 test service).
# Fixture through tests/lib/fixture.sh (F17): the port is reserved before
# the driver starts (refuse if occupied), the driver runs as a setsid
# process group, cleanup signals only that group.
set -u
cd "$(dirname "$0")/.."
source tests/lib/fixture.sh
fixture_scrub_env
export IMPERIALISM_CHECKPOINT_DIR=$(mktemp -d /var/tmp/imp-ckpt-XXXXXX) # test checkpoints never touch the production dir
fixture_acquire 8662
A=0
OUT=$(mktemp /tmp/f11.$$.XXXXXX) || exit 1
trap 'rm -f "$OUT"; fixture_cleanup' EXIT
fixture_spawn timeout 1800 python3 agents/python/test_f11_browser.py 8662 > "$OUT" 2>&1
wait "$FIXTURE_PID" || A=$?
fixture_cleanup
tail -20 "$OUT"
if [ "$A" -ne 0 ] || ! grep -q "F11 BROWSER PASS" "$OUT"; then
  echo "F11 BROWSER TEST FAIL (exit $A)"; exit 1
fi
echo "F11 BROWSER TEST PASS"
