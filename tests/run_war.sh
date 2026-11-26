#!/bin/bash
# P3 war-state proof: declaration with both-side boycott/mission
# reset/grant withdrawal, the war-join card, peace with embassy
# restoration, and the entanglement-confirmation plumbing.
# Declared port: 8627 (P3 range 8624-8631).
set -u
export IMPERIALISM_CHECKPOINT_DIR=$(mktemp -d /var/tmp/imp-ckpt-XXXXXX)  # test checkpoints never touch the production dir

cd "$(dirname "$0")/.."
for _v in $(compgen -v IMPERIALISM_ 2>/dev/null); do unset "$_v"; done
for port in 8627; do
  pid=$(ss -tlnp 2>/dev/null | grep ":$port " | grep -o "pid=[0-9]*" | head -1 | cut -d= -f2)
  [ -n "$pid" ] && { kill "$pid" 2>/dev/null; sleep 2; kill -9 "$pid" 2>/dev/null; }
done
OUT_war=$(mktemp /tmp/war.out.XXXXXX) || exit 1
trap 'rm -f "$OUT_war"' EXIT
timeout 1800 python3 agents/python/test_war.py 8627 > "$OUT_war" 2>&1
A=$?
tail -5 "$OUT_war"
if [ "$A" -ne 0 ] || ! grep -q "WAR STATE PASS" "$OUT_war"; then
  echo "WAR TEST FAIL (exit $A)"; exit 1
fi
echo "WAR TEST PASS"
