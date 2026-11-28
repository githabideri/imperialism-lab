#!/bin/bash
# F16 typed-command-contract lane. Declared port: 8595 (batch C range
# 8592-8596). F17 fixture: reserved port acquired (refuse-if-occupied),
# driver in its own process group, cleanup signals only that group.
set -u
cd "$(dirname "$0")/.."
source tests/lib/fixture.sh
fixture_scrub_env
export IMPERIALISM_CHECKPOINT_DIR=$(mktemp -d /var/tmp/imp-ckpt-XXXXXX)  # test checkpoints never touch the production dir
fixture_acquire 8595
OUT=$(mktemp /tmp/f16_contract.$$.XXXXXX) || exit 1
trap 'rm -f "$OUT"; fixture_cleanup' EXIT
fixture_spawn timeout 2400 python3 agents/python/test_f16_contract.py 8595 > "$OUT" 2>&1
A=0
wait "$FIXTURE_PID" || A=$?
fixture_cleanup
tail -25 "$OUT"
if [ "$A" -ne 0 ] || ! grep -q "F16 CONTRACT PASS" "$OUT"; then
  echo "F16 CONTRACT FAIL (exit $A)" >&2
  exit 1
fi
echo "F16 CONTRACT PASS"
