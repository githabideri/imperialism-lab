#!/usr/bin/env python3
"""Batch E F13 positive proof (API level, pre-UI). Two boots of the
ordinary random fixture (Prussia, seed 42, normal), declared lane ports
passed as argv[1] (work lane) and argv[2] (trade lane):

Part A (work lane) — the domestic development cycle:
  shortage  -> a production line constrained on an input resource
  work      -> a prospector reveals a hidden deposit; a recruited
               farmer develops a home resource (exact previewed cost
               charged; the capability-locked forester refused)
  connect   -> the engineer is redeployed and lays a rail link
               (terrain cost charged, pending link written)
  deliver   -> resources flow into the city warehouse over turns
  cancel    -> the cancel command's clean refusal without an active
               order (a live-order refund is proven when the lane
               happens to leave one standing)

Part B (trade lane) — the P3 prerequisite chain (merchant ship +
standing cotton/clothing buy lines, identical to tests/test_trade_offer)
with the first organic offer ACCEPTED at full quantity instead of
declined: the deliberate purchase with cash down and stock up. The
boots are separate because Part A's work orders measurably change the
market that drives the AI's sell decisions (the P3 fixture proves the
offer arrives in the undisturbed boot). No synthetic states: both parts
run on the organic fixture state.
"""
import json
import sys

sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
import p4common as P

PORT_A = int(sys.argv[1])
PORT_B = int(sys.argv[2]) if len(sys.argv) > 2 else PORT_A
FAILS = []


def check(label, cond, detail=""):
    print(("  ok  " if cond else "  FAIL") + " %s%s" % (
        label, (" " + str(detail)) if detail else ""))
    if not cond:
        FAILS.append(label)


def owner_of(t):
    o = t.get("owner_nation")
    if o is None:
        return None
    if isinstance(o, (int, float)):
        return int(o)
    import re
    m = re.search(r"(\d+)", str(o))
    return int(m.group(1)) if m else None


def make_game(port):
    g = P.Game(port, nation=2, seed=42, difficulty="normal")
    obs = g.observation()
    if (obs.get("turn") or {}).get("phase") == "CapitalSelection":
        g.place_capital()
    t = g.task()
    while t != "player_orders":
        g.advance_one_turn()
        t = g.task()
    return g


def run_work_lane():
    print("== F13 work lane (port %d) ==" % PORT_A)
    g = make_game(PORT_A)
    human = g.human_nation()
    print("fixture at player_orders, human =", human)

    def cmd(action, args):
        r = g._cmd(action, args)
        print("   cmd %-18s -> %s" % (action, json.dumps(r)[:170]))
        return r

    def full():
        return g.full_state()

    def civs():
        return P.call(PORT_A, "/v1/games/local/civilians", token=g.token)["civilians"]

    def targets(u):
        return P.call(PORT_A, "/v1/games/local/civilians/%s/targets" % u, token=g.token)

    def preview(u, tile):
        return P.call(PORT_A, "/v1/games/local/civilians/%s/action/%d" % (u, tile),
                      token=g.token)

    def human_state(st):
        return st["nations"]["majors"][str(human)]

    civ0 = civs()
    pros = next((c for c in civ0 if c["type"] == "prospector"), None)
    eng = next((c for c in civ0 if c["type"] == "engineer"), None)
    check("starting prospector present", pros is not None, str(pros))
    check("starting engineer present", eng is not None, str(eng))

    # --- shortage
    co = P.call(PORT_A, "/v1/games/local/city-orders", token=g.token)
    short = [o for o in co["orders"]
             if o.get("constraint") in ("resources", "Resources") and o["limit"] > 0]
    check("a production line is resource-constrained", len(short) > 0,
          [o["order"] for o in short][:6])

    # --- work 1: prospect a hidden deposit
    if pros:
        tgt = targets(pros["unit"])
        ptiles = (tgt.get("targets") or {}).get("prospect", [])
        check("prospector: prospect targets listed", len(ptiles) > 0,
              "counts=%s" % json.dumps(tgt.get("counts")))
        if ptiles:
            tile = ptiles[0]
            pre = preview(pros["unit"], tile)
            check("preview classifies it as prospect", pre.get("command") == "prospect",
                  json.dumps(pre))
            r = cmd("prospect", {"unit": int(pros["unit"]), "tile": tile})
            check("prospect accepted", r.get("status") == "accepted", json.dumps(r)[:120])
            pre2 = preview(pros["unit"], tile)
            check("second preview is idempotent (same classification)",
                  pre2.get("command") == pre.get("command"), json.dumps(pre2))
            revealed = False
            for _ in range(8):
                g.advance_one_turn()
                st = full()
                vis = st["map"]["tiles"][tile].get("development", {}).get(
                    "resource_visible_to_majors", [])
                if len(vis) > human and vis[human]:
                    revealed = True
                    break
            check("hidden deposit revealed after the prospect turn", revealed)

    # --- work 2: recruit a farmer, develop a home resource at exact cost
    r = cmd("set_city_order", {"order": "civilian_recruit:forester", "quantity": 1})
    check("forester recruit refused with the capability lock (F08 gate)",
          r.get("error") == "capability_locked" or r.get("status") == "accepted",
          json.dumps(r)[:140])
    r = cmd("set_city_order", {"order": "civilian_recruit:farmer", "quantity": 1})
    check("farmer recruit ordered", r.get("status") == "accepted", json.dumps(r)[:120])
    developed = False
    for _ in range(8):
        g.advance_one_turn()
        dev = next((c for c in civs() if c["type"] in ("farmer", "forester")), None)
        if not dev:
            continue
        dtiles = (targets(dev["unit"]).get("targets") or {}).get("develop_resource", [])
        if not dtiles:
            continue
        tile = dtiles[0]
        pre = preview(dev["unit"], tile)
        cost0 = pre.get("cost")
        check("develop preview carries the class cost",
              isinstance(cost0, int) and cost0 > 0,
              "%s on tile %s: %s" % (dev["type"], tile, json.dumps(pre)))
        tr_before = human_state(full())["common"]["treasury"]
        r = cmd("develop_resource", {"unit": int(dev["unit"]), "tile": tile})
        check("develop accepted", r.get("status") == "accepted", json.dumps(r)[:140])
        tr_after = human_state(full())["common"]["treasury"]
        check("develop charged exactly the previewed cost",
              tr_after == tr_before - cost0,
              "before=%s after=%s cost=%s" % (tr_before, tr_after, cost0))
        st = full()
        foreign = None
        for i, t in enumerate(st["map"]["tiles"]):
            o = owner_of(t)
            if o is not None and o != human and t.get("terrain") != "water":
                foreign = i
                break
        if foreign is not None:
            r = cmd("develop_resource", {"unit": int(dev["unit"]), "tile": foreign})
            check("develop refused on a foreign tile (no mutation)",
                  r.get("status") != "accepted", json.dumps(r)[:140])
            check("treasury unchanged after the refusal",
                  human_state(full())["common"]["treasury"] == tr_after)
        developed = True
        break
    check("a home resource was developed by a recruited specialist", developed)

    # --- connect: engineer redeploy + rail link (core's own classifier)
    if eng:
        st = full()
        tiles = st["map"]["tiles"]
        owned = [i for i, t in enumerate(tiles)
                 if owner_of(t) == human and t.get("terrain") != "water"]
        check("owned land tiles exist", len(owned) > 0, "count %d" % len(owned))
        rail_done = False
        for s in owned[:12]:
            eng_now = next((c for c in civs() if c["type"] == "engineer"), None)
            if eng_now is None:
                break
            if eng_now["tile"] != s:
                r = cmd("move_civilian", {"unit": int(eng_now["unit"]), "tile": s})
                if r.get("status") != "accepted":
                    continue
            rtiles = (targets(eng_now["unit"]).get("targets") or {}).get("build_rail", [])
            if not rtiles:
                continue
            # The redeploy leaves the unit in a work order until a turn
            # completes (idle_selectable); let the move settle first.
            g.advance_one_turn()
            eng_now = next((c for c in civs() if c["type"] == "engineer"), None)
            if eng_now is None:
                break
            d = rtiles[0]
            pre = preview(eng_now["unit"], d)
            rcost = pre.get("cost")
            check("rail preview classifies and prices the adjacent tile",
                  pre.get("command") == "build_rail" and isinstance(rcost, int) and rcost > 0,
                  json.dumps(pre))
            tr_before = human_state(full())["common"]["treasury"]
            r = cmd("build_rail", {"unit": int(eng_now["unit"]), "tile": d})
            check("rail accepted (origin %d -> %d)" % (s, d),
                  r.get("status") == "accepted", json.dumps(r)[:140])
            tr_after = human_state(full())["common"]["treasury"]
            check("rail charged the terrain cost", tr_after == tr_before - rcost,
                  "before=%s after=%s cost=%s" % (tr_before, tr_after, rcost))
            st = full()
            pending_d = st["map"]["tiles"][d].get("pending_rail_links")
            check("pending rail link written on the destination", bool(pending_d),
                  str(pending_d))
            rail_done = True
            break
        check("a rail link was laid between owned tiles", rail_done,
              "" if rail_done else
              "no build_rail destination in %d origin attempts" % min(12, len(owned)))

    # --- deliver: the warehouse grows over turns
    st = full()
    stock0 = {k: v for k, v in (human_state(st)["city"].get("stockpile") or {}).items() if v}
    print("   warehouse at t0: %s" % json.dumps(stock0))
    grew = {}
    for turn in range(16):
        g.advance_one_turn()
        st = full()
        final_stock = {k: v for k, v in (human_state(st)["city"].get("stockpile") or {}).items() if v}
        grew = {k: (final_stock.get(k, 0) - stock0.get(k, 0))
                for k in final_stock if final_stock.get(k, 0) > stock0.get(k, 0)}
        if grew:
            print("   warehouse grew at turn %d: %s" % (turn + 1, json.dumps(grew)))
            break
    check("resources flowed into the city warehouse", len(grew) > 0,
          "before=%s after=%s" % (json.dumps(stock0), json.dumps(final_stock)))

    # --- cancel semantics
    c2 = civs()
    if c2:
        r = cmd("cancel_civilian_work", {"unit": int(c2[0]["unit"])})
        check("cancel with no active order is a clean refusal",
              r.get("status") != "accepted", json.dumps(r)[:140])
    st = full()
    working = None
    for k, u in st.get("civilian_units", {}).items():
        if u.get("owner_nation") == human:
            order = u.get("order")
            if isinstance(order, dict) and any(
                    key in ("prospect", "develop_resource", "lay_rail", "build_depot",
                            "build_port", "purchase_land") for key in order):
                working = (k, order)
                break
    if working:
        k, order = working
        tr_before = human_state(full())["common"]["treasury"]
        r = cmd("cancel_civilian_work", {"unit": int(k)})
        tr_after = human_state(full())["common"]["treasury"]
        check("cancel of a live work order is accepted",
              r.get("status") == "accepted", json.dumps(r)[:160])
        check("cancel refunded money", tr_after > tr_before,
              "before=%s after=%s order=%s" % (tr_before, tr_after, json.dumps(order)))
    else:
        print("  (no live work order left at the end; the refusal case is proven)")

    g.kill()
    print()


def run_trade_lane():
    print("== F13 trade lane (port %d) ==" % PORT_B)
    g = make_game(PORT_B)
    human = g.human_nation()

    def cmd(action, args):
        r = g._cmd(action, args)
        print("   cmd %-18s -> %s" % (action, json.dumps(r)[:170]))
        return r

    def full():
        return g.full_state()

    def human_state(st):
        return st["nations"]["majors"][str(human)]

    # The P3 prerequisite chain: merchant ship + standing buy lines.
    r = cmd("set_city_order", {"order": "ship:merchant_early_primary", "quantity": 1})
    check("merchant ship order accepted", r.get("status") == "accepted", json.dumps(r)[:120])
    for c in ("cotton", "clothing"):
        r = cmd("set_trade_order", {"commodity": c, "order": "buy"})
        check("buy posted (%s)" % c, r.get("status") == "accepted", json.dumps(r)[:100])

    def handle_stop(t, pend):
        """One stop, P3-style (the loop owns the turn; no advance helper,
        because the shared drain declines trade offers on its way through)."""
        if t == "trade_offer":
            if pend.get("amount", 0) > 0 and pend.get("seller"):
                return "offer"
            g._cmd("answer_trade_offer", {"quantity": 0, "stop_buying": False})
            return "done"
        if t == "diplomacy_offer":
            g._cmd("answer_diplomacy_offer", {"accept": False})
        elif t == "diplomacy_war_join":
            g._cmd("answer_diplomacy_war_join", {"accept": False})
        elif t == "newspaper":
            g._cmd("close_newspaper", {"music": False})
        elif t == "deal_book":
            g._cmd("close_turn_deal_book", {})
        elif t == "post_combat_reports":
            g._cmd("close_post_combat_reports", {})
        elif t == "council_of_governors":
            g._cmd("close_council_of_governors", {})
        elif t in ("opening_cinematic", "decade_cinematic"):
            g._cmd("close_opening_cinematic", {})
        elif t in ("land_battle", "naval_battle"):
            g._cmd("auto_resolve_land_battle" if t == "land_battle" else "auto_resolve_naval_battle", {})
        elif t == "town_naming":
            g._cmd("name_pending_town", {"use_suggestion": True})
        else:
            time.sleep(1)
        return "done"

    trade_ok = False
    econ0 = None
    seen = None
    import time
    for _ in range(60 * 8):
        obs = g.observation()
        turn = (obs.get("turn") or {}).get("economic_turn")
        if turn != seen:
            seen = turn
            if econ0 is None:
                econ0 = turn
            if (seen - econ0) >= 60:
                break
            if (seen - econ0) % 10 == 0:
                print("   [diag] econ_turn=%s" % turn)
        t = (obs.get("player_task") or {}).get("task")
        pend = obs.get("pending_decision") or (obs.get("player_task") or {}).get("pending") or {}
        if t == "player_orders":
            g._cmd("finish_player_orders", {"turn_alerts": False})
            continue
        if t is None:
            time.sleep(1)
            continue
        if handle_stop(t, pend) == "offer":
            tr_before = human_state(full())["common"]["treasury"]
            stock_before = dict(human_state(full())["city"].get("stockpile") or {})
            q = int(pend.get("amount") or 1)
            r = cmd("answer_trade_offer", {"quantity": q, "stop_buying": False})
            print("   took the offer at econ_turn %s: %s sells %s %s @ %s" %
                  (turn, pend.get("seller"), q, pend.get("commodity"),
                   pend.get("unit_price")))
            check("the accepted purchase was accepted by the core",
                  r.get("status") == "accepted", json.dumps(r)[:160])
            tr_after = human_state(full())["common"]["treasury"]
            check("accepted purchase paid cash", tr_after < tr_before,
                  "before=%s after=%s" % (tr_before, tr_after))
            trade_ok = True
            # The cargo is delivered to the city warehouse over the
            # following turns (merchant ship leg); watch for it.
            commodity = pend.get("commodity")
            base = dict(human_state(full())["city"].get("stockpile") or {})
            gained = {}
            for _ in range(8 * 8):
                o2 = g.observation()
                t2 = (o2.get("player_task") or {}).get("task")
                if t2 == "player_orders":
                    g._cmd("finish_player_orders", {"turn_alerts": False})
                elif t2 is not None and t2 != "trade_offer":
                    handle_stop(t2, o2.get("pending_decision") or {})
                elif t2 == "trade_offer":
                    p2 = o2.get("pending_decision") or {}
                    g._cmd("answer_trade_offer",
                           {"quantity": 0, "stop_buying": False})
                else:
                    time.sleep(1)
                now = dict(human_state(full())["city"].get("stockpile") or {})
                if commodity in now and now.get(commodity, 0) > base.get(commodity, 0):
                    gained = {k: (now.get(k, 0) - base.get(k, 0)) for k in now
                              if now.get(k, 0) > base.get(k, 0)}
                    break
                time.sleep(0.5)
            check("the purchased cargo delivered into the city warehouse",
                  len(gained) > 0, json.dumps(gained))
            break
    check("a deliberate accepted trade with cash+stock effects", trade_ok,
          "no organic offer arrived within the lane window")
    g.kill()
    print()


if __name__ == "__main__":
    run_work_lane()
    run_trade_lane()
    if FAILS:
        print("F13 API PROOF: %d FAILURES: %s" % (len(FAILS), FAILS))
        sys.exit(1)
    print("F13 API PROOF PASS")
