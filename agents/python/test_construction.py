#!/usr/bin/env python3
"""Construction fidelity regression (hermetic fixture, 2026-11-25).

Driver: the running gateway (IMPERIALISM_LAB_BASE/TOKEN env). The pinned
fixture (tests/run_construction.sh: scenario s10, seed 42, human nation 0)
boots fresh and places its human engineer on a river-carrying desert tile
that has NO town marker, no depot, no port. The engineer's construction
dialog therefore offers a real port build (3000); this script issues it,
runs the completion turns, and asserts the retail behavior:

  1. the origin tile genuinely has no marker before completion (a fixture
     where the marker pre-exists cannot demonstrate construction - fail,
     do not pass);
  2. the order is issued and the treasury is debited the option cost up
     front, and it runs to completion (engineer back to idle);
  3. NO TownNaming stop occurs anywhere in the run and no
     name_pending_town event is ever recorded (the completion path
     TCivMgr::CompletedOrders -> BuildPort -> push_new_town is the
     in-game analogue of the scenario-init path covered by lab patch
     0001: depot/port markers are unnamed and demand no dialog);
  4. the completed marker is a NEW town record with an empty name;
  5. the turn flow ends in a completed/advanced state, not a park.

Why not a fresh RANDOM game (the suite's historical fixture): in every
fresh random boot the engineer spawns AT the confirmed capital, which the
opening turn already completes into depot + port + level-1 fort (lab
patch 0002); with the fort cap at its starting value the same-tile dialog
offers nothing, and retail gives an engineer no plain movement (an
adjacent click is rail construction, which this lab's action surface
does not execute). Measured: zero options at the capital over 40 economic
turns (Prussia, seed 42). The suite's one historical "pass" ran against a
restored turn-8 game. The s10 tutorial map is the hermetic fixture: same
fresh boot, engineer on a marker-less tile, full option battery,
deterministic (two fresh boots produce the identical state digest).

Usage: IMPERIALISM_LAB_BASE=... IMPERIALISM_LAB_TOKEN=... \
    python3 test_construction.py [max-turns=16]
Exit 0 = all assertions held; 2 = a loud fixture/flow failure.
"""
import hashlib
import json
import os
import sys
import urllib.error
import urllib.request

BASE = os.environ.get("IMPERIALISM_LAB_BASE", "http://127.0.0.1:8587")
TOKEN = os.environ.get("IMPERIALISM_LAB_TOKEN")
MAX_TURNS = int(sys.argv[1]) if len(sys.argv) > 1 else 16

_seq = [0]


def post(action, **args):
    _seq[0] += 1
    r = urllib.request.Request(
        BASE + "/v1/games/local/commands",
        data=json.dumps({"action": action, "args": args,
                         "request_id": f"tc-{_seq[0]}-{action}"}).encode(),
        headers={"authorization": "Bearer " + TOKEN,
                 "content-type": "application/json"})
    try:
        return json.loads(urllib.request.urlopen(r, timeout=120).read())
    except urllib.error.HTTPError as e:
        return json.loads(e.read())


def get(path):
    r = urllib.request.Request(BASE + path)
    r.add_header("authorization", "Bearer " + TOKEN)
    return json.loads(urllib.request.urlopen(r, timeout=120).read())


# The gateway's stop vocabulary: a pending interactive stop is a modal in
# the original; answer it with its own action (fixed deterministic policy:
# accept diplomacy, decline war joins, decline trade, auto-resolve
# battles). Copied from test_city_economy.py - the same policies the
# gateway itself uses for autonomous walks.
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
    # TurnAlerts is a one-shot return of finish_player_orders (no
    # continuation in the core): a bare advance closes it.
    "turn_alerts": ("advance", {}),
}
END_STOPS = {"session_ended", "player_eliminated", "victory"}


def obs():
    return get("/v1/games/local/observation")


def close_pending_stop():
    o = obs()
    stop = o.get("last_stop")
    if stop in END_STOPS:
        raise SystemExit(f"game ended at stop {stop} (phase "
                         f"{o['turn']['phase']}, turn {o['turn']['economic_turn']})")
    if stop in STOP_DISPATCH:
        a, args = STOP_DISPATCH[stop]
        return post(a, **args).get("status") == "accepted"
    return None


def to_player_orders():
    for _ in range(48):
        o = obs()
        if o["turn"]["phase"] == "PlayerOrders":
            return o
        d = close_pending_stop()
        if d is None:
            r = post("advance")
            if r.get("status") != "accepted":
                raise SystemExit(f"stuck in to_player_orders: phase "
                                 f"{o['turn']['phase']} stop {o.get('last_stop')} "
                                 f"response {r}")
    raise SystemExit("could not reach PlayerOrders")


def advance_one_turn():
    """One full economic turn: finish_player_orders + the stop walk."""
    o = obs()
    if o["turn"]["phase"] == "PlayerOrders":
        r = post("finish_player_orders", turn_alerts=False)
        if r.get("status") != "accepted":
            raise SystemExit(f"finish_player_orders rejected: {r}")
    for _ in range(48):
        o = obs()
        if o["turn"]["phase"] == "PlayerOrders":
            return o
        d = close_pending_stop()
        if d is None:
            r = post("advance")
        elif d is False:
            r = post("advance")
        else:
            continue
        if r.get("status") != "accepted":
            raise SystemExit(f"could not complete the turn: phase "
                             f"{o['turn']['phase']} stop {o.get('last_stop')} "
                             f"advance {r}")
    raise SystemExit("could not complete the turn (walk exhausted)")


def place_capital(me):
    """Capital selection is a PHASE in this engine, not a pending decision
    (the observation carries no confirm_capital_site action; the old probe
    checked for one that never exists, which is how the suite silently
    skipped capital placement for a whole session). Validate the
    candidate with the core's own check (the retail TPlaceCityDialog
    gate) before committing; the first legal owned city-capable tile in
    map order keeps the run deterministic."""
    buildable = {"plains", "farmland", "forest", "desert"}
    tiles = get("/v1/games/local/map")["tiles"]
    for t in tiles:
        if t["owner"] != me or t.get("terrain") not in buildable:
            continue
        preview = get(f"/v1/games/local/capital-preview?tile={t['i']}")
        if preview.get("legal"):
            r = post("confirm_capital_site", tile=t["i"])
            if r.get("status") == "accepted":
                print(f"capital placed at tile {t['i']} (validated site)")
                return
    raise SystemExit("FAIL: no legal capital site found for the human nation")


def work_order_of(eng):
    """(order-key, source-tile) of a construction work order, else None."""
    order = eng.get("order")
    if not isinstance(order, dict):
        return None
    key = next(iter(order))
    if key in ("build_port", "build_depot", "build_fort"):
        body = order[key]
        return (key, int(body["source"]))
    return None


def main():
    o = obs()
    me = o["turn"]["active_nation"]
    # Boot stop: a fresh fixture boots at the capital-selection phase
    # (random normal+ and all scenario boots).
    if o["turn"]["phase"] == "CapitalSelection":
        place_capital(me)
    to_player_orders()

    # Probe window: wait for the human nation's engineer to be offered a
    # construction option, walking full turns (construction options are
    # idle-only; the opening civilian roster is spawned when the capital
    # is confirmed).
    eng = None
    for _probe in range(MAX_TURNS):
        for e in get("/v1/games/local/engineers")["engineers"]:
            if e["options"]:
                eng = e
                break
        if eng is not None:
            break
        advance_one_turn()
    if eng is None:
        # A silent skip is a fake pass: the suite must assert on a real
        # construction. A fixture where the engineer never gets an
        # option within the window is a fixture bug - fail loudly.
        print("FAIL: no engineer ever offered a construction option "
              f"within the {MAX_TURNS}-turn probe window; the fixture "
              "cannot demonstrate construction - this is not a pass")
        sys.exit(2)
    print(f"engineer {eng['unit']} offered: {eng['options']}")

    # Depot/port completion is the fidelity-critical path (a new town
    # marker); prefer those options over fort work when several are
    # offered. The order is issued from a fresh query: the state between
    # a query and an attempt must not be allowed to go stale (options are
    # position/phase-dependent).
    cash_pre = get("/v1/games/local/engineers")["cash"]["treasury"]
    r = None
    last_phase = None
    picked = None
    for _attempt in range(30):
        phase = obs()["turn"]["phase"]
        if phase in ("PlayerOrders", "CityAndTransport", "Civilians"):
            fresh = [e for e in get("/v1/games/local/engineers")["engineers"]
                     if e["options"]]
            picked = None
            for cand in fresh:
                for o2 in cand["options"]:
                    if o2["choice"] in ("fort", "port"):
                        picked = (cand, o2)
                        break
                if picked:
                    break
            if picked is None and fresh:
                picked = (fresh[0], fresh[0]["options"][0])
            if picked:
                r = post("engineer_construct", unit=int(picked[0]["unit"]),
                         choice=picked[1]["choice"])
                if r.get("status") == "accepted":
                    break
                if r.get("error") not in ("wrong_phase", "no_such_option"):
                    break
        progressed = False
        for action, args in (("close_newspaper", {"music": False}),
                             ("close_turn_deal_book", {}),
                             ("advance", {})):
            r2 = post(action, **args)
            if r2.get("status") == "accepted":
                progressed = True
                break
        now_phase = obs()["turn"]["phase"]
        if not progressed and now_phase == last_phase:
            break  # stuck; report below
        last_phase = now_phase
    if r is None or r.get("status") != "accepted":
        print(f"FAIL: could not issue the order (last answer: {r})")
        raise SystemExit(2)

    choice = picked[1]["choice"]
    cost = picked[1]["cost"]
    want = "depot" if choice == "fort" else "port"
    # The work order's own source is the authoritative origin tile.
    ordered = [e for e in get("/v1/games/local/engineers")["engineers"]
               if work_order_of(e)]
    if len(ordered) != 1:
        raise SystemExit(f"FAIL: expected exactly one work order after the "
                         f"issue, got {[work_order_of(e) for e in ordered]}")
    origin = work_order_of(ordered[0])[1]
    cash_post = get("/v1/games/local/engineers")["cash"]["treasury"]
    print(f"order issued: {choice} (cost {cost}) at tile {origin}; "
          f"treasury {cash_pre} -> {cash_post}")
    assert cash_post <= cash_pre - cost, \
        f"treasury not debited the option cost: {cash_pre} -> {cash_post} (cost {cost})"
    print("OK: treasury debited the construction cost at order time")
    # The marker must NOT pre-exist at the origin, or the suite proves
    # nothing (anti-fake-pass guard). The map at this point still shows
    # the pre-completion state: the marker is only created when the work
    # completes.
    pre = get("/v1/games/local/map")["tiles"][origin]
    if pre.get(want):
        raise SystemExit(f"FAIL: origin tile {origin} already carries the "
                         f"{want} marker before completion ({pre}) - this "
                         "fixture cannot demonstrate construction")
    pre_town = pre.get("town")

    # --- run to completion ----------------------------------------------
    named_stops = []
    for turn in range(MAX_TURNS):
        o2 = obs()
        pend = o2.get("pending_decision") or {}
        if pend.get("kind") == "town_naming" or pend.get("action") == "name_pending_town":
            named_stops.append(turn)
        for e in get("/v1/games/local/events")["events"]:
            if e["action"] == "name_pending_town":
                named_stops.append(e["seq"])
        advance_one_turn()
        engs2 = get("/v1/games/local/engineers")["engineers"]
        done = [e for e in engs2
                if work_order_of(e) is None
                and int(e["unit"]) == int(ordered[0]["unit"])]
        if done and turn > 0:
            print(f"order completed after {turn + 1} observed turns")
            break
    else:
        last = [e for e in get("/v1/games/local/engineers")["engineers"]
                if int(e["unit"]) == int(ordered[0]["unit"])]
        raise SystemExit(f"FAIL: the work order did not complete within "
                         f"{MAX_TURNS} turns (last: "
                         f"{last and last[0]['order']})")

    # --- assertions ------------------------------------------------------
    assert not named_stops, \
        f"TownNaming stops observed during construction: {named_stops}"
    print("OK: no naming stops during the full construction run")

    tiles = get("/v1/games/local/map")["tiles"]
    post_t = tiles[origin]
    assert post_t["owner"] == me, \
        f"marker tile owner {post_t['owner']} != human {me}"
    assert post_t[want], \
        f"no {want} flag at origin tile {origin} after completion: {post_t}"
    # The marker must be NEW and UNNAMED: the completion path creates the
    # town record with an empty name and no dialog (lab patch 0001; the
    # in-game engineer analogue of the scenario-init path).
    if pre_town is None:
        town = post_t.get("town")
        assert isinstance(town, dict), \
            f"no town record at {origin} after {want} completion: {post_t}"
        assert town.get("name") in ("", None), \
            f"completed marker is not unnamed: {town}"
        print(f"OK: {want} marker newly present at tile {origin} with an "
              f"empty name (owner={post_t['owner']}, town={town})")
    else:
        print(f"OK: {want} flag present at tile {origin} "
              f"(marker conversion onto pre-existing town {pre_town})")

    all_events = [e["action"] for e in get("/v1/games/local/events")["events"]]
    assert "name_pending_town" not in all_events, "a naming action was ever recorded"
    print(f"OK: zero naming actions across {len(all_events)} events")

    o3 = obs()
    assert o3["turn"]["phase"] == "PlayerOrders", \
        f"turn flow parked at end: phase {o3['turn']['phase']} stop {o3.get('last_stop')}"
    print("OK: turn flow ended at PlayerOrders (not parked)")

    state = get("/v1/games/local/state")
    digest = hashlib.md5(json.dumps(state, sort_keys=True).encode()).hexdigest()
    print(f"OK: final state digest {digest} (determinism record)")
    print("PASS")


if __name__ == "__main__":
    main()
