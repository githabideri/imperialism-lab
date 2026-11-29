#!/bin/bash
# fixture.sh — shared fixture launcher for the test runners (F17, 2026-11-28;
# ownership rework 2026-11-29, R01).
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
#       already listening, or if another LIVE runner holds its lock.
#       Never kills a stranger: a refusal touches nothing outside this
#       invocation's own (already-acquired) locks.
#
#       Ownership model (R01): each acquisition is made by the atomicity
#       of `mkdir` on a per-port lock directory (no "test -d then
#       mkdir -p" — that race let two concurrent claimants both proceed).
#       After a successful mkdir the lock file is written carrying a
#       random owner_token (unique per invocation) plus the holder/
#       fixture pids. Only ports whose directory THIS invocation actually
#       created are recorded in OWNED_PORTS; a refused port is never
#       added. fixture_cleanup may signal or remove a lock ONLY if it is
#       in OWNED_PORTS AND its owner_token equals this invocation's
#       token. A stale lock (holder_pid dead) is stolen and re-stamped
#       with a fresh token.
#
#       Locks live under /var/tmp/imp-lab-fixture (one directory per
#       port, one lock file).
#
#   fixture_spawn CMD...
#       Starts the fixture (or the driver that spawns it) with setsid:
#       a new session and process group, where the group leader's pid
#       equals the group id. The pid+pgid is recorded in each of this
#       invocation's port locks so cleanup can find the whole tree
#       (including a gateway a crashed driver leaked). The runner then
#       does:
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
#       Signals ONLY the process groups this invocation spawned or
#       recorded in its own port locks (TERM, group-liveness wait,
#       KILL), then removes only the port locks this invocation owns and
#       that still carry this invocation's owner_token. Never touches a
#       pid or lock it did not acquire. Idempotent; belongs in the
#       runner's EXIT trap.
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
OWNED_PORTS=""
# owner_token: unique per invocation. Generated once per shell (below);
# a fresh shell (each runner is its own bash process) gets a fresh
# token, so two runners can never share one.
OWNER_TOKEN=""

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

# -- internal helpers -----------------------------------------------------

_fixture_new_token() {
  # One random token per invocation: 16 hex from /dev/urandom plus the
  # shell pid, so two shells can never collide even if the random halves
  # did (they cannot, but the pid makes "ours" trivially local).
  OWNER_TOKEN="$$-$(od -An -N8 -tx8 /dev/urandom 2>/dev/null | tr -d ' \n')"
}

_lock_get() { # $1=lockfile  $2=key  -> value (empty if absent)
  grep "^$2=" "$1" 2>/dev/null | head -1 | cut -d= -f2-
}

# Liveness of a single pid. Routed through a function so a test harness
# can force the answer (see tests/test_fixture_ownership.sh) without
# reaching for `kill` in the assertion path.
fixture_pid_alive() { kill -0 "$1" 2>/dev/null; }

# Liveness of a whole process group. Probing the GROUP (not just the
# leader) means a dead leader with live descendants is still reaped.
fixture_group_alive() { kill -0 -- "-$1" 2>/dev/null; }

_port_holder() {
  # pid of a listener on :$1 (empty when none or not visible to us)
  ss -tlnp 2>/dev/null | grep ":$1 " | grep -o "pid=[0-9]*" | head -1 | cut -d= -f2
  return 0
}

_port_listening() {
  ss -tln 2>/dev/null | grep -q ":$1 "
}

# Write this invocation's lock file into directory $1 (which we own),
# recording the current holder/fixture state and the owner_token.
_write_lock() { # $1=lockdir
  local port holder fpid fpgid
  port=$(basename "$1" | sed 's/^port-//')
  # If this dir was freshly created by us there is no prior lock; if we
  # are (re)writing our own, preserve the recorded fixture pids.
  holder=$(_lock_get "$1/lock" holder_pid); [ -n "$holder" ] || holder=$$
  fpid=$(_lock_get "$1/lock" fixture_pid);  [ -n "$fpid" ]  || fpid="-"
  fpgid=$(_lock_get "$1/lock" fixture_pgid); [ -n "$fpgid" ] || fpgid="-"
  {
    echo "port=$port"
    echo "runner=$0"
    echo "holder_pid=$holder"
    echo "fixture_pid=$fpid"
    echo "fixture_pgid=$fpgid"
    echo "acquired=$(date -u +%FT%TZ)"
    echo "owner_token=$OWNER_TOKEN"
  } > "$1/lock"
}

# -- acquisition ----------------------------------------------------------

# Claim one port. Returns 0 and records it in OWNED_PORTS on success;
# returns 1 on any refusal (the caller turns that into FATAL + exit).
# A refusal never adds the port to OWNED_PORTS and never signals or
# removes a lock it does not own.
_acquire_one() {
  local port=$1 d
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
      return 1
      ;;
  esac

  # A listening port is not a fixture we may take.
  if _port_listening "$port"; then
    local holder
    holder=$(_port_holder "$port")
    echo "FATAL: fixture port $port is occupied${holder:+ (pid $holder)}; refusing to run (free it first; a listener does not prove it is ours)" >&2
    return 1
  fi

  # Atomic claim: mkdir succeeds only for exactly one concurrent
  # claimant. Never a "-d test + mkdir -p" pair.
  if mkdir "$d" 2>/dev/null; then
    _write_lock "$d"
    OWNED_PORTS="$OWNED_PORTS $port"
    return 0
  fi

  # The directory already exists. Read the current lock.
  local tok holder runner
  tok=$(_lock_get "$d/lock" owner_token)
  holder=$(_lock_get "$d/lock" holder_pid)
  runner=$(_lock_get "$d/lock" runner)

  # Re-acquiring our own lock (idempotent second call): keep it.
  if [ -n "$tok" ] && [ "$tok" = "$OWNER_TOKEN" ]; then
    OWNED_PORTS="$OWNED_PORTS $port"
    return 0
  fi

  # A live foreign holder: refuse. The lock is left byte-for-byte
  # intact; nothing is signalled (we do not even read its pgid for a
  # kill here).
  if [ -n "$holder" ] && fixture_pid_alive "$holder"; then
    echo "FATAL: fixture port $port is held by runner pid $holder (${runner:-unknown}); refusing to run" >&2
    return 1
  fi

  # No lock file at all: another claimant just mkdir'd and has not
  # written its lock yet. Do NOT steal a directory that may be a
  # live in-progress claim; refuse (the next run will see the written
  # lock).
  if [ ! -f "$d/lock" ]; then
    echo "FATAL: fixture port $port has a lock directory without a lock file (a claimant is mid-acquisition); refusing to run" >&2
    return 1
  fi

  # A lock whose holder is dead: stale. Steal it, but only if we can
  # still prove the holder is dead at the moment we remove the directory
  # (a concurrent re-claim would have rewritten owner_token/handler, and
  # we must not clobber it).
  local dead_holder
  dead_holder=""
  [ -z "$holder" ] && dead_holder="absent"
  { [ -n "$holder" ] && ! fixture_pid_alive "$holder"; } && dead_holder="dead"
  [ -n "$dead_holder" ] || {
    echo "FATAL: fixture port $port lock state changed during acquisition; refusing to run" >&2
    return 1
  }
  # Re-verify the token we are about to overwrite is still the one we
  # read (no re-claim in between), then take the directory.
  local tok_now
  tok_now=$(_lock_get "$d/lock" owner_token)
  [ "$tok_now" = "$tok" ] || {
    echo "FATAL: fixture port $port lock re-stamped by another claimant; refusing to run" >&2
    return 1
  }
  rm -rf "$d"
  if ! mkdir "$d" 2>/dev/null; then
    # Lost the steal race to a third claimant: it now owns the directory.
    echo "FATAL: fixture port $port was re-acquired while stealing a stale lock; refusing to run" >&2
    return 1
  fi
  _write_lock "$d"
  OWNED_PORTS="$OWNED_PORTS $port"
  return 0
}

fixture_acquire() {
  local port
  _fixture_new_token
  for port in "$@"; do
    if ! _acquire_one "$port"; then
      fixture_cleanup
      exit 1
    fi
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
  for port in $OWNED_PORTS; do
    d="$LOCKDIR/port-$port"
    [ -d "$d" ] || continue
    # Only re-stamp a lock we actually own (token must match); a
    # re-stamped-by-someone-else lock is not ours to rewrite.
    [ "$(_lock_get "$d/lock" owner_token)" = "$OWNER_TOKEN" ] || continue
    {
      _lock_get "$d/lock" port
      _lock_get "$d/lock" runner
      _lock_get "$d/lock" holder_pid
      echo "fixture_pid=$FIXTURE_PID"
      echo "fixture_pgid=$FIXTURE_PID"
      _lock_get "$d/lock" acquired
      echo "owner_token=$OWNER_TOKEN"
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
    if [ -n "${FIXTURE_PID:-}" ] && ! fixture_pid_alive "$FIXTURE_PID"; then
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

# Kill one recorded process group (TERM, group-liveness wait, KILL) if any
# member is still alive. Probes the GROUP, not just the leader, so a dead
# leader with live descendants is still reaped.
_kill_group() {
  local g=$1 i
  [ -n "$g" ] && [ "$g" != "-" ] || return 0
  if fixture_group_alive "$g"; then
    kill -TERM -- "-$g" 2>/dev/null || true
    i=0
    while [ "$i" -lt 10 ]; do
      fixture_group_alive "$g" || break
      i=$((i + 1))
      sleep 0.5
    done
    if fixture_group_alive "$g"; then
      kill -KILL -- "-$g" 2>/dev/null || true
    fi
  fi
  return 0
}

# Signal/remove ONLY what this invocation owns: the groups it spawned
# (FIXTURE_GROUPS, always ours by construction) and, for each port in
# OWNED_PORTS whose lock still carries THIS invocation's owner_token, the
# group recorded in that lock and the lock directory itself. Anything else
# (a foreign live lock, a re-stamped lock) is left untouched.
fixture_cleanup() {
  local g port d tok fpid
  for g in $FIXTURE_GROUPS; do
    _kill_group "$g"
  done
  for port in $OWNED_PORTS; do
    d="$LOCKDIR/port-$port"
    [ -d "$d" ] || continue
    tok=$(_lock_get "$d/lock" owner_token)
    [ "$tok" = "$OWNER_TOKEN" ] || continue
    fpid=$(_lock_get "$d/lock" fixture_pgid)
    _kill_group "$fpid"
    rm -rf "$d"
  done
  FIXTURE_PID=""
  FIXTURE_GROUPS=""
  OWNED_PORTS=""
  return 0
}
