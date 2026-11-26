#!/bin/bash
# M02 map-view regression: shape, adjacency symmetry (odd rows + wrap),
# footprint vs independent neighbor math, viewer-relative visibility,
# purity of reads, determinism across boots.
set -u
export IMPERIALISM_CHECKPOINT_DIR=$(mktemp -d /var/tmp/imp-ckpt-XXXXXX)  # test checkpoints never touch the production dir

cd "$(dirname "$0")/.."
# the test owns its fixture: never inherit the production env family
for _v in $(compgen -v IMPERIALISM_ 2>/dev/null); do unset "$_v"; done
for port in 8597 8598; do
  pid=$(ss -tlnp 2>/dev/null | grep ":$port " | grep -o "pid=[0-9]*" | head -1 | cut -d= -f2)
  [ -n "$pid" ] && kill "$pid" 2>/dev/null && sleep 1
done
OUT_mapview=$(mktemp /tmp/mapview.out.XXXXXX) || exit 1
trap 'rm -f "$OUT_mapview"' EXIT
timeout 900 python3 agents/python/test_map_view.py 8597 > "$OUT_mapview" 2>&1
A=$?
tail -3 "$OUT_mapview"
if [ "$A" -ne 0 ] || ! grep -q "MAP VIEW PASS" "$OUT_mapview"; then
  echo "MAP VIEW TEST FAIL (exit $A)"; exit 1
fi
echo "MAP VIEW TEST PASS"
