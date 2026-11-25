#!/bin/bash
# No-naming boot regression (patch 0001): Normal and Introductory random
# boots must run their opening turns with zero TownNaming stops/actions.
set -u
cd "$(dirname "$0")/.."
for port in 8594 8595 8596; do
  pid=$(ss -tlnp 2>/dev/null | grep ":$port " | grep -o "pid=[0-9]*" | head -1 | cut -d= -f2)
  [ -n "$pid" ] && kill "$pid" 2>/dev/null && sleep 1
done
A=0; B=0
timeout 600 python3 agents/python/nz_boot.py 8594 normal 3   > /tmp/nz_a.out 2>&1 || A=$?
timeout 600 python3 agents/python/nz_boot.py 8595 introductory 3 > /tmp/nz_b.out 2>&1 || B=$?
tail -2 /tmp/nz_a.out; echo "---"; tail -2 /tmp/nz_b.out
if [ "$A" -ne 0 ] || [ "$B" -ne 0 ] || ! grep -q "NO-NAMING PASS" /tmp/nz_a.out || ! grep -q "NO-NAMING PASS" /tmp/nz_b.out; then
  echo "NZ-BOOT TEST FAIL (exit $A/$B)"; exit 1
fi
echo "NZ-BOOT TEST PASS (normal + introductory, zero naming)"
