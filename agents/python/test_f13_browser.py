#!/usr/bin/env python3
"""F13 browser lane — the domestic development loop as a human
performs it in the browser, at desktop (1280x800) and phone (390x844)
widths, with screenshots.

  desktop:
    the starting prospector is sent to a hidden deposit through the
    people-panel work flow (choose worker -> choose tile -> accept the
    preview; the active order shows its remaining turns); the world is
    walked with the task box's original "End turn" button until the
    deposit is revealed; the farmer then develops that tile through the
    same flow (the exact cash cost is charged, the cancel refunds it);
    the economy panel's production-loop line is captured; a standing
    buy line (set once, from the test, so the market has a counterparty)
    brings a trade offer to the original task box, and the offer is
    accepted there (cash down, stock up — read back from the game).

  phone:
    the same work flow in the narrow layout, plus the loop line.

The oracle is the gateway's read models, not the UI's own echo: the
tile's revealed resource, the worker's order and refund, the treasury
and stock deltas are read back from the game after every click.

Usage: test_f13_browser.py <port> <screenshot_dir>
"""
import json
import os
import sys
import time
import atexit

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import batchdcdp as C
import p4common as P

PORT = int(sys.argv[1])
SHOTS = sys.argv[2]
# P3 lanes: the CDP debug port is configurable (IMP_CDP_PORT) so the
# runner can reserve a per-lane chromium port; the default is the lane's
# original slot.
CDP = int(os.environ.get("IMP_CDP_PORT", "9336"))
os.makedirs(SHOTS, exist_ok=True)

FAILS = []
_G = None


def _gc():
    try:
        _G.kill()
    except Exception:
        pass


def check(label, cond, detail=""):
    print(("  ok  " if cond else "  FAIL") + " %s%s" % (
        label, (" " + str(detail)) if detail else ""))
    if not cond:
        FAILS.append(label)


def shot(cdp, name):
    cdp.screenshot(os.path.join(SHOTS, name))
    print("  shot %s" % name)


def robust(cdp, js, url, tries=4):
    """CDP evaluate with stall recovery: a stalled main thread or a
    dropped page gets a fresh navigate before retrying (the game
    state is on the gateway, so a reload loses nothing)."""
    last = None
    for i in range(tries):
        try:
            return cdp.evaluate(js, timeout=25)
        except Exception as e:
            last = e
            print("  cdp stall (%s); reload attempt %d" % (type(e).__name__, i + 1))
            try:
                cdp.navigate(url, timeout=60)
                C.wait_for(cdp, "document.querySelector('#status').textContent.indexOf('ok')===0",
                           timeout=120, name="page ok (recovery)")
            except Exception:
                time.sleep(2)
    raise last


def walk_to_player_orders(g):
    for _ in range(300):
        if g.task() == "player_orders":
            return True
        o = g.observation()
        t = (o.get("player_task") or {}).get("task")
        if t == "trade_offer":
            p = o.get("pending_decision") or {}
            g._cmd("answer_trade_offer",
                   {"quantity": 0, "stop_buying": bool(p.get("stop_buying"))})
        elif t == "diplomacy_offer":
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
        elif t == "great_power_loss":
            g._cmd("acknowledge_great_power_loss", {})
        else:
            time.sleep(0.5)
    return g.task() == "player_orders"


def end_turn_via_ui(cdp, url, leave_trades=False):
    """The player's own button in the original task box. With
    leave_trades the walker stops at a trade offer instead of
    declining it: the page's task box is where that offer is accepted."""
    robust(cdp, "(function(){var b=Array.from(document.querySelectorAll('#taskbox button'))"
                ".find(x=>/end turn/i.test(x.textContent));if(b){b.click();return true;}return false;})()",
           url)
    if leave_trades:
        walk_leave_trades(_G)
    else:
        walk_to_player_orders(_G)


def walk_leave_trades(g):
    """Walk stops, but leave a trade offer pending (the page shows it)."""
    for _ in range(300):
        if g.task() == "player_orders":
            return True
        o = g.observation()
        t = (o.get("player_task") or {}).get("task")
        if t == "trade_offer":
            return False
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
        elif t == "great_power_loss":
            g._cmd("acknowledge_great_power_loss", {})
        else:
            time.sleep(0.5)
    return g.task() == "player_orders"


def civ(g):
    return P.call(PORT, "/v1/games/local/civilians", token=g.token).get("civilians", [])


def targets(g, unit):
    return P.call(PORT, "/v1/games/local/civilians/%s/targets" % unit, token=g.token)


def work_pick(cdp, url, worker):
    """Click 'choose where it works' on the worker's row. The people
    panel re-renders itself every refresh (its box is emptied and
    refilled), so the click is retried until it actually lands."""
    C.wait_for(cdp, "document.querySelectorAll('#peoplebox .work-row').length>0",
               timeout=30, name="work rows rendered")
    js = ("(function(){var bs=Array.from(document.querySelectorAll('#peoplebox .work-row'));"
          "var r=bs.find(r=>r.textContent.toLowerCase().indexOf('%s')>=0);"
          "if(!r)return false;var b=Array.from(r.querySelectorAll('button'))"
          ".find(x=>x.textContent.indexOf('choose')>=0);"
          "if(!b)return false;b.click();return true;})()" % worker)
    for _ in range(8):
        if robust(cdp, js, url) is True:
            return True
        time.sleep(3)
    return False


def work_opened(cdp, kind):
    return C.wait_for(cdp,
                      "Array.from(document.querySelectorAll('#peoplebox .work-targets button'))"
                      ".some(b=>/tile \\d+/.test(b.textContent))",
                      timeout=25, name="target list for " + kind)


def work_open(cdp, url, worker):
    """Pick the worker and wait for its target list. The headless
    chromium on this box intermittently stalls a single in-flight
    fetch (the people panel's targets request), leaving the list at
    'asking the game…'; a page reload resets its connection pool and
    the flow resumes. Bounded retries; a reload loses nothing (the
    world is on the gateway)."""
    for attempt in range(4):
        ok = work_pick(cdp, url, worker)
        if ok:
            try:
                return work_opened(cdp, worker)
            except Exception:
                print("   target list did not fill (fetch stall?); reload attempt %d"
                      % (attempt + 1))
        _reload(cdp, url)
    return work_pick(cdp, url, worker) and work_opened(cdp, worker)


def work_tile_click(cdp, url):
    for i in range(8):
        r = robust(cdp, "(function(){try{"
                        "var bs=Array.from(document.querySelectorAll('#peoplebox .work-targets button'));"
                        "var b=bs.find(function(x){return /tile \\d+/.test(x.textContent);});"
                        "if(!b)return 'no tile btn among ' + bs.length + ': ' + bs.map(function(x){return x.textContent;}).slice(0,3).join('|');"
                        "b.click();return true;}catch(e){return 'THROW: ' + e.name + ': ' + e.message;}})()", url)
        if r is True:
            return True
        print("   tile-click diag[%d]: %s" % (i, str(r)[:160]))
        time.sleep(3)
    return False


def work_confirm(cdp, url):
    C.wait_for(cdp, "Array.from(document.querySelectorAll('#peoplebox .work-targets button'))"
                   ".some(b=>b.textContent.indexOf('yes, order it')>=0)",
               timeout=30, name="preview")
    for _ in range(8):
        r = robust(cdp, "(function(){try{"
                       "var b=Array.from(document.querySelectorAll('#peoplebox .work-targets button'))"
                       ".find(function(x){return x.textContent.indexOf('yes, order it')>=0;});"
                       "if(!b)return 'no yes btn among ' + document.querySelectorAll('#peoplebox .work-targets button').length;"
                       "b.click();return true;}catch(e){return 'THROW: ' + e.name + ': ' + e.message;}})()", url)
        if r is True:
            return True
        print("   yes-click diag: %s" % str(r)[:160])
        # the preview was re-rendered away; open it again
        try:
            C.wait_for(cdp, "Array.from(document.querySelectorAll('#peoplebox .work-targets button'))"
                           ".some(b=>/tile \\d+/.test(b.textContent))",
                       timeout=20, name="tile list again")
            robust(cdp, "(function(){var b=Array.from(document.querySelectorAll('#peoplebox .work-targets button'))"
                        ".find(x=>/tile \\d+/.test(x.textContent));if(b)b.click();})()", url)
            C.wait_for(cdp, "Array.from(document.querySelectorAll('#peoplebox .work-targets button'))"
                           ".some(b=>b.textContent.indexOf('yes, order it')>=0)",
                       timeout=20, name="preview again")
        except Exception:
            time.sleep(2)
    return False


def _reload(cdp, url):
    try:
        cdp.navigate(url, timeout=60)
        C.wait_for(cdp, "document.querySelector('#status').textContent.indexOf('ok')===0",
                   timeout=120, name="page ok (retry)")
    except Exception:
        time.sleep(2)


def place_work_order(cdp, url, worker):
    """Pick the worker, open the targets, choose the first tile,
    confirm the preview. A panel re-render can eat any single step;
    a page reload restarts the sequence (bounded). True when the
    order was issued."""
    for attempt in range(5):
        work_pick(cdp, url, worker)
        try:
            work_opened(cdp, worker)
        except Exception:
            print("   targets did not fill (attempt %d); reloading" % (attempt + 1))
            _reload(cdp, url)
            continue
        if not work_tile_click(cdp, url):
            print("   tile click did not land (attempt %d); reloading" % (attempt + 1))
            _reload(cdp, url)
            continue
        if work_confirm(cdp, url):
            return True
        print("   confirm did not land (attempt %d); reloading" % (attempt + 1))
        _reload(cdp, url)
    return False


def work_cancel(cdp, url, worker):
    C.wait_for(cdp, "Array.from(document.querySelectorAll('#peoplebox .work-row'))"
                   ".some(r=>r.textContent.indexOf('cancel (refund')>=0)",
               timeout=40, name="active order listed")
    for _ in range(8):
        if robust(cdp, "(function(){var r=Array.from(document.querySelectorAll('#peoplebox .work-row'))"
                       ".find(x=>x.textContent.toLowerCase().indexOf('%s')>=0"
                       "&&x.textContent.indexOf('cancel (refund')>=0);"
                       "if(!r)return false;var b=Array.from(r.querySelectorAll('button'))"
                       ".find(x=>x.textContent.indexOf('cancel')>=0);if(!b)return false;b.click();return true;})()" % worker,
                  url) is True:
            return True
        time.sleep(3)
    return False



def ensure_player_orders(g):
    """Return the world to the player_orders stop (answer the
    trade offers the buy lines generate, close the papers). UI
    commands are refused with wrong_phase at any other stop
    (measured: the develop stage 2 died exactly there)."""
    for _ in range(300):
        if g.task() == "player_orders":
            return True
        o = g.observation()
        t = (o.get("player_task") or {}).get("task")
        if t == "trade_offer":
            g._cmd("answer_trade_offer", {"quantity": 0, "stop_buying": False})
        elif t == "newspaper":
            g._cmd("close_newspaper", {"music": False})
        elif t == "deal_book":
            g._cmd("close_turn_deal_book", {})
        elif t == "diplomacy_offer":
            g._cmd("answer_diplomacy_offer", {"accept": False})
        elif t == "diplomacy_war_join":
            g._cmd("answer_diplomacy_war_join", {"accept": False})
        elif t == "town_naming":
            g._cmd("name_pending_town", {"use_suggestion": True})
        elif t == "great_power_loss":
            g._cmd("acknowledge_great_power_loss", {})
        else:
            time.sleep(0.3)
    return False


def main():
    global _G
    g = P.Game(PORT, nation=0, seed=42, difficulty="normal")
    _G = g
    atexit.register(_gc)
    obs = g.observation()
    if (obs.get("turn") or {}).get("phase") == "CapitalSelection":
        g.place_capital()
    while g.task() != "player_orders":
        g.advance_one_turn()
    print("world at player_orders, human =", g.human_nation())

    # world prep: an idle farmer (the recruit takes a few turns to
    # arrive in service); the world's starting prospector and engineer
    # are already in service.
    # recruits are city orders in the original (the retail city-order
    # dialog): civilian_recruit:<kind>
    r = g._cmd("set_city_order", {"order": "civilian_recruit:farmer", "quantity": 1})
    check("farmer recruit accepted (world prep)", r.get("status") == "accepted",
          json.dumps(r)[:140])
    for _ in range(400):
        g.advance_one_turn()
        walk_to_player_orders(g)
        if any(c["type"] == "farmer" and c["order"] in (None, "idle") for c in civ(g)):
            break
    check("an idle farmer is in service (world prep)",
          any(c["type"] == "farmer" and c["order"] in (None, "idle") for c in civ(g)))

    url = "http://127.0.0.1:%d/?token=%s" % (PORT, g.token)

    # trade lane prerequisites (the P3 chain): a merchant ship and
    # standing buy lines, so the AI has a counterparty it can deliver
    # to. The trade itself is still performed in the browser.
    # the merchant ship needs city capacity; early on the core's limit
    # can be 0, so the lane keeps retrying during the reveal walk
    ship_done = False
    r = g._cmd("set_city_order", {"order": "ship:merchant_early_primary", "quantity": 1})
    if r.get("status") == "accepted":
        ship_done = True
    check("merchant ship ordered (world prep)", ship_done,
          json.dumps(r)[:160])
    for c in ("cotton", "clothing"):
        r = g._cmd("set_trade_order", {"commodity": c, "order": "buy"})
        check("buy line posted (%s, world prep)" % c, r.get("status") == "accepted",
              json.dumps(r)[:120])

    # ---------------------------------------------------------------- desktop
    proc, cdp = C.launch_chromium(CDP, 1280, 800)
    try:
        cdp.set_metrics(1280, 800, mobile=False)
        cdp.navigate(url)
        C.wait_for(cdp, "document.querySelector('#status').textContent.indexOf('ok')===0",
                   timeout=120, name="page ok")
        C.wait_for(cdp, "!document.body.classList.contains('mapnotice')",
                   timeout=60, name="map drawn")
        shot(cdp, "f13-desktop-01-loaded.png")

        # 1) the prospector: a hidden deposit through the work flow
        ok = work_open(cdp, url, "prospector")
        check("the prospector's targets opened (UI)", ok)
        shot(cdp, "f13-desktop-02-prospect-targets.png")
        ok = place_work_order(cdp, url, "prospector")
        check("the prospect order was confirmed from the preview (UI)", ok)
        C.wait_for(cdp, "document.querySelector('#status').textContent.indexOf('ok')===0",
                   timeout=30, name="prospect accepted")
        t = targets(g, [c for c in civ(g) if c["type"] == "prospector"][0]["unit"])
        print("   prospect active (oracle):",
              json.dumps([c for c in civ(g) if c["type"] == "prospector"]))
        shot(cdp, "f13-desktop-03-prospect-active.png")

        # 2) walk the world (the player's own End turn) until the
        #    deposit is revealed and the farmer has a develop target
        revealed = None
        for _ in range(12):
            if not ship_done:
                r = g._cmd("set_city_order", {"order": "ship:merchant_early_primary", "quantity": 1})
                if r.get("status") == "accepted":
                    ship_done = True
                    print("   merchant ship ordered (reveal walk)")
            end_turn_via_ui(cdp, url)
            farm = [c for c in civ(g) if c["type"] == "farmer"
                    and c["order"] in (None, "idle")]
            if farm:
                tt = targets(g, farm[0]["unit"])
                dev = (tt.get("targets") or {}).get("develop_resource") or []
                if dev:
                    revealed = dev[0]
                    break
        check("the deposit was revealed and offers a develop tile (oracle)",
              revealed is not None, "tile=%s" % revealed)
        if revealed is not None:
            ensure_player_orders(g)
            shot(cdp, "f13-desktop-04-revealed.png")

        # 3) the farmer develops it: the exact cost, the refund
        if revealed is not None:
            farm = [c for c in civ(g) if c["type"] == "farmer"
                    and c["order"] in (None, "idle")][0]
            pv = P.call(PORT, "/v1/games/local/civilians/%s/action/%s" % (farm["unit"], revealed),
                        token=g.token)
            tr0 = g.full_state()["nations"]["majors"][str(g.human_nation())]["common"]["treasury"]
            ok = work_open(cdp, url, "farmer")
            check("the farmer's develop targets opened (UI)", ok)
            shot(cdp, "f13-desktop-04b-develop-targets.png")
            ok2 = place_work_order(cdp, url, "farmer")
            check("the develop order was confirmed from the preview (UI)", ok2 is True)
            C.wait_for(cdp, "document.querySelector('#status').textContent.indexOf('ok')===0",
                       timeout=30, name="develop move accepted")
            print("   status after stage 1:", cdp.evaluate("document.querySelector('#status').textContent"))
            # The original's develop click is two-stage: the first
            # issue moves the developer onto the working position
            # (immediate); the second issue from that position sets
            # the actual work order (measured: issue 1 moved the
            # worker, no order; the API proof's single click set the
            # order because its worker was already in position).
            # The cost is charged when the order is set.
            farm1 = [c for c in civ(g) if c["type"] == "farmer"][0]
            print("   farmer after stage 1:", json.dumps(farm1))
            ensure_player_orders(g)
            ok3 = place_work_order(cdp, url, "farmer")
            check("the develop order was set by the second click (UI)", ok3 is True)
            C.wait_for(cdp, "document.querySelector('#status').textContent.indexOf('ok')===0",
                       timeout=30, name="develop order accepted")
            time.sleep(2)
            farm_now = [c for c in civ(g) if c["type"] == "farmer"][0]
            print("   civ oracle after stage 2:", json.dumps(farm_now))
            check("the develop order is active (oracle)",
                  farm_now["order"] not in (None, "idle"),
                  "order=%s" % farm_now["order"])
            tr1 = g.full_state()["nations"]["majors"][str(g.human_nation())]["common"]["treasury"]
            # The delta may include other work completing on the
            # turn (the merchant ship from world prep); the develop
            # cost must be part of it.
            check("the develop charged the core's own cost (oracle)",
                  tr0 - tr1 >= pv.get("cost", 1) and tr1 <= tr0,
                  "before=%s after=%s develop cost=%s delta=%s" % (tr0, tr1, pv.get("cost"), tr0 - tr1))
            shot(cdp, "f13-desktop-05-develop-active.png")
            ok = work_cancel(cdp, url, "farmer")
            check("the cancel was pressed (UI)", ok is True)
            C.wait_for(cdp, "document.querySelector('#status').textContent.indexOf('ok')===0",
                       timeout=30, name="cancel accepted")
            tr2 = g.full_state()["nations"]["majors"][str(g.human_nation())]["common"]["treasury"]
            # The refund is measured around the cancel itself: the
            # treasury gains back exactly the charged develop cost.
            check("the cancel refunded the exact cost (oracle)",
                  tr2 - tr1 == pv.get("cost", 0),
                  "before-cancel=%s after-cancel=%s refund=%s expected=%s" % (tr1, tr2, tr2 - tr1, pv.get("cost")))
            shot(cdp, "f13-desktop-06-develop-refunded.png")

        # 4) the production loop line in the economy panel
        C.wait_for(cdp, "document.querySelector('#economybox .loop-line')!==null",
                   timeout=30, name="loop line")
        print("  loop line:", cdp.evaluate("document.querySelector('#economybox .loop-line').textContent")[:140])
        shot(cdp, "f13-desktop-07-economy-loop.png")

        # 5) a trade offer arrives through the original task box
        #    (P3-style: the loop owns the turn; an offer is NEVER
        #    declined by the walker before the page has shown it)
        def stockpile():
            return dict(g.full_state()["nations"]["majors"][str(g.human_nation())]
                        ["city"].get("stockpile") or {})

        def handle_stop(t, pend):
            if t == "trade_offer":
                if pend.get("amount", 0) > 0 and pend.get("seller"):
                    return "offer"
                g._cmd("answer_trade_offer", {"quantity": 0, "stop_buying": False})
            elif t == "diplomacy_offer":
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
                g._cmd("auto_resolve_land_battle" if t == "land_battle" else
                       "auto_resolve_naval_battle", {})
            elif t == "town_naming":
                g._cmd("name_pending_town", {"use_suggestion": True})
            elif t == "great_power_loss":
                g._cmd("acknowledge_great_power_loss", {})
            else:
                time.sleep(0.5)
            return "done"

        offer = None
        cash0 = cash1 = None
        for _ in range(60):
            o = g.observation()
            t = (o.get("player_task") or {}).get("task")
            if t == "player_orders":
                end_turn_via_ui(cdp, url, leave_trades=True)
                continue
            if t is None:
                time.sleep(1)
                continue
            if handle_stop(t, o.get("pending_decision") or {}) == "offer":
                # the page shows the offer in the task box within its
                # 3 s poll; wait for it, then accept through the UI
                try:
                    C.wait_for(cdp, "Array.from(document.querySelectorAll('#taskbox button'))"
                               ".some(b=>b.textContent.indexOf('Buy all')===0)",
                               timeout=30, name="offer in task box")
                except Exception:
                    g._cmd("answer_trade_offer", {"quantity": 0, "stop_buying": False})
                    continue
                offer = g.observation().get("pending_decision") or {}
                cash0 = g.full_state()["nations"]["majors"][str(g.human_nation())]["common"]["treasury"]
                base_stock = stockpile()
                shot(cdp, "f13-desktop-07a-trade-offer.png")
                robust(cdp, "(function(){var b=Array.from(document.querySelectorAll('#taskbox button'))"
                            ".find(x=>x.textContent.indexOf('Buy all')===0);if(b)b.click();return true;})()",
                       url)
                C.wait_for(cdp, "document.querySelector('#status').textContent.indexOf('ok')===0",
                           timeout=30, name="trade accepted")
                cash1 = g.full_state()["nations"]["majors"][str(g.human_nation())]["common"]["treasury"]
                print("   accepted at UI: %s sells %s %s @ %s; cash %s -> %s" % (
                    offer.get("seller"), offer.get("amount"),
                    offer.get("commodity"), offer.get("unit_price"), cash0, cash1))
                break
        check("a trade offer with goods arrived (oracle)", bool(offer.get("amount")),
              json.dumps(offer)[:160] if offer else "none")
        if offer:
            commodity = offer.get("commodity")
            gained = {}
            # The cargo only moves when the world turns (the
            # merchant ship must be built first, then the purchase
            # ships and docks): advance the world until the
            # stockpile grows (the API proof's shape).
            for _ in range(40):
                g.advance_one_turn()
                for _ in range(300):
                    if g.task() == "player_orders":
                        break
                    o = g.observation()
                    t = (o.get("player_task") or {}).get("task")
                    if t == "trade_offer":
                        g._cmd("answer_trade_offer", {"quantity": 0, "stop_buying": False})
                    elif t == "newspaper":
                        g._cmd("close_newspaper", {"music": False})
                    elif t == "deal_book":
                        g._cmd("close_turn_deal_book", {})
                    elif t == "diplomacy_offer":
                        g._cmd("answer_diplomacy_offer", {"accept": False})
                    elif t == "diplomacy_war_join":
                        g._cmd("answer_diplomacy_war_join", {"accept": False})
                    elif t == "town_naming":
                        g._cmd("name_pending_town", {"use_suggestion": True})
                    elif t == "great_power_loss":
                        g._cmd("acknowledge_great_power_loss", {})
                    else:
                        time.sleep(0.3)
                now = stockpile()
                if now.get(commodity, 0) > base_stock.get(commodity, 0):
                    gained = {k: now[k] - base_stock.get(k, 0) for k in now
                              if now.get(k, 0) > base_stock.get(k, 0)}
                    break
            check("the acceptance charged cash (oracle)",
                  cash1 is not None and cash0 is not None and cash1 < cash0,
                  "before=%s after=%s" % (cash0, cash1))
            check("the purchased cargo delivered into the city warehouse (oracle)",
                  bool(gained), json.dumps(gained))
            shot(cdp, "f13-desktop-08-trade-done.png")
    finally:
        cdp.close()
        proc.kill()

    # ---------------------------------------------------------------- phone
    proc, cdp = C.launch_chromium(CDP, 390, 844)
    try:
        cdp.set_metrics(390, 844, mobile=True)
        cdp.navigate(url)
        C.wait_for(cdp, "document.querySelector('#status').textContent.indexOf('ok')===0",
                   timeout=120, name="page ok (phone)")
        C.wait_for(cdp, "!document.body.classList.contains('mapnotice')",
                   timeout=60, name="map drawn (phone)")
        shot(cdp, "f13-phone-01-loaded.png")
        # the narrow work flow: whatever target exists right now
        w = None
        for kind in ("farmer", "prospector", "engineer"):
            for c in civ(g):
                if c["type"] == kind and c["order"] in (None, "idle"):
                    tt = targets(g, c["unit"])
                    if any(v for v in (tt.get("targets") or {}).values() if v):
                        w = (kind, c)
                        break
            if w:
                break
        if w:
            ok = work_open(cdp, url, w[0])
            check("the phone worker's targets opened (UI)", ok)
            shot(cdp, "f13-phone-02-choose-targets.png")
            ok2 = place_work_order(cdp, url, w[0])
            check("the phone work flow ordered work (UI)", ok2 is True)
            C.wait_for(cdp, "document.querySelector('#status').textContent.indexOf('ok')===0",
                       timeout=30, name="phone order accepted")
            shot(cdp, "f13-phone-03-order-placed.png")
        else:
            check("the phone found a worker with a target", False)
        C.wait_for(cdp, "document.querySelector('#economybox .loop-line')!==null",
                   timeout=30, name="loop line (phone)")
        shot(cdp, "f13-phone-04-economy-loop.png")
    finally:
        cdp.close()
        proc.kill()

    g.kill()
    print()
    if FAILS:
        print("F13 BROWSER LANE: %d FAILURES: %s" % (len(FAILS), FAILS))
        sys.exit(1)
    print("F13 BROWSER LANE PASS")


if __name__ == "__main__":
    main()
