#!/bin/bash
# P3 diplomacy regression: country intelligence, consulate/embassy
# missions, recurring grants (deal-book aid), subsidy/boycott in the
# core matrix, NPA resolution, alliance, and player-word rejections.
# Declared port: 8626 (P3 range 8624-8631).
set -u
export IMPERIALISM_CHECKPOINT_DIR=$(mktemp -d /var/tmp/imp-ckpt-XXXXXX)  # test checkpoints never touch the production dir

cd "$(dirname "$0")/.."
for _v in $(compgen -v IMPERIALISM_ 2>/dev/null); do unset "$_v"; done
for port in 8626; do
  pid=$(ss -tlnp 2>/dev/null | grep ":$port " | grep -o "pid=[0-9]*" | head -1 | cut -d= -f2)
  [ -n "$pid" ] && { kill "$pid" 2>/dev/null; sleep 2; kill -9 "$pid" 2>/dev/null; }
done
OUT_dip=$(mktemp /tmp/diplomacy.out.XXXXXX) || exit 1
trap 'rm -f "$OUT_dip"' EXIT
timeout 1800 python3 agents/python/test_diplomacy.py 8626 > "$OUT_dip" 2>&1
A=$?
tail -5 "$OUT_dip"
if [ "$A" -ne 0 ] || ! grep -q "DIPLOMACY PASS" "$OUT_dip"; then
  echo "DIPLOMACY TEST FAIL (exit $A)"; exit 1
fi
echo "DIPLOMACY TEST PASS"
