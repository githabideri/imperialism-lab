#!/bin/bash
# P6 lane — the comparison harness: three baseline policies x the fixed
# fixture set, twice per cell (determinism), scoring report.
# Declared port(s): 8660 (run 1), 8661 (run 2) — one gateway at a time,
# inside the P6 range 8656-8666 (P5 used 8637-8655).
set -u
CKDIR=$(mktemp -d /var/tmp/imp-ckpt-XXXXXX)  # test checkpoints never touch the production dir
export IMPERIALISM_CHECKPOINT_DIR="$CKDIR"
RES=$(mktemp -d /var/tmp/imp-p6-results-XXXXXX)

cd "$(dirname "$0")/.."
for _v in $(compgen -v IMPERIALISM_ 2>/dev/null); do unset "$_v"; done
for p in 8660 8661; do
  pid=$(ss -tlnp 2>/dev/null | grep ":$p " | grep -o "pid=[0-9]*" | head -1 | cut -d= -f2)
  [ -n "$pid" ] && { kill "$pid" 2>/dev/null; sleep 2; kill -9 "$pid" 2>/dev/null; }
done
OUT=$(mktemp /tmp/p6_p6_compare.$$.XXXXXX) || exit 1
trap 'rm -f "$OUT"; rm -rf "$CKDIR"; rm -rf "$RES"' EXIT

# Foreground, generous timeout: 18 cells x 2 runs x up to 40 turns each.
timeout 21600 python3 agents/python/test_p6_compare.py \
  --port-a 8660 --port-b 8661 --horizon 40 --results-dir "$RES" > "$OUT" 2>&1
A=$?
tail -25 "$OUT"
for p in 8660 8661; do
  pid=$(ss -tlnp 2>/dev/null | grep ":$p " | grep -o "pid=[0-9]*" | head -1 | cut -d= -f2)
  [ -n "$pid" ] && kill "$pid" 2>/dev/null
done
if [ "$A" -ne 0 ] || ! grep -q "P6 COMPARE DONE" "$OUT"; then
  echo "P6 COMPARE TEST FAIL (exit $A)"; exit 1
fi
# Keep the machine-readable report (cells + per-cell replay records) in
# the lab repo: the committed evidence for the receipt.
mkdir -p docs/p6-compare-results
cp -f "$RES"/*.json docs/p6-compare-results/ 2>/dev/null
grep "P6 COMPARE DONE" "$OUT"
