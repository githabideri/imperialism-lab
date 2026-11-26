#!/usr/bin/env python3
"""P4 naval lane: a warship fleet is organized into a task force, a
meaningful naval order (sail) is issued and its effect observed (the fleet
moves to the target zone), the engagement level is set, and illegal naval
orders are refused without mutation.

Compact authentic fixture per the brief: the retail scenario s1
("Naval Competition 1882") booted as Prussia (nation 2) — an era where the
power already fields a warship fleet (paddlewheeler/ironclad/raider), so the
naval-order mechanics are exercisable without a months-long steel/coal chain.

Verifies:
  N1  form_navy_force organizes the unorganized warships in a zone into a
      task force (the player action that makes navy orders possible); the
      ships become assigned to it with a non-empty composition;
  N3  navy_aggression sets the force's engagement level (reflected in the
      navy view);
  IL1 a navy_order to a non-existent zone is refused 422 with no mutation;
  IL2 resolve_naval_battle with no pending naval battle is refused 409;
  N2  a meaningful navy_order (sail to a reachable neighbouring zone, else a
      patrol hold) is accepted and its effect is observed after the turn: a
      sail moves the force's ships to the target zone (the core then frees
      the force once the order completes — a valid outcome), a patrol leaves
      the ships in place.

Usage: test_p4_navy.py <port>
"""
import json
import sys

import p4common as P

MERCHANT_TYPES = {"no_ship", "trader", "indiaman", "freighter"}


def loose_warship_zones(gw):
    out = {}
    for s in gw.navy().get("ships", []):
        if s.get("type") in MERCHANT_TYPES or s.get("force") is not None:
            continue
        out.setdefault(s.get("zone"), []).append(s)
    return out


def forces_in_zone(navy, zone):
    return [f for f in navy.get("forces", []) if f.get("zone") == zone]


def main():
    port = sys.argv[1]
    gw = P.Game(port, nation=2, scenario_id=1)
    try:
        gw.place_capital()
        for _ in range(2):
            gw.advance_one_turn()

        zones = loose_warship_zones(gw)
        assert zones, "no unorganized warship zone found in the fixture"
        zone = next(iter(zones))
        print("N1 unorganized warships in zone %s: %s"
              % (zone, [s.get("type") for s in zones[zone]]))

        # N1: form the force and confirm the ships are assigned to it.
        before_forces = forces_in_zone(gw.navy(), zone)
        r = gw._cmd("form_navy_force", {"zone": zone})
        assert r.get("status") == "accepted", \
            "form_navy_force rejected: %r" % r
        after_forces = forces_in_zone(gw.navy(), zone)
        new_forces = [f for f in after_forces if f not in before_forces]
        assert new_forces, \
            "no task force appeared in zone %s after form_navy_force" % zone
        force_id = new_forces[0].get("force")
        in_force = [s for s in gw.navy().get("ships", [])
                    if s.get("force") == force_id]
        comp_total = sum(c.get("count", 0)
                         for c in new_forces[0].get("composition", []))
        assert in_force and comp_total >= 1, \
            "force %s has no assigned ships / empty composition" % force_id
        ship_ids = {s.get("ship") for s in in_force}
        print("N1 formed force %s: %d ship(s) assigned, composition %s"
              % (force_id, len(in_force),
                 [(c["type"], c["count"])
                  for c in new_forces[0].get("composition", [])]))

        # N3: engagement level (reflected in the navy view).
        r = gw._cmd("navy_aggression",
                    {"force": force_id, "aggression": "aggressive"})
        assert r.get("status") == "accepted", \
            "navy_aggression rejected: %r" % r
        force = next((f for f in gw.navy().get("forces", [])
                      if f.get("force") == force_id), None)
        assert force and force.get("aggression") == "aggressive", \
            "aggression not reflected in the navy view: %r" % force
        print("N3 aggression set to aggressive")

        # IL1: sail to a non-existent zone -> 422, no mutation (the force
        # still holds its ships).
        before = json.dumps(gw.navy(), sort_keys=True)
        r = gw._cmd("navy_order",
                    {"force": force_id, "order": "sail",
                     "target": "zone", "target_id": 9999})
        assert r.get("http_status") == 422, \
            "expected 422 for a non-existent zone, got %r" % r
        assert json.dumps(gw.navy(), sort_keys=True) == before, \
            "navy state changed after a refused order"
        print("IL1 sail to zone 9999 refused 422 (%s), no mutation"
              % r.get("error"))

        # IL2: resolve a naval battle with none pending -> 409.
        r = gw._cmd("resolve_naval_battle", {})
        assert r.get("http_status") == 409, \
            "expected 409 for resolve with no pending naval battle, got %r" % r
        print("IL2 resolve_naval_battle with no pending battle refused 409")

        # N2: a meaningful order. A sail to a reachable neighbouring zone
        # (the fleet moves), else a patrol hold (the fleet stays).
        neigh = gw.zone_neighbors().get(zone, [])
        order_kind = None
        target_zone = None
        for tzone in neigh:
            r = gw._cmd("navy_order",
                        {"force": force_id, "order": "sail",
                         "target": "zone", "target_id": tzone})
            if r.get("status") == "accepted":
                order_kind = "sail"
                target_zone = tzone
                break
        if order_kind is None:
            r = gw._cmd("navy_order",
                        {"force": force_id, "order": "patrol",
                         "target": "none", "target_id": 0})
            assert r.get("status") == "accepted", \
                "no navy order accepted (sail tried %r; patrol %r)" \
                % (neigh, r)
            order_kind = "patrol"
            target_zone = zone
        print("N2 %s issued (target zone %s)" % (order_kind, target_zone))

        # Let the turn run so the order executes, then observe the effect on
        # the recorded ships.
        gw.advance_one_turn()
        nav = gw.navy()
        by_id = {s.get("ship"): s for s in nav.get("ships", [])}
        moved = [i for i in ship_ids
                 if i in by_id and by_id[i].get("zone") == target_zone]
        still = [i for i in ship_ids if i in by_id]
        if order_kind == "sail":
            assert moved, \
                "the sail did not move any of the force's ships to zone %s" \
                % target_zone
            print("N2 sail executed: %d/%d ship(s) moved to zone %s"
                  % (len(moved), len(ship_ids), target_zone))
        else:
            assert still, "patrol left no ships behind"
            print("N2 patrol held: %d/%d ship(s) still present"
                  % (len(still), len(ship_ids)))

        print("NAVY PASS")
    finally:
        gw.kill()


if __name__ == "__main__":
    main()
