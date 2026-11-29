#!/bin/bash
# World-identity browser lane (P3 / R04): after a replacement the page
# re-reads the correct world (not stale) and a stale-id command is refused.
# Lane-portable: WORLD_GW_PORT / WORLD_CDP_PORT (defaults 8680 / 9344).
set -u
cd "$(dirname "$0")/.."
source tests/lib/fixture.sh
fixture_scrub_env
export IMPERIALISM_CHECKPOINT_DIR=$(mktemp -d /var/tmp/imp-ckpt-wid-XXXXXX)
GW_PORT="${WORLD_GW_PORT:-8680}"
CDP_PORT="${WORLD_CDP_PORT:-9344}"
export IMP_CDP_PORT="$CDP_PORT"
fixture_acquire "$GW_PORT" "$CDP_PORT"
SHOTS=/var/tmp/wid-shots-$$
mkdir -p "$SHOTS"
A=0
OUT=$(mktemp /var/tmp/wid.$$.$$.XXXXXX) || exit 1
trap 'rm -f "$OUT"; fixture_cleanup' EXIT
fixture_spawn timeout 3000 python3 agents/python/test_world_identity.py "$GW_PORT" "$SHOTS" > "$OUT" 2>&1
wait "$FIXTURE_PID" || A=$?
fixture_cleanup
echo "SHOTS_DIR=$SHOTS"
tail -20 "$OUT"
if [ "$A" -ne 0 ] || ! grep -q "WORLD IDENTITY PASS" "$OUT"; then
  echo "WORLD IDENTITY TEST FAIL (exit ${A:-?})"; exit 1
fi
echo "WORLD IDENTITY TEST PASS"
