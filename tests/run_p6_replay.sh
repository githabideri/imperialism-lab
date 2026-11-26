#!/bin/bash
# P6 lane — replay record round-trip: record a campaign, replay the exact
# command sequence against the same build, require the identical final
# state digest.
# Declared port(s): 8658 (recorded run), 8659 (replay run) — inside the
# P6 range 8656-8666 (P5 used 8637-8655).
set -u
CKDIR=$(mktemp -d /var/tmp/imp-ckpt-XXXXXX)  # test checkpoints never touch the production dir
export IMPERIALISM_CHECKPOINT_DIR="$CKDIR"

cd "$(dirname "$0")/.."
for _v in $(compgen -v IMPERIALISM_ 2>/dev/null); do unset "$_v"; done
for p in 8658 8659; do
  pid=$(ss -tlnp 2>/dev/null | grep ":$p " | grep -o "pid=[0-9]*" | head -1 | cut -d= -f2)
  [ -n "$pid" ] && { kill "$pid" 2>/dev/null; sleep 2; kill -9 "$pid" 2>/dev/null; }
done
OUT=$(mktemp /tmp/p6_p6_replay.$$.XXXXXX) || exit 1
trap 'rm -f "$OUT"; rm -rf "$CKDIR"' EXIT

# The recorded campaign: the baseline fixture (Prussia, seed 42, normal),
# the economic policy, 12 turns. The record (fixture + build identity +
# initial-state digest + full command sequence + final digest) lands in
# the lab repo as committed evidence: docs/p6-replay-record.json
REC=docs/p6-replay-record.json
VERIFY=docs/p6-replay-verify.json

timeout 1800 python3 agents/python/replay_cli.py record "$REC" 8658 \
  --policy economic --turns 12 --nation 2 --seed-text 42 > "$OUT" 2>&1
A=$?
if [ "$A" -ne 0 ] || ! grep -q "P6 REPLAY RECORD" "$OUT"; then
  tail -12 "$OUT"
  echo "P6 REPLAY TEST FAIL (record exit $A)"; exit 1
fi
timeout 1800 python3 agents/python/replay_cli.py replay "$REC" "$VERIFY" 8659 >> "$OUT" 2>&1
A=$?
tail -12 "$OUT"
for p in 8658 8659; do
  pid=$(ss -tlnp 2>/dev/null | grep ":$p " | grep -o "pid=[0-9]*" | head -1 | cut -d= -f2)
  [ -n "$pid" ] && kill "$pid" 2>/dev/null
done
if [ "$A" -ne 0 ] || ! grep -q "P6 REPLAY PASS" "$OUT"; then
  echo "P6 REPLAY TEST FAIL (replay exit $A)"; exit 1
fi
echo "P6 REPLAY TEST PASS"
