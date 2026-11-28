#!/bin/bash
# Construction fidelity test runner: boots a FRESH gateway and drives
# agents/python/test_construction.py against it.
#   $1 = port (the suite owns 8591; never 8587 or the other suites' ports).
#
# THE FIXTURE (pinned 2026-11-25) and why this one:
#   scenario s10 ("Tutorial Two: Military Units"), seed 42. The .inf names
#   nation 0 (blue) as the human; the gateway boots it through the
#   retail scenario load path and the player confirms the capital at the
#   first validated site (tile 2127 for this seed). The s10 map places
#   the human engineer (unit 591) on tile 2450: a desert tile with a
#   river, no town marker, no depot, no port. The engineer's
#   same-tile construction dialog therefore offers a PORT build (3000),
#   and its completion (TCivMgr::CompletedOrders -> BuildPort ->
#   push_new_town) creates a NEW town record with an empty name and no
#   naming stop: exactly the fidelity claim of lab patch 0001, through
#   the in-game engineer path (the tutorial scenario scripts cover only
#   the scenario-init path).
#
# Why not the old random fixture (Prussia/42): a fresh random boot
# spawns the engineer AT the confirmed capital, which the opening turn
# already completes into depot + port + level-1 fort (patch 0002); with
# the fort cap at its starting value the dialog offers nothing there,
# and retail gives an engineer no plain movement (an adjacent click is
# rail construction, which the lab's action surface does not execute).
# Measured: zero options at the capital over 40 economic turns. The
# suite's one historical "pass" ran against a restored turn-8 game.
#
# Determinism (measured 2026-11-25): two fresh boots of this fixture run
# through the suite's exact command sequence to the identical state
# digest (md5 a3d6d3b2e6ecb25756dd983a115dbf7d at completion).
#
# The fixture goes through tests/lib/fixture.sh (F17): the reserved
# port is acquired (REFUSE if occupied or held by a live runner; never
# kill a stranger), the gateway runs as a setsid process group (cleanup
# signals only that group), and the fixture identity is asserted before
# the driver's first command.
set -u
cd "$(dirname "$0")/.."
source tests/lib/fixture.sh
fixture_scrub_env
export IMPERIALISM_CHECKPOINT_DIR=$(mktemp -d /var/tmp/imp-ckpt-XXXXXX)  # test checkpoints never touch the production dir

# The runner owns its fixture: never inherit the caller's production
# env family; the fixture is declared here.
PORT=${1:-8591}
TOKEN="cons-$PORT-$(date +%s)"
export IMPERIALISM_RETAIL_DIR=${IMPERIALISM_RETAIL_DIR:-/srv/imperialism/retail}
export IMPERIALISM_BIND=127.0.0.1:$PORT
export IMPERIALISM_LAB_TOKEN=$TOKEN
export IMPERIALISM_MODE=scenario
export IMPERIALISM_SCENARIO_INDEX=1   # s10 (the enumerated tutorials are s9..s15)
export IMPERIALISM_SEED=42
GW=${IMPERIALISM_GW_BIN:-/srv/imperialism-lab/gateway/target/release/imperialism-lab-gateway}

fixture_acquire "$PORT"

BOOTLOG=$(mktemp /tmp/cons-boot.XXXXXX) || exit 1
trap 'fixture_cleanup; rm -f "$BOOTLOG"' EXIT
fixture_spawn "$GW" > "$BOOTLOG" 2>&1
fixture_wait_boot "$PORT" 30 || { echo "construction gateway failed to boot:"; cat "$BOOTLOG"; exit 1; }
# Identity before the first command: the s10 scenario fixture, nation 0
# (blue) as the human, stopped at the capital-site gate.
fixture_assert_identity "$PORT" "$TOKEN" '{"phase":"CapitalSelection","scenario_map":"*","human_nation":0}' \
  || { echo "FATAL: construction fixture identity mismatch (expected s10/nation-0 at CapitalSelection)"; exit 1; }
sleep 6
grep booted "$BOOTLOG" || { echo "construction gateway failed to boot:"; cat "$BOOTLOG"; exit 1; }
export IMPERIALISM_LAB_BASE=http://127.0.0.1:$PORT
timeout 900 python3 /srv/imperialism-lab/agents/python/test_construction.py
RC=$?
exit $RC
