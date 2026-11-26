#!/bin/bash
# P4 browser verification. Declared port: 8636 (P4 range extended for the UI
# lane; P3 took 8624-8631, the P4 command lanes took 8632-8635). Never 8587
# (production) or 8601 (the test service).
set -u
export IMPERIALISM_CHECKPOINT_DIR=$(mktemp -d /var/tmp/imp-ckpt-XXXXXX)  # test checkpoints never touch the production dir

cd "$(dirname "$0")/.."
for _v in $(compgen -v IMPERIALISM_ 2>/dev/null); do unset "$_v"; done
for p in 8636; do
  pid=$(ss -tlnp 2>/dev/null | grep ":$p " | grep -o "pid=[0-9]*" | head -1 | cut -d= -f2)
  [ -n "$pid" ] && { kill "$pid" 2>/dev/null; sleep 2; kill -9 "$pid" 2>/dev/null; }
done
SHOTS=/tmp/p4browser-$$
mkdir -p "$SHOTS"
OUT=$(mktemp /tmp/p4_browser.$$.XXXXXX) || exit 1
trap 'rm -f "$OUT"' EXIT
timeout 2400 python3 agents/python/test_p4_browser.py 8636 "$SHOTS" > "$OUT" 2>&1
A=$?
tail -10 "$OUT"
echo "SHOTS_DIR=$SHOTS"
if [ "$A" -ne 0 ] || ! grep -q "BROWSER PASS" "$OUT"; then
  echo "P4 BROWSER TEST FAIL (exit $A)"; exit 1
fi
echo "P4 BROWSER TEST PASS"
