#!/bin/bash
# P6 lane — replay record round-trip: record a campaign, replay the exact
# command sequence against the same build, require the identical final
# state digest.
# Declared port(s): 8658 (recorded run), 8659 (replay run) — inside the
# P6 range 8656-8666 (P5 used 8637-8655).
# The fixture goes through tests/lib/fixture.sh (F17): both ports are
# acquired up front (REFUSE if occupied or held by a live runner; never
# kill a stranger), each driver runs as a setsid process group, and
# cleanup signals only those groups.
set -u
CKDIR=$(mktemp -d /var/tmp/imp-ckpt-XXXXXX)  # test checkpoints never touch the production dir
export IMPERIALISM_CHECKPOINT_DIR="$CKDIR"

cd "$(dirname "$0")/.."
source tests/lib/fixture.sh
fixture_scrub_env
fixture_acquire 8658 8659
OUT=$(mktemp /tmp/p6_p6_replay.$$.XXXXXX) || exit 1
trap 'rm -f "$OUT"; rm -rf "$CKDIR"; fixture_cleanup' EXIT

# The recorded campaign: the baseline fixture (Prussia, seed 42, normal),
# the economic policy, 12 turns. The record (fixture + build identity +
# initial-state digest + full command sequence + final digest) lands in
# the lab repo as committed evidence: docs/p6-replay-record.json
REC=docs/p6-replay-record.json
VERIFY=docs/p6-replay-verify.json

fixture_spawn timeout 1800 python3 agents/python/replay_cli.py record "$REC" 8658 \
  --policy economic --turns 12 --nation 2 --seed-text 42 > "$OUT" 2>&1
A=0
wait "$FIXTURE_PID" || A=$?
if [ "$A" -ne 0 ] || ! grep -q "P6 REPLAY RECORD" "$OUT"; then
  tail -12 "$OUT"
  echo "P6 REPLAY TEST FAIL (record exit $A)"; exit 1
fi
fixture_spawn timeout 1800 python3 agents/python/replay_cli.py replay "$REC" "$VERIFY" 8659 >> "$OUT" 2>&1
A=0
wait "$FIXTURE_PID" || A=$?
tail -12 "$OUT"
fixture_cleanup
if [ "$A" -ne 0 ] || ! grep -q "P6 REPLAY PASS" "$OUT"; then
  echo "P6 REPLAY TEST FAIL (replay exit $A)"; exit 1
fi
echo "P6 REPLAY TEST PASS"
