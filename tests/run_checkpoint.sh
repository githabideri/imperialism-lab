#!/usr/bin/env bash
# Checkpoint/restore determinism test (gateway feature, checkpoint v2).
#
# runA: fresh boot -> 3 scripted turns -> checkpoint -> 3 more turns -> digest
# runB: fresh boot -> 6 uninterrupted turns -> digest (+ state dump)
# runC: boot from runA's checkpoint -> verify restored state == checkpoint
#       document (exact) -> 3 turns -> digest (+ state dump)
#
# Assertions:
#   A == B    : the checkpoint operation is non-invasive.
#   C exact   : the restored state equals the checkpoint document
#               bit-for-bit (full GameState including the RNG).
#   B == C    : the restored continuation matches the uninterrupted one
#               bit-for-bit. Checkpoint v2 carries the live region-marker
#               counter (retail g_nNextRegionMarkerId is not part of the
#               save format and a loaded process would restart it at 1,
#               re-issuing ids of existing regions; the marker is a
#               region identity key, so the lab carries it).
#
# The fixture goes through tests/lib/fixture.sh (F17): the reserved
# ports are acquired (REFUSE if occupied or held by a live runner; never
# kill a stranger), each driver runs as a setsid process group (any
# gateway it spawns — including one a failed boot leaks — stays inside
# the group), and the fixture identity is asserted before the driver's
# first command.
set -euo pipefail
cd "$(dirname "$0")/.."
# the test owns its fixture: never inherit the production env family
source tests/lib/fixture.sh
fixture_scrub_env
# self-provision: read the token from the estate env file if the
# caller did not export it (this suite takes the token from the
# environment, unlike the other runners - 2026-11-25)
if [ -z "${IMPERIALISM_LAB_TOKEN:-}" ]; then
  IMPERIALISM_LAB_TOKEN=$(grep IMPERIALISM_LAB_TOKEN /etc/imperialism-lab.env | cut -d= -f2)
  export IMPERIALISM_LAB_TOKEN
fi

if [ -z "${IMPERIALISM_LAB_TOKEN:-}" ]; then
  case "${BASH_SOURCE:-}" in *imperialism-lab-gateway*) exit 0 ;; esac
  echo "IMPERIALISM_LAB_TOKEN must be set" >&2
  exit 1
fi

# The driver's fixture (agents/python/test_checkpoint.py): random mode,
# nation 2, difficulty normal, seed 42. runC boots from runA's
# checkpoint (mode/seed env ignored by the gateway) and restores that
# same identity, so one identity document covers all three runs. The
# phase is deliberately not asserted: it moves with the first scripted
# turn.
CKPT_IDENTITY='{"human_nation":2,"difficulty":"normal","scenario_map":null}'

TMPDIR_CKPT=$(mktemp -d /tmp/imp-ckpt-XXXX)
export IMPERIALISM_CHECKPOINT_DIR=$TMPDIR_CKPT
CKPT_OUTS=""
cleanup() { rm -rf "$TMPDIR_CKPT"; [ -n "$CKPT_OUTS" ] && rm -f $CKPT_OUTS; return 0; }
trap 'fixture_cleanup; cleanup' EXIT

# Pre-flight: 8621-8623 are this test's reserved ports. Anything else
# listening there (a deployed instance, another test) is a collision we
# must REFUSE, not absorb: the health check would otherwise pass against
# the foreign process and the test's commands would corrupt it
# (incident 2026-11-25: run against the live 8601 playtest instance).
fixture_acquire 8621 8622 8623

# One driver run on its reserved port: spawn it in its own process
# group, prove the fixture booted (public health) and carries the
# expected identity (authenticated observation, the driver's own token
# is the one this runner exported), then wait for the driver to finish.
# The driver's stdout streams to this script's stdout (as before) and
# is kept in $CKPT_LAST_OUT for the digest extraction below.
run() {
  local port=$1 mode=$2; shift 2
  local rc
  CKPT_LAST_OUT=$(mktemp /tmp/imp-ckpt-run.$$.XXXXXX)
  CKPT_OUTS="$CKPT_OUTS $CKPT_LAST_OUT"
  export IMPERIALISM_LAB_PORT=$port
  fixture_spawn python3 agents/python/test_checkpoint.py "$mode" "$@" > "$CKPT_LAST_OUT" 2>&1
  if ! fixture_wait_boot "$port" 60; then
    wait "$FIXTURE_PID" || true
    cat "$CKPT_LAST_OUT"
    echo "FATAL: run$mode fixture did not reach a healthy boot on :$port" >&2
    return 1
  fi
  if ! fixture_assert_identity "$port" "$IMPERIALISM_LAB_TOKEN" "$CKPT_IDENTITY"; then
    wait "$FIXTURE_PID" || true
    cat "$CKPT_LAST_OUT"
    echo "FATAL: run$mode fixture identity mismatch on :$port (expected $CKPT_IDENTITY)" >&2
    return 1
  fi
  rc=0
  wait "$FIXTURE_PID" || rc=$?
  cat "$CKPT_LAST_OUT"
  return $rc
}

runA_out=$(run 8621 runA) || { echo "FAIL: runA (fixture boot/identity or driver failure)"; exit 1; }
echo "$runA_out"
ckpt=$(echo "$runA_out" | grep -o '/[^ ]*ckpt-turn[^ ]*\.json' | head -1)
if [ -z "$ckpt" ]; then echo "FAIL: no checkpoint path in runA output" >&2; exit 1; fi
cp "$ckpt" "$TMPDIR_CKPT/ckpt-used.json"

runB_out=$(run 8622 runB --dump "$TMPDIR_CKPT/B-final.json") || { echo "FAIL: runB (fixture boot/identity or driver failure)"; exit 1; }
echo "$runB_out"

runC_out=$(run 8623 runC --verify-restore "$TMPDIR_CKPT/ckpt-used.json" --dump "$TMPDIR_CKPT/C-final.json") || { echo "FAIL: runC (fixture boot/identity or driver failure)"; exit 1; }
echo "$runC_out"

digest() { echo "$1" | grep '^DIGEST' | awk '{print $2}'; }
dA=$(digest "$runA_out"); dB=$(digest "$runB_out"); dC=$(digest "$runC_out")

echo "----------------------------------------"
echo "digest A (ckpt in-flight) : $dA"
echo "digest B (uninterrupted)  : $dB"
echo "digest C (restored)       : $dC"

if [ "$dA" = "$dB" ]; then
  echo "OK: checkpoint is non-invasive (A == B)"
else
  echo "FAIL: A != B (the checkpoint operation changed the source game)" >&2
  exit 1
fi
if [ "$dB" = "$dC" ]; then
  echo "OK: restored continuation is bit-for-bit identical (B == C)"
else
  echo "FAIL: B != C (restore diverges from the uninterrupted run)" >&2
  exit 1
fi

# Defense in depth: exact field-level comparison of the dumped states
# (the digest equality already implies this; the walk names any field
# that ever disagrees).
python3 - "$TMPDIR_CKPT/B-final.json" "$TMPDIR_CKPT/C-final.json" <<'PYEOF'
import json, sys
a = json.load(open(sys.argv[1]))
b = json.load(open(sys.argv[2]))
diffs = []
def walk(x, y, p):
    if len(diffs) > 40:
        return
    if isinstance(x, dict) and isinstance(y, dict):
        for k in sorted(set(x) | set(y), key=str):
            inx, iny = k in x, k in y
            if inx != iny:
                val = json.dumps(x[k] if inx else y[k])
                which = "B" if inx else "C"
                diffs.append(p + "." + k + " presence-in-" + which + " " + val[:70])
            else:
                walk(x[k], y[k], p + "." + k)
    elif isinstance(x, list) and isinstance(y, list):
        if len(x) != len(y):
            diffs.append(p + " len " + str(len(x)) + " vs " + str(len(y)))
        for i, (u, v) in enumerate(zip(x, y)):
            walk(u, v, p + "[" + str(i) + "]")
    else:
        if type(x) != type(y) or json.dumps(x) != json.dumps(y):
            diffs.append(p + ": " + json.dumps(x)[:40] + " vs " + json.dumps(y)[:40])
walk(a, b, "$")
for d in diffs:
    print("  DIFF:", d)
print("exact comparison: %d diffs" % len(diffs))
sys.exit(0 if not diffs else 1)
PYEOF

# Keep the dumps around for inspection (the trap removes $TMPDIR_CKPT).
mkdir -p /tmp/imp-ckpt-last
cp "$TMPDIR_CKPT/B-final.json" "$TMPDIR_CKPT/C-final.json" /tmp/imp-ckpt-last/ 2>/dev/null || true

echo "========================================"
echo "CHECKPOINT TEST PASS"
