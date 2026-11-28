#!/bin/bash
# P6 lane — the comparison harness: three baseline policies x the fixed
# fixture set, twice per cell (determinism), scoring report.
# Declared port(s): 8660 (run 1), 8661 (run 2) — one gateway at a time,
# inside the P6 range 8656-8666 (P5 used 8637-8655).
# The fixture goes through tests/lib/fixture.sh (F17): the reserved
# port(s) are acquired (REFUSE if occupied or held by a live runner; never
# kill a stranger), the driver runs as a setsid process group (any gateway
# it spawns stays inside the group), and cleanup signals only that group.
set -u
cd "$(dirname "$0")/.."
source tests/lib/fixture.sh
fixture_scrub_env
CKDIR=$(mktemp -d /var/tmp/imp-ckpt-XXXXXX)  # test checkpoints never touch the production dir
export IMPERIALISM_CHECKPOINT_DIR="$CKDIR"
RES=$(mktemp -d /var/tmp/imp-p6-results-XXXXXX)
fixture_acquire 8660 8661
OUT=$(mktemp /tmp/p6_p6_compare.$$.XXXXXX) || exit 1
trap 'rm -f "$OUT"; rm -rf "$CKDIR"; rm -rf "$RES"; fixture_cleanup' EXIT
fixture_spawn timeout 21600 python3 agents/python/test_p6_compare.py --port-a 8660 --port-b 8661 --horizon 40 --results-dir $RES > "$OUT" 2>&1
A=0
wait "$FIXTURE_PID" || A=$?
fixture_cleanup
tail -25 "$OUT"
if [ "$A" -ne 0 ] || ! grep -q "P6 COMPARE DONE" "$OUT"; then
  echo "P6 COMPARE TEST FAIL (exit $A)" >&2
  exit 1
fi
# Keep the machine-readable report (cells + per-cell replay records) in
# the lab repo: the committed evidence for the receipt.
mkdir -p docs/p6-compare-results
cp -f "$RES"/*.json docs/p6-compare-results/ 2>/dev/null
grep "P6 COMPARE DONE" "$OUT"
echo "P6 COMPARE TEST PASS"
