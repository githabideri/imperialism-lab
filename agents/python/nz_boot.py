#!/usr/bin/env python3
"""No-naming boot check (patch 0001 regression, self-contained).

Usage: nz_boot.py <port> <difficulty> [turns=3]
Boots the gateway with the random fixture (Prussia, seed 42), runs the
given number of turns driving only advance/newspaper/deal-book, and
asserts that no TownNaming stop or naming action ever appears.
Introductory runs matter specifically: the completion ADVICE of the
original (THelpMgr) must not be confused with naming.
"""
import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request

PORT = sys.argv[1]
DIFF = sys.argv[2]
TURNS = int(sys.argv[3]) if len(sys.argv) > 3 else 3
BASE = f"http://127.0.0.1:{PORT}"
TOKEN = f"nz-{DIFF}-{int(time.time())}"
GW_BIN = os.environ.get("IMPERIALISM_GW_BIN",
                        "/srv/imperialism-lab/gateway/target/release/imperialism-lab-gateway")
RETAIL = os.environ.get("IMPERIALISM_RETAIL_DIR", "/srv/imperialism/retail")


def call(path, body=None):
    r = urllib.request.Request(
        BASE + path,
        data=(json.dumps(body).encode() if body else None),
        headers={"authorization": f"Bearer {TOKEN}", "content-type": "application/json"},
    )
    try:
        return json.loads(urllib.request.urlopen(r, timeout=120).read())
    except urllib.error.HTTPError as e:
        return json.loads(e.read())
    except (urllib.error.URLError, ConnectionError, TimeoutError):
        return {}  # gateway not up yet; probe loops retry


def main():
# the test owns its fixture: never inherit the production env
    # (IMPERIALISM_* carries the production game, e.g. a
    # restore-on-restart checkpoint) - 2026-11-25 battery leak
    env = {k: v for k, v in os.environ.items()
           if not k.startswith("IMPERIALISM_")}
    env.update({
        "IMPERIALISM_RETAIL_DIR": RETAIL,
        "IMPERIALISM_BIND": f"127.0.0.1:{PORT}",
        "IMPERIALISM_LAB_TOKEN": TOKEN,
        "IMPERIALISM_MODE": "random",
        "IMPERIALISM_NATION": "2",
        "IMPERIALISM_DIFFICULTY": DIFF,
        "IMPERIALISM_RANDOM_SEED": "42",
        "IMPERIALISM_RANDOM_CLOCK": "0",
        "IMPERIALISM_SEED": "42",
    })
    gw = subprocess.Popen([GW_BIN], env=env,
                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        for _ in range(90):
            if call("/v1/health"):
                break
            time.sleep(1)
        named = 0
        for _ in range(TURNS):
            obs = call("/v1/games/local/observation")
            if not obs.get("turn"):
                time.sleep(2)
                continue
            if (obs.get("pending_decision") or {}).get("action") == "name_pending_town":
                named += 1
            for action, args in (("advance", {}),
                                 ("close_newspaper", {"music": False}),
                                 ("close_turn_deal_book", {})):
                r = call("/v1/games/local/commands",
                         {"action": action, "args": args,
                          "request_id": "nz-" + action})
                if r.get("status") == "accepted":
                    break
            ev = call("/v1/games/local/events")
            named += sum(1 for e in ev.get("events", [])
                         if e.get("action") == "name_pending_town")
        obs = {}
        for _ in range(30):
            obs = call("/v1/games/local/observation")
            if obs.get("turn"):
                break
            time.sleep(2)
        if not obs.get("turn"):
            raise SystemExit(f"gateway never reported a turn (last: {obs})")
        print(f"run={DIFF}: naming-stops={named} "
              f"economic_turn={obs['turn']['economic_turn']} phase={obs['turn']['phase']}")
        assert named == 0, f"naming stop observed on {DIFF}"
        print("NO-NAMING PASS")
    finally:
        gw.terminate()
        gw.wait(timeout=10)


if __name__ == "__main__":
    main()
