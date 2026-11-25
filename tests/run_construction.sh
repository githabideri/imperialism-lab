#!/bin/bash
# Construction fidelity test runner: boots a fresh gateway (fixture via
# env) and drives agents/python/test_construction.py against it.
#   $1 = port; other IMPERIALISM_* env vars define the fixture.
set -u
# The runner owns its fixture (2026-11-25): never inherit the caller's
# production env family; the standard fixture is declared here.
for _v in $(compgen -v IMPERIALISM_ 2>/dev/null); do unset "$_v"; done
PORT=${1:-8591}
TOKEN="cons-$PORT-$(date +%s)"
export IMPERIALISM_RETAIL_DIR=${IMPERIALISM_RETAIL_DIR:-/srv/imperialism/retail}
export IMPERIALISM_BIND=127.0.0.1:$PORT
export IMPERIALISM_LAB_TOKEN=$TOKEN
export IMPERIALISM_MODE=random
export IMPERIALISM_NATION=2
export IMPERIALISM_DIFFICULTY=normal
export IMPERIALISM_RANDOM_SEED=42
export IMPERIALISM_RANDOM_CLOCK=0
export IMPERIALISM_SEED=42
GW=${IMPERIALISM_GW_BIN:-/srv/imperialism-lab/gateway/target/release/imperialism-lab-gateway}
BOOTLOG=$(mktemp /tmp/cons-boot.XXXXXX) || exit 1
trap 'rm -f "$BOOTLOG"' EXIT
"$GW" > "$BOOTLOG" 2>&1 &
GW_PID=$!
sleep 6
grep booted "$BOOTLOG" || { echo "construction gateway failed to boot:"; cat "$BOOTLOG"; exit 1; }
export IMPERIALISM_LAB_BASE=http://127.0.0.1:$PORT
timeout 900 python3 /srv/imperialism-lab/agents/python/test_construction.py
RC=$?
kill $GW_PID 2>/dev/null
exit $RC
