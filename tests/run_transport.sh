#!/bin/bash
# Transport-development cycle: two identical boots (same seed/actions) must
# produce identical outcome digests; each run asserts the depot+port
# effects and zero TownNaming.
set -u
export IMPERIALISM_CHECKPOINT_DIR=$(mktemp -d /var/tmp/imp-ckpt-XXXXXX)  # test checkpoints never touch the production dir

cd "$(dirname "$0")/.."
OUT_TP_A=$(mktemp /tmp/tp_a.XXXXXX) || exit 1
OUT_TP_B=$(mktemp /tmp/tp_b.XXXXXX) || exit 1
trap 'rm -f "$OUT_TP_A" "$OUT_TP_B"' EXIT
# the test owns its fixture: never inherit the production env family
for _v in $(compgen -v IMPERIALISM_ 2>/dev/null); do unset "$_v"; done
for port in 8594 8595; do
  pid=$(ss -tlnp 2>/dev/null | grep ":$port " | grep -o "pid=[0-9]*" | head -1 | cut -d= -f2)
  [ -n "$pid" ] && kill "$pid" 2>/dev/null && sleep 1
done
timeout 900 python3 agents/python/test_transport.py 8598 > "$OUT_TP_A" 2>&1; A=$?
timeout 900 python3 agents/python/test_transport.py 8599 > "$OUT_TP_B" 2>&1; B=$?
tail -2 "$OUT_TP_A"; echo "---"; tail -2 "$OUT_TP_B"
DA=$(grep -o "digest: [0-9a-f]*" "$OUT_TP_A" | head -1)
DB=$(grep -o "digest: [0-9a-f]*" "$OUT_TP_B" | head -1)
if [ "$A" -ne 0 ] || [ "$B" -ne 0 ] || [ -z "$DA" ] || [ "$DA" != "$DB" ]; then
  echo "TRANSPORT TEST FAIL (exit $A/$B; digests: '$DA' vs '$DB')"; exit 1
fi
echo "TRANSPORT TEST PASS (identical digests: $DA)"
