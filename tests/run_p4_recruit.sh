#!/bin/bash
# P4 recruit lane. Declared port: 8632 (P4 range 8632-8635).
set -u
export IMPERIALISM_CHECKPOINT_DIR=$(mktemp -d /var/tmp/imp-ckpt-XXXXXX)  # test checkpoints never touch the production dir

cd "$(dirname "$0")/.."
for _v in $(compgen -v IMPERIALISM_ 2>/dev/null); do unset "$_v"; done
for p in 8632; do
  pid=$(ss -tlnp 2>/dev/null | grep ":$p " | grep -o "pid=[0-9]*" | head -1 | cut -d= -f2)
  [ -n "$pid" ] && { kill "$pid" 2>/dev/null; sleep 2; kill -9 "$pid" 2>/dev/null; }
done
OUT=$(mktemp /tmp/p4_recruit.$$.XXXXXX) || exit 1
trap 'rm -f "$OUT"' EXIT
timeout 2400 python3 agents/python/test_p4_recruit.py 8632 > "$OUT" 2>&1
A=$?
tail -6 "$OUT"
if [ "$A" -ne 0 ] || ! grep -q "PASS" "$OUT"; then
  echo "P4 RECRUIT TEST FAIL (exit $A)"; exit 1
fi
echo "P4 RECRUIT TEST PASS"
