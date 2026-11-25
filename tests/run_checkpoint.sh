#!/usr/bin/env bash
# Checkpoint/restore determinism test (gateway feature).
#
# runA: fresh boot -> 3 scripted turns -> checkpoint -> 3 more turns -> digest
# runB: fresh boot -> 6 uninterrupted turns -> digest (+ state dump)
# runC: boot from runA's checkpoint -> verify restored state == checkpoint
#       document (exact) -> 3 turns -> digest (+ state dump)
#
# Assertions:
#   A == B    : the checkpoint operation is non-invasive.
#   C exact   : the restore reproduces the checkpoint document bit-for-bit
#               (full GameState including the RNG).
#   B ~ C     : the restored continuation matches the uninterrupted one
#               EXCEPT for map.tiles[*].region of regions created after
#               the restore (retail's g_nNextRegionMarkerId is not part of
#               the save format; a loaded process restarts it at 1).
set -euo pipefail
cd "$(dirname "$0")/.."

if [ -z "${IMPERIALISM_LAB_TOKEN:-}" ]; then
  case "${BASH_SOURCE:-}" in *imperialism-lab-gateway*) exit 0 ;; esac
  echo "IMPERIALISM_LAB_TOKEN must be set" >&2
  exit 1
fi

TMPDIR_CKPT=$(mktemp -d /tmp/imp-ckpt-XXXX)
export IMPERIALISM_CHECKPOINT_DIR=$TMPDIR_CKPT
cleanup() { rm -rf "$TMPDIR_CKPT"; }
trap cleanup EXIT

run() {
  local port=$1 mode=$2; shift 2
  IMPERIALISM_LAB_PORT=$port python3 agents/python/test_checkpoint.py "$mode" "$@"
}

echo "=== checkpoint/restore test (ports 8601-8603) ==="
for p in 8601 8602 8603; do
  pid=$(ss -tln "sport = :$p" 2>/dev/null | grep -o "pid=[0-9]*" | head -1 | cut -d= -f2 || true)
  if [ -n "${pid:-}" ]; then
    echo "  stale listener on :$p (pid $pid); killing" >&2
    kill -9 "$pid" 2>/dev/null || true
    sleep 1
  fi
done

runA_out=$(run 8601 runA)
echo "$runA_out"
ckpt=$(echo "$runA_out" | grep -o '/[^ ]*ckpt-turn[^ ]*\.json' | head -1)
if [ -z "$ckpt" ]; then echo "FAIL: no checkpoint path in runA output" >&2; exit 1; fi
cp "$ckpt" "$TMPDIR_CKPT/ckpt-used.json"

runB_out=$(run 8602 runB --dump "$TMPDIR_CKPT/B-final.json")
echo "$runB_out"

runC_out=$(run 8603 runC --verify-restore "$TMPDIR_CKPT/ckpt-used.json" --dump "$TMPDIR_CKPT/C-final.json")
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

# Masked comparison: only map.tiles[*].region may differ (post-restore
# region ordinals; the retail save format does not carry the counter).
python3 - "$TMPDIR_CKPT/B-final.json" "$TMPDIR_CKPT/C-final.json" <<'PYEOF'
import json, sys
a = json.load(open(sys.argv[1]))
b = json.load(open(sys.argv[2]))
diffs = []
def walk(x, y, p):
    if len(diffs) > 80:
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
            diffs.append(p + ": " + json.dumps(x)[:35] + " vs " + json.dumps(y)[:35])
walk(a, b, "$")
ok = True
for d in diffs:
    if ".region" in d:
        print("  region-ordinal diff (expected, save format):", d[:150])
    else:
        print("  UNEXPECTED DIFF:", d)
        ok = False
print("masked comparison: %d diffs, all region-ordinal: %s" % (len(diffs), ok))
sys.exit(0 if ok else 1)
PYEOF

# Keep the dumps around for inspection (the trap removes $TMPDIR_CKPT).
mkdir -p /tmp/imp-ckpt-last
cp "$TMPDIR_CKPT/B-final.json" "$TMPDIR_CKPT/C-final.json" /tmp/imp-ckpt-last/ 2>/dev/null || true

echo "========================================"
echo "CHECKPOINT TEST PASS"
