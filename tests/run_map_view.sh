#!/bin/bash
# M02 map-view regression: shape, adjacency symmetry (odd rows + wrap),
# footprint vs independent neighbor math, viewer-relative visibility,
# purity of reads, determinism across boots.
set -u
cd "$(dirname "$0")/.."
for port in 8597 8598; do
  pid=$(ss -tlnp 2>/dev/null | grep ":$port " | grep -o "pid=[0-9]*" | head -1 | cut -d= -f2)
  [ -n "$pid" ] && kill "$pid" 2>/dev/null && sleep 1
done
timeout 900 python3 agents/python/test_map_view.py 8597 > /tmp/mapview.out 2>&1
A=$?
tail -3 /tmp/mapview.out
if [ "$A" -ne 0 ] || ! grep -q "MAP VIEW PASS" /tmp/mapview.out; then
  echo "MAP VIEW TEST FAIL (exit $A)"; exit 1
fi
echo "MAP VIEW TEST PASS"
