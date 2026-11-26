#!/bin/bash
# No-naming boot regression (patch 0001): Normal and Introductory random
# boots must run their opening turns with zero TownNaming stops/actions.
set -u
export IMPERIALISM_CHECKPOINT_DIR=$(mktemp -d /var/tmp/imp-ckpt-XXXXXX)  # test checkpoints never touch the production dir

cd "$(dirname "$0")/.."
OUT_NZ_A=$(mktemp /tmp/nz_a.XXXXXX) || exit 1
OUT_NZ_B=$(mktemp /tmp/nz_b.XXXXXX) || exit 1
trap 'rm -f "$OUT_NZ_A" "$OUT_NZ_B"' EXIT
# the test owns its fixture: never inherit the production env family
for _v in $(compgen -v IMPERIALISM_ 2>/dev/null); do unset "$_v"; done
for port in 8594 8595 8596; do
  pid=$(ss -tlnp 2>/dev/null | grep ":$port " | grep -o "pid=[0-9]*" | head -1 | cut -d= -f2)
  [ -n "$pid" ] && kill "$pid" 2>/dev/null && sleep 1
done
A=0; B=0
timeout 600 python3 agents/python/nz_boot.py 8594 normal 3   > "$OUT_NZ_A" 2>&1 || A=$?
timeout 600 python3 agents/python/nz_boot.py 8595 introductory 3 > "$OUT_NZ_B" 2>&1 || B=$?
tail -2 "$OUT_NZ_A"; echo "---"; tail -2 "$OUT_NZ_B"
if [ "$A" -ne 0 ] || [ "$B" -ne 0 ] || ! grep -q "NO-NAMING PASS" "$OUT_NZ_A" || ! grep -q "NO-NAMING PASS" "$OUT_NZ_B"; then
  echo "NZ-BOOT TEST FAIL (exit $A/$B)"; exit 1
fi
echo "NZ-BOOT TEST PASS (normal + introductory, zero naming)"
