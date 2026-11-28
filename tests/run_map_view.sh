#!/bin/bash
# M02 map-view regression: shape, adjacency symmetry (odd rows + wrap),
# footprint vs independent neighbor math, viewer-relative visibility,
# purity of reads, determinism across boots.
# The fixture goes through tests/lib/fixture.sh (F17): the reserved
# port(s) are acquired (REFUSE if occupied or held by a live runner; never
# kill a stranger), the driver runs as a setsid process group (any gateway
# it spawns stays inside the group), and cleanup signals only that group.
set -u
cd "$(dirname "$0")/.."
source tests/lib/fixture.sh
fixture_scrub_env
export IMPERIALISM_CHECKPOINT_DIR=$(mktemp -d /var/tmp/imp-ckpt-XXXXXX)  # test checkpoints never touch the production dir
fixture_acquire 8597 8598
OUT=$(mktemp /tmp/mapview.$$.XXXXXX) || exit 1
trap 'rm -f "$OUT"; fixture_cleanup' EXIT
fixture_spawn timeout 900 python3 agents/python/test_map_view.py 8597 > "$OUT" 2>&1
A=0
wait "$FIXTURE_PID" || A=$?
fixture_cleanup
tail -3 "$OUT"
if [ "$A" -ne 0 ] || ! grep -q "MAP VIEW PASS" "$OUT"; then
  echo "MAP VIEW TEST FAIL (exit $A)" >&2
  exit 1
fi
echo "MAP VIEW TEST PASS"
