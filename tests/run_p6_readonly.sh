#!/bin/bash
# P6 lane — read-only invariance proof.
# Declared port(s): 8656 (read-batched session), 8657 (control session) —
# inside the P6 range 8656-8666 (P5 used 8637-8655).
set -u
CKDIR=$(mktemp -d /var/tmp/imp-ckpt-XXXXXX)  # test checkpoints never touch the production dir
export IMPERIALISM_CHECKPOINT_DIR="$CKDIR"

cd "$(dirname "$0")/.."
for _v in $(compgen -v IMPERIALISM_ 2>/dev/null); do unset "$_v"; done
for p in 8656 8657; do
  pid=$(ss -tlnp 2>/dev/null | grep ":$p " | grep -o "pid=[0-9]*" | head -1 | cut -d= -f2)
  [ -n "$pid" ] && { kill "$pid" 2>/dev/null; sleep 2; kill -9 "$pid" 2>/dev/null; }
done
OUT=$(mktemp /tmp/p6_p6_readonly.$$.XXXXXX) || exit 1
trap 'rm -f "$OUT"; rm -rf "$CKDIR"' EXIT
timeout 3600 python3 agents/python/test_p6_readonly.py > "$OUT" 2>&1
A=$?
tail -8 "$OUT"
for p in 8656 8657; do
  pid=$(ss -tlnp 2>/dev/null | grep ":$p " | grep -o "pid=[0-9]*" | head -1 | cut -d= -f2)
  [ -n "$pid" ] && kill "$pid" 2>/dev/null
done
if [ "$A" -ne 0 ] || ! grep -q "read-only invariance holds" "$OUT"; then
  echo "P6 READONLY TEST FAIL (exit $A)"; exit 1
fi
echo "P6 READONLY TEST PASS"
