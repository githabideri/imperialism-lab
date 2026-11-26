#!/bin/bash
# P3 trade re-investigation regression: the organic Offer Sheet fixture
# (Prussia, seed 42, normal) on TWO identical boots — one organic offer
# sheet must reach the player within 48 turns with the full prerequisite
# chain, and the per-turn digests of both boots must be identical.
# Declared ports: 8624, 8625 (P3 range 8624-8631).
set -u
export IMPERIALISM_CHECKPOINT_DIR=$(mktemp -d /var/tmp/imp-ckpt-XXXXXX)  # test checkpoints never touch the production dir

cd "$(dirname "$0")/.."
for _v in $(compgen -v IMPERIALISM_ 2>/dev/null); do unset "$_v"; done
for port in 8624 8625; do
  pid=$(ss -tlnp 2>/dev/null | grep ":$port " | grep -o "pid=[0-9]*" | head -1 | cut -d= -f2)
  [ -n "$pid" ] && { kill "$pid" 2>/dev/null; sleep 2; kill -9 "$pid" 2>/dev/null; }
done
OUT_trade=$(mktemp /tmp/trade_offer.out.XXXXXX) || exit 1
trap 'rm -f "$OUT_trade"' EXIT
timeout 1800 python3 agents/python/test_trade_offer.py 8624 8625 > "$OUT_trade" 2>&1
A=$?
tail -5 "$OUT_trade"
if [ "$A" -ne 0 ] || ! grep -q "TRADE OFFER PASS" "$OUT_trade"; then
  echo "TRADE OFFER TEST FAIL (exit $A)"; exit 1
fi
echo "TRADE OFFER TEST PASS"
