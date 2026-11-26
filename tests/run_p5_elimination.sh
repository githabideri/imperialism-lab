#!/bin/bash
# P5 Elimination lane (patch 0006 work item). Declared port(s): 8648 8649.
set -u
export IMPERIALISM_CHECKPOINT_DIR=$(mktemp -d /var/tmp/imp-ckpt-XXXXXX)  # test checkpoints never touch the production dir

cd "$(dirname "$0")/.."
for _v in $(compgen -v IMPERIALISM_ 2>/dev/null); do unset "$_v"; done
for p in 8648 8649; do
  pid=$(ss -tlnp 2>/dev/null | grep ":$p " | grep -o "pid=[0-9]*" | head -1 | cut -d= -f2)
  [ -n "$pid" ] && { kill "$pid" 2>/dev/null; sleep 2; kill -9 "$pid" 2>/dev/null; }
done
OUT=$(mktemp /tmp/p5_p5_elimination.$$.XXXXXX) || exit 1
trap 'rm -f "$OUT"' EXIT
timeout 3600 python3 agents/python/test_p5_elimination.py > "$OUT" 2>&1
A=$?
tail -8 "$OUT"
if [ "$A" -ne 0 ] || ! grep -q "PASS: eliminated AI major" "$OUT"; then
  echo "P5 ELIMINATION TEST FAIL (exit $A)"; exit 1
fi
echo "P5 ELIMINATION TEST PASS"
