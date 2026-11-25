#!/bin/bash
# Apply the lab's fidelity patches to a pristine checkout of the pinned
# upstream (0001 depot/port naming, 0002 capital placement, 0003 scenario
# sea-zone densification, 0004 region-marker checkpoint accessors; they
# touch disjoint files and are applied in number order).
# Usage: apply.sh [checkout-dir] (default: /srv/imperialism-lab/upstream)
set -euo pipefail
CHECKOUT="${1:-/srv/imperialism-lab/upstream}"
HERE=$(cd "$(dirname "$0")" && pwd)
PIN=$(cat "$HERE/PIN.sha")
HEAD=$(git -C "$CHECKOUT" rev-parse HEAD 2>/dev/null || echo mismatch)
if [ "$HEAD" != "$PIN" ]; then
  echo "refusing: upstream checkout HEAD $HEAD != pinned $PIN" >&2
  exit 1
fi
if [ -n "$(git -C "$CHECKOUT" status --porcelain 2>/dev/null | grep -v '^??' || true)" ]; then
  echo "refusing: upstream checkout has uncommitted modifications (stash or review first)" >&2
  exit 1
fi
git -C "$CHECKOUT" apply --check "$HERE/0001-depot-port-naming-fidelity.patch"
git -C "$CHECKOUT" apply "$HERE/0001-depot-port-naming-fidelity.patch"
git -C "$CHECKOUT" apply --check "$HERE/0002-capital-placement-fidelity.patch"
git -C "$CHECKOUT" apply "$HERE/0002-capital-placement-fidelity.patch"
echo "applied 0001 + 0002 to $CHECKOUT (pin $PIN)"
