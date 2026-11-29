#!/usr/bin/env python3
"""P6 baseline policy 3 — MILITARY.

Objective: gain at least one new province (a province that belonged to
another nation at the start of the campaign) within the horizon.

Strategy (player-visible input only, from the map, armies and
diplomacy views; the battle stops are resolved in the core's own NAMED
mode, tactical-delegated — the Defence Minister plays the field, which
is the original's headless tactical choice, not a hidden auto-advance):

  1. Find the weakest opening: one of your provinces that has idle
     non-militia units, adjacent to a province of a great power you are
     not at war with yet.
  2. Declare the war (the diplomacy map's own order; its rejection
     codes are the feedback), then issue the hostile move order from
     that province (the core's own movement-budget and adjacency rules
     decide if it executes).
  3. While at war, re-issue the hostile order every turn from any of
     your idle garrisons onto the enemy's adjacent province, until the
     capture lands.

No machine learning: a fixed rule, run identically on every fixture.
"""
from p4common import idle_non_militia_by_province
from p6common import BasePolicy


class Military(BasePolicy):
    name = "military"
    objective = ("gain at least one new province within the horizon "
                 "(declare + attack; battles in the core's named "
                 "tactical-delegated mode)")
    horizon = 40

    def began(self, view):
        self.human = view.human_nation()
        self.provinces_start = self._own_provinces(view)
        self.wars_declared = 0
        self.attacks_issued = 0

    def _own_provinces(self, view):
        provs = {}
        for t in (view.map().get("tiles") or []):
            p = t.get("province")
            if p is None:
                continue
            provs.setdefault(p, {}).setdefault("owner", t.get("owner"))
        return {p: d["owner"] for p, d in provs.items()}

    def _neighbors(self, view):
        """province -> set of provinces sharing a tile edge.

        F19: ported from the core's own map_geometry neighbour table
        (HexDirection): six neighbours with the odd-row stagger,
        horizontal wrap, no vertical wrap. The old four-neighbour
        square grid without wrap made "no adjacent target"
        unreliable evidence about a seed.
        """
        from p4common import WIDTH, HEIGHT
        # two passes, as before: the full tile->province map must be
        # in place before any adjacency lookup
        tile_prov = {}
        for t in (view.map().get("tiles") or []):
            if t.get("province") is None:
                continue
            tile_prov[t["i"]] = t["province"]
        adj = {}
        for i, p in tile_prov.items():
            r, c = divmod(i, WIDTH)
            odd = r & 1
            for dr, dc in ((-1, 1 if odd else 0),        # NE
                           (0, 1),                        # E
                           (1, 1 if odd else 0),          # SE
                           (1, 0 if odd else -1),         # SW
                           (0, -1),                       # W
                           (-1, 0 if odd else -1)):       # NW
                nr = r + dr
                if not 0 <= nr < HEIGHT:
                    continue
                nc = (c + dc) % WIDTH                     # horizontal wrap
                q = tile_prov.get(nr * WIDTH + nc)
                if q is not None and q != p:
                    adj.setdefault(p, set()).add(q)
        return adj

    def _war_partners(self, view):
        dip = view.diplomacy() or {}
        return {n["nation"] for n in dip.get("nations") or []
                if not n.get("us") and n.get("relationship") == "war"}

    def turn(self, view):
        wars = self._war_partners(view)
        owners = self._own_provinces(view)
        neighbors = self._neighbors(view)
        idle = idle_non_militia_by_province(view.armies() or {})
        # candidate attacks: our idle province -> adjacent enemy province
        candidates = []
        for p, units in sorted(idle.items()):
            if owners.get(p) != self.human:
                continue
            for q in sorted(neighbors.get(p, ())):
                owner = owners.get(q)
                if owner is None or owner == self.human:
                    continue
                candidates.append((p, q, owner))
        if not candidates:
            return
        if not wars:
            # open the war on the first candidate's great-power owner
            # (minors cannot be war partners of great powers in the
            # core's own table; if the owner is a minor the declaration
            # is refused and the next turn re-tries the next candidate)
            p, q, owner = candidates[0]
            r = self._cmd_checked(view, "diplomacy_order",
                                  {"target": owner, "kind": "declare_war"})
            if r.get("status") == "accepted":
                self.wars_declared += 1
            return
        # at war: issue the first hostile order whose source is one of
        # our garrisons and whose destination is owned by a war partner
        for p, q, owner in candidates:
            if owner not in wars:
                continue
            r = self._cmd_checked(view, "move_army",
                                  {"from": p, "to": q, "hostile": True})
            self.attacks_issued += 1
            break

    def score(self, view, harness):
        end = self._own_provinces(view)
        gained = sorted(p for p, owner in end.items()
                        if owner == self.human
                        and self.provinces_start.get(p) != self.human)
        lost = sorted(p for p, owner in self.provinces_start.items()
                      if owner == self.human and end.get(p) != self.human)
        achieved = len(gained) >= 1
        return {
            "objective": ">=1 new province",
            "achieved": achieved,
            "provinces_gained": gained,
            "provinces_lost": lost,
            "wars_declared": self.wars_declared,
            "attacks_issued": self.attacks_issued,
            "units_lost": harness.get("units_lost", 0),
            "rejections": self.rejections,
        }
