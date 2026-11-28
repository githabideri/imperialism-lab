#!/bin/bash
# Apply the lab's fidelity patches to a pristine checkout of the pinned
# upstream (0001 depot/port naming, 0002 capital placement, 0003 scenario
# sea-zone densification, 0004 region-marker checkpoint accessors, 0005
# interior-planning checkpoint accessors, 0006 eliminated-major guards; they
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
for p in 0001-depot-port-naming-fidelity 0002-capital-placement-fidelity 0003-scenario-sea-zone-densify 0004-region-marker-checkpoint 0005-interior-planning-checkpoint 0006-eliminated-major-guards 0007-shipid-key-deserialize 0008-town-naming-fidelity; do
  git -C "$CHECKOUT" apply --check "$HERE/$p.patch"
  git -C "$CHECKOUT" apply "$HERE/$p.patch"
done
echo "applied 0001+0002+0003+0004+0005+0006+0007+0008 to $CHECKOUT (pin $PIN)"
