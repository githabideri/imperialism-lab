#!/usr/bin/env python3
"""P4 recruitment lane (F18 rewrite, 2026-11-28): a GENUINE military
recruit, proven against the ambient seasonal militia.

Why this rewrite. The first version of this lane posted
`military_recruit:regular_infantry` at turn 0 of the 1815 Prussia
fixture and asserted "new military units appear". The core silently
REFUSED that order: the opening city has no arms in stock (regulars
cost 1 arms each, specs.rs), so the row's limit is 0. The gateway's
response envelope still reported "accepted" (finding F16: a core
refusal is recorded in the event stream, not in the envelope), so the
lane never saw the refusal. The "new units" it then passed on (eight
minutemen at turn 6) are the ambient seasonal militia pass
(`grow_militia`, the quarter tick), which fires in every game — the
F18 diagnostic ran an ordered and a no-order arm of the same fixture
and the two were byte-identical, both gaining exactly those eight.

What this lane now proves on the same 1815 Prussia random fixture
(seed 42, normal, clock 0), by measurement:

  R1  The recruit as the retail chain runs it. t0: the
      `expansion:metalworks` order (event result "applied") raises the
      arms factory from 0 to 1 capacity; t1: `item:arms` (event result
      "applied") makes the factory produce 1 arm per production
      cycle. On the first cycle with >= 3 arms in stock and >= 3 low
      workers (measured: cycle 4) the lane posts
      `military_recruit:regular_infantry` quantity 3 and asserts both
      the envelope (accepted — the core admits the order at entry
      once the resources exist, the post-F16 honest shape) and the
      EVENT result reading "applied".
  R1a The ordered KIND appears: exactly 3 new units of kind
      "regulars" (the slot's 1815 recipe), with new ids, one cycle
      after the order — the core's `produce_city_units` commit.
  R1b The cost is exactly the spec (specs.rs
      `military_recruitment_spec`: 500 cash, 1 arms, 1 low worker
      per unit): treasury -1500, stockpile arms -3, low workers -3,
      on the order cycle; the slot's ordered quantity is consumed
      3 -> 0 on the next cycle.
  R1d A same-fixture no-order control arm (identical actions minus
      the recruit) produces ZERO new regulars and the SAME ambient
      new-unit set as the ordered arm (the tick-6 militia pass,
      eight minutemen in both arms); the ordered arm's ambient ids
      are the control arm's ids shifted by exactly the three ordered
      units — the shared global id sequence showing the recruit's
      footprint.
  R2  The t0 warship order is the live F16 witness, post-fix:
      refuse-at-issue is canonical (retail validates orders at
      entry), so the envelope is an honest 422 refusal naming the
      core's reason (limit 0 / Resources), the event stream keeps
      the audit record, and the slot shows its limiting constraint
      with a zero queued quantity.
  R3  The armies/navy views carry the P4 shape (unchanged from the
      original lane).
  R4  Two independent boots of the ordered arm: byte-identical
      armies+navy digest at the end, identical new-unit ids,
      identical treasury trajectory, identical event results.

Boots the Prussia random fixture (seed 42, normal, clock 0) — the
1815 opening; the 1882 fixture the navy lane boots cannot carry this
proof: its treasury runs into debt by cycle 3, and the recruit
limit's treasury gate (the core only applies it for diplomacy-
eligible owners) then refuses any order, so an 1882 recruit needs a
fixture with a healthier treasury and a longer-stable game.

Usage: test_p4_recruit.py <port>
"""
import hashlib
import json
import sys

import p4common as P

# The 1815 recipe of the regular_infantry slot (specs.rs
# `military_recruitment_spec`: Regulars -> (1 arms, no secondary,
# 500 cash, Low workforce band, divisor 1)).
REGULARS = "regulars"
QTY = 3
CASH_PER_UNIT = 500
ARMS_PER_UNIT = 1
WORKERS_PER_UNIT = 1

FINAL_TURN = 8          # watch through the tick-6 ambient militia pass


def event_result(gw, order):
    """The core's own verdict for the most recent set_city_order with
    this order string, from the event stream (the envelope cannot be
    trusted: F16)."""
    evs = P.call(gw.port, "/v1/games/local/events", token=gw.token)
    found = None
    for e in (evs.get("events") or []):
        b = e.get("body") or {}
        if b.get("order") == order:
            found = b.get("result")
    return found


def snapshot(gw, human):
    st = gw.full_state()
    major = (st.get("nations") or {}).get("majors", {}).get(str(human), {})
    city = major.get("city", {})
    s = city.get("stockpile") or {}
    pop = city.get("population") or {}
    labor = pop.get("production_labor") or {}
    mil = (city.get("orders") or {}).get("military_recruitment") or {}
    return {
        "treasury": (major.get("common") or {}).get("treasury"),
        "arms": s.get("arms") or 0,
        "steel": s.get("steel") or 0,
        "low": labor.get("low") or 0,
        "mw_cap": city.get("production_accum", {}).get("metalworks") or 0,
        "mil_rq": (mil.get("regular_infantry") or {}).get(
            "progress", {}).get("quantity") or 0,
    }


def roster(gw):
    out = {}
    for u in gw.armies().get("roster", []):
        out[u.get("unit")] = u.get("kind")
    return out


def digest_views(gw):
    a, n = gw.armies(), gw.navy()
    return hashlib.md5(json.dumps({"armies": a, "navy": n},
                                  sort_keys=True).encode()).hexdigest()


def check_view_shape(a, n):
    """R3: the armies and navy views carry the P4 shape."""
    assert a.get("human") is not None and isinstance(a.get("roster"), list)
    assert a["roster"], "armies roster empty"
    for row in a["roster"][:1]:
        for k in ("unit", "kind", "province", "can_upgrade"):
            assert k in row, "armies roster row missing %s: %r" % (k, row)
    prov_rows = [p for p in a.get("provinces", []) if p.get("garrison")]
    assert prov_rows, "no province carries a garrison view"
    sample = prov_rows[0]
    for k in ("province", "fort_level", "garrison", "composition"):
        assert k in sample, "province view missing %s: %r" % (k, sample)
    assert sample["garrison"], "garrison list empty"
    for u in sample["garrison"][:1]:
        for k in ("unit", "kind", "order", "idle", "militia",
                  "can_upgrade"):
            assert k in u, "garrison unit missing %s: %r" % (k, u)
    for s in n.get("ships", []):
        for k in ("ship", "type", "zone", "force", "selected",
                  "has_admiral"):
            assert k in s, "navy ship missing %s: %r" % (k, s)
    for f in n.get("forces", []):
        for k in ("force", "zone", "order", "aggression"):
            assert k in f, "navy force missing %s: %r" % (k, f)


def run_arm(gw, do_recruit):
    """Drive one full arm of the lane on a fresh gateway. Returns a
    result dict; asserts inside are the arm-local proof."""
    gw.place_capital()
    gw.drain_to_player_orders()
    human = gw.observation()["turn"]["human_nation"]

    # R2: the t0 warship order — the live F16 witness, post-fix.
    # Refuse-at-issue is canonical: the core refuses the order at
    # entry (the opening city has no steel, the ship's limit is 0)
    # and retail's city dialog validates orders at entry the same
    # way — you cannot queue an unaffordable order. The post-F16
    # envelope is honest: a 422 refusal naming the core's reason.
    # The event stream keeps the audit record, and the slot stays
    # visible with its limiting constraint but a zero queued
    # quantity (nothing was enqueued).
    r = gw._cmd("set_city_order",
                {"order": "ship:warship_early_primary", "quantity": 2})
    assert r.get("http_status") == 422 and r.get("error") == "rejected", \
        "warship order envelope unexpected: %r" % r
    assert "limit 0 / Resources" in r.get("detail", ""), \
        "refusal detail should name the core's reason: %r" % r
    ws_res = event_result(gw, "ship:warship_early_primary")
    assert ws_res == "rejected (limit 0 / Resources)", \
        "warship order event result unexpected: %r (F16 witness)" % ws_res
    gw.drain_to_player_orders()
    st = gw.full_state()
    slot = (((st.get("nations") or {}).get("majors", {}).get(str(human), {})
             .get("city", {}).get("orders", {}).get("ships", {}))
            .get("warship_early_primary", {}).get("progress", {}))
    constraint = slot.get("limiting_constraint")
    assert constraint == "resources", \
        "warship slot limiting_constraint %r (expected resources)" % constraint
    assert slot.get("quantity") == 0, \
        "refused order must not enqueue a quantity: %r" % slot

    # Chain start: build the arms factory, then feed it.
    r = gw._cmd("set_city_order",
                {"order": "expansion:metalworks", "quantity": 1})
    assert r.get("status") == "accepted", "expansion envelope: %r" % r
    assert event_result(gw, "expansion:metalworks") == "applied", \
        "expansion not applied: %r" % event_result(gw, "expansion:metalworks")
    gw.drain_to_player_orders()

    base = roster(gw)
    seen = set()
    result = {"treasury": [], "new_by_kind": {}, "new_ids": {},
              "first_new_turn": {}, "digest": None,
              "order_turn": None, "ws_result": ws_res,
              "constraint": constraint,
              "order_cost": None}
    snap = snapshot(gw, human)
    result["treasury"].append(snap["treasury"])

    for turn in range(1, FINAL_TURN + 1):
        gw.advance_one_turn()
        snap = snapshot(gw, human)
        # Keep the (one-shot-per-cycle) arms order at factory capacity.
        if snap["mw_cap"] >= 1 and turn <= FINAL_TURN:
            co = P.call(gw.port, "/v1/games/local/city-orders",
                        token=gw.token)
            row = next((x for x in (co.get("orders") or [])
                        if x.get("order") == "item:arms"), {})
            if (row.get("quantity") or 0) < snap["mw_cap"]:
                r = gw._cmd("set_city_order",
                            {"order": "item:arms",
                             "quantity": snap["mw_cap"]})
                assert r.get("status") == "accepted", \
                    "item:arms envelope: %r" % r
                res = event_result(gw, "item:arms")
                assert res == "applied", \
                    "item:arms not applied at turn %d: %r" % (turn, res)
                gw.drain_to_player_orders()
                snap = snapshot(gw, human)

        # The recruit: post it on the first ready cycle.
        if do_recruit and result["order_turn"] is None \
                and turn < FINAL_TURN \
                and snap["arms"] >= QTY * ARMS_PER_UNIT \
                and snap["low"] >= QTY * WORKERS_PER_UNIT:
            before = snap
            r = gw._cmd("set_city_order",
                        {"order": "military_recruit:regular_infantry",
                         "quantity": QTY})
            assert r.get("status") == "accepted", \
                "recruit envelope: %r" % r
            res = event_result(gw, "military_recruit:regular_infantry")
            assert res == "applied", \
                "recruit order refused by the core (event result %r) — " \
                "check the arms/worker preconditions" % res
            result["order_turn"] = turn
            gw.drain_to_player_orders()
            snap = snapshot(gw, human)
            result["order_cost"] = {
                "treasury": snap["treasury"] - before["treasury"],
                "arms": snap["arms"] - before["arms"],
                "low": snap["low"] - before["low"],
                "mil_rq": snap["mil_rq"],
            }

        cur = roster(gw)
        for uid, kind in cur.items():
            if uid not in base and uid not in seen:
                seen.add(uid)
                result["new_ids"].setdefault(kind, []).append(uid)
                result["first_new_turn"].setdefault(kind, turn)
        result["treasury"].append(snap["treasury"])
        result["digest"] = digest_views(gw)
        result["last_snap"] = snap

    if do_recruit:
        assert result["order_turn"] is not None, \
            "recruit never became possible by turn %d " \
            "(last snapshot %r) — the chain is not ready" \
            % (FINAL_TURN, result["last_snap"])

    last_a, last_n = gw.armies(), gw.navy()
    check_view_shape(last_a, last_n)
    result["armies"] = last_a
    result["navy"] = last_n
    return result


def main():
    port = sys.argv[1]

    gw1 = P.Game(port, nation=2, seed=42, clock=0, difficulty="normal")
    try:
        a1 = run_arm(gw1, do_recruit=True)
    finally:
        gw1.kill()
    print("R1a/R1b ordered arm: recruit at turn %r, cost %r"
          % (a1["order_turn"], a1["order_cost"]))

    # R4: second independent boot of the ordered arm.
    gw2 = P.Game(port, nation=2, seed=42, clock=0, difficulty="normal")
    try:
        a2 = run_arm(gw2, do_recruit=True)
    finally:
        gw2.kill()

    # R1d: the no-order control arm, same fixture.
    gw3 = P.Game(port, nation=2, seed=42, clock=0, difficulty="normal")
    try:
        c = run_arm(gw3, do_recruit=False)
    finally:
        gw3.kill()

    # --- R1a: the ordered kind appears, one cycle after the order -----
    reg_ids = a1["new_ids"].get(REGULARS, [])
    assert len(reg_ids) == QTY, \
        "ordered arm: %d new %s units, expected exactly %d: %r" \
        % (len(reg_ids), REGULARS, QTY, sorted(map(str, reg_ids)))
    first = a1["first_new_turn"].get(REGULARS)
    assert first == a1["order_turn"] + 1, \
        "ordered units first appeared at turn %r, expected the cycle " \
        "after the order (turn %r)" % (first, a1["order_turn"] + 1)
    print("R1a ordered kind %r: new ids %s (first turn %s, order turn %s)"
          % (REGULARS, sorted(map(str, reg_ids)), first, a1["order_turn"]))

    # --- R1b: the exact spec cost, consumed order --------------------
    cost = a1["order_cost"]
    assert cost["treasury"] == -QTY * CASH_PER_UNIT, \
        "treasury delta %d, expected -%d (3 x %d)" \
        % (cost["treasury"], QTY * CASH_PER_UNIT, CASH_PER_UNIT)
    assert cost["arms"] == -QTY * ARMS_PER_UNIT, \
        "arms delta %d, expected -%d" % (cost["arms"], QTY * ARMS_PER_UNIT)
    assert cost["low"] == -QTY * WORKERS_PER_UNIT, \
        "low-worker delta %d, expected -%d" \
        % (cost["low"], QTY * WORKERS_PER_UNIT)
    assert cost["mil_rq"] == QTY, \
        "slot ordered quantity after the order: %r (expected %d)" \
        % (cost["mil_rq"], QTY)
    assert a1["last_snap"]["mil_rq"] == 0, \
        "slot ordered quantity not consumed: %r" % a1["last_snap"]["mil_rq"]
    print("R1b cost: treasury %d arms %d low %d; slot consumed to 0"
          % (cost["treasury"], cost["arms"], cost["low"]))

    # --- R1d: ambient separation vs the no-order control -------------
    a_ambient = {k: sorted(map(str, v))
                 for k, v in sorted(a1["new_ids"].items())
                 if k != REGULARS}
    c_ambient = {k: sorted(map(str, v))
                 for k, v in sorted(c["new_ids"].items())
                 if k != REGULARS}
    assert REGULARS not in c["new_ids"], \
        "control arm grew %d %s without any recruit order: %r" \
        % (len(c["new_ids"].get(REGULARS, [])), REGULARS,
           sorted(map(str, c["new_ids"].get(REGULARS, []))))
    assert list(a_ambient) == list(c_ambient), \
        "ambient kinds differ: ordered %r vs control %r" \
        % (sorted(a_ambient), sorted(c_ambient))
    for kind in a_ambient:
        assert len(a_ambient[kind]) == len(c_ambient[kind]), \
            "ambient count differs for %r: %d vs %d" \
            % (kind, len(a_ambient[kind]), len(c_ambient[kind]))
    # Shared global id sequence: the three ordered units shift the
    # ambient ids by exactly QTY.
    for kind in a_ambient:
        expect = [int(i) + QTY for i in c_ambient[kind]]
        got = [int(i) for i in a_ambient[kind]]
        assert got == expect, \
            "ambient id shift for %r: %r, expected %r (the three ordered " \
            "units took the first three ids of the shared sequence)" \
            % (kind, got, expect)
    print("R1d ambient pass identical across arms: %s (ordered arm ids "
          "shifted by exactly the %d ordered units)"
          % (a_ambient, QTY))

    # Same treasury trajectory up to (not including) the recruit cycle.
    n_pre = a1["order_turn"]  # treasury entries: t0..t(order_turn)
    assert a1["treasury"][:n_pre] == c["treasury"][:n_pre], \
        "treasury diverges before the recruit: %r vs %r" \
        % (a1["treasury"][:n_pre], c["treasury"][:n_pre])

    # --- R2: the F16 witness and the slot precondition ---------------
    assert a1["ws_result"] == c["ws_result"] == "rejected (limit 0 / Resources)"
    assert a1["constraint"] == c["constraint"] == "resources"
    print("R2 warship order: honest 422 refusal, event %r, slot %r"
          % (a1["ws_result"], a1["constraint"]))

    # --- R4: determinism across the two ordered boots ----------------
    assert a1["digest"] == a2["digest"], \
        "R4 determinism: view digests differ: %s vs %s" \
        % (a1["digest"], a2["digest"])
    assert a1["new_ids"] == a2["new_ids"], \
        "R4 determinism: new unit ids differ: %r vs %r" \
        % (a1["new_ids"], a2["new_ids"])
    assert a1["treasury"] == a2["treasury"], \
        "R4 determinism: treasury trajectories differ"
    assert a1["order_turn"] == a2["order_turn"], \
        "R4 determinism: recruit at different turns"
    print("R4 determinism: digest %s identical across boots; new ids %s"
          % (a1["digest"], sorted(map(str,
             [i for ids in a1["new_ids"].values() for i in ids]))))

    print("R3 armies/navy view shape verified")
    print("RECRUIT PASS")


if __name__ == "__main__":
    main()
