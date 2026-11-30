#!/bin/bash
# P4 re-run of the P6 comparison matrix (R08). Same harness, same
# fixture set, same policies (the fixed economic + diplomatic
# policies); declared ports 8653 (run 1) and 8654 (run 2) — one
# gateway at a time, inside the P4 range 8656-8686's neighbor band
# assigned to this campaign. $1: results directory (machine-readable
# cell records + per-cell replay records).
set -u
cd "$(dirname "$0")/.."
source tests/lib/fixture.sh
fixture_scrub_env
CKDIR=$(mktemp -d /var/tmp/imp-ck-XXXXXX)
export IMPERIALISM_CHECKPOINT_DIR="$CKDIR"
RES="${1:-$(mktemp -d /var/tmp/imp-p6-results-XXXXXX)}"
mkdir -p "$RES"
fixture_acquire 8653 8654
OUT=$(mktemp /tmp/p6_p4matrix.$$.XXXXXX) || exit 1
trap 'rm -f "$OUT"; rm -rf "$CKDIR"; fixture_cleanup' EXIT
fixture_spawn timeout 43200 python3 agents/python/test_p6_compare.py --port-a 8653 --port-b 8654 --horizon 40 --results-dir "$RES" > "$OUT" 2>&1
A=0
wait "$FIXTURE_PID" || A=$?
fixture_cleanup
tail -30 "$OUT"
if [ "$A" -ne 0 ] || ! grep -q "P6 COMPARE DONE" "$OUT"; then
  echo "P4 MATRIX LANE FAIL (exit $A)" >&2
  exit 1
fi
echo "P4 MATRIX LANE PASS (records in $RES)"
