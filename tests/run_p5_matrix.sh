#!/bin/bash
# P5 Matrix lane. Declared port(s): 8641 8642 8643 8644 8645 (P5 range 8637-8647).
set -u
export IMPERIALISM_CHECKPOINT_DIR=$(mktemp -d /var/tmp/imp-ckpt-XXXXXX)  # test checkpoints never touch the production dir

cd "$(dirname "$0")/.."
for _v in $(compgen -v IMPERIALISM_ 2>/dev/null); do unset "$_v"; done
for p in 8641 8642 8643 8644 8645; do
  pid=$(ss -tlnp 2>/dev/null | grep ":$p " | grep -o "pid=[0-9]*" | head -1 | cut -d= -f2)
  [ -n "$pid" ] && { kill "$pid" 2>/dev/null; sleep 2; kill -9 "$pid" 2>/dev/null; }
done
OUT=$(mktemp /tmp/p5_p5_matrix.$$.XXXXXX) || exit 1
trap 'rm -f "$OUT"' EXIT
timeout 3600 python3 agents/python/test_p5_matrix.py 8641 8642 8643 8644 8645 > "$OUT" 2>&1
A=$?
tail -6 "$OUT"
if [ "$A" -ne 0 ] || ! grep -q "no poison, no drift" "$OUT"; then
  echo "P5 MATRIX TEST FAIL (exit $A)"; exit 1
fi
echo "P5 MATRIX TEST PASS"
