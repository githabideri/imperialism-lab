#!/usr/bin/env bash
# test_fixture_ownership.sh — mocked regression for the R01 fixture-ownership
# rework. The INVERTED expectation of the reviewer's probe
# (evidence/probe_fixture_ownership.sh): their probe proved the OLD launcher
# kills a foreign fixture on refusal; this proves the NEW launcher never does.
#
# No gateway, no real ports, no real signals. We source the actual launcher
# and intercept every `kill`, `sleep` and port-probe with logging shell
# functions (the reviewer's pattern). All pids/groups are invented; a `-0`
# liveness probe is answered "alive" and is NOT logged, so the kill log
# records only *destructive* signal attempts (TERM/KILL). A violation is
# any destructive signal aimed at a foreign group/pid, or any modification
# of a foreign lock.
set -u
cd "$(dirname "$0")/.."

WORK=$(mktemp -d /var/tmp/imp-ownership-test.XXXXXX) || exit 1
trap 'rm -rf "$WORK"' EXIT
LOCKDIR="$WORK/locks"
mkdir -p "$LOCKDIR"
KILL_LOG="$WORK/fake-kill-log.txt"
: > "$KILL_LOG"
export LOCKDIR KILL_LOG

# Source the real launcher first, then shadow its probes/signal calls.
source tests/lib/fixture.sh

# --- mocks (inherited by every subshell) --------------------------------
kill() {
  local sig=${1-}
  case "$sig" in
    -0|0) return 0 ;;                 # liveness: pretend alive, do not log
    *) echo "$*" >> "$KILL_LOG" ;;    # record the destructive attempt
  esac
  return 0
}
sleep() { :; }
_port_listening() { return 1; }       # no real ports; every port is "free"

PASS=0
FAIL=0
ok()  { echo "PASS: $1"; PASS=$((PASS+1)); }
bad() { echo "FAIL: $1"; FAIL=$((FAIL+1)); }

# A foreign lock (an invented live holder) is byte-stable and untouched.
mk_foreign_lock() { # $1=port  $2=holderpid  $3=pgid  $4=token
  mkdir -p "$LOCKDIR/port-$1"
  cat > "$LOCKDIR/port-$1/lock" <<LOCK
port=$1
runner=another-running-test
holder_pid=$2
fixture_pid=$3
fixture_pgid=$3
acquired=2026-11-29T00:00:00Z
owner_token=$4
LOCK
}

# --------------------------------------------------------------------------
# (a) refuse a live foreign holder: non-zero exit, zero foreign signals,
#     foreign lock byte-identical.
# --------------------------------------------------------------------------
echo "== (a) live foreign holder =="
mk_foreign_lock 19301 424242 777777 foreign-token-abc
before=$(sha256sum "$LOCKDIR/port-19301/lock" | cut -d' ' -f1)
: > "$KILL_LOG"
rc=0
( fixture_acquire 19301 ) || rc=$?
after=$(sha256sum "$LOCKDIR/port-19301/lock" | cut -d' ' -f1)
[ "$rc" -ne 0 ]                 && ok "a: refused with non-zero exit ($rc)" || bad "a: expected non-zero exit, got $rc"
grep -E '424242|777777' "$KILL_LOG" >/dev/null && bad "a: foreign group/pid was signalled: $(tr '\n' ' ' <"$KILL_LOG")" || ok "a: zero foreign-group/pid signals in kill log"
[ "$before" = "$after" ]        && ok "a: foreign lock byte-identical" || bad "a: foreign lock changed (sha256)"

# --------------------------------------------------------------------------
# (b) two concurrent claimants race the same empty port (real mkdir race):
#     exactly one wins; the loser leaves the winner's lock intact.
# --------------------------------------------------------------------------
echo "== (b) concurrent claimants =="
rm -rf "$LOCKDIR/port-19302"
: > "$KILL_LOG"
( fixture_acquire 19302 ) & pa=$!
( fixture_acquire 19302 ) & pb=$!
wa=0; wb=0
wait "$pa"; wa=$?
wait "$pb"; wb=$?
winners=0; [ "$wa" -eq 0 ] && winners=$((winners+1)); [ "$wb" -eq 0 ] && winners=$((winners+1))
[ "$winners" -eq 1 ]        && ok "b: exactly one owner (wa=$wa wb=$wb)" || bad "b: expected exactly one winner, got $winners (wa=$wa wb=$wb)"
if [ -f "$LOCKDIR/port-19302/lock" ]; then
  ntok=$(grep -c '^owner_token=' "$LOCKDIR/port-19302/lock")
  [ "$ntok" -eq 1 ]          && ok "b: winner's lock has a single owner_token" || bad "b: winner's lock has $ntok owner_token lines"
  grep -E '424242|777777|19301' "$KILL_LOG" >/dev/null && bad "b: a foreign entity was signalled: $(tr '\n' ' ' <"$KILL_LOG")" || ok "b: no foreign signals during the race"
else
  bad "b: winner's lock is missing after the race"
fi

# --------------------------------------------------------------------------
# (c) normal acquire: record a fake fixture pgid in our own lock, cleanup
#     signals/removes ONLY our group and our lock.
# --------------------------------------------------------------------------
echo "== (c) normal acquire + cleanup =="
rm -rf "$LOCKDIR/port-19303"
: > "$KILL_LOG"
fixture_acquire 19303 || { echo "FATAL: (c) acquire should have succeeded"; exit 1; }
d="$LOCKDIR/port-19303"
[ -f "$d/lock" ] && ok "c: acquired lock exists" || { bad "c: acquired lock missing"; exit 1; }
# Simulate what fixture_spawn records (a fake group we own).
sed -i 's/^fixture_pid=.*/fixture_pid=888888/' "$d/lock"
sed -i 's/^fixture_pgid=.*/fixture_pgid=888888/' "$d/lock"
FIXTURE_GROUPS=" 888888"
fixture_cleanup
[ ! -d "$d" ]                && ok "c: our own lock removed" || bad "c: our own lock still present after cleanup"
grep -q -- '-TERM -- -888888' "$KILL_LOG" && ok "c: TERM sent to our own group" || bad "c: no TERM for our own group"
grep -q -- '-KILL -- -888888' "$KILL_LOG" && ok "c: KILL sent to our own group" || bad "c: no KILL for our own group"
# Every destructive line must reference only our own group.
foreign=$(grep -E '424242|777777|19301|19302' "$KILL_LOG" || true)
[ -z "$foreign" ]           && ok "c: cleanup signalled only our own group" || bad "c: cleanup signalled something foreign: $foreign"
# Cleanup must NOT have touched the foreign locks from (a).
[ -d "$LOCKDIR/port-19301" ] && ok "c: foreign lock from (a) still present" || bad "c: foreign lock from (a) was removed"

# --------------------------------------------------------------------------
echo
echo "FIXTURE OWNERSHIP: PASS=$PASS FAIL=$FAIL"
[ "$FAIL" -eq 0 ] && { echo "RESULT: PASS"; exit 0; }
echo "RESULT: FAIL"
exit 1
