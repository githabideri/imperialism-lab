#!/bin/bash
# M08 save/load regression: checkpoint round-trip (byte-identical state),
# restored-vs-uninterrupted continuation, pending-decision refusal,
# production 403, invalid-name 422s.
set -u
cd "$(dirname "$0")/.."
for port in 8599 8600; do
  pid=$(ss -tlnp 2>/dev/null | grep ":$port " | grep -o "pid=[0-9]*" | head -1 | cut -d= -f2)
  [ -n "$pid" ] && kill "$pid" 2>/dev/null && sleep 1
done
rm -rf /var/lib/imperialism-lab-checkpoints-test
timeout 1800 python3 agents/python/test_save_load.py 8599 > /tmp/saveload.out 2>&1
A=$?
tail -4 /tmp/saveload.out
if [ "$A" -ne 0 ] || ! grep -q "SAVE/LOAD PASS" /tmp/saveload.out; then
  echo "SAVE/LOAD TEST FAIL (exit $A)"; exit 1
fi
echo "SAVE/LOAD TEST PASS"
