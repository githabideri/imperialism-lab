#!/bin/bash
# Construction fidelity test runner: boots a fresh gateway (fixture via
# env) and drives agents/python/test_construction.py against it.
#   $1 = port; other IMPERIALISM_* env vars define the fixture.
set -u
PORT=${1:-8591}
TOKEN="cons-$PORT-$(date +%s)"
export IMPERIALISM_BIND=127.0.0.1:$PORT
export IMPERIALISM_LAB_TOKEN=$TOKEN
GW=${IMPERIALISM_GW_BIN:-/srv/imperialism-lab/gateway/target/release/imperialism-lab-gateway}
"$GW" > /tmp/cons-$PORT-boot.log 2>&1 &
GW_PID=$!
sleep 6
grep booted /tmp/cons-$PORT-boot.log
export IMPERIALISM_LAB_BASE=http://127.0.0.1:$PORT
timeout 900 python3 /srv/imperialism-lab/agents/python/test_construction.py
RC=$?
kill $GW_PID 2>/dev/null
exit $RC
