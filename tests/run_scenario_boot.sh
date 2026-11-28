#!/bin/bash
# Scenario boot regression (patch 0003): every EXISTING retail scenario map
# must boot through the raw-id path and reach a live listener; the ids whose
# map file is absent from the retail tree must die with the file-not-found
# error, never with a sea-zone panic.
# Ports: 8598 (test-only; never 8587). Two passes are NOT compared by digest:
# the assertion is boot success per id, deterministic by construction.
# The fixture goes through tests/lib/fixture.sh (F17): the reserved port is
# acquired (REFUSE if occupied or held by a live runner; never kill a
# stranger). Each per-id gateway runs in its own process group
# (start_new_session in the embedded driver) and the driver stops only
# that group.
set -u
cd "$(dirname "$0")/.."
source tests/lib/fixture.sh
fixture_scrub_env
export IMPERIALISM_CHECKPOINT_DIR=$(mktemp -d /var/tmp/imp-ckpt-XXXXXX)  # test checkpoints never touch the production dir
DIR=$(cd "$(dirname "$0")/.." && pwd)
PORT=8598
BIN="$DIR/gateway/target/debug/imperialism-lab-gateway"
[ -x "$BIN" ] || BIN="$DIR/gateway/target/release/imperialism-lab-gateway"
TOKEN=$(grep IMPERIALISM_LAB_TOKEN /etc/imperialism-lab.env | cut -d= -f2)
[ -n "$TOKEN" ] || { echo "FAIL: cannot read the bearer token (run as root; an empty token would self-auth)" >&2; exit 1; }

fixture_acquire "$PORT"
trap 'fixture_cleanup' EXIT

EXISTS="0 1 3 9 10 11 12 13 14 15"
ABSENT="2 4 5 6 7 8"

fail=0
for id in $EXISTS; do
  if python3 - "$id" "$PORT" "$BIN" "$TOKEN" <<'EOF'
import atexit, http.client, json, os, signal, subprocess, sys, time
sid, port, binpath, token = sys.argv[1], int(sys.argv[2]), sys.argv[3], sys.argv[4]
env = {k: v for k, v in os.environ.items()
       if not k.startswith("IMPERIALISM_")}
env.update(IMPERIALISM_LAB_TOKEN=token, IMPERIALISM_MODE="scenario",
           IMPERIALISM_SCENARIO_ID=sid,
           IMPERIALISM_BIND=f"127.0.0.1:{port}",
           IMPERIALISM_RETAIL_DIR="/srv/imperialism/retail",
           IMPERIALISM_SEED="7")
proc = subprocess.Popen([binpath], env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                        start_new_session=True)
def stop(p):
    # only this process group: the gateway (and any leaked child) lives in it
    try:
        p.terminate()
        p.wait(timeout=10)
    except Exception:
        try:
            os.killpg(os.getpgid(p.pid), signal.SIGKILL)
        except Exception:
            pass
atexit.register(stop, proc)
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
            # identity check (F17): a raw-id scenario boot must carry the
            # scenario map in the serialized turn (a random fixture reads
            # null there) — the requested fixture is the one that booted
            sm = t.get("scenario_map")
            if sm is None:
                print(f"s{sid}: IDENTITY FAIL (scenario_map null; the fixture did not boot the requested scenario)")
                sys.exit(1)
            print(f"s{sid}: boots, scenario_map={sm} phase={t.get('phase')} stop={j.get('last_stop')}")
            ok = True
            break
    except Exception:
        pass
stop(proc)
sys.exit(0 if ok else 1)
EOF
  then :; else fail=1; echo "FAIL: scenario id $id did not boot"; fi
done

for id in $ABSENT; do
  if python3 - "$id" "$PORT" "$BIN" "$TOKEN" <<'EOF'
import atexit, http.client, os, signal, subprocess, sys, time
sid, port, binpath, token = sys.argv[1], int(sys.argv[2]), sys.argv[3], sys.argv[4]
env = {k: v for k, v in os.environ.items()
       if not k.startswith("IMPERIALISM_")}
env.update(IMPERIALISM_LAB_TOKEN=token, IMPERIALISM_MODE="scenario",
           IMPERIALISM_SCENARIO_ID=sid,
           IMPERIALISM_BIND=f"127.0.0.1:{port}",
           IMPERIALISM_RETAIL_DIR="/srv/imperialism/retail",
           IMPERIALISM_SEED="7")
proc = subprocess.Popen([binpath], env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                        start_new_session=True)
def stop(p):
    try:
        p.terminate()
        p.wait(timeout=10)
    except Exception:
        try:
            os.killpg(os.getpgid(p.pid), signal.SIGKILL)
        except Exception:
            pass
atexit.register(stop, proc)
time.sleep(10)
rc = proc.poll()
stop(proc)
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
