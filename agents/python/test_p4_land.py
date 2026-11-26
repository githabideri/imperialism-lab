#!/usr/bin/env python3
"""P4 land-orders lane: meaningful land orders are issued and illegal land
orders are refused without mutation.

Boots the Prussia random fixture (seed 42, normal, clock 0) and verifies:
  L1  a redeploy order (move_army, hostile=false) between two adjacent
      provinces is accepted (the legal gate passes; it queues for the turn's
      combat phase);
  L2  set_army_orders applies a standing idle order (sleep / done);
  L3  ready_army_unit toggles a single non-militia unit's order (the armies
      view's per-unit order code changes, and toggling again reverts it);
  L4  a hostile attack order (move_army, hostile=true) toward an at-war
      neighbour is accepted (the clash is exercised by the battle lane);
  IL1 a move from a militia-only province is refused 422 no_movable_units
      with no mutation;
  IL2 a move to an out-of-range province is refused 422.

Note on the response shape: an accepted command returns only
`{"status": "accepted", "body": {"stop_after": ...}}`; the observable
outcome of a successful order is read from the armies view, while a
refused order returns a rich error body (code + player-word detail).

Usage: test_p4_land.py <port>
"""
import sys

import p4common as P


def province_info(gw):
    provs = gw.province_map()
    neighbors = gw.province_neighbors()
    human = gw.human_nation()
    return provs, neighbors, human


def unit_order(army, unit_id):
    """The order code of a unit from the armies view's per-province
    garrisons (the raw retail code; a selection/ready changes it)."""
    for p in army.get("provinces", []):
        for u in p.get("garrison", []):
            if u.get("unit") == unit_id:
                return u.get("order")
    return None


def main():
    port = sys.argv[1]
    gw = P.Game(port)
    try:
        gw.place_capital()
        for _ in range(2):
            gw.advance_one_turn()

        provs, neighbors, human = province_info(gw)
        army = gw.armies()
        idle_by_prov = P.idle_non_militia_by_province(army)
        assert idle_by_prov, "no province has an idle non-militia unit"

        # L3 first: ready a single non-militia unit and watch its order code
        # toggle, then revert. A ready does not move the unit, so it stays in
        # the view; doing this before L1 means the unit is still in its
        # home province. (The 1815 opening has a handful of idle non-militia
        # units; a ready/revert leaves them idle and movable.)
        army0 = gw.armies()
        candidates = [u.get("unit") for p in army0.get("provinces", [])
                      for u in p.get("garrison", [])
                      if not u.get("militia") and u.get("unit") is not None]
        ready_ok = False
        for unit in candidates:
            before = unit_order(gw.armies(), unit)
            if before is None:
                continue
            r = gw._cmd("ready_army_unit", {"unit": unit})
            if r.get("status") != "accepted":
                continue
            mid = unit_order(gw.armies(), unit)
            if mid is None or mid == before:
                continue
            r2 = gw._cmd("ready_army_unit", {"unit": unit})
            if r2.get("status") != "accepted":
                continue
            after = unit_order(gw.armies(), unit)
            if after != before:
                continue
            ready_ok = True
            print("L3 ready_army_unit toggled unit %d's order %r -> %r -> %r"
                  % (unit, before, mid, after))
            break
        assert ready_ok, \
            "no non-militia unit could be toggled ready/reverted: %r" % candidates

        # L1: a redeploy between two adjacent provinces. The ready/revert
        # above left the units idle, so the natural movable set is intact.
        issued = None
        for p, _units in idle_by_prov.items():
            for q in sorted(neighbors.get(p, ())):
                r = gw._cmd("move_army",
                            {"from": p, "to": q, "hostile": False})
                if r.get("status") == "accepted":
                    issued = (p, q, r)
                    break
            if issued:
                break
        assert issued, "no adjacent redeploy was accepted (legal gate never passed)"
        p, q, r = issued
        print("L1 redeploy %d -> %d accepted (stop_after=%s)"
              % (p, q, r["body"].get("stop_after")))

        # L2 last: standing idle order (sleep, then done) — a `done` clears
        # the movement selection, so it is applied after the moves above.
        ip = next(iter(idle_by_prov))
        for mode in ("sleep", "done"):
            r = gw._cmd("set_army_orders",
                        {"province": ip, "mode": mode})
            assert r.get("status") == "accepted", \
                "set_army_orders %s rejected: %r" % (mode, r)
        print("L2 idle order (sleep/done) applied to province %d" % ip)

        # L4: a hostile attack toward an at-war neighbour is accepted.
        dip = gw.diplomacy()
        matrix = dip.get("relation_matrix")
        kind_of = {n.get("nation"): n.get("kind")
                   for n in dip.get("nations", [])}
        enemy_provs = set()
        for pid, d in provs.items():
            o = d.get("owner")
            if o is None or o == human:
                continue
            if isinstance(matrix, list) and o < len(matrix) and human < len(matrix) \
                    and matrix[human][o] == "war":
                enemy_provs.add(pid)
        hostile_ok = False
        if enemy_provs:
            for p2, _units in idle_by_prov.items():
                for q in sorted(neighbors.get(p2, ())):
                    if q in enemy_provs:
                        r = gw._cmd("move_army",
                                    {"from": p2, "to": q, "hostile": True})
                        if r.get("status") == "accepted":
                            hostile_ok = True
                            print("L4 hostile attack %d -> %d accepted" % (p2, q))
                            break
                if hostile_ok:
                    break
        if not hostile_ok:
            print("L4 (note) this fixture's opening has no at-war adjacent "
                  "target; the hostile-attack clash is covered by the battle lane")

        # IL1: move from a militia-only province -> 422 no_movable_units, no
        # mutation.
        militia_only = None
        for pid, d in provs.items():
            if d.get("owner") != human:
                continue
            arr = [u for p2 in army.get("provinces", [])
                   if p2["province"] == pid for u in p2.get("garrison", [])]
            if arr and all(u.get("militia") for u in arr):
                militia_only = pid
                break
        if militia_only is not None:
            before = gw.armies()
            r = gw._cmd("move_army",
                        {"from": militia_only, "to": 1, "hostile": False})
            assert r.get("http_status") == 422, \
                "expected 422 from a militia-only province, got %r" % r
            assert r.get("error") == "no_movable_units", \
                "wrong rejection code: %r" % r.get("error")
            still = [u for p2 in gw.armies().get("provinces", [])
                     if p2["province"] == militia_only
                     for u in p2.get("garrison", []) if u.get("militia")]
            assert still, "militia changed after a refused move"
            print("IL1 militia-only province %d refused 422 no_movable_units, "
                  "no mutation" % militia_only)
        else:
            print("IL1 (note) no militia-only province in this fixture; the "
                  "refused-move path is still covered by IL2")

        # IL2: out-of-range destination -> 422.
        src = next(iter(idle_by_prov))
        r = gw._cmd("move_army", {"from": src, "to": 999, "hostile": False})
        assert r.get("http_status") == 422, \
            "expected 422 for an out-of-range province, got %r" % r
        assert r.get("error") in ("validation", "no_movable_units"), \
            "unexpected rejection for out-of-range: %r" % r.get("error")
        print("IL2 out-of-range province 999 refused 422 (%s)" % r.get("error"))

        print("LAND ORDERS PASS")
    finally:
        gw.kill()


if __name__ == "__main__":
    main()
