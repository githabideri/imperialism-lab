#!/bin/bash
# P3 trade re-investigation regression: the organic Offer Sheet fixture
# (Prussia, seed 42, normal) on TWO identical boots — one organic offer
# sheet must reach the player within 48 turns with the full prerequisite
# chain, and the per-turn digests of both boots must be identical.
# Declared ports: 8624, 8625 (P3 range 8624-8631).
# The fixture goes through tests/lib/fixture.sh (F17): the reserved
# port(s) are acquired (REFUSE if occupied or held by a live runner; never
# kill a stranger), the driver runs as a setsid process group (any gateway
# it spawns stays inside the group), and cleanup signals only that group.
set -u
cd "$(dirname "$0")/.."
source tests/lib/fixture.sh
fixture_scrub_env
export IMPERIALISM_CHECKPOINT_DIR=$(mktemp -d /var/tmp/imp-ckpt-XXXXXX)  # test checkpoints never touch the production dir
fixture_acquire 8624 8625
OUT_A=$(mktemp /tmp/trade_offer_a.$$.XXXXXX) || exit 1
OUT_B=$(mktemp /tmp/trade_offer_b.$$.XXXXXX) || exit 1
trap 'rm -f "$OUT_A" "$OUT_B"; fixture_cleanup' EXIT
fixture_spawn timeout 1800 python3 agents/python/test_trade_offer.py 8624 8625 > "$OUT_A" 2>&1
A=0
wait "$FIXTURE_PID" || A=$?
fixture_spawn timeout 1800 python3 agents/python/test_trade_offer.py 8624 8625 > "$OUT_B" 2>&1
B=0
wait "$FIXTURE_PID" || B=$?
fixture_cleanup
tail -2 "$OUT_A"; echo "---"; tail -2 "$OUT_B"
# The driver carries its own determinism proof (the per-turn digest
# comparison of its two boots prints "TRADE OFFER PASS"); it no longer
# emits a raw "digest: <hex>" line for the runner to diff, so the
# runner checks that marker on both launches (2026-11-28 battery).
DA=$(grep -c "TRADE OFFER PASS" "$OUT_A")
DB=$(grep -c "TRADE OFFER PASS" "$OUT_B")
if [ "$A" -ne 0 ] || [ "$B" -ne 0 ] || [ "$DA" = "0" ] || [ "$DB" = "0" ]; then
  echo "TRADE OFFER TEST FAIL (exit $A/$B; pass-marker counts: $DA vs $DB)" >&2
  exit 1
fi
echo "TRADE OFFER TEST PASS (both launches carry the in-driver determinism proof)"
