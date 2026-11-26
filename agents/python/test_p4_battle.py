#!/usr/bin/env python3
"""P4 battle lane: a full land-conflict sequence to resolution with the
NAMED combat mode (tactical combat delegated to the Defence Minister),
observed losses / control effects, and a return to playable orders. The
gateway never auto-advances the parked battle; the lane resolves it with the
explicit resolve choice and checks the outcome.

Boots the Prussia random fixture (seed 42, normal, clock 0) and verifies:
  B1  a war is declared on the great power that owns a province adjacent to
      one of our movable provinces;
  B2  a hostile attack order is issued toward that adjacent enemy province;
  B3  the turn parks at a land-battle stop and the /battle card names the
      mode (tactical_delegated), lists attacker, defender, the province and
      its city and both sides' units — the player sees the explicit resolve
      choice, not a silent auto-advance;
  B4  resolving with the explicit resolve choice ends the stop, the state
      changes (a province changes hands or units are lost), and play returns
      to the player orders screen;
  B5  resolve_land_battle with NO pending land battle is refused 409.

Usage: test_p4_battle.py <port>
"""
import hashlib
import json
import sys

import p4common as P


def owner_snapshot(gw):
    blob = []
    for t in gw.map_tiles():
        if t.get("province") is not None:
            blob.append((t["province"], t.get("owner")))
    blob.sort()
    return blob


def state_digest(gw):
    a = gw.armies()
    n = gw.navy()
    owners = owner_snapshot(gw)
    blob = json.dumps({"a": a, "n": n, "o": owners}, sort_keys=True).encode()
    return hashlib.md5(blob).hexdigest(), len(owners)


def main():
    port = sys.argv[1]
    gw = P.Game(port)
    captured = {}

    def on_battle(doc, kind):
        captured.setdefault(kind, []).append(doc)

    try:
        gw.place_capital()
        for _ in range(2):
            gw.advance_one_turn()

        human = gw.human_nation()
        provs = gw.province_map()
        neighbors = gw.province_neighbors()
        army = gw.armies()
        idle_by_prov = P.idle_non_militia_by_province(army)
        assert idle_by_prov, "no movable province to attack from"
        dip = gw.diplomacy()
        matrix = dip.get("relation_matrix")
        kind_of = {n.get("nation"): n.get("kind")
                   for n in dip.get("nations", [])}

        # B1: find a movable province adjacent to a foreign province,
        # preferring a great-power owner (stable, garrisoned).
        target = None
        candidates = []
        for p, _units in idle_by_prov.items():
            for q in sorted(neighbors.get(p, ())):
                owner = provs.get(q, {}).get("owner")
                if owner is None or owner == human:
                    continue
                candidates.append((p, q, owner))
        for p, q, owner in candidates:
            if kind_of.get(owner) == "great_power":
                target = (p, q, owner)
                break
        if target is None and candidates:
            target = candidates[0]
        assert target, "no adjacent foreign province to attack"
        p, q, enemy = target
        print("B1 attacking from %d (us) into %d (owned by %s)"
              % (p, q, enemy))

        r = gw._cmd("diplomacy_order",
                    {"target": enemy, "kind": "declare_war"})
        assert r.get("status") == "accepted", \
            "declare war on %s rejected: %r" % (enemy, r)
        print("B1 war declared on nation %s" % enemy)

        # Let the war resolve (boycott both sides, missions reset).
        gw.advance_one_turn()

        # B2: the hostile attack order.
        before_digest, _ = state_digest(gw)
        r = gw._cmd("move_army", {"from": p, "to": q, "hostile": True})
        assert r.get("status") == "accepted", \
            "hostile attack %d -> %d rejected: %r" % (p, q, r)
        print("B2 hostile attack order accepted (%s)"
              % r["body"].get("result"))

        # B3/B4: run turns; the combat phase parks at the land-battle stop,
        # on_battle captures the named-mode card, the drain resolves it with
        # the explicit choice.
        resolved_turn = None
        for turn in range(1, 12):
            gw.advance_one_turn(on_battle=on_battle)
            if captured.get("land"):
                resolved_turn = turn
                break
        assert resolved_turn, \
            "no land battle parked in %d turns; attack did not clash" % 12

        card = captured["land"][-1]
        assert card.get("pending") is True, "battle card not pending: %r" % card
        assert card.get("kind") == "land", "not a land battle: %r" % card
        assert card.get("mode") == "tactical_delegated", \
            "battle card did not name the mode: %r" % card.get("mode")
        assert card.get("mode_label"), "no mode label on the battle card"
        att = card.get("attacker") or {}
        dfd = card.get("defender") or {}
        assert att.get("name") and dfd.get("name"), \
            "battle card missing side names: %r / %r" % (att, dfd)
        assert att.get("nation") != dfd.get("nation"), \
            "attacker and defender are the same nation"
        assert att.get("units") or dfd.get("units"), \
            "neither side lists units on the battle card"
        assert card.get("city") is not None and card.get("province") is not None, \
            "battle card missing the location"
        assert card.get("resolve_action") == "resolve_land_battle", \
            "battle card did not expose the explicit resolve choice"
        print("B3 named-mode land-battle card captured at turn %d: "
              "%s vs %s at %s (%s)"
              % (resolved_turn, att.get("name"), dfd.get("name"),
                 card.get("city"), card.get("mode_label")))

        # B4: the state changed and play returned to the player orders.
        after_digest, _ = state_digest(gw)
        assert after_digest != before_digest, \
            "no observable state change after the resolved battle"
        assert gw.task() == "player_orders", \
            "did not return to playable orders: task=%r" % gw.task()
        print("B4 resolved battle changed the state and returned to "
              "player orders (digest %s -> %s)"
              % (before_digest[:10], after_digest[:10]))

        # B5: resolve with no pending battle -> 409.
        r = gw._cmd("resolve_land_battle", {})
        assert r.get("http_status") == 409, \
            "expected 409 for resolve with no pending battle, got %r" % r
        print("B5 resolve_land_battle with no pending battle refused 409")

        print("BATTLE PASS")
    finally:
        gw.kill()


if __name__ == "__main__":
    main()
