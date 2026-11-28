#!/usr/bin/env python3
"""F07 visibility lane: every player-facing payload is
viewer-relative; a hidden deposit is not inferable from any of them.

Boots the Prussia/seed-42 fixture, plays a few turns, then checks the
four player surfaces against the full state (the bearer-gated
/v1/games/local/state is the reference the player can never see):

  V1  /map/render: on every tile whose resource is NOT visible to the
      player, the dev level (s/e) and the resource ids (r1/r2) are
      null; the visibility flags themselves stay consistent.
  V2  /map: `dev` is null on invisible tiles, and every listed unit
      belongs to the player (no foreign civilians).
  V3  /roster: every family (civilian, military, ships, ship_fleet)
      carries the player's nation only.
  V4  /diplomacy: no foreign row carries the exact treasury or the
      exact population; the player's own row still does.
  V5  inference check: the set of tiles that HAVE an edge resource in
      the full state but are not visible to the player must not leak
      any of those resource names/ids/dev values into /map or
      /map/render.
  V6  positive control: when a resource IS visible, its id still
      renders (the fix does not blind the visible map).

Usage: test_f07_visibility.py <port>
"""
import sys

import p4common as P

RES_NAMES = [
    "cotton", "wool", "timber", "coal", "iron", "horses", "oil", "food",
    "fabric", "lumber", "paper", "steel", "fuel", "clothing", "furniture",
    "hardware", "arms", "grain", "fruit", "fish", "livestock", "gems",
    "gold",
]
ID2NAME = {i: n for i, n in enumerate(RES_NAMES)}
NAME2ID = {n: i for i, n in enumerate(RES_NAMES)}


def is_vis(t, human):
    """resource_visible_to_majors serializes as an array indexed by
    major nation (0..6)."""
    vis = t["development"].get("resource_visible_to_majors")
    if isinstance(vis, list):
        return bool(vis[human]) if human < len(vis) else False
    if isinstance(vis, dict):
        return bool(vis.get(human))
    return False


def check(label, cond, info=""):
    if not cond:
        raise SystemExit("FAIL %s: %s" % (label, info))
    print("  ok  %s" % label)


def main():
    port = sys.argv[1]
    g = P.Game(port)
    try:
        g.place_capital()
        for _ in range(3):
            g.advance_one_turn()

        st = P.call(port, "/v1/games/local/state", token=g.token)
        human = g.human_nation()
        tiles = st["map"]["tiles"]

        # reference: per tile, resource present + visible to the human
        hidden = 0
        visible = 0
        for i, t in enumerate(tiles):
            vis = is_vis(t, human)
            has = any(r is not None for r in t.get("edge_resources", []))
            if has and not vis:
                hidden += 1
            if has and vis:
                visible += 1
        print("  fixture: %d hidden-resource tiles, %d visible"
              % (hidden, visible))

        # ---- V1: /map/render -----------------------------------------
        mv = P.call(port, "/v1/games/local/map/render", token=g.token)
        rows = mv.get("tiles") or []
        assert rows, "no rows in /map/render: %r" % list(mv.keys())
        bad = []
        for i, t in enumerate(tiles):
            row = rows[i]
            vis = is_vis(t, human)
            has = any(r is not None for r in t.get("edge_resources", []))
            if has and not vis:
                if any(v is not None
                       for v in (row[12], row[13], row[14], row[15])):
                    bad.append((i, row[12:16]))
        check("V1 /map/render: hidden deposits carry no dev/resource "
              "values",
              not bad, "leaking rows: %r" % bad[:4])

        # ---- V2: /map --------------------------------------------------
        m = P.call(port, "/v1/games/local/map", token=g.token)
        mrows = m.get("tiles") or []
        assert mrows, "no rows in /map"
        bad_dev = []
        foreign_units = []
        for i, t in enumerate(tiles):
            row = mrows[i]
            vis = is_vis(t, human)
            has = any(r is not None for r in t.get("edge_resources", []))
            if has and not vis:
                d = row.get("dev") or {}
                if d.get("surface") is not None or d.get("extractive") is not None:
                    bad_dev.append((i, d))
            for u in row.get("units") or []:
                if u.get("owner") != human:
                    foreign_units.append((i, u))
        check("V2 /map: dev null on invisible tiles", not bad_dev,
              "leaking: %r" % bad_dev[:4])
        check("V2 /map: no foreign civilian units", not foreign_units,
              "leaking: %r" % foreign_units[:4])

        # ---- V3: /roster -----------------------------------------------
        r = P.call(port, "/v1/games/local/roster", token=g.token)
        bad_roster = []
        for fam in ("civilian", "military", "ships"):
            for kind, by_owner in (r.get(fam) or {}).items():
                for owner in by_owner:
                    if int(owner) != human:
                        bad_roster.append((fam, kind, owner))
        for owner in (r.get("ship_fleet") or {}):
            if int(owner) != human:
                bad_roster.append(("ship_fleet", "", owner))
        check("V3 /roster: player's nation only", not bad_roster,
              "leaking: %r" % bad_roster[:4])

        # ---- V4: /diplomacy --------------------------------------------
        d = P.call(port, "/v1/games/local/diplomacy", token=g.token)
        bad_dip = []
        own_row = None
        for row in d.get("nations") or []:
            if row.get("us"):
                own_row = row
                continue
            if "treasury" in row or "population" in row:
                bad_dip.append((row.get("nation"),
                                "treasury" in row, "population" in row))
        check("V4 /diplomacy: no foreign treasury/population",
              not bad_dip, "leaking: %r" % bad_dip[:4])
        check("V4 /diplomacy: own row keeps its treasury",
              own_row is not None and "treasury" in own_row)

        # ---- V5: inference check over the per-tile payload fields -----
        # for every tile that HAS an edge resource in the full state but
        # is not visible to the player: /map lists no resource names for
        # it, and /map/render carries neither of its ids.
        name_leaks = []
        id_leaks = []
        for i, t in enumerate(tiles):
            vis = is_vis(t, human)
            if vis:
                continue
            for res in t.get("edge_resources", []):
                if res is None:
                    continue
                if res in (mrows[i].get("resources") or []):
                    name_leaks.append((i, res))
                if rows[i][14] == NAME2ID.get(res) or rows[i][15] == NAME2ID.get(res):
                    id_leaks.append((i, res, rows[i][14:16]))
        check("V5 no hidden resource name in /map",
              not name_leaks, "leaking: %r" % name_leaks[:4])
        check("V5 no hidden resource id in /map/render",
              not id_leaks, "leaking: %r" % id_leaks[:4])

        # ---- V6: visible resources still render ------------------------
        if visible:
            got = 0
            for i, t in enumerate(tiles):
                vis = (t["development"]["resource_visible_to_majors"]
                       .get(human) if human < 7 else False)
                if not vis:
                    continue
                res = t.get("edge_resources", [])
                if res[0] is not None and rows[i][14] == NAME2ID.get(res[0]):
                    got += 1
            check("V6 visible resources still carry their ids",
                  got > 0, "no visible resource rendered")
        else:
            print("  skip V6 (no visible resource in this fixture yet)")

        print("F07 VISIBILITY PASS (port %s)" % port)
    finally:
        g.kill()


if __name__ == "__main__":
    main()
