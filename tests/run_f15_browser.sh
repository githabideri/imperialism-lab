#!/bin/bash
# Batch E F15 browser lane: technology purchase/cancel and the new
# diplomacy decisions (colony boycott, minor incorporation) performed
# in the browser at desktop (1280x800) and phone (390x844) widths,
# with screenshots. Declared ports: 8668 (gateway), 9337 (CDP).
set -u
cd "$(dirname "$0")/.."
source tests/lib/fixture.sh
fixture_scrub_env
# P3: the lane's gateway + CDP ports are overridable (F15_GW_PORT /
# F15_CDP_PORT); the defaults are the lane's declared ports.
GW_PORT="${F15_GW_PORT:-8668}"
CDP_PORT="${F15_CDP_PORT:-9337}"
export IMP_CDP_PORT="$CDP_PORT"
export IMPERIALISM_CHECKPOINT_DIR=$(mktemp -d /var/tmp/imp-ckpt-XXXXXX)
fixture_acquire "$GW_PORT" "$CDP_PORT"
SHOTS=$(mktemp -d /var/tmp/f15-shots-XXXXXX)
OUT=$(mktemp /tmp/f15-browser.$$.XXXXXX)
trap 'rm -f "$OUT"; fixture_cleanup' EXIT
fixture_spawn timeout 3600 python3 agents/python/test_f15_browser.py "$GW_PORT" "$SHOTS" > "$OUT" 2>&1
A=0
wait "$FIXTURE_PID" || A=$?
fixture_cleanup
tail -6 "$OUT"
echo "screenshots: $SHOTS ($(ls "$SHOTS" | wc -l) files)"
if [ "$A" -ne 0 ] || ! grep -q "F15 BROWSER LANE PASS" "$OUT"; then
  echo "F15 BROWSER LANE FAIL (exit $A)" >&2
  exit 1
fi
echo "F15 BROWSER LANE PASS"
