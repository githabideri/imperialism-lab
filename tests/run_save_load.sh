#!/bin/bash
# M08 save/load regression: checkpoint round-trip (byte-identical state),
# restored-vs-uninterrupted continuation, pending-decision refusal,
# production 403, invalid-name 422s.
set -u
export IMPERIALISM_CHECKPOINT_DIR=$(mktemp -d /var/tmp/imp-ckpt-XXXXXX)  # test checkpoints never touch the production dir

cd "$(dirname "$0")/.."
# the test owns its fixture: never inherit the production env family
for _v in $(compgen -v IMPERIALISM_ 2>/dev/null); do unset "$_v"; done
for port in 8599 8600; do
  pid=$(ss -tlnp 2>/dev/null | grep ":$port " | grep -o "pid=[0-9]*" | head -1 | cut -d= -f2)
  [ -n "$pid" ] && kill "$pid" 2>/dev/null && sleep 1
done
rm -rf /var/tmp/imperialism-lab-checkpoints-test
OUT_saveload=$(mktemp /tmp/saveload.out.XXXXXX) || exit 1
trap 'rm -f "$OUT_saveload"' EXIT
timeout 1800 python3 agents/python/test_save_load.py 8599 > "$OUT_saveload" 2>&1
A=$?
tail -4 "$OUT_saveload"
if [ "$A" -ne 0 ] || ! grep -q "SAVE/LOAD PASS" "$OUT_saveload"; then
  echo "SAVE/LOAD TEST FAIL (exit $A)"; exit 1
fi
echo "SAVE/LOAD TEST PASS"
