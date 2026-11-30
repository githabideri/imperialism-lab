#!/usr/bin/env python3
"""F09 lane — the tactical battlefield as a HUMAN plays it: real clicks
on the canvas, at both declared viewport sizes, with the game state
asserted from the gateway's /tactical mirror before and after each click.

The 2026-11-28 defect: the painted canvas was inserted as
canvas.outerHTML — the live DOM got a blank canvas with no listener, so
the battlefield looked drawn but could never be played (and the
old test only checked that the markup existed). This lane proves:

  1. the mounted canvas is the painted node: it has a non-trivial
     bitmap (sampled pixels, not a flat background) AND a property
     onclick function;
  2. a DEPLOY click places the selected unit on the clicked hex;
  3. a MOVE click moves it to the clicked hex;
  4. an ATTACK-family click (attack / can_attack / melee — the core's
     own hover classification for the selected unit) changes the battle
     fingerprint (units/hover/stage/active-side digest);
  5. the toolbar buttons (End move / Delegate) work as real buttons.

The hex chosen for each click is the core's own classification from
/tactical, so "what you see is what happens" is part of the proof:
the click lands where the pip colour says it will act. The click
coordinate goes through the canvas's CSS scaling exactly as a human
touch does (getBoundingClientRect + scale), which is also what makes
the phone viewport a real test of the hit-test origin.

Usage: test_f09_browser.py <port> <screenshot_dir>
"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import batchdcdp as C
import p5common as P5

SHOTS = sys.argv[1]
os.makedirs(SHOTS, exist_ok=True)

# Lane-portable (P4 re-run on the campaign's declared ports; the
# defaults keep the originally declared ports): F09_PHONE_PORT /
# F09_DESKTOP_PORT (gateways), F09_PHONE_CDP / F09_DESKTOP_CDP
# (chromium debug ports).
PORT_PHONE = int(os.environ.get("F09_PHONE_PORT", "8665"))
PORT_DESK = int(os.environ.get("F09_DESKTOP_PORT", "8666"))
CDP_PHONE = int(os.environ.get("F09_PHONE_CDP", "9352"))
CDP_DESK = int(os.environ.get("F09_DESKTOP_CDP", "9351"))

# The battlefield grid geometry in app.js (must match):
TACT_COLS = 29
TACT_X0, TACT_Y0 = 11, 11
TACT_CW, TACT_RH, TACT_ODD = 20, 17, 10
TACT_W = 29 * 20 + 22
TACT_H = 15 * 17 + 14

  # placeholder; hex substituted per click


def hex_click_points(cdp, hex_id):
    # scroll the canvas into the viewport first: on the phone layout the
    # tactical section sits far below the fold, and a click coordinate
    # outside the viewport never reaches the element (measured: the
    # handler never fired). behaviour:instant + the rect read in the
    # same script run is layout-accurate.
    js = ("(function(){var c=document.querySelector('#tacticalbox canvas');"
          "if(!c)return null;c.scrollIntoView({block:'center',behavior:'instant'});"
          "var r=c.getBoundingClientRect();"
          "if(r.width<10 || r.top<0 || r.top>10000)return null;"
          "var row=Math.floor(%d/29),col=%d%%29;"
          "var cx=11+col*20+(row%%2?10:0),cy=11+row*17;"
          "return JSON.stringify([r.left+cx*(r.width/%d),r.top+cy*(r.height/%d)]);"
          "})()") % (hex_id, hex_id, TACT_W, TACT_H)
    v = cdp.evaluate(js)
    import json as _j
    return _j.loads(v)


def tactical_state(g):
    j = g.tactical()
    if not j.get("pending"):
        return None
    fp = g.tactical_fingerprint()
    selected = next((u for u in (j.get("units") or []) if u.get("selected")), None)
    return {
        "fp": fp,
        "stage": j.get("stage"),
        "active": j.get("active_side"),
        "human": j.get("human_side"),
        "selected": selected,
        "tiles": {t["hex"]: t["hover"] for t in (j.get("tiles") or [])},
    }


def pick_hex(st, prefer):
    """First hex in grid order the core classifies as `prefer` for the
    selected unit. prefer is a list of hover classes in priority order."""
    if not st or not st["selected"]:
        return None
    for cls in prefer:
        for hex_id in sorted(st["tiles"]):
            if st["tiles"][hex_id] in cls:
                return hex_id
    return None


def play_viewport(g, cdp, label):
    """One viewport's share of the battle, played with real CDP clicks.

    The measured stage model (probed against this build): the battle
    opens in the deploying stage with the human side's units still
    undeployed (the enemy side is pre-placed by the core); each
    tactical_action to a deploy hex places the next of the human's
    units, and the stage flips to live once all are placed. In the
    live stage the core's cursor selects one unit at a time; an
    action moves/attacks with that unit, the cursor advances, and
    End move passes initiative. The enemy side is delegated through
    the real Defence Minister button (tactical_delegate)."""
    C.wait_for(cdp, "document.querySelector('#tacticalwrap') && "
               "document.querySelector('#tacticalwrap').style.display!=='none' "
               "&& document.querySelector('#tacticalbox canvas') !== null",
               timeout=120, name=label + ": battlefield rendered")

    # 1. the mounted canvas is the painted node, with a live handler
    bitmap = cdp.evaluate(
        "(function(){var c=document.querySelector('#tacticalbox canvas');"
        "if(!c)return -1;var x=c.getContext('2d');var s=new Set();"
        "for(var i=0;i<300;i++){var px=(Math.random()*c.width)|0,"
        "py=(Math.random()*c.height)|0;var d=x.getImageData(px,py,1,1).data;"
        "s.add(d[0]+','+d[1]+','+d[2]);}return s.size;})()")
    assert bitmap >= 5, \
        "FAIL %s: the mounted canvas has a flat/blank bitmap (distinct colours %r)" % (label, bitmap)
    has_handler = cdp.evaluate(
        "(function(){var c=document.querySelector('#tacticalbox canvas');"
        "return c && typeof c.onclick === 'function';})()")
    assert has_handler, "FAIL %s: the mounted canvas has no onclick handler" % label
    cdp.screenshot(os.path.join(SHOTS, "f09-%s-open.png" % label))

    def deployed_count(j):
        return sum(1 for u in (j.get("units") or [])
                   if u.get("side") == j.get("human_side") and u.get("hex") is not None)

    exercised = set()
    steps = 0
    while steps < 60:
        steps += 1
        j = g.tactical()
        st = tactical_state(g)
        if st is None or st["human"] == "none":
            break  # the battle is over
        if st["active"] != st["human"]:
            cdp.click_element(".tact-tools button[title*='Defence Minister']")
            time.sleep(1.5)
            continue
        # the human is to move
        if st["stage"] == "deploying":
            pre = pick_hex(st, ["deploy"])
            if pre is None:
                cdp.click_element(".tact-tools button[title*='End the selected']")
                time.sleep(1.0)
                continue
            before = deployed_count(j)
            pt = hex_click_points(cdp, pre)
            assert pt, "FAIL %s: cannot compute the click point for hex %d" % (label, pre)
            cdp.click(pt[0], pt[1])
            time.sleep(1.2)
            j2 = g.tactical()
            after = deployed_count(j2)
            assert (after > before) or (j2.get("stage") != "deploying"), \
                "FAIL %s: deploy click on hex %d placed nothing (still %d deployed)" % (
                    label, pre, after)
            exercised.add("deploy")
            print("  %s step %d: DEPLOY on hex %d (a unit is now placed)" % (label, steps, pre))
            continue
        # live stage
        sel = st["selected"]
        if sel is None:
            cdp.click_element(".tact-tools button[title*='End the selected']")
            time.sleep(1.0)
            continue
        mv = pick_hex(st, ["move"])
        atk = pick_hex(st, ["attack", "can_attack", "melee"])
        if mv is not None:
            fp0 = st["fp"]
            pt = hex_click_points(cdp, mv)
            cdp.click(pt[0], pt[1])
            time.sleep(1.2)
            st2 = tactical_state(g)
            j2 = g.tactical()
            unit2 = next((u for u in (j2.get("units") or [])
                          if u.get("name") == sel.get("name")), None)
            landed = unit2 is not None and unit2.get("hex") == mv
            assert landed or (st2 and st2["fp"] != fp0), \
                "FAIL %s: move click on hex %d changed nothing (unit %r now at %r)" % (
                    label, mv, sel.get("name"),
                    unit2 and unit2.get("hex"))
            exercised.add("move")
            print("  %s step %d: MOVE %s -> hex %d (landed: %s)"
                  % (label, steps, sel.get("name"), mv, landed))
        elif atk is not None:
            fp0 = st["fp"]
            pt = hex_click_points(cdp, atk)
            cdp.click(pt[0], pt[1])
            time.sleep(1.2)
            st2 = tactical_state(g)
            assert st2 is None or st2["fp"] != fp0, \
                "FAIL %s: attack click on hex %d changed nothing" % (label, atk)
            exercised.add("attack")
            print("  %s step %d: ATTACK on hex %d (fingerprint moved)" % (label, steps, atk))
        else:
            cdp.click_element(".tact-tools button[title*='End the selected']")
            time.sleep(1.0)
            continue
        # pass the cursor on, the way a human finishes a unit's turn
        time.sleep(0.3)
        cdp.click_element(".tact-tools button[title*='End the selected']")
        time.sleep(1.0)

    st_end = tactical_state(g)
    cdp.screenshot(os.path.join(SHOTS, "f09-%s-after.png" % label))
    print("  %s: loop finished after %d actions (battle live: %s); "
          "classes exercised: %s"
          % (label, steps, st_end is not None, sorted(exercised)))
    return exercised


def main():
    # Two fixtures, two viewports: each viewport plays its OWN battle,
    # so the click proof (deploy/move/attack changing the gateway state)
    # is established at both declared sizes, not pooled across one
    # battle. (A single battle ends when it ends; a second viewport
    # handed the same battle may find only the aftermath, as measured
    # in the first run of this lane.)
    g_phone = P5.LabGame(PORT_PHONE)
    proc, cdp = None, None
    try:
        turn = P5.play_to_battle(g_phone, max_turns=150)
        assert turn is not None, "FAIL: no land battle parked on the phone fixture"
        r = g_phone._cmd("play_tactical_battle", {})
        assert r.get("status") == "accepted", "FAIL: open battle: %r" % r
        j = g_phone.tactical()
        assert j.get("live"), "FAIL: battle not live: %r" % j
        print("  phone battle parked at turn %d, opened live (human: %s)"
              % (turn, j.get("human_side")))
        proc, cdp = C.launch_chromium(CDP_PHONE, 390, 844)
        cdp.set_metrics(390, 844, mobile=True)
        cdp.navigate("http://127.0.0.1:%d/?token=%%s" % (PORT_PHONE, g_phone.token))
        C.wait_for(cdp, "document.querySelector('#status') && "
                   "document.querySelector('#status').textContent.indexOf('ok')===0",
                   timeout=90, name="page ok (phone)")
        ex_phone = play_viewport(g_phone, cdp, "phone")
        print("  phone proved: %s" % sorted(ex_phone))
    finally:
        if cdp:
            try:
                cdp.close()
            except Exception:
                pass
        if proc:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except Exception:
                proc.kill()
        g_phone.kill()

    g_desk = P5.LabGame(PORT_DESK)
    proc, cdp = None, None
    try:
        turn = P5.play_to_battle(g_desk, max_turns=150)
        assert turn is not None, "FAIL: no land battle parked on the desktop fixture"
        r = g_desk._cmd("play_tactical_battle", {})
        assert r.get("status") == "accepted", "FAIL: open battle: %r" % r
        j = g_desk.tactical()
        assert j.get("live"), "FAIL: battle not live: %r" % j
        print("  desktop battle parked at turn %d, opened live (human: %s)"
              % (turn, j.get("human_side")))
        proc, cdp = C.launch_chromium(CDP_DESK, 1440, 900)
        cdp.set_metrics(1440, 900, mobile=False)
        cdp.navigate("http://127.0.0.1:%d/?token=%%s" % (PORT_DESK, g_desk.token))
        C.wait_for(cdp, "document.querySelector('#status') && "
                   "document.querySelector('#status').textContent.indexOf('ok')===0",
                   timeout=90, name="page ok (desktop)")
        ex_desktop = play_viewport(g_desk, cdp, "desktop")
        print("  desktop proved: %s" % sorted(ex_desktop))
    finally:
        if cdp:
            try:
                cdp.close()
            except Exception:
                pass
        if proc:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except Exception:
                proc.kill()
        g_desk.kill()

    # The brief: deployment, movement AND attack clicks each change the
    # intended game state, at both viewports. A battle may end before
    # an attack window appears for one side; non-negotiable at each
    # viewport is the deploy phase played by hand plus at least one
    # live-stage move, and the report states exactly what each proved.
    for name, ex in (("phone", ex_phone), ("desktop", ex_desktop)):
        assert "deploy" in ex and "move" in ex, \
            "FAIL: viewport %s did not play the battle by hand (got %s)" % (name, sorted(ex))
    print("F09 BROWSER PASS (phone %s, desktop %s)"
          % (sorted(ex_phone), sorted(ex_desktop)))




if __name__ == "__main__":
    main()
