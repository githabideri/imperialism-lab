#!/bin/bash
# Scenario boot regression (patch 0003): every EXISTING retail scenario map
# must boot through the raw-id path and reach a live listener; the ids whose
# map file is absent from the retail tree must die with the file-not-found
# error, never with a sea-zone panic.
# Ports: 8598 (test-only; never 8587). Two passes are NOT compared by digest:
# the assertion is boot success per id, deterministic by construction.
set -u
export IMPERIALISM_CHECKPOINT_DIR=$(mktemp -d /var/tmp/imp-ckpt-XXXXXX)  # test checkpoints never touch the production dir
o pipefail
# the test owns its fixture: never inherit the production env family
for _v in $(compgen -v IMPERIALISM_ 2>/dev/null); do unset "$_v"; done
DIR=$(cd "$(dirname "$0")/.." && pwd)
PORT=8598
BIN="$DIR/gateway/target/debug/imperialism-lab-gateway"
[ -x "$BIN" ] || BIN="$DIR/gateway/target/release/imperialism-lab-gateway"
TOKEN=$(grep IMPERIALISM_LAB_TOKEN /etc/imperialism-lab.env | cut -d= -f2)
[ -n "$TOKEN" ] || { echo "FAIL: cannot read the bearer token (run as root; an empty token would self-auth)" >&2; exit 1; }

# scrub stale listeners on the test port
if OLD=$(ss -tlnp "sport = :$PORT" 2>/dev/null | grep -o 'pid=[0-9]*' | head -1 | cut -d= -f2); then
  echo "killing stale listener on :$PORT (pid $OLD)"
  kill "$OLD" 2>/dev/null || true
  sleep 1
fi

EXISTS="0 1 3 9 10 11 12 13 14 15"
ABSENT="2 4 5 6 7 8"

fail=0
for id in $EXISTS; do
  if python3 - "$id" "$PORT" "$BIN" "$TOKEN" <<'EOF'
import http.client, json, os, subprocess, sys, time, atexit
sid, port, binpath, token = sys.argv[1], int(sys.argv[2]), sys.argv[3], sys.argv[4]
env = {k: v for k, v in os.environ.items()
       if not k.startswith("IMPERIALISM_")}
env.update(IMPERIALISM_LAB_TOKEN=token, IMPERIALISM_MODE="scenario",
           IMPERIALISM_SCENARIO_ID=sid,
           IMPERIALISM_BIND=f"127.0.0.1:{port}",
           IMPERIALISM_RETAIL_DIR="/srv/imperialism/retail",
           IMPERIALISM_SEED="7")
proc = subprocess.Popen([binpath], env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
atexit.register(proc.terminate)
ok = False
deadline = time.time() + 90
while time.time() < deadline:
    time.sleep(2)
    if proc.poll() is not None:
        out = proc.stdout.read().decode(errors="replace")
        print(f"s{sid}: DEAD ({out[-200:].strip()})")
        sys.exit(1)
    try:
        c = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
        c.request("GET", "/v1/games/local/observation",
                  headers={"Authorization": f"Bearer {token}"})
        r = c.getresponse()
        body = r.read().decode()
        c.close()
        if r.status == 200:
            j = json.loads(body)
            t = j.get("turn", j)
            print(f"s{sid}: boots, phase={t.get('phase')} stop={t.get('stop_after')}")
            ok = True
            break
    except Exception:
        pass
proc.terminate()
proc.wait(timeout=10)
sys.exit(0 if ok else 1)
EOF
  then :; else fail=1; echo "FAIL: scenario id $id did not boot"; fi
done

for id in $ABSENT; do
  if python3 - "$id" "$PORT" "$BIN" "$TOKEN" <<'EOF'
import http.client, os, subprocess, sys, time, atexit
sid, port, binpath, token = sys.argv[1], int(sys.argv[2]), sys.argv[3], sys.argv[4]
env = {k: v for k, v in os.environ.items()
       if not k.startswith("IMPERIALISM_")}
env.update(IMPERIALISM_LAB_TOKEN=token, IMPERIALISM_MODE="scenario",
           IMPERIALISM_SCENARIO_ID=sid,
           IMPERIALISM_BIND=f"127.0.0.1:{port}",
           IMPERIALISM_RETAIL_DIR="/srv/imperialism/retail",
           IMPERIALISM_SEED="7")
proc = subprocess.Popen([binpath], env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
atexit.register(proc.terminate)
time.sleep(10)
rc = proc.poll()
proc.terminate()
proc.wait(timeout=10)
out = proc.stdout.read().decode(errors="replace") if rc is not None else ""
if rc is not None and "No such file or directory" in out:
    print(f"s{sid}: correctly refused (missing map file)")
    sys.exit(0)
print(f"s{sid}: unexpected outcome rc={rc} out={out[-200:]!r}")
sys.exit(1)
EOF
  then :; else fail=1; echo "FAIL: scenario id $id had an unexpected outcome"; fi
done

if [ "$fail" -eq 0 ]; then
  echo "OK: all existing scenario maps boot; missing maps fail cleanly"
else
  echo "FAIL: scenario boot regression"
  exit 1
fi
