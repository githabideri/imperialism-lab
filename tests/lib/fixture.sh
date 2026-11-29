#!/bin/bash
# fixture.sh — shared fixture launcher for the test runners (F17, 2026-11-28).
#
# A "fixture" is a gateway a test runner brings up to run against, on a
# port the runner reserved. A listening port proves nothing about
# ownership: the old per-runner "scrub" loops killed whatever pid owned
# a fixed port (SIGTERM, then SIGKILL), which can be the production
# instance or another test's gateway (incident 2026-11-25: a runner ran
# against the live 8601 playtest instance). The rules this lib encodes:
#
#   fixture_scrub_env
#       Unsets the gateway's game-state environment variables
#       (gateway/src/main.rs boot()) by name, one at a time: the runner
#       then declares its fixture explicitly. IMPERIALISM_LAB_TOKEN is
#       kept (auth material is not game state); the asset path is reset
#       to the documented default; binary paths are cleared so a runner
#       must name its binary explicitly.
#
#   fixture_acquire PORT...
#       Claims the runner's reserved ports. REFUSES (exit 1) if any is
#       already listening, or if another live runner holds its lock.
#       Never kills a stranger. Locks live under /var/tmp/imp-lab-fixture
#       (one directory per port, one lock file; a dead holder is stolen).
#
#   fixture_spawn CMD...
#       Starts the fixture (or the driver that spawns it) with setsid:
#       a new session and process group, where the group leader's pid
#       equals the group id. The pid+pgid is appended to each port lock
#       so cleanup can find the whole tree (including a gateway a
#       crashed driver leaked). The runner then does:
#           fixture_spawn CMD... > out 2>&1
#           wait "$FIXTURE_PID"
#
#   fixture_wait_boot PORT [TIMEOUT]
#       Polls the public /v1/health until ok. In the lanes where the
#       runner spawns the gateway this is the "booted before the first
#       command" proof; it gives up early if the fixture process died.
#
#   fixture_assert_identity PORT TOKEN EXPECTED_JSON
#       GET /v1/games/local/observation with the fixture's token and
#       compares EXPECTED_JSON against the document's `turn` block.
#       Value = exact match; null = must be null; "*" = must be present
#       (non-null). Run it before the first command in the lanes where
#       the runner owns the fixture token. In the python-driven lanes
#       the driver holds the token (it generates it), so the
#       authenticated identity check stays in the driver's own boot
#       gate; the launcher's job there is that the port is ours before
#       the driver starts and the fixture tree is our group.
#       Note: the observation does not expose the core's RNG seed (it
#       drives the fixture but is not part of the serialized turn view);
#       a lane's two-boot digest equality is the seed proof. What this
#       assert covers is the rest of the identity: nation, difficulty,
#       scenario_map (mode), phase, calendar.
#
#   fixture_cleanup
#       Signals ONLY the process groups this runner spawned (TERM,
#       short wait, KILL), then removes the port locks. Never touches a
#       pid it did not spawn. Idempotent; belongs in the runner's
#       EXIT trap.
#
# Runners source this AFTER their `cd` to the repo root and call the
# functions in this order:
#   fixture_scrub_env; (declare fixture env) ; fixture_acquire PORT...
#   fixture_spawn ...; wait "$FIXTURE_PID"
#   (fixture_wait_boot / fixture_assert_identity where the lane can)
#   fixture_cleanup (explicit after the verdict, and in the trap)

LOCKDIR=/var/tmp/imp-lab-fixture
FIXTURE_PID=""
FIXTURE_GROUPS=""
FIXTURE_PORTS=""

# -- environment ----------------------------------------------------------

fixture_scrub_env() {
  # The gateway's game-state inputs (gateway/src/main.rs boot()),
  # named individually: an inherited value is a caller's fixture, not
  # ours, and the runner declares its own below.
  unset IMPERIALISM_MODE \
        IMPERIALISM_SCENARIO_INDEX \
        IMPERIALISM_SCENARIO_ID \
        IMPERIALISM_RANDOM_SEED \
        IMPERIALISM_RANDOM_CLOCK \
        IMPERIALISM_NATION \
        IMPERIALISM_DIFFICULTY \
        IMPERIALISM_SEED \
        IMPERIALISM_BIND \
        IMPERIALISM_CHECKPOINT \
        IMPERIALISM_CHECKPOINT_DIR \
        IMPERIALISM_LAB_PORT
  # Binary / base URLs: cleared; a runner that needs them names them
  # explicitly (an inherited one would silently point the fixture at
  # somebody else's build or instance).
  unset IMPERIALISM_GW_BIN IMPERIALISM_LAB_BIN IMPERIALISM_LAB_BASE
  # Asset path: the documented default, overridable by the runner.
  export IMPERIALISM_RETAIL_DIR="${IMPERIALISM_RETAIL_DIR:-/srv/imperialism/retail}"
  # IMPERIALISM_LAB_TOKEN is deliberately NOT cleared: it is auth
  # material, not game state, and the runner decides whether its
  # fixture uses it.
  return 0
}

# -- acquisition ----------------------------------------------------------

_port_holder() {
  # pid of a listener on :$1 (empty when none or not visible to us)
  ss -tlnp 2>/dev/null | grep ":$1 " | grep -o "pid=[0-9]*" | head -1 | cut -d= -f2
  return 0
}

_port_listening() {
  ss -tln 2>/dev/null | grep -q ":$1 "
}

fixture_acquire() {
  local port d holder runner
  for port in "$@"; do
    FIXTURE_PORTS="$FIXTURE_PORTS $port"
    d="$LOCKDIR/port-$port"
    # Service-owned ports are never fixture ports, even while the
    # service is down: a lane gateway would be a ghost on the
    # services address, and the next systemctl start would fail or
    # steal it back. (2026-11-29: a stray pkill -f on the release
    # binary killed BOTH lab services at once; the lanes must not
    # sit on 8587/8601 whatever else happens.)
    case "$port" in
      8587|8601)
        echo "FATAL: port $port belongs to a lab service (production/test); lanes may not acquire it" >&2
        fixture_cleanup
        exit 1
        ;;
    esac
    if _port_listening "$port"; then
      holder=$(_port_holder "$port")
      echo "FATAL: fixture port $port is occupied${holder:+ (pid $holder)}; refusing to run (free it first; a listener does not prove it is ours)" >&2
      fixture_cleanup
      exit 1
    fi
    if [ -d "$d" ]; then
      holder=$(grep '^holder_pid=' "$d/lock" 2>/dev/null | head -1 | cut -d= -f2)
      runner=$(grep '^runner=' "$d/lock" 2>/dev/null | head -1 | cut -d= -f2-)
      if [ -n "$holder" ] && kill -0 "$holder" 2>/dev/null; then
        echo "FATAL: fixture port $port is held by runner pid $holder (${runner:-unknown}); refusing to run" >&2
        fixture_cleanup
        exit 1
      fi
      rm -rf "$d" # dead holder: steal the port
    fi
    mkdir -p "$d"
    {
      echo "port=$port"
      echo "runner=$0"
      echo "holder_pid=$$"
      echo "fixture_pid=-"
      echo "fixture_pgid=-"
      echo "acquired=$(date -u +%FT%TZ)"
    } > "$d/lock"
  done
  return 0
}

# -- spawn ----------------------------------------------------------------

fixture_spawn() {
  if ! command -v setsid >/dev/null 2>&1; then
    echo "FATAL: setsid not found (util-linux); cannot own the fixture as a process group" >&2
    exit 1
  fi
  # A subshell is never a process-group leader, so setsid() inside it
  # cannot fail with EPERM; its pid becomes the session leader's pid
  # (== the new group id). The fixture's own children (e.g. a gateway
  # spawned by a driver) inherit the group, so one signal reaches the
  # whole tree.
  ( setsid "$@" ) &
  FIXTURE_PID=$!
  FIXTURE_GROUPS="$FIXTURE_GROUPS $FIXTURE_PID"
  local port d
  for port in $FIXTURE_PORTS; do
    d="$LOCKDIR/port-$port"
    [ -d "$d" ] || continue
    {
      grep -v '^fixture_pid=\|^fixture_pgid=' "$d/lock" 2>/dev/null || true
      echo "fixture_pid=$FIXTURE_PID"
      echo "fixture_pgid=$FIXTURE_PID"
    } > "$d/lock.tmp"
    mv "$d/lock.tmp" "$d/lock"
  done
  return 0
}

# -- boot / identity ------------------------------------------------------

fixture_wait_boot() {
  local port=${1:-} timeout=${2:-60} i=0
  [ -n "$port" ] || return 1
  while [ "$i" -lt $((timeout * 5)) ]; do
    if curl -sf "http://127.0.0.1:${port}/v1/health" 2>/dev/null | python3 -c '
import json, sys
try:
    d = json.load(sys.stdin)
except Exception:
    sys.exit(1)
sys.exit(0 if d.get("ok") else 1)'; then
      return 0
    fi
    # The fixture process is gone; waiting cannot help.
    if [ -n "${FIXTURE_PID:-}" ] && ! kill -0 "$FIXTURE_PID" 2>/dev/null; then
      return 1
    fi
    i=$((i + 1))
    sleep 0.2
  done
  echo "FATAL: fixture on :$port did not report healthy within ${timeout}s" >&2
  return 1
}

fixture_assert_identity() {
  local port=$1 token=$2 expected=$3 body
  if ! body=$(curl -sf -H "Authorization: Bearer $token" \
      "http://127.0.0.1:${port}/v1/games/local/observation" 2>/dev/null); then
    echo "FATAL: fixture identity: no authenticated observation on :$port (gateway down or wrong token)" >&2
    return 1
  fi
  if ! python3 - "$body" "$expected" <<'PYEOF'
import json, sys
doc = json.loads(sys.argv[1])
exp = json.loads(sys.argv[2])
turn = doc.get("turn") or {}
bad = []
for k, want in sorted(exp.items()):
    got = turn.get(k)
    if want == "*":
        if got is None:
            bad.append("%s: expected present, got null" % k)
    elif got != want:
        bad.append("%s: expected %r, got %r" % (k, want, got))
if bad:
    print("FIXTURE IDENTITY MISMATCH: " + "; ".join(bad))
    sys.exit(1)
print("fixture identity OK: " + json.dumps(exp, sort_keys=True))
PYEOF
  then
    return 1
  fi
  return 0
}

# -- cleanup --------------------------------------------------------------

# Kill one recorded process group (TERM, wait, KILL) if it is alive.
_kill_group() {
  local g=$1 i
  [ -n "$g" ] && [ "$g" != "-" ] || return 0
  if kill -0 "$g" 2>/dev/null; then
    kill -TERM -- "-$g" 2>/dev/null || true
    i=0
    while [ "$i" -lt 10 ]; do
      kill -0 "$g" 2>/dev/null || break
      i=$((i + 1))
      sleep 0.5
    done
    if kill -0 "$g" 2>/dev/null; then
      kill -KILL -- "-$g" 2>/dev/null || true
    fi
  fi
  return 0
}

fixture_cleanup() {
  local g port i d fpid
  for g in $FIXTURE_GROUPS; do
    _kill_group "$g"
  done
  # Groups recorded in our own port locks but not in $FIXTURE_GROUPS:
  # that is a spawn done in a subshell (e.g. a runner that captures a
  # run with $( ... )) whose fixture tree this shell must still reap.
  for port in $FIXTURE_PORTS; do
    d="$LOCKDIR/port-$port"
    [ -d "$d" ] || continue
    fpid=$(grep '^fixture_pgid=' "$d/lock" 2>/dev/null | head -1 | cut -d= -f2)
    _kill_group "$fpid"
    rm -rf "$d"
  done
  FIXTURE_PID=""
  FIXTURE_GROUPS=""
  FIXTURE_PORTS=""
  return 0
}

