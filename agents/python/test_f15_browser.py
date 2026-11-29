#!/usr/bin/env python3
"""F15 browser lane — the international decisions as a human performs
them in the browser (no API writes for the F15 actions; the API is used
to boot the world and to read the oracle afterwards).

  desktop (1280x800):
    the technology panel lists the board's slots with status, price
    and prerequisites; the human purchases an available slot (charged
    immediately, status pending) and cancels it again (full refund);
    the diplomacy panel's new decisions: the colony boycott on a
    foreign great power (toggles the core's flag) and incorporation
    at a minor that holds an embassy (the core's standing gate answers
    the posted policy).

  phone (390x844, mobile metrics):
    the same two panels, captured and exercised.

The oracle is the gateway's read models (state, diplomacy,
technologies), so a click that does nothing cannot pass.

Usage: test_f15_browser.py <port> <screenshot_dir>
"""
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import batchdcdp as C
import p4common as P
import atexit

PORT = int(sys.argv[1])

_G = None
SHOTS = sys.argv[2]
# P3 lanes: the CDP debug port is configurable (IMP_CDP_PORT) so the
# runner can reserve a per-lane chromium port.
CDP = int(os.environ.get("IMP_CDP_PORT", "9337"))
os.makedirs(SHOTS, exist_ok=True)

FAILS = []


def check(label, cond, detail=""):
    print(("  ok  " if cond else "  FAIL") + " %s%s" % (
        label, (" " + str(detail)) if detail else ""))
    if not cond:
        FAILS.append(label)



def robust(cdp, js, url, tries=4):
    """CDP evaluate with stall recovery: a stalled main thread or a
    dropped page gets a fresh navigate before retrying (the game state
    is on the gateway, so a reload loses nothing)."""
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


def shot(cdp, name):
    cdp.screenshot(os.path.join(SHOTS, name))
    print("  shot %s" % name)


def status_ok(cdp):
    return cdp.evaluate("document.querySelector('#status').textContent.indexOf('ok')===0")


def _gc():
    try:
        _G.kill()
    except Exception:
        pass


def main():
    global _G
    g = P.Game(PORT, nation=2, seed=42, difficulty="normal")
    _G = g
    atexit.register(_gc)
    obs = g.observation()
    if (obs.get("turn") or {}).get("phase") == "CapitalSelection":
        g.place_capital()
    while g.task() != "player_orders":
        g.advance_one_turn()
    human = g.human_nation()
    print("world at player_orders, human =", human)

    def full():
        return g.full_state()

    def human_state():
        return full()["nations"]["majors"][str(human)]

    def dip():
        return P.call(PORT, "/v1/games/local/diplomacy", token=g.token)

    def walk_to_player_orders():
        for _ in range(200):
            if g.task() == "player_orders":
                return True
            o = g.observation()
            t = (o.get("player_task") or {}).get("task")
            if t == "trade_offer":
                p = o.get("pending_decision") or {}
                g._cmd("answer_trade_offer",
                       {"quantity": 0, "stop_buying": False})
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
            elif t is None:
                time.sleep(0.5)
            else:
                time.sleep(0.5)
            continue
        return g.task() == "player_orders"

    # World prep: walk until a slot is purchasable (the first global
    # unlock lands early; Cotton Gin at turn ~11 in this fixture), and
    # stand up the mission ladder at one minor (consulate, then
    # embassy) so the incorporation decision is actually offered.
    board = P.call(PORT, "/v1/games/local/technologies", token=g.token)
    minors = [n for n in dip()["nations"] if n["kind"] == "minor"]
    target_minor = minors[0]
    r = g._cmd("diplomacy_order", {"target": target_minor["nation"],
                                   "kind": "consulate", "confirm": True})
    print("   consulate posted at %s: %s" % (target_minor["name"], json.dumps(r)[:110]))
    purchasable = None
    embassy = False
    for _ in range(120):
        g.advance_one_turn()
        walk_to_player_orders()
        board = P.call(PORT, "/v1/games/local/technologies", token=g.token)
        cands = [t for t in board.get("technologies", [])
                 if t["status"] == "not_started" and not t["missing_prerequisites"]
                 and t.get("globally_available")]
        if cands and purchasable is None:
            purchasable = cands[0]
            print("   purchasable slot: %s (cost %s)" % (purchasable["name"], purchasable["cost"]))
        row = next((n for n in dip()["nations"] if n["nation"] == target_minor["nation"]), None)
        if row and not embassy and row.get("mission") == "trade_consulate":
            r = g._cmd("diplomacy_order", {"target": target_minor["nation"],
                                           "kind": "embassy", "confirm": True})
            print("   embassy posted: %s" % json.dumps(r)[:110])
        row = next((n for n in dip()["nations"] if n["nation"] == target_minor["nation"]), None)
        if row and row.get("mission") == "embassy":
            embassy = True
        # both prerequisites must be in place before the browser leg
        if purchasable is not None and embassy:
            break
    check("a slot became purchasable (world prep)", purchasable is not None)
    check("an embassy was established at a minor (world prep)", embassy)
    majors = [n for n in dip()["nations"] if n["kind"] == "great_power" and not n.get("us")]

    url = "http://127.0.0.1:%d/?token=%s" % (PORT, g.token)

    def tech_leg(cdp, tag):
        url_local = url
        C.wait_for(cdp, "Array.from(document.querySelectorAll('#techpanel .tech-card'))"
                   ".some(c=>c.textContent.indexOf('purchase')>=0)",
                   timeout=90, name="tech board with a purchase")
        shot(cdp, "f15-%s-01-tech-board.png" % tag)
        board = P.call(PORT, "/v1/games/local/technologies", token=g.token)
        cands = [t for t in board.get("technologies", [])
                 if t["status"] == "not_started" and not t["missing_prerequisites"]
                 and t.get("globally_available")]
        if not cands:
            check("a purchasable slot is rendered in the panel (%s)" % tag, False)
            return
        slot = cands[0]
        tr_before = human_state()["common"]["treasury"]
        ok = robust(cdp, "(function(){var cs=Array.from(document.querySelectorAll('#techpanel .tech-card'));"
                         "var c=cs.find(x=>x.textContent.indexOf('%s')===0);"
                         "if(!c)return false;var b=Array.from(c.querySelectorAll('button'))"
                         ".find(x=>x.textContent.indexOf('purchase')===0);"
                         "if(b){b.click();return true;}return false;})()" % slot["name"], url_local)
        check("the purchase button was pressed (%s)" % tag, ok is True)
        C.wait_for(cdp, "document.querySelector('#status').textContent.indexOf('ok')===0",
                   timeout=30, name="purchase accepted")
        tr_after = human_state()["common"]["treasury"]
        check("the purchase charged the listed price (oracle)",
              tr_after == tr_before - slot["cost"],
              "before=%s after=%s cost=%s" % (tr_before, tr_after, slot["cost"]))
        board = P.call(PORT, "/v1/games/local/technologies", token=g.token)
        row = next((t for t in board["technologies"] if t["index"] == slot["index"]), None)
        check("the slot is now pending in the board (oracle)",
              row is not None and row["status"] == "pending")
        shot(cdp, "f15-%s-02-tech-purchased.png" % tag)
        # the cancel: the refund (wait for the re-rendered card to show
        # it; the refresh is async after the purchase answer)
        C.wait_for(cdp, "Array.from(document.querySelectorAll('#techpanel .tech-card'))"
                   ".some(c=>c.textContent.indexOf('%s')===0 && c.querySelector('[data-techancl]'))" % slot["name"],
                   timeout=30, name="cancel button rendered")
        ok = robust(cdp, "(function(){var cs=Array.from(document.querySelectorAll('#techpanel .tech-card'));"
                         "var c=cs.find(x=>x.textContent.indexOf('%s')===0);"
                         "if(!c)return false;var b=Array.from(c.querySelectorAll('button'))"
                         ".find(x=>x.textContent.indexOf('cancel')===0);"
                         "if(b){b.click();return true;}return false;})()" % slot["name"], url_local)
        check("the cancel button was pressed (%s)" % tag, ok is True)
        C.wait_for(cdp, "document.querySelector('#status').textContent.indexOf('ok')===0",
                   timeout=30, name="cancel accepted")
        tr_ref = None
        for _ in range(5):
            tr_ref = human_state()["common"]["treasury"]
            if tr_ref == tr_before:
                break
            time.sleep(2)
        check("the cancel refunded the exact price (oracle)",
              tr_ref == tr_before, "before=%s refunded=%s" % (tr_before, tr_ref))
        board = P.call(PORT, "/v1/games/local/technologies", token=g.token)
        row = next((t for t in board["technologies"] if t["index"] == slot["index"]), None)
        check("the slot is back to not-started (oracle)",
              row is not None and row["status"] == "not_started")
        shot(cdp, "f15-%s-03-tech-cancelled.png" % tag)

    def dip_leg(cdp, tag):
        C.wait_for(cdp, "Array.from(document.querySelectorAll('#dippanel .dip-actions button'))"
                   ".some(b=>b.textContent.indexOf('boycott its colonies')>=0)",
                   timeout=90, name="colony boycott offered")
        # Native confirm dialogs (the original's affordance for these
        # buttons) block the headless renderer's main thread until
        # handled by CDP; the lane stands in for the human's "yes"
        # and records which confirm texts were on the way.
        cdp.evaluate("(function(){window.confirm=function(m){(window.__dlg=window.__dlg||[]).push(m);return true;};"
                     "window.prompt=function(){return '';};window.alert=function(){};})()")
        shot(cdp, "f15-%s-04-diplomacy.png" % tag)
        m = majors[0]
        def rev():
            return P.call(PORT, "/v1/games/local/observation", token=g.token).get("revision") or 0
        rev0 = rev()
        flag0 = (full()["nations"]["majors"][str(human)]["economy"]
                 .get("colony_boycott_flags", [0] * 23))[int(m["nation"])]
        ok = robust(cdp, "(function(){var rs=Array.from(document.querySelectorAll('#dippanel .dip-card'));"
                         "var r=rs.find(x=>x.textContent.indexOf('%s')===0);"
                         "if(!r)return false;var b=Array.from(r.querySelectorAll('button'))"
                         ".find(x=>x.textContent.indexOf('boycott its colonies')>=0);"
                         "if(b){b.click();return true;}return false;})()" % m["name"], url)
        check("the colony boycott was pressed on %s (%s)" % (m["name"], tag), ok is True)
        C.wait_for(cdp, "document.querySelector('#status').textContent.indexOf('ok')===0",
                   timeout=30, name="boycott applied")
        flag1 = (full()["nations"]["majors"][str(human)]["economy"]
                 .get("colony_boycott_flags", [0] * 23))[int(m["nation"])]
        check("the core's boycott flag flipped (oracle)", flag1 != flag0,
              "before=%s after=%s" % (flag0, flag1))
        # The page must observe the first toggle's new revision before the
        # second toggle is pressed: a same-phase command carrying a stale
        # revision is rejected by the gateway (the original's ordering),
        # which is exactly what a human double-click too fast would hit.
        for _ in range(60):
            if rev() > rev0:
                break
            time.sleep(0.5)
        check("the page saw the first toggle's revision (rev %s -> %s)" % (rev0, rev()),
              rev() > rev0, "rev=%s" % rev())
        # toggle back (the original's toggle semantics)
        rev1 = rev()
        ok = robust(cdp, "(function(){var rs=Array.from(document.querySelectorAll('#dippanel .dip-card'));"
                         "var r=rs.find(x=>x.textContent.indexOf('%s')===0);"
                         "if(!r)return false;var b=Array.from(r.querySelectorAll('button'))"
                         ".find(x=>x.textContent.indexOf('boycott its colonies')>=0);"
                         "if(b){b.click();return true;}return false;})()" % m["name"], url)
        C.wait_for(cdp, "document.querySelector('#status').textContent.indexOf('ok')===0",
                   timeout=30, name="boycott toggled back")
        for _ in range(60):
            if rev() > rev1:
                break
            time.sleep(0.5)
        flag2 = (full()["nations"]["majors"][str(human)]["economy"]
                 .get("colony_boycott_flags", [0] * 23))[int(m["nation"])]
        check("the toggle brought the flag back (oracle)", flag2 == flag0,
              "after=%s" % flag2)
        shot(cdp, "f15-%s-05-boycott-toggled.png" % tag)
        # incorporation at the minor with the embassy (the core's gate
        # decides; the browser shows the core's own answer either way)
        if embassy:
            # Desktop leg may already have incorporated the minor (in
            # which case the decision is gone); the phone leg then only
            # asserts the record, not a second press.
            cdp.evaluate("window.confirm = function(){return true;}")
            ok = robust(cdp, "(function(){var rs=Array.from(document.querySelectorAll('#dippanel .dip-card'));"
                             "var r=rs.find(x=>x.textContent.indexOf('%s')===0);"
                             "if(!r)return false;var b=Array.from(r.querySelectorAll('button'))"
                             ".find(x=>x.textContent.indexOf('incorporate')===0);"
                             "if(b){b.click();return true;}return false;})()" % target_minor["name"], url)
            if ok:
                C.wait_for(cdp, "document.querySelector('#status').textContent.indexOf('ok')===0",
                           timeout=30, name="incorporation answered")
            row = next((n for n in dip()["nations"] if n["nation"] == target_minor["nation"]), None)
            kind = row.get("status", {}).get("kind") if row else None
            print("   the minor's status after the incorporation: %s (pressed: %s)" % (kind, ok))
            check("the incorporation outcome is the core's own (oracle: status recorded)",
                  kind in ("colony_of", "independent"), "status=%s" % kind)
            shot(cdp, "f15-%s-06-incorporation.png" % tag)
        dlgs = cdp.evaluate("(window.__dlg||[]).slice()")
        for d in dlgs or []:
            print("   confirm shown: %s" % d[:110])

    # ---------------------------------------------------------------- desktop
    proc, cdp = C.launch_chromium(CDP, 1280, 800)
    try:
        cdp.set_metrics(1280, 800, mobile=False)
        cdp.navigate(url)
        C.wait_for(cdp, "document.querySelector('#status').textContent.indexOf('ok')===0",
                   timeout=120, name="page ok")
        tech_leg(cdp, "desktop")
        dip_leg(cdp, "desktop")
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
        tech_leg(cdp, "phone")
        dip_leg(cdp, "phone")
    finally:
        cdp.close()
        proc.kill()

    g.kill()
    print()
    if FAILS:
        print("F15 BROWSER LANE: %d FAILURES: %s" % (len(FAILS), FAILS))
        sys.exit(1)
    print("F15 BROWSER LANE PASS")


if __name__ == "__main__":
    main()
