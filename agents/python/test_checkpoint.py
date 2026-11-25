#!/usr/bin/env python3
"""Checkpoint/restore determinism test (gateway feature).

Modes (one gateway process per invocation):
  runA: boot fresh (fixture: random, Prussia, seed 42), play 3 scripted
        turns, take a checkpoint, play 3 more, print state digest.
  runB: boot fresh (same fixture), play 6 uninterrupted scripted turns,
        print state digest.
  runC: boot from the checkpoint file (IMPERIALISM_CHECKPOINT env),
        play 3 scripted turns, print state digest.

Protocol (tests/run_checkpoint.sh): runA, runB, runC on distinct ports.
  A == B  : the checkpoint operation itself is non-invasive (the source
            game continues identically with and without a checkpoint).
  B == C  : restoring a checkpoint reproduces the uninterrupted
            continuation bit-for-bit.

  runC additionally takes --verify-restore <ckptfile>: asserts the
  freshly restored state equals the checkpoint document bit-for-bit.
  runB/runC take --dump <path>: writes the final /state JSON for the
  exact comparison (checkpoint v2 carries the live region-marker
  counter, so the two final states must be identical).

The digest is over the full serialized GameState (map, nations, units,
turn state, and the RNG), so identical digests prove exact continuation.

Deterministic by design: scripted actions only (no agent randomness).
"""
import atexit
import hashlib
import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request

BASE = f"http://127.0.0.1:{os.environ.get('IMPERIALISM_LAB_PORT', '8601')}"
TOKEN = os.environ.get("IMPERIALISM_LAB_TOKEN", "test-token")
_seq = [0]

STOP_DISPATCH = {
    "newspaper": ("close_newspaper", {"music": False}),
    "deal_book": ("close_turn_deal_book", {}),
    "technology_advance": ("acknowledge_technology_report", {}),
    "diplomacy_offer": ("answer_diplomacy_offer", {"accept": True}),
    "diplomacy_war_join": ("answer_diplomacy_war_join", {"accept": False}),
    "trade_offer": ("answer_trade_offer", {"quantity": 0, "stop_buying": True}),
    "land_battle": ("auto_resolve_land_battle", {}),
    "naval_battle": ("auto_resolve_naval_battle", {}),
    "post_combat_reports": ("close_post_combat_reports", {}),
    "great_power_loss": ("acknowledge_great_power_loss", {}),
    "opening_cinematic": ("close_opening_cinematic", {}),
    "decade_cinematic": ("close_opening_cinematic", {}),
    "council_of_governors": ("close_council_of_governors", {}),
    "game_score": ("close_game_score", {}),
    "high_scores": ("close_high_scores", {}),
    "turn_alerts": ("advance", {}),
}
END_STOPS = {"session_ended", "player_eliminated", "victory"}

MODE = None
CKPT_FILE = None
DUMP_PATH = None


def call(path, body=None, method=None, timeout=120):
    data = body if isinstance(body, (bytes, bytearray)) else (
        json.dumps(body).encode() if body is not None else None)
    req = urllib.request.Request(BASE + path, data=data, method=method,
                                 headers={"authorization": f"Bearer {TOKEN}",
                                          "content-type": "application/json"})
    try:
        return json.loads(urllib.request.urlopen(req, timeout=timeout).read())
    except urllib.error.HTTPError as e:
        return {"__status": e.code, "raw": e.read().decode()[:300]}


def post(action, **args):
    _seq[0] += 1
    return call("/v1/games/local/commands",
                {"action": action, "args": args,
                 "request_id": f"ck-{MODE}-{_seq[0]}-{action}"})


def obs():
    return call("/v1/games/local/observation")


def to_po():
    for i in range(24):
        o = obs()
        if o["turn"]["phase"] == "PlayerOrders":
            return o
        stop = o.get("last_stop")
        if stop in END_STOPS:
            raise SystemExit(f"session ended at stop {stop} (iter {i})")
        if stop in STOP_DISPATCH:
            action, args = STOP_DISPATCH[stop]
            r = post(action, **args)
        else:
            r = post("advance")
        if "__status" in r:
            raise SystemExit(f"turn walk failed at stop {stop}: {r}")
    raise SystemExit(f"could not reach PlayerOrders (last stop: {o.get('last_stop')})")


def place_capital():
    o = obs()
    if o["turn"]["phase"] != "CapitalSelection":
        return
    tiles = call("/v1/games/local/map")["tiles"]
    cap = next(t["i"] for t in tiles
               if t["owner"] == 2 and t["terrain"] in ("plains", "farmland", "forest", "desert"))
    r = post("confirm_capital_site", tile=cap)
    if "__status" in r:
        raise SystemExit(f"capital placement failed: {r}")
    print(f"  capital placed at {cap}", flush=True)


def scripted_turn():
    place_capital()
    to_po()
    rows = call("/v1/games/local/city-orders")["orders"]
    cand = sorted((r for r in rows
                   if r["order"].startswith("civilian_recruit:") and r.get("limit", 0) > 0),
                  key=lambda r: r["order"])
    if cand:
        post("set_city_order", order=cand[0]["order"], quantity=1)
    r = post("finish_player_orders", turn_alerts=False)
    if "__status" in r:
        raise SystemExit(f"finish_player_orders: {r}")
    to_po()
    print(f"  turn {obs()['turn']['economic_turn']} done", flush=True)


def take_checkpoint():
    out = call("/v1/games/local/checkpoint", b"{}", method="POST")
    if "__status" in out or "path" not in out:
        raise SystemExit(f"checkpoint refused: {out}")
    print(f"  checkpoint: {out['path']} (turn {out['turn']}, {out['size']} bytes)", flush=True)
    return out["path"]


def verify_restore_exact():
    """The restored state must equal the checkpoint document bit-for-bit
    (the checkpoint carries the full serialized GameState, including the
    RNG; the restore is a pure deserialization)."""
    doc_state = json.load(open(CKPT_FILE))["state"]
    live = call("/v1/games/local/state")
    if json.dumps(doc_state, sort_keys=True) == json.dumps(live, sort_keys=True):
        print("  restore exact: live state == checkpoint document", flush=True)
        return
    diffs = []

    def walk(x, y, pth):
        if len(diffs) > 10:
            return
        if isinstance(x, dict) and isinstance(y, dict):
            for k in set(x) | set(y):
                if k not in x or k not in y:
                    diffs.append(f"{pth}.{k}")
                else:
                    walk(x[k], y[k], f"{pth}.{k}")
        elif isinstance(x, list) and isinstance(y, list):
            if len(x) != len(y):
                diffs.append(pth)
            for i, (u, v) in enumerate(zip(x, y)):
                walk(u, v, f"{pth}[{i}]")
        else:
            if json.dumps(x) != json.dumps(y):
                diffs.append(pth)

    walk(doc_state, live, "$")
    raise SystemExit(f"restore NOT exact: {len(diffs)} diffs, e.g. {diffs[:5]}")


def state_digest():
    body = call("/v1/games/local/state")
    text = json.dumps(body, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(text.encode()).hexdigest()


def boot():
    # sanitize: the test owns its fixture (2026-11-25)
    env = {k: v for k, v in os.environ.items()
           if not k.startswith("IMPERIALISM_")}
    env["IMPERIALISM_RETAIL_DIR"] = "/srv/imperialism/retail"
    env["IMPERIALISM_BIND"] = BASE.replace("http://", "")
    env["IMPERIALISM_LAB_TOKEN"] = TOKEN
    env["IMPERIALISM_MODE"] = "random"
    env["IMPERIALISM_NATION"] = "2"
    env["IMPERIALISM_DIFFICULTY"] = "normal"
    env["IMPERIALISM_RANDOM_SEED"] = "42"
    env["IMPERIALISM_RANDOM_CLOCK"] = "0"
    env["IMPERIALISM_SEED"] = "42"
    if MODE == "runC":
        env["IMPERIALISM_CHECKPOINT"] = CKPT_FILE
    bin = os.environ.get("IMPERIALISM_LAB_BIN",
                         "/srv/imperialism-lab/gateway/target/debug/imperialism-lab-gateway")
    p = subprocess.Popen([bin], env=env, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL)
    for _ in range(80):
        try:
            r = urllib.request.Request(BASE + "/v1/health")
            d = json.loads(urllib.request.urlopen(r, timeout=5).read())
            if d.get("ok"):
                return p
        except Exception:
            pass
        time.sleep(0.5)
    raise SystemExit("gateway did not come up")


def main():
    global MODE, CKPT_FILE, DUMP_PATH
    MODE = sys.argv[1]
    verify = "--verify-restore" in sys.argv
    if verify:
        CKPT_FILE = sys.argv[sys.argv.index("--verify-restore") + 1]
    else:
        CKPT_FILE = os.path.join(os.environ.get("IMPERIALISM_CHECKPOINT_DIR")
                                 or "/tmp/imp-ckpt-test", "ckpt-turn4.json")
    if "--dump" in sys.argv:
        DUMP_PATH = sys.argv[sys.argv.index("--dump") + 1]
    print(f"--- {MODE} ---", flush=True)
    p = boot()
    atexit.register(p.terminate)
    try:
        if verify and MODE == "runC":
            verify_restore_exact()
        if MODE == "runA":
            for _ in range(3):
                scripted_turn()
            take_checkpoint()
            for _ in range(3):
                scripted_turn()
        elif MODE == "runB":
            for _ in range(6):
                scripted_turn()
        elif MODE == "runC":
            o = obs()
            if o["turn"]["phase"] != "PlayerOrders":
                raise SystemExit(f"restore landed at {o['turn']['phase']}, "
                                 f"expected PlayerOrders")
            for _ in range(3):
                scripted_turn()
        else:
            raise SystemExit(f"unknown mode {MODE}")
        digest = state_digest()
        print(f"DIGEST {digest} (turn {obs()['turn']['economic_turn']})")
        if DUMP_PATH:
            with open(DUMP_PATH, "w") as f:
                json.dump(call("/v1/games/local/state"), f)
            print(f"  state dumped: {DUMP_PATH}", flush=True)
    finally:
        p.terminate()


if __name__ == "__main__":
    main()
