#!/bin/bash
# Drift detector: the live upstream checkout's uncommitted diff must be
# byte-identical to what apply.sh produces from a pristine checkout at the
# pin (patches 0001 + 0002 + 0003 + 0004 + 0005 + 0006, in order). Run
# before builds / in CI.
# Usage: verify.sh [checkout-dir]
set -euo pipefail
CHECKOUT="${1:-/srv/imperialism-lab/upstream}"
HERE=$(cd "$(dirname "$0")" && pwd)
PIN=$(cat "$HERE/PIN.sha")
HEAD=$(git -C "$CHECKOUT" rev-parse HEAD 2>/dev/null || echo mismatch)
if [ "$HEAD" != "$PIN" ]; then
  echo "FAIL: checkout HEAD $HEAD != pinned $PIN" >&2
  exit 1
fi

# Materialize the expected diff in a temporary worktree at the pin.
TMP=$(mktemp -d)
trap 'rm -rf "$TMP"; git -C "$CHECKOUT" worktree remove --force "$TMP/wt" 2>/dev/null || true' EXIT
git -C "$CHECKOUT" worktree add --detach "$TMP/wt" "$PIN" >/dev/null
git -C "$TMP/wt" apply "$HERE/0001-depot-port-naming-fidelity.patch"
git -C "$TMP/wt" apply "$HERE/0002-capital-placement-fidelity.patch"
git -C "$TMP/wt" apply "$HERE/0003-scenario-sea-zone-densify.patch"
git -C "$TMP/wt" apply "$HERE/0004-region-marker-checkpoint.patch"
git -C "$TMP/wt" apply "$HERE/0005-interior-planning-checkpoint.patch"
git -C "$TMP/wt" apply "$HERE/0006-eliminated-major-guards.patch"
git -C "$TMP/wt" apply "$HERE/0007-shipid-key-deserialize.patch"
git -C "$TMP/wt" diff > "$TMP/expected.diff"

if diff -u "$TMP/expected.diff" <(git -C "$CHECKOUT" diff) > /dev/null; then
  echo "OK: checkout matches the committed patches 0001+0002+0003+0004+0005+0006+0007 (pin $PIN)"
else
  echo "FAIL: checkout diff drifts from the committed patches" >&2
  diff -u "$TMP/expected.diff" <(git -C "$CHECKOUT" diff) | head -30
  exit 1
fi
