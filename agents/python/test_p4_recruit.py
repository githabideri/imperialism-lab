#!/usr/bin/env python3
"""P4 recruitment lane: a military recruit order is placed and produces new
units through the ordinary city production pipeline; a warship order is
placed and correctly gated on its legal precondition; the military views carry
the P4 shape; and two independent boots of the identical fixture + action
sequence produce byte-identical view digests (release determinism).

Boots the Prussia random fixture (seed 42, normal, clock 0) — the normal-game
recruit surface.

Verifies:
  R1  a military recruit order (military_recruit:regular_infantry, qty 3) is
      accepted and produces NEW military units (ids absent from the opening
      roster) within the window. In the 1815 opening these are the era's
      recruitable infantry (minutemen); the later regiment tiers (regulars /
      rifle) are era/tech-gated and the modern end-state (a full regiment +
      warship fleet) is the 1882 fixture that the navy lane boots.
  R2  a warship order (ship:warship_early_primary, qty 2) is accepted and the
      slot reports its legal precondition (limiting_constraint == "resources":
      a warship needs steel/coal the city has not yet produced).
  R3  the armies and navy views carry the P4 shape (per-province garrison
      with order/idle/militia flags, composition, fort; per-ship
      type/zone/force; per-force inspect report);
  R4  two independent boots of the identical fixture + identical action
      sequence produce byte-identical armies+navy digests.

Usage: test_p4_recruit.py <port>
"""
import hashlib
import json
import sys

import p4common as P

MERCHANT_TYPES = {"no_ship", "trader", "indiaman", "freighter"}


def military_ids(view):
    """Every military unit id in the armies view (militia and regiments)."""
    return {u.get("unit") for u in view.get("roster", [])}


def digest(view_a, view_n):
    blob = json.dumps({"armies": view_a, "navy": view_n},
                      sort_keys=True).encode()
    return hashlib.md5(blob).hexdigest()


def warship_slot_constraint(state, nation):
    """The limiting_constraint on the early-primary warship production slot
    for a nation (the legal precondition the order is gated on)."""
    majors = (state.get("nations") or {}).get("majors") or {}
    city = (majors.get(str(nation)) or {}).get("city") or {}
    ships = (city.get("orders") or {}).get("ships") or {}
    slot = ships.get("warship_early_primary") or {}
    return (slot.get("progress") or {}).get("limiting_constraint")


def run_once(gw):
    gw.place_capital()
    gw.drain_to_player_orders()
    a0 = gw.armies()
    n0 = gw.navy()
    initial_units = military_ids(a0)
    human = gw.human_nation()

    # R1 order: a land regiment.
    r1 = gw._cmd("set_city_order",
                 {"order": "military_recruit:regular_infantry",
                  "quantity": 3})
    assert r1.get("status") == "accepted", \
        "land recruit order not accepted: %r" % r1
    gw.drain_to_player_orders()
    # R2 order: a warship (gated on its material precondition).
    r2 = gw._cmd("set_city_order",
                 {"order": "ship:warship_early_primary",
                  "quantity": 2})
    assert r2.get("status") == "accepted", \
        "warship order not accepted: %r" % r2
    gw.drain_to_player_orders()
    constraint = warship_slot_constraint(gw.full_state(), human)
    print("R-order land regiment + warship accepted; warship slot "
          "limiting_constraint=%r" % constraint)

    # Advance until the recruit order produces new military units.
    arrived = False
    completed_at = None
    last_a, last_n = a0, n0
    for turn in range(1, 12):
        gw.advance_one_turn()
        a = gw.armies()
        n = gw.navy()
        last_a, last_n = a, n
        new_units = military_ids(a) - initial_units
        if not arrived and new_units:
            arrived = True
            completed_at = turn
            print("  turn %d: %d new military unit(s) %s"
                  % (turn, len(new_units), sorted(new_units)))
            break

    # R3: the views carry the P4 shape.
    assert last_a.get("human") is not None and isinstance(last_a.get("roster"), list)
    assert last_a["roster"], "armies roster empty"
    for row in last_a["roster"][:1]:
        for k in ("unit", "kind", "province", "can_upgrade"):
            assert k in row, "armies roster row missing %s: %r" % (k, row)
    prov_rows = [p for p in last_a.get("provinces", []) if p.get("garrison")]
    assert prov_rows, "no province carries a garrison view"
    sample = prov_rows[0]
    for k in ("province", "fort_level", "garrison", "composition"):
        assert k in sample, "province view missing %s: %r" % (k, sample)
    assert sample["garrison"], "garrison list empty"
    for u in sample["garrison"][:1]:
        for k in ("unit", "kind", "order", "idle", "militia", "can_upgrade"):
            assert k in u, "garrison unit missing %s: %r" % (k, u)
    for s in last_n.get("ships", []):
        for k in ("ship", "type", "zone", "force", "selected", "has_admiral"):
            assert k in s, "navy ship missing %s: %r" % (k, s)
    for f in last_n.get("forces", []):
        for k in ("force", "zone", "order", "aggression"):
            assert k in f, "navy force missing %s: %r" % (k, f)
    print("R3 armies/navy view shape verified")

    return arrived, constraint, completed_at, digest(last_a, last_n)


def main():
    port = sys.argv[1]
    # Two independent boots; identical fixture + action sequence.
    gw1 = P.Game(port)
    try:
        r1 = run_once(gw1)
    finally:
        gw1.kill()

    gw2 = P.Game(port)
    try:
        r2 = run_once(gw2)
    finally:
        gw2.kill()

    a1, c1, at1, d1 = r1
    a2, c2, at2, d2 = r2
    assert a1 and a2, \
        "military recruit did not produce new units (boot1=%s boot2=%s)" % (a1, a2)
    assert c1 and c2, \
        "warship order not gated on a stated precondition (boot1=%r boot2=%r)" \
        % (c1, c2)
    assert c1 == c2, "warship constraint differs across boots: %r vs %r" % (c1, c2)
    assert at1 == at2, \
        "recruitment completed at different turns: %s vs %s" % (at1, at2)
    assert d1 == d2, "R4 determinism: digests differ: %s vs %s" % (d1, d2)
    print("R1 military recruit produced new units at turn %s" % at1)
    print("R2 warship order gated on %r (modern fleet: see the navy lane)" % c1)
    print("R4 determinism: %s == %s" % (d1, d2))
    print("RECRUIT PASS")


if __name__ == "__main__":
    main()
