#!/bin/bash
# No-naming boot regression (patch 0001): Normal and Introductory random
# boots must run their opening turns with zero TownNaming stops/actions.
# The fixture goes through tests/lib/fixture.sh (F17): the reserved
# ports are acquired (REFUSE if occupied or held by a live runner; never
# kill a stranger), each driver runs as a setsid process group, and
# cleanup signals only those groups.
set -u
cd "$(dirname "$0")/.."
source tests/lib/fixture.sh
fixture_scrub_env
export IMPERIALISM_CHECKPOINT_DIR=$(mktemp -d /var/tmp/imp-ckpt-XXXXXX)  # test checkpoints never touch the production dir
fixture_acquire 8594 8595 8596
OUT_NZ_A=$(mktemp /tmp/nz_a.XXXXXX) || exit 1
OUT_NZ_B=$(mktemp /tmp/nz_b.XXXXXX) || exit 1
trap 'rm -f "$OUT_NZ_A" "$OUT_NZ_B"; fixture_cleanup' EXIT
fixture_spawn timeout 600 python3 agents/python/nz_boot.py 8594 normal 3 > "$OUT_NZ_A" 2>&1
A=0
wait "$FIXTURE_PID" || A=$?
fixture_spawn timeout 600 python3 agents/python/nz_boot.py 8595 introductory 3 > "$OUT_NZ_B" 2>&1
B=0
wait "$FIXTURE_PID" || B=$?
fixture_cleanup
tail -2 "$OUT_NZ_A"; echo "---"; tail -2 "$OUT_NZ_B"
if [ "$A" -ne 0 ] || [ "$B" -ne 0 ] || ! grep -q "NO-NAMING PASS" "$OUT_NZ_A" || ! grep -q "NO-NAMING PASS" "$OUT_NZ_B"; then
  echo "NZ-BOOT TEST FAIL (exit $A/$B)"; exit 1
fi
echo "NZ-BOOT TEST PASS (normal + introductory, zero naming)"
