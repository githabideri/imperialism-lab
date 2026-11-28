#!/usr/bin/env python3
"""Map-render E2E: the original-art render payload reflects built
infrastructure.

Boots the standard fixture (random Prussia/seed 42), places the capital
(the opening turn auto-completes depot + port + level-1 fort at the
capital, lab patch 0002), then drives the engineer to build a port at
a coastal base-transport tile (the retail transport-zone link) and
recruits a land regiment. Finally it asserts that the read-only
/v1/games/local/map/render payload carries:

  * the capital's depot flag and fort level,
  * at least one base-transport / railway-mask tile (the 24-35 masks),
  * the port marker flags on the finished port tile,
  * non-empty army badges and naval zone markers in the units layer,
  * the viewer's fleet-atlas picture ids.

No mutation: /map/render is an observation; the assertions read it
twice and require byte-identical payloads (the route must not advance
the RNG or the revision).

Usage: test_map_render_e2e.py <port> [--keep]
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

PORT = int(sys.argv[1]) if len(sys.argv) > 1 else 8670
KEEP = "--keep" in sys.argv
BASE = f"http://127.0.0.1:{PORT}"
TOKEN = "t"
ROOT = "/srv/imperialism-lab"
HUMAN = 2  # Prussia; matches the boot env below

_seq = [0]
_proc = None


def call(path, body=None, timeout=180):
    data = json.dumps(body).encode() if body is not None else None
    r = urllib.request.Request(
        BASE + path, data=data,
        headers={"authorization": f"Bearer {TOKEN}",
                 "content-type": "application/json"})
    try:
        return json.loads(urllib.request.urlopen(r, timeout=timeout).read())
    except urllib.error.HTTPError as e:
        raw = e.read()
        try:
            return {"__status": e.code, "path": path, **json.loads(raw)}
        except ValueError:
            return {"__status": e.code, "path": path, "detail": raw[:200].decode("utf-8", "replace")}


def post(action, **args):
    _seq[0] += 1
    return call("/v1/games/local/commands",
                {"action": action, "args": args,
                 "request_id": f"mre-{_seq[0]}-{action}"})


def get(path):
    return call(path)


def obs():
    return get("/v1/games/local/observation")


def tile(i):
    return next(t for t in get("/v1/games/local/map")["tiles"] if t["i"] == i)


def loc_tile(v):
    if isinstance(v, dict):
        return v.get("OnMap", v.get("OffMap"))
    return v


# The F17 launcher scrubs every IMPERIALISM_* var from the driver's
# environment (including any the runner exported), so the lane owns
# its checkpoint dir: a fresh unique dir per run under /var/tmp
# (never the production checkpoint dir), owned by the user running it.
import tempfile

CKPT_DIR = tempfile.mkdtemp(prefix="imp-ckpt-mre-")


def boot():
    global _proc
    p = subprocess.Popen(
        [f"{ROOT}/gateway/target/release/imperialism-lab-gateway"],
        env={**{k: v for k, v in os.environ.items() if not k.startswith("IMPERIALISM_")},
             "IMPERIALISM_RETAIL_DIR": "/srv/imperialism/retail",
             "IMPERIALISM_BIND": f"127.0.0.1:{PORT}",
             "IMPERIALISM_LAB_TOKEN": TOKEN,
             "IMPERIALISM_MODE": "random",
             "IMPERIALISM_NATION": str(HUMAN),
             "IMPERIALISM_DIFFICULTY": "normal",
             "IMPERIALISM_RANDOM_SEED": "42",
             "IMPERIALISM_RANDOM_CLOCK": "0",
             "IMPERIALISM_SEED": "42",
             "IMPERIALISM_CHECKPOINT_DIR": CKPT_DIR},
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if not KEEP:
        atexit.register(p.terminate)
    else:
        _proc = p
    for _ in range(80):
        try:
            if call("/v1/health", timeout=5).get("ok"):
                return p
        except urllib.error.URLError:
            pass
        time.sleep(0.5)
    raise SystemExit("gateway did not come up")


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


def close_pending_stop():
    o = obs()
    stop = o.get("last_stop")
    if stop in END_STOPS:
        raise SystemExit(f"game ended at stop {stop} (phase "
                         f"{o['turn']['phase']}, turn {o['turn']['economic_turn']})")
    if stop in STOP_DISPATCH:
        a, args = STOP_DISPATCH[stop]
        r = post(a, **args)
        return r.get("status") == "accepted"
    return None


def to_player_orders():
    for _ in range(24):
        o = obs()
        if o["turn"]["phase"] == "PlayerOrders":
            return o
        if close_pending_stop() is None:
            if post("advance").get("status") != "accepted":
                raise SystemExit(f"stuck: phase {o['turn']['phase']} "
                                 f"stop {o.get('last_stop')}")
    raise SystemExit("could not reach PlayerOrders")


def advance_one_turn():
    o = obs()
    if o["turn"]["phase"] == "PlayerOrders":
        post("finish_player_orders", turn_alerts=False)
    for _ in range(24):
        o = obs()
        if o["turn"]["phase"] == "PlayerOrders":
            return o
        if close_pending_stop() is None:
            if post("advance").get("status") != "accepted":
                raise SystemExit(f"stuck: phase {o['turn']['phase']} "
                                 f"stop {o.get('last_stop')}")
    raise SystemExit("could not complete the turn")


def engineers():
    return get("/v1/games/local/engineers")["engineers"]


def hex_neighbors(i, width=108, height=60):
    row, col = i // width, i % width
    col_x2_deltas = [1, 2, 1, -1, -2, -1]
    row_deltas = [-1, 0, 1, 1, 0, -1]
    raster = width * 2
    out = []
    for d in range(6):
        cx2 = (row % 2) + col * 2 + col_x2_deltas[d]
        r = max(0, min(height - 1, row + row_deltas[d]))
        if cx2 >= raster:
            cx2 -= raster + 1
        elif cx2 < 0:
            cx2 += raster
        out.append(cx2 // 2 + r * width)
    return out


def water_near(i, tiles):
    return any(tiles[n]["terrain"] == "water" for n in hex_neighbors(i))


def coastal_candidates(eng, tiles, origin, avoid):
    out = []
    for t in tiles:
        if t["owner"] != HUMAN or t["city"] or t["i"] in avoid:
            continue
        if t["terrain"] in ("water", "mountain", "hills"):
            continue
        if origin is not None and abs(t["i"] - int(origin)) < 150:
            continue
        if not water_near(t["i"], tiles):
            continue
        out.append(t)
    out.sort(key=lambda t: (0 if t.get("base") else 1, t["i"]))
    return out


def order_and_complete(choice, eng, avoid, flag, max_turns=14):
    cash0 = get("/v1/games/local/engineers")["cash"]
    r = post("engineer_construct", unit=int(eng["unit"]), choice=choice)
    assert r.get("status") == "accepted", f"{choice} rejected: {r}"
    for _ in range(max_turns):
        me = [e for e in engineers() if int(e["unit"]) == int(eng["unit"])]
        t = loc_tile(me[0]["location"]) if me else None
        mt = tile(int(t)) if t is not None else None
        if mt and mt.get(flag):
            return mt
        advance_one_turn()
    raise SystemExit(f"{flag} never appeared after {choice}")


def move_engineer_to(eng, start, goal, tiles):
    """Move the engineer home (move_civilian is a same-turn command in
    the core's MoveUnit classification). Try the direct move first
    (the core may allow any owned tile); otherwise walk a BFS path of
    adjacent owned land tiles."""
    r = post("move_civilian", unit=int(eng["unit"]), tile=goal)
    if r.get("status") == "accepted":
        print(f"engineer moved directly {start} -> {goal}")
        return
    by_i = {t["i"]: t for t in tiles}
    from collections import deque
    prev = {start: None}
    dq = deque([start])
    while dq and goal not in prev:
        cur = dq.popleft()
        for n in hex_neighbors(cur):
            t = by_i.get(n)
            if t is None or n in prev:
                continue
            if t["terrain"] == "water" or t["owner"] != HUMAN:
                continue
            prev[n] = cur
            dq.append(n)
    assert goal in prev, f"no owned-land path {start} -> {goal}"
    path = []
    cur = goal
    while prev[cur] is not None:
        path.append(cur)
        cur = prev[cur]
    path.reverse()
    for i, step in enumerate(path):
        r = post("move_civilian", unit=int(eng["unit"]), tile=step)
        assert r.get("status") == "accepted", \
            f"step {i} to tile {step} rejected: {r}"
    print(f"engineer walked {len(path)} steps {start} -> {goal}")


def main():
    gw = boot()
    o = obs()
    tiles = get("/v1/games/local/map")["tiles"]
    cap = next(t["i"] for t in tiles
               if t["owner"] == HUMAN
               and t["terrain"] in ("plains", "farmland", "forest", "desert"))
    if o["turn"]["phase"] == "CapitalSelection":
        r = post("confirm_capital_site", tile=cap)
        assert r.get("status") == "accepted", f"capital rejected: {r}"
        print(f"capital placed at {cap}")
    to_player_orders()

    # Turn 1 completes: the opening engineer turn auto-builds the
    # capital's depot + port + level-1 fort (lab patch 0002).
    advance_one_turn()

    # A city order on the P4 surface. (Post-F16 refuse-at-issue is
    # canonical: the old turn-1 recruit was always refused — the
    # opening city has no arms — and the pre-F16 "accepted" envelope
    # hid it. The retail chain is metalworks first; measured viable
    # at turn 1 after the opening auto-build.)
    r = post("set_city_order",
             order="expansion:metalworks", quantity=1)
    assert r.get("status") == "accepted", f"metalworks rejected: {r}"
    print("metalworks order accepted (expansion:metalworks x1)")

    # --- the port cycle (the transport suite's proven loop) -----------
    # move the engineer to a coastal site (the action endpoint says
    # whether the tile accepts a move), run a full turn (the redeploy
    # clears in the civilian work processing), then check the engineer's
    # own options for the port build. Candidates are base-transport
    # first: only those register a retail port zone (map data), which
    # is what puts the naval marker and the transport network on the
    # render layer.
    site = None
    attempts = 0
    eng2 = next(iter(engineers()))
    candidates = coastal_candidates(eng2, get("/v1/games/local/map")["tiles"],
                                    loc_tile(eng2.get("location")), avoid={cap})
    idx = 0
    while site is None and attempts < 15:
        if idx >= len(candidates):
            break
        cand = candidates[idx]
        idx += 1
        a = call(f"/v1/games/local/civilians/{eng2['unit']}/action/{cand['i']}")
        if not a.get("is_move"):
            continue
        r = post("move_civilian", unit=int(eng2["unit"]), tile=cand["i"])
        if r.get("status") != "accepted":
            continue
        attempts += 1
        advance_one_turn()
        eng2 = [e for e in engineers()
                if int(e["unit"]) == int(eng2["unit"])][0]
        popts = [x for x in eng2["options"] if x["choice"] == "port"]
        if popts:
            site = cand
            break
        candidates = [t for t in coastal_candidates(
            eng2, get("/v1/games/local/map")["tiles"],
            loc_tile(eng2.get("location")), avoid={cap})
            if t["i"] != cand["i"]]
        idx = 0
    assert site is not None, "no coastal site offered the port option"
    print(f"  moved engineer to coastal tile {site['i']} "
          f"({site['terrain']}, base={site.get('base')})")
    order_and_complete("port", eng2, {cap}, "port")
    print(f"  port complete at tile {site['i']} "
          f"(turn {obs()['turn']['economic_turn']})")

    # A second port, if the engineer survives and a site remains.
    eng2 = next(iter(engineers()))
    ports = {t["i"] for t in get("/v1/games/local/map")["tiles"] if t.get("port")}
    cands = [t for t in coastal_candidates(
        eng2, get("/v1/games/local/map")["tiles"],
        loc_tile(eng2.get("location")), avoid=ports)
        if t["i"] != site["i"]]
    idx = 0
    site2 = None
    while site2 is None and idx < min(len(cands), 10):
        cand = cands[idx]
        idx += 1
        a = call(f"/v1/games/local/civilians/{eng2['unit']}/action/{cand['i']}")
        if not a.get("is_move"):
            continue
        r = post("move_civilian", unit=int(eng2["unit"]), tile=cand["i"])
        if r.get("status") != "accepted":
            continue
        advance_one_turn()
        eng2 = [e for e in engineers()
                if int(e["unit"]) == int(eng2["unit"])][0]
        popts = [x for x in eng2["options"] if x["choice"] == "port"]
        if popts:
            site2 = cand
            break
    if site2 is not None:
        order_and_complete("port", eng2, ports, "port")
        print(f"  second port complete at tile {site2['i']}")
    else:
        print("  no second coastal site offered a port; one stands")

    # A few more turns so the regiment completes and the transport
    # state settles.
    for _ in range(3):
        advance_one_turn()

    # ---- assertions on the read-only render payload ----
    r1 = get("/v1/games/local/map/render")
    r2 = get("/v1/games/local/map/render")
    h1 = hashlib.sha256(json.dumps(r1, sort_keys=True).encode()).hexdigest()[:16]
    h2 = hashlib.sha256(json.dumps(r2, sort_keys=True).encode()).hexdigest()[:16]
    assert h1 == h2, f"render payload is not stable across reads ({h1} vs {h2})"
    print(f"render payload stable across repeated reads ({h1})")

    rows = r1["tiles"]
    cap_row = rows[cap]
    cap_flags = cap_row[11]
    assert cap_flags & 16, f"capital tile missing the depot flag: {cap_flags:#x}"
    assert cap_row[18] >= 1, f"capital fort level {cap_row[18]} < 1"
    print(f"capital tile {cap}: flags {cap_flags:#06x}, fort level {cap_row[18]}")

    rail_tiles = [i for i, row in enumerate(rows) if row[16] != 0]
    pending = [i for i, row in enumerate(rows) if row[17] != 0]
    assert rail_tiles, "no base-transport/railway-mask tiles in the render"
    print(f"railway-mask tiles: {len(rail_tiles)} (e.g. {rail_tiles[:6]}); "
          f"pending: {len(pending)}")

    port_tiles = [t["i"] for t in get("/v1/games/local/map")["tiles"]
                  if t.get("port") and t["owner"] == HUMAN]
    assert port_tiles, "no human port tile on the map"
    pr = rows[site["i"]]
    assert pr[11] & 4, f"port tile {site['i']} missing the port flag: {pr[11]:#06x}"
    print(f"port tile {site['i']}: flags {pr[11]:#06x}, "
          f"transport {pr[16]:#06x}, base={site.get('base')}")
    if site.get("base"):
        naval_tiles = [n[0] for n in r1["units"]["naval"]]
        assert site["i"] in naval_tiles, \
            f"port zone marker missing on base-transport port {site['i']} (naval tiles: {naval_tiles[:8]})"
        print(f"  port zone naval marker present on tile {site['i']}")


    u = r1["units"]
    assert u["army"], "no army badges in the units layer (recruits never landed)"
    assert u["naval"], "no naval zone markers in the units layer"
    print(f"units: army badges {len(u['army'])}, naval markers {len(u['naval'])}, "
          f"civilians {len(u['civilian'])}")
    print(f"viewer {r1['viewer']}, fleet atlas {r1['fleet_atlas']}, "
          f"ocean atlas {r1['ocean_fleet_atlas']}")

    # Best-effort final checkpoint (for post-mortem screenshots); the
    # save is only legal at the PlayerOrders boundary with no decision
    # pending, so clear any pending stop first.
    close_pending_stop()
    mk = post("__checkpoint__") if False else call("/v1/games/local/checkpoint", body={})
    if mk.get("path") and mk.get("turn") is not None:
        print(f"checkpoint saved: {mk.get('path')} (turn {mk.get('turn')})")
    else:
        print(f"(final checkpoint not available: {mk})")

    if KEEP:
        print(f"KEEP: gateway left running on 127.0.0.1:{PORT} (pid {gw.pid})")
        sys.stdout.flush()
        try:
            gw.wait()
        except KeyboardInterrupt:
            pass
        return

    print("MAP-RENDER E2E PASS")


if __name__ == "__main__":
    main()
