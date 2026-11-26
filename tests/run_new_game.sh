#!/bin/bash
# M03 new-game regression: setup options, byte-identical env-equivalent
# game, scenario boot, player-readable rejects, non-mutation, and the
# production instance's 403.
set -u
export IMPERIALISM_CHECKPOINT_DIR=$(mktemp -d /var/tmp/imp-ckpt-XXXXXX)  # test checkpoints never touch the production dir

cd "$(dirname "$0")/.."
# the test owns its fixture: never inherit the production env family
for _v in $(compgen -v IMPERIALISM_ 2>/dev/null); do unset "$_v"; done
for port in 8598; do
  pid=$(ss -tlnp 2>/dev/null | grep ":$port " | grep -o "pid=[0-9]*" | head -1 | cut -d= -f2)
  [ -n "$pid" ] && kill "$pid" 2>/dev/null && sleep 1
done
OUT_newgame=$(mktemp /tmp/newgame.out.XXXXXX) || exit 1
trap 'rm -f "$OUT_newgame"' EXIT
timeout 900 python3 agents/python/test_new_game.py 8598 > "$OUT_newgame" 2>&1
A=$?
tail -3 "$OUT_newgame"
if [ "$A" -ne 0 ] || ! grep -q "NEW GAME PASS" "$OUT_newgame"; then
  echo "NEW GAME TEST FAIL (exit $A)"; exit 1
fi
echo "NEW GAME TEST PASS"
