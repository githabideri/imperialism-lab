#!/bin/bash
# F20 startup-hardening lane. Declared ports: 8596 (valid fixture) and
# 8597 (refused boots — the process must die and never listen).
# F17 fixture: reserved ports acquired (refuse-if-occupied), driver in
# its own process group, cleanup signals only that group.
set -u
cd "$(dirname "$0")/.."
source tests/lib/fixture.sh
fixture_scrub_env
export IMPERIALISM_CHECKPOINT_DIR=$(mktemp -d /var/tmp/imp-ckpt-XXXXXX)  # test checkpoints never touch the production dir
fixture_acquire 8596 8597
OUT=$(mktemp /tmp/f20_startup.$$.XXXXXX) || exit 1
trap 'rm -f "$OUT"; fixture_cleanup' EXIT
fixture_spawn timeout 2400 python3 agents/python/test_f20_startup.py 8596 8597 > "$OUT" 2>&1
A=0
wait "$FIXTURE_PID" || A=$?
fixture_cleanup
tail -14 "$OUT"
if [ "$A" -ne 0 ] || ! grep -q "F20 STARTUP PASS" "$OUT"; then
  echo "F20 STARTUP FAIL (exit $A)" >&2
  exit 1
fi
echo "F20 STARTUP PASS"
