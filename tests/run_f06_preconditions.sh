#!/bin/bash
# F06 legality lane. Declared port: 8592 (batch C range 8592-8596).
# The fixture goes through tests/lib/fixture.sh (F17): the reserved
# port is acquired (REFUSE if occupied or held by a live runner; never
# kill a stranger), the driver runs as a setsid process group (any
# gateway it spawns stays inside the group), and cleanup signals only
# that group.
set -u
cd "$(dirname "$0")/.."
source tests/lib/fixture.sh
fixture_scrub_env
export IMPERIALISM_CHECKPOINT_DIR=$(mktemp -d /var/tmp/imp-ckpt-XXXXXX)  # test checkpoints never touch the production dir
fixture_acquire 8592
OUT=$(mktemp /tmp/f06_preconditions.$$.XXXXXX) || exit 1
trap 'rm -f "$OUT"; fixture_cleanup' EXIT
fixture_spawn timeout 2400 python3 agents/python/test_f06_preconditions.py 8592 > "$OUT" 2>&1
A=0
wait "$FIXTURE_PID" || A=$?
fixture_cleanup
tail -8 "$OUT"
if [ "$A" -ne 0 ] || ! grep -q "F06 PRECONDITIONS PASS" "$OUT"; then
  echo "F06 PRECONDITIONS FAIL (exit $A)" >&2
  exit 1
fi
echo "F06 PRECONDITIONS PASS"
