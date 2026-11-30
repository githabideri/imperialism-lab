#!/bin/bash
# P4B lane — controlled boundary tests for the incorporation gate (R05):
# eight edited-checkpoint boots on one declared port, sequential.
# Declared port: 8682 (the P4 re-review lane range 8682-8686).
set -u
cd "$(dirname "$0")/.."
source tests/lib/fixture.sh
fixture_scrub_env
CKDIR=$(mktemp -d /var/tmp/imp-ck-XXXXXX)
export IMPERIALISM_CHECKPOINT_DIR="$CKDIR"
RES=$(mktemp -d /var/tmp/imp-p4b-results-XXXXXX)
fixture_acquire 8682
OUT=$(mktemp /tmp/p6_p4b.$$.XXXXXX) || exit 1
trap 'rm -f "$OUT"; rm -rf "$CKDIR"; rm -rf "$RES"; rm -rf /var/tmp/imp-p4b; fixture_cleanup' EXIT
fixture_spawn timeout 7200 python3 agents/python/test_incorporation_boundaries.py 8682 > "$OUT" 2>&1
A=0
wait "$FIXTURE_PID" || A=$?
fixture_cleanup
tail -30 "$OUT"
# the machine-readable per-case results (oracle vs engine verdicts) are
# the lane's evidence: keep them where the caller says (default: the
# repo's P4 results area if given via $1, else a scratch dir).
DEST="${1:-$RES}"
mkdir -p "$DEST" 2>/dev/null || true
cp -f /var/tmp/imp-p4b/p4b-results-*.json "$DEST"/ 2>/dev/null || true
if [ "$A" -ne 0 ] || ! grep -q "P4B BOUNDARY LANE PASS" "$OUT"; then
  echo "P4B BOUNDARY LANE FAIL (exit $A)" >&2
  exit 1
fi
echo "P4B BOUNDARY LANE PASS"
