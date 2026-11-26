#!/bin/bash
# P5 scenario save/load regression lane (patch 0007 work item).
# Declared ports: 8653, 8654, 8655.
set -u
cd "$(dirname "$0")/.."
for _v in $(compgen -v IMPERIALISM_ 2>/dev/null); do unset "$_v"; done
for p in 8653 8654 8655; do
  pid=$(ss -tlnp 2>/dev/null | grep ":$p " | grep -o "pid=[0-9]*" | head -1 | cut -d= -f2)
  [ -n "$pid" ] && { kill "$pid" 2>/dev/null; sleep 2; kill -9 "$pid" 2>/dev/null; }
done
OUT=$(mktemp /tmp/p5_saveload.$$.XXXXXX) || exit 1
trap 'rm -f "$OUT"' EXIT
timeout 3600 python3 agents/python/test_p5_saveload.py > "$OUT" 2>&1
A=$?
tail -10 "$OUT"
if [ "$A" -ne 0 ] || ! grep -q "PASS: s0 scenario checkpoint restores" "$OUT"; then
  echo "P5 SAVE/LOAD TEST FAIL (exit $A)"; exit 1
fi
echo "P5 SAVE/LOAD TEST PASS"
