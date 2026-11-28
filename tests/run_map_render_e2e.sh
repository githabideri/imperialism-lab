#!/bin/bash
# Map-render E2E runner: the original-art render payload reflects built
# infrastructure (capital depot + fort, coastal transport links, port
# flags, army/naval/civilian units layer). The suite owns port 8670 and
# refuses to start if anything else is listening there.
set -u
export IMPERIALISM_CHECKPOINT_DIR=$(mktemp -d /var/tmp/imp-ckpt-mre-XXXXXX)
cd "$(dirname "$0")/.."
for _v in $(compgen -v IMPERIALISM_ 2>/dev/null); do unset "$_v"; done
PORT=8670
pid=$(ss -tlnp 2>/dev/null | grep ":$PORT " | grep -o "pid=[0-9]*" | head -1 | cut -d= -f2)
if [ -n "$pid" ]; then
  echo "MAP-RENDER E2E REFUSE: port $PORT already in use (pid $pid)"; exit 1
fi
timeout 1800 python3 agents/python/test_map_render_e2e.py $PORT
rc=$?
[ $rc -ne 0 ] && echo "MAP-RENDER E2E FAIL (exit $rc)"
exit $rc
