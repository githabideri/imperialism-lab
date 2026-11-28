#!/usr/bin/env python3
"""play_world.py — drive a loaded game a few years: place the capital
(if still pending), build the opening transport (a coastal port, then a
second inland depot so a railway link appears), and settle into normal
turns. Prints a short line per turn. Used on both instances.

usage: play_world.py <base-url> <token> [--max-turns N] [--label NAME]
       [--skip-build]   (skip the transport build; just play turns)
"""
import json
import sys
import urllib.request

BASE = sys.argv[1]
TOKEN = sys.argv[2]
args = sys.argv[3:]
MAX_TURNS = 24
LABEL = "world"
SKIP_BUILD = False
i = 0
while i < len(args):
    if args[i] == "--max-turns":
        MAX_TURNS = int(args[i + 1]); i += 2
    elif args[i] == "--label":
        LABEL = args[i + 1]; i += 2
    elif args[i] == "--skip-build":
        SKIP_BUILD = True; i += 1
    else:
        i += 1


def call(path, body=None):
    req = urllib.request.Request(
        BASE + path,
        data=(json.dumps(body).encode() if body is not None else None),
        headers={"Authorization": "Bearer " + TOKEN,
                 "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=300) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        return {"__status": e.code, **json.loads(e.read() or b"{}")}


def get(path):
    return call(path)


_seq = [0]
def post(action, **kw):
    _seq[0] += 1
    return call("/v1/games/local/commands",
                {"action": action, "args": kw,
                 "request_id": "play-%s-%d-%d" % (LABEL, _seq[0], kw.get("unit", 0))})


def obs():
    return get("/v1/games/local/observation")


def phase():
    return (obs().get("turn") or {}).get("phase")


def year_turn():
    t = (obs().get("turn") or {})
    return (t.get("year"), t.get("economic_turn"), t.get("season"))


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
        print(f"  [{LABEL}] game ended at stop {stop}")
        return True
    if stop in STOP_DISPATCH:
        a, args = STOP_DISPATCH[stop]
        r = post(a, **args)
        return r.get("status") == "accepted" or r.get("__status") in (200, 202)
    return False


def to_player_orders():
    for _ in range(8):
        o = obs()
        if (o.get("turn") or {}).get("phase") == "PlayerOrders":
            return o
        if close_pending_stop() is False:
            if post("advance").get("status") != "accepted":
                print(f"  [{LABEL}] stuck: phase {(o.get('turn') or {}).get('phase')} "
                      f"stop {o.get('last_stop')}")
                return None
    return obs()


def advance_one_turn():
    o = obs()
    if (o.get("turn") or {}).get("phase") == "PlayerOrders":
        post("finish_player_orders", turn_alerts=False)
    for _ in range(8):
        o = obs()
        if (o.get("turn") or {}).get("phase") == "PlayerOrders":
            return o
        if close_pending_stop() is False:
            if post("advance").get("status") != "accepted":
                print(f"  [{LABEL}] stuck: phase {(o.get('turn') or {}).get('phase')} "
                      f"stop {o.get('last_stop')}")
                return None
    return obs()


def engineers():
    j = get("/v1/games/local/engineers")
    return j.get("engineers") or []


def tiles():
    return get("/v1/games/local/map")["tiles"]


def hex_neighbors(i, width=108, height=60):
    row, col = divmod(i, width)
    even = (row % 2 == 0)
    deltas = [(0, 1), (0, -1), (-1, 0 if even else 1),
              (-1, -1 if even else 0), (1, 0 if even else 1),
              (1, -1 if even else 0)]
    out = []
    for dr, dc in deltas:
        r, c = row + dr, col + dc
        if 0 <= r < height and 0 <= c < width:
            out.append(r * width + c)
    return out


def find_eng(unit):
    for e in engineers():
        if int(e["unit"]) == int(unit):
            return e
    return None


def loc_tile(v):
    if isinstance(v, dict):
        for k in ("OnMap", "onMap"):
            if k in v and v[k] is not None:
                return int(v[k])
    elif v is not None:
        try:
            return int(v)
        except (TypeError, ValueError):
            return None
    return None


def human_nation():
    return (obs().get("turn") or {}).get("human_nation")


def choose_capital_candidates(tiles, human):
    def score(t):
        if t.get("owner") != human or t.get("terrain") == "water":
            return 99
        s = 0
        if t.get("river"):
            s += 10
        if t.get("coast"):
            s += 3
        if t.get("terrain") in ("farmland", "plains"):
            s += 5
        if t.get("resources"):
            s += 2
        return -s
    cands = [t["i"] for t in tiles
             if t.get("owner") == human and t.get("terrain") != "water"]
    cands.sort(key=lambda i: (score(next(t for t in tiles if t["i"] == i)), i))
    return cands


def choose_capital(tiles, human):
    # prefer owned land with river, then farmland/plains, then any land
    def score(t):
        if t.get("owner") != human or t.get("terrain") == "water":
            return 99
        s = 0
        if t.get("river"):
            s += 10
        if t.get("coast"):
            s += 3
        if t.get("terrain") in ("farmland", "plains"):
            s += 5
        if t.get("base") or t.get("railway"):
            s += 4
        if t.get("resources"):
            s += 2
        return -s
    cands = [t for t in tiles if t.get("owner") == human
             and t.get("terrain") != "water"]
    if not cands:
        return None
    cands.sort(key=lambda t: (score(t), t["i"]))
    return cands[0]["i"]


def build_coastal_port(eng, human, cap, tiles):
    """The E2E-proven loop: find a coastal base-transport site that
    offers the port option after a move + full turn."""
    by_i = {t["i"]: t for t in tiles}
    cands = [t for t in tiles
             if t.get("owner") == human and t.get("coast")
             and t.get("base") and t["i"] != cap]
    cands.sort(key=lambda t: t["i"])
    for cand in cands:
        if not cands:
            break
        a = call(f"/v1/games/local/civilians/{eng['unit']}/action/{cand['i']}")
        if not a.get("is_move"):
            continue
        r = post("move_civilian", unit=int(eng["unit"]), tile=cand["i"])
        if r.get("status") != "accepted":
            continue
        advance_one_turn()
        eng = find_eng(eng["unit"])
        if not eng:
            return None
        if any(x.get("choice") == "port" for x in (eng.get("options") or [])):
            r = post("engineer_construct", unit=int(eng["unit"]), choice="port")
            if r.get("status") == "accepted":
                print(f"  [{LABEL}] port built at tile {cand['i']}")
                return cand["i"]
    return None


def build_second_depot(eng, human, cap, tiles):
    """A depot (retail BuildDepot) on an inland base-transport tile away
    from the capital: the transport network draws the railway link."""
    by_i = {t["i"]: t for t in tiles}
    cands = [t for t in tiles
             if t.get("owner") == human and t.get("base")
             and not t.get("coast") and t["i"] != cap]
    # distance-ish: pick the one farthest from the capital
    def dist(i):
        r1, c1 = divmod(cap, 108)
        r2, c2 = divmod(i, 108)
        return abs(r1 - r2) + abs(c1 - c2)
    cands.sort(key=lambda t: -dist(t["i"]))
    for cand in cands[:6]:
        a = call(f"/v1/games/local/civilians/{eng['unit']}/action/{cand['i']}")
        if not a.get("is_move"):
            # the engineer may already be on a usable tile
            if any(x.get("choice") == "fort" for x in (eng.get("options") or [])):
                r = post("engineer_construct", unit=int(eng["unit"]), choice="fort")
                if r.get("status") == "accepted":
                    print(f"  [{LABEL}] second depot (station) at tile {loc_tile(eng.get('location'))}")
                    return loc_tile(eng.get("location"))
            continue
        r = post("move_civilian", unit=int(eng["unit"]), tile=cand["i"])
        if r.get("status") != "accepted":
            continue
        advance_one_turn()
        eng = find_eng(eng["unit"])
        if not eng:
            break
        if any(x.get("choice") == "fort" for x in (eng.get("options") or [])):
            r = post("engineer_construct", unit=int(eng["unit"]), choice="fort")
            if r.get("status") == "accepted":
                print(f"  [{LABEL}] second depot (station) at tile {cand['i']}")
                return cand["i"]
    return None


def transport_count(tiles):
    links = 0
    for t in tiles:
        if t.get("railway"):
            links += 1
    return links


def main():
    o = obs()
    t = (o.get("turn") or {})
    print(f"[{LABEL}] boot state: {t.get('year')} {t.get('season')} turn "
          f"{t.get('economic_turn')} phase {t.get('phase')} human "
          f"human {(o.get('turn') or {}).get('human_nation')}")
    human = human_nation()
    tiles_ = tiles()

    if phase() == "CapitalSelection":
        cap = None
        cands = choose_capital_candidates(tiles_, human)
        for c in cands:
            r = post("confirm_capital_site", tile=c)
            if r.get("status") == "accepted":
                cap = c
                break
        assert cap is not None, f"capital rejected for {len(cands)} candidates"
        print(f"[{LABEL}] capital placed at tile {cap}")
        to_player_orders()
        # turn 1 completes the opening infrastructure (lab patch 0002)
        advance_one_turn()
    else:
        cap = None
        for tt in tiles_:
            if tt.get("owner") == human and tt.get("town"):
                cap = tt["i"]
                break

    built_port = False
    built_depot = False
    recruit_cooldown = 0
    if not SKIP_BUILD:
        for _ in range(MAX_TURNS):
            year, eturn, season = year_turn()
            eng = next(iter(engineers()), None)
            if eng is None and recruit_cooldown <= 0:
                r = post("set_city_order", order="civilian_recruit:engineer", quantity=1)
                if r.get("status") == "accepted":
                    print(f"  [{LABEL}] {year} {season} turn {eturn} — engineer recruited")
                recruit_cooldown = 4
                advance_one_turn()
                continue
            recruit_cooldown -= 1
            if not built_port and eng:
                res = build_coastal_port(eng, human, cap, tiles())
                if res is not None:
                    built_port = True
                    continue
            if not built_depot and eng:
                res = build_second_depot(eng, human, cap, tiles())
                if res is not None:
                    built_depot = True
                    continue
            year, eturn, season = year_turn()
            tl = transport_count(tiles())
            print(f"  [{LABEL}] {year} {season} turn {eturn} "
                  f"(links {tl}, port {built_port}, depot {built_depot})")
            o2 = advance_one_turn()
            if o2 is None:
                break
            if built_port and built_depot:
                # settle a few turns so the world breathes
                pass
    year, eturn, season = year_turn()
    tl = transport_count(tiles())
    o = obs()
    n_units = len(o.get("military_units") or [])
    n_civ = len(o.get("civilian_units") or [])
    print(f"[{LABEL}] settled at {year} {season} turn {eturn}: railway "
          f"tiles {tl}, military units {n_units}, workers {n_civ}, "
          f"cash {(o.get('treasury') or {}).get('cash', '?')}")


if __name__ == "__main__":
    main()
