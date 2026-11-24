#!/usr/bin/env python3
"""simple_econ — a deterministic, rules-based economic agent.

Policy (deliberately simple, so results are attributable):
  * names any pending town (suggested name),
  * accepts no diplomacy / declines trade offers (keeps the baseline neutral),
  * in the CityAndTransport phase, sets its home city's food_processing,
    transport_capacity and population_growth orders to their current retail
    limits (max out the growth levers the v0 gateway exposes),
  * otherwise walks the turn machine (advance) to the next stop,
  * auto-resolves any battle it meets (retail Auto, faithful).

Usage: simple_econ.py TURNS   (env: IMPERIALISM_LAB_BASE, IMPERIALISM_LAB_TOKEN)

Output: one line per decision + a final summary (evidence for paired
comparison runs: same scenario+seed, candidate policy vs. baseline).
"""
import json, os, sys, uuid, urllib.request

BASE = os.environ.get("IMPERIALISM_LAB_BASE", "http://127.0.0.1:8587")
TOKEN = os.environ.get("IMPERIALISM_LAB_TOKEN", "")


def call(path, body=None):
    req = urllib.request.Request(BASE + path, method="POST" if body else "GET")
    req.add_header("content-type", "application/json")
    if TOKEN:
        req.add_header("authorization", "Bearer " + TOKEN)
    data = json.dumps(body).encode() if body is not None else None
    try:
        with urllib.request.urlopen(req, data) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        # 409 is a normal protocol answer (gate/reject), not a crash: return
        # it so the caller can inspect and choose the next move.
        body = e.read().decode()
        if e.code in (409, 422):  # protocol answers, not crashes
            try:
                return json.loads(body)
            except ValueError:
                return {"status": "rejected", "error": body}
        print(f"HTTP {e.code} from {path}: {body}", file=sys.stderr)
        raise


def cmd(action, args):
    return call("/v1/games/local/commands",
                {"action": action, "args": args, "request_id": str(uuid.uuid4())})


def observe():
    return call("/v1/games/local/observation")


def main():
    turns = int(sys.argv[1]) if len(sys.argv) > 1 else 5
    town_counter = 0
    for turn in range(turns):
        guard = 0
        while guard < 80:
            guard += 1
            obs = observe()
            phase = obs["turn"]["phase"]
            if phase == "PlayerOrders":
                break
            pd = obs.get("pending_decision")
            acts = {a["action"]: a for a in obs.get("legal_actions", [])}
            # 1) a pending town naming shadows everything.
            if isinstance(pd, dict) and pd.get("kind") == "town_naming":
                town_counter += 1
                r = cmd("name_pending_town", {"use_suggestion": True})
                print(f"[t{turn}] {phase} name_pending_town(suggested) -> {r['body']}")
                continue
            # 2) battles: the faithful headless auto-resolvers.
            for b in ("auto_resolve_land_battle", "auto_resolve_naval_battle"):
                if b in acts:
                    r = cmd(b, {})
                    print(f"[t{turn}] {phase} {b} -> stop_after={r['body'].get('stop_after')}")
                    break
            else:
                # 3) the economic decision: max the growth levers.
                if phase == "CityAndTransport" and "set_city_order" in acts:
                    limits = {o["order"]: o["maximum"] for o in obs.get("city_orders", [])}
                    for name in ("food_processing", "transport_capacity", "population_growth"):
                        q = min(limits.get(name, 0), 1000)
                        r = cmd("set_city_order", {"order": name, "quantity": q})
                        print(f"[t{turn}] {phase} set_city_order {name}={q} -> {r['body'].get('result')}")
                    continue
                # 4) everything else: the neutral walk.
                rejected_here = 0
                for preferred in ("confirm_capital_site", "skip_capital_selection",
                                  "answer_diplomacy_offer", "answer_diplomacy_war_join",
                                  "finish_player_orders", "close_newspaper",
                                  "acknowledge_technology_report", "close_turn_deal_book",
                                  "answer_trade_offer", "advance"):
                    if preferred not in acts:
                        continue
                    args = {}
                    if preferred == "confirm_capital_site":
                        # Retail city sites: plains, farmland, forest, desert.
                        me = obs["turn"]["active_nation"]
                        buildable = {"plains", "farmland", "forest", "desert"}
                        tiles = call("/v1/games/local/map")["tiles"]
                        owned = [t["i"] for t in tiles
                                 if t["owner"] == me and t.get("terrain") in buildable]
                        if owned:
                            args = {"tile": owned[0]}
                    elif preferred == "close_newspaper":
                        args = {"music": False}
                    elif preferred == "answer_trade_offer":
                        args = {"quantity": 0, "stop_buying": True}
                    elif preferred == "answer_diplomacy_offer":
                        args = {"accept": True}
                    elif preferred == "answer_diplomacy_war_join":
                        args = {"accept": False}
                    r = cmd(preferred, args)
                    if r.get("status") == "accepted":
                        stop = (r.get("body") or {}).get("stop_after")
                        print(f"[t{turn}] {phase} {preferred} -> stop_after={stop}")
                        break
                    if preferred == "confirm_capital_site" and r.get("error") == "validation":
                        # This tile was rejected by the core validator: try
                        # the next buildable candidate before falling back.
                        me = obs["turn"]["active_nation"]
                        buildable = {"plains", "farmland", "forest", "desert"}
                        tiles = call("/v1/games/local/map")["tiles"]
                        owned = [t["i"] for t in tiles
                                 if t["owner"] == me and t.get("terrain") in buildable]
                        used = args.get("tile")
                        if used in owned:
                            owned.remove(used)
                        if owned:
                            r = cmd(preferred, {"tile": owned[0]})
                            if r.get("status") == "accepted":
                                stop = (r.get("body") or {}).get("stop_after")
                                print(f"[t{turn}] {phase} {preferred} (2nd tile) -> stop_after={stop}")
                                break
                        # fall through to the rejection bookkeeping below
                    # A rejection is a protocol answer. A sessionless trade
                    # offer cannot be answered: fall through to advance.
                    rejected_here += 1
                    print(f"[t{turn}] {phase} {preferred} REJECTED: {r}")
                    if rejected_here >= 2:
                        print(f"[t{turn}] parked in phase {phase} after rejections")
                        return
        else:
            print(f"[t{turn}] stuck (80 actions in one turn); giving up")
            return
        # The economic decision: the player sets home-city orders from the
        # map before finishing the turn.
        obs = observe()
        if obs["turn"]["phase"] == "PlayerOrders":
            limits = {o_["order"]: o_["maximum"] for o_ in obs.get("city_orders", [])}
            for name in ("food_processing", "transport_capacity", "population_growth"):
                q = min(limits.get(name, 0), 1000)
                r = cmd("set_city_order", {"order": name, "quantity": q})
                if r.get("status") == "accepted":
                    print(f"[t{turn}] set_city_order {name}={q} -> {(r.get('body') or {}).get('result')}")
                else:
                    print(f"[t{turn}] set_city_order {name}={q} REJECTED: {r}")
        r = cmd("finish_player_orders", {"turn_alerts": False})
        if r.get("status") != "accepted":
            print(f"[t{turn}] finish_player_orders REJECTED: {r}")
            return
        o2 = observe()
        print(f"[t{turn}] finished -> economic_turn={o2['turn']['economic_turn']} "
              f"year={o2['turn']['diplomacy_year_term_raw']} rev={o2['revision']}")
    # Final summary: the measurable outcome of the policy.
    obs = observe()
    summary = {
        "economic_turn": obs["turn"]["economic_turn"],
        "year": obs["turn"]["diplomacy_year_term_raw"],
        "phase": obs["turn"]["phase"],
        "revision": obs["revision"],
        "city_orders": obs.get("city_orders"),
    }
    print(json.dumps({"summary": summary}, indent=2))


if __name__ == "__main__":
    main()
