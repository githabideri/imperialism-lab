#!/bin/bash
# P3 diplomacy regression: country intelligence, consulate/embassy
# missions, recurring grants (deal-book aid), subsidy/boycott in the
# core matrix, NPA resolution, alliance, and player-word rejections.
# Declared port: 8626 (P3 range 8624-8631).
# The fixture goes through tests/lib/fixture.sh (F17): the reserved
# port(s) are acquired (REFUSE if occupied or held by a live runner; never
# kill a stranger), the driver runs as a setsid process group (any gateway
# it spawns stays inside the group), and cleanup signals only that group.
set -u
cd "$(dirname "$0")/.."
source tests/lib/fixture.sh
fixture_scrub_env
export IMPERIALISM_CHECKPOINT_DIR=$(mktemp -d /var/tmp/imp-ckpt-XXXXXX)  # test checkpoints never touch the production dir
fixture_acquire 8626
OUT=$(mktemp /tmp/diplomacy.$$.XXXXXX) || exit 1
trap 'rm -f "$OUT"; fixture_cleanup' EXIT
fixture_spawn timeout 1800 python3 agents/python/test_diplomacy.py 8626 > "$OUT" 2>&1
A=0
wait "$FIXTURE_PID" || A=$?
fixture_cleanup
tail -5 "$OUT"
if [ "$A" -ne 0 ] || ! grep -q "DIPLOMACY PASS" "$OUT"; then
  echo "DIPLOMACY TEST FAIL (exit $A)" >&2
  exit 1
fi
echo "DIPLOMACY TEST PASS"
