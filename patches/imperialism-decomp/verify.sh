#!/bin/bash
# Drift detector: the live upstream checkout's uncommitted diff must be
# byte-identical to the committed patch. Run before builds / in CI.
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
if diff -u "$HERE/0001-depot-port-naming-fidelity.patch" <(git -C "$CHECKOUT" diff) > /dev/null; then
  echo "OK: checkout matches the committed patch (pin $PIN)"
else
  echo "FAIL: checkout diff drifts from the committed patch" >&2
  diff -u "$HERE/0001-depot-port-naming-fidelity.patch" <(git -C "$CHECKOUT" diff) | head -20
  exit 1
fi
