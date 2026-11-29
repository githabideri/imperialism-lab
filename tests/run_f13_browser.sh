#!/bin/bash
# Batch E F13 browser lane: the domestic development loop performed in
# the browser at desktop (1280x800) and phone (390x844) widths, with
# screenshots. Declared ports: 8667 (gateway), 9336 (CDP).
set -u
cd "$(dirname "$0")/.."
source tests/lib/fixture.sh
fixture_scrub_env
export IMPERIALISM_CHECKPOINT_DIR=$(mktemp -d /var/tmp/imp-ckpt-XXXXXX)
fixture_acquire 8667 9336
SHOTS=$(mktemp -d /var/tmp/f13-shots-XXXXXX)
OUT=$(mktemp /tmp/f13-browser.$$.XXXXXX)
trap 'rm -f "$OUT"; fixture_cleanup' EXIT
fixture_spawn timeout 3600 python3 agents/python/test_f13_browser.py 8667 "$SHOTS" > "$OUT" 2>&1
A=0
wait "$FIXTURE_PID" || A=$?
fixture_cleanup
tail -6 "$OUT"
echo "screenshots: $SHOTS ($(ls "$SHOTS" | wc -l) files)"
if [ "$A" -ne 0 ] || ! grep -q "F13 BROWSER LANE PASS" "$OUT"; then
  echo "F13 BROWSER LANE FAIL (exit $A)" >&2
  exit 1
fi
echo "F13 BROWSER LANE PASS"
