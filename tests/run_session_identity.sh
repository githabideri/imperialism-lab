#!/bin/bash
# F12 session (generation) identity lane. Declared port: 8652 (free slot
# between the P5 range 8637-8651 and the p6 range 8653+).
# The fixture goes through tests/lib/fixture.sh (F17): the reserved
# port(s) are acquired (REFUSE if occupied or held by a live runner; never
# kill a stranger), the driver runs as a setsid process group (any gateway
# it spawns stays inside the group), and cleanup signals only that group.
set -u
cd "$(dirname "$0")/.."
source tests/lib/fixture.sh
fixture_scrub_env
# P3: the lane's gateway + CDP ports are overridable (SID_GW_PORT /
# SID_CDP_PORT); the defaults are the lane's declared ports.
GW_PORT="${SID_GW_PORT:-8652}"
CDP_PORT="${SID_CDP_PORT:-9335}"
export IMP_CDP_PORT="$CDP_PORT"
export IMPERIALISM_CHECKPOINT_DIR=$(mktemp -d /var/tmp/imp-ckpt-XXXXXX)  # test checkpoints never touch the production dir
fixture_acquire "$GW_PORT" "$CDP_PORT"
OUT=$(mktemp /tmp/session_identity.$$.XXXXXX) || exit 1
trap 'rm -f "$OUT"; fixture_cleanup' EXIT
fixture_spawn timeout 1800 python3 agents/python/test_session_identity.py "$GW_PORT" > "$OUT" 2>&1
A=0
wait "$FIXTURE_PID" || A=$?
fixture_cleanup
tail -4 "$OUT"
if [ "$A" -ne 0 ] || ! grep -q "SESSION IDENTITY PASS" "$OUT"; then
  echo "SESSION IDENTITY TEST FAIL (exit $A)" >&2
  exit 1
fi
