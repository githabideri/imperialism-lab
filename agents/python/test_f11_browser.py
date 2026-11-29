#!/usr/bin/env python3
"""F11 lane — the refresh coordinator, proven by a HUMAN-shaped session in
a real browser (headless chromium, CDP, trusted input).

The 2026-11-28 defect class: every 3s the page rebuilt every panel no
matter what; a human thinking for ten seconds had their form reset,
their expanded lists collapsed and their camera dragged home. This lane
proves the repaired behaviour by doing exactly what a human does:

  A. edit the setup form (seed/nation/difficulty), expand the checkpoint
     list, zoom the map, then SIT FOR 11 SECONDS (several 3s polls fire
     with an unchanged revision). The edit, the expansion and the camera
     must survive, byte for byte (DOM nodes tagged with dataset markers
     prove no re-render happened).

  B. a SECOND client (a plain API session, "the other human on the same
     game") plays a full turn. The page must pick the revision change up
     within one poll: the turn label and the city-order quantity update
     (facts move), while the setup edit, the expanded list and the
     camera still do not (drafts survive the remote change — acceptance
     criterion of the plan's section D).

Usage: test_f11_browser.py <port> <screenshot_dir>
"""
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import batchdcdp as C
import p5common as P5
import p4common as P4

PORT = int(sys.argv[1])
SHOTS = "/tmp/f11-shots"
os.makedirs(SHOTS, exist_ok=True)
DBG = 9331


def tag(el, mark):
    # tag a live DOM node so a re-render (new node, empty dataset) is
    # detectable from the outside
    return "(function(){var e=document.querySelector(%r);if(!e)return 'noel';" \
           "e.dataset.mark=%r;return 'ok';})()" % (el, mark)


def mark_of(el):
    return ("(function(){var e=document.querySelector(%r);"
            "return e?e.dataset.mark||'':null;})()" % el)


def main():
    g = P5.LabGame(PORT)
    try:
        # --- bring the fixture to a savable PlayerOrders -----------------
        if g.task() == "capital_selection":
            g.place_capital()
        for _ in range(3):
            if g.task() == "player_orders":
                break
            g.advance_one_turn()
        if g.task() != "player_orders":
            raise SystemExit("FAIL: fixture not at player_orders: %r" % g.task())
        rev0 = g.observation()["revision"]
        # one checkpoint on disk so the save list has a real row
        ck = g.checkpoint_save()
        ckname = g.checkpoint_name(ck)
        print("  fixture at rev %d, checkpoint %s" % (rev0, ckname))

        # --- the human's browser -----------------------------------------
        proc, cdp = C.launch_chromium(DBG, 390, 844)
        try:
            cdp.set_metrics(390, 844, mobile=True)
            cdp.navigate("http://127.0.0.1:%d/?token=%s" % (PORT, g.token))
            C.wait_for(cdp, "!!document.querySelector('#setseed')",
                       timeout=90, name="setup form rendered")
            C.wait_for(cdp, "document.querySelector('#status') && "
                       "document.querySelector('#status').textContent.indexOf('ok')===0",
                       timeout=90, name="page ok at a revision")

            # A. the human edits the setup form, expands the save list,
            # zooms the map, and thinks.
            cdp.cmd("Network.enable")
            cdp.evaluate(
                "(function(){"
                "var s=document.querySelector('#setseed');"
                "s.value='43';s.dispatchEvent(new Event('input',{bubbles:true}));"
                "var n=document.querySelector('#setnation');"
                "n.value='3';n.dispatchEvent(new Event('change',{bubbles:true}));"
                "var d=document.querySelector('#setdiff');"
                "if(d&&d.options.length>1){d.selectedIndex=1;"
                "d.dispatchEvent(new Event('change',{bubbles:true}));}"
                "})()")
            assert cdp.evaluate(tag("#setupbox", "edit-A")) == "ok"
            cdp.click_element("#listckpts")
            try:
                C.wait_for(cdp, "document.querySelector('#ckplist') && "
                           "document.querySelector('#ckplist').children.length>0",
                           timeout=20, name="checkpoint list expanded")
            except C.CDPError:
                print("  DIAG listckpts:", repr(cdp.evaluate(
                    "document.querySelector('#listckpts') ? 'present' : 'absent'")))
                print("  DIAG ckplist html:", repr(cdp.evaluate(
                    "document.querySelector('#ckplist') ? "
                    "document.querySelector('#ckplist').outerHTML.slice(0,200) : 'null'")))
                print("  DIAG console:", cdp.console_messages()[-8:])
                raise
            assert cdp.evaluate(tag("#ckplist", "exp-A")) == "ok", \
                "cannot tag the expanded list"
            cdp.click_element("#zoomin")
            cdp.click_element("#zoomin")
            zoom1 = cdp.evaluate(
                "document.querySelector('#zoomlabel').textContent")
            print("  A: edited form (seed 43, nation 3, diff), list expanded, "
                  "zoom label %r" % zoom1)

            # the human sits for 11 seconds: >= 3 polls fire, revision
            # unchanged. The poll must keep GOING (it is the liveness
            # check) but must not rebuild anything: zero panel fetches.
            obs_n = C.count_requests(cdp, "/v1/games/local/observation", 11)
            panels_n = C.count_requests(cdp, "/v1/games/local/city-orders", 0.1)
            assert obs_n >= 3, "FAIL A: the 3s poll did not run (%d in 11s)" % obs_n
            assert panels_n == 0, \
                "FAIL A: an unchanged revision still fetched the panels (%d)" % panels_n
            edits_ok = cdp.evaluate(
                "(function(){"
                "return document.querySelector('#setseed').value==='43'"
                " && document.querySelector('#setnation').value==='3';"
                "})()")
            setup_mark = cdp.evaluate(mark_of("#setupbox"))
            list_mark = cdp.evaluate(mark_of("#ckplist"))
            list_rows = cdp.evaluate(
                "document.querySelector('#ckplist').children.length")
            zoom2 = cdp.evaluate(
                "document.querySelector('#zoomlabel').textContent")
            assert edits_ok, "FAIL A: the setup edit was clobbered by the polls"
            assert setup_mark == "edit-A", \
                "FAIL A: the setup form was re-rendered (node replaced)"
            assert list_mark == "exp-A" and list_rows > 0, \
                "FAIL A: the expanded checkpoint list collapsed"
            assert zoom2 == zoom1, "FAIL A: the camera moved (zoom %r -> %r)" % (zoom1, zoom2)
            print("  A PASS: 11s of polls; edit/list/zoom all intact")

            # B. the second client plays a full turn (API, same game).
            class Client2:
                """A second player on the same fixture: the stop-walk
                helpers need this interface."""
                def __init__(self, port, token):
                    self.port, self.token = port, token

                def _cmd(self, action, args=None):
                    return P4.call(
                        self.port, "/v1/games/local/commands",
                        {"action": action, "args": args or {},
                         "request_id": action + "-c2-%d" % int(time.time()*1000)},
                        token=self.token)

                def observation(self):
                    return P4.call(self.port, "/v1/games/local/observation",
                                   token=self.token)

                def task(self):
                    return (self.observation().get("player_task") or {}).get("task")

                def battle(self):
                    return P4.call(self.port, "/v1/games/local/battle",
                                   token=self.token)

                def place_capital(self):
                    pass  # not needed: the fixture's capital is placed

            c2 = Client2(PORT, g.token)
            # make the turn observably different: one fabric order, then
            # finish the turn and walk the stops to the next player_orders.
            # the legal early-game order: a second expansion building
            # (the item orders are blocked at turn 4 by "no capacity",
            # limit 0). quantity 1, the player's own minimum.
            picked = "expansion:metalworks"
            def metal_val(cd):
                return cd.evaluate(
                    "(function(){var els=document.querySelectorAll('#cityorders li');"
                    "for(var i=0;i<els.length;i++){"
                    " var nm=els[i].querySelector('.order-name');"
                    " if(nm && nm.textContent.toLowerCase().indexOf('metalworks')>=0){"
                    "  return els[i].querySelector('.order-val').textContent;}"
                    "}"
                    "return '';})()")
            # the human's panel before the remote order: the row reads
            # "0 / 19" (limit = what the current resources allow).
            metal_before = metal_val(cdp)
            assert metal_before.endswith("/ 19"), \
                "unexpected pre-order metalworks row: %r" % metal_before
            r = c2._cmd("set_city_order",
                        {"order": picked, "quantity": 1})
            assert r.get("status") == "accepted", \
                "FAIL B: second client's order was not accepted: %r" % r
            for _ in range(60):
                t = P5._step(c2)
                if t == "player_orders":
                    break
                if t in (None,):
                    break
            obs = g.observation()
            rev1 = obs["revision"]
            assert rev1 > rev0, "FAIL B: the remote turn did not move the revision"
            print("  B: second client played a turn (order %s), rev %d -> %d"
                  % (picked, rev0, rev1))

            # the page picks it up on its own within one or two polls.
            def page_rev():
                return cdp.evaluate(
                    "(function(){var m=document.querySelector('#status')"
                    ".textContent.match(/rev (\\d+)/);return m?+m[1]:-1;})()")
            base = page_rev()
            t0 = time.time()
            while time.time() - t0 < 12:
                if page_rev() >= rev1:
                    break
                time.sleep(0.5)
            assert page_rev() >= rev1, \
                "FAIL B: the page never picked up the remote revision"
            # facts moved: the turn label advanced (a full turn completed).
            turn_txt = cdp.evaluate("document.querySelector('#meta').textContent")
            turn_now = obs["turn"]["economic_turn"]
            assert ("turn %d" % turn_now) in turn_txt, \
                "FAIL B: the turn label did not update (%r vs turn %d)" % (turn_txt, turn_now)
            # and the order the second client placed is visible in the
            # city-orders panel: the one-shot expansion completed during
            # the turn, so the row now reads "0 / 18" (its build consumed
            # one resource set, the limit dropped) instead of "0 / 19".
            # That is the fact change the refresh coordinator must carry
            # to a panel the human is reading.
            # wait for the panel to carry the new fact (the status line
            # updates before the async panel fetch lands — a fixed sleep
            # would flake).
            t0 = time.time()
            metal_after = metal_before
            while time.time() - t0 < 45:
                metal_after = metal_val(cdp)
                if metal_after != metal_before:
                    break
                time.sleep(1.0)
            mb = metal_before.split(" / "); ma = metal_after.split(" / ")
            assert len(mb) == 2 and len(ma) == 2, \
                "metalworks row not in 'N / L' form: %r -> %r" % (metal_before, metal_after)
            assert ma[0] == "0" and int(ma[1]) == int(mb[1]) - 1, \
                "FAIL B: the city-orders panel did not reflect the order (%r -> %r)" % (
                    metal_before, metal_after)
            print("  B: panel row moved %r -> %r (the remote fact)" % (metal_before, metal_after))
            # and the human's working state survived the remote change.
            # (The save box's turn label is legitimately part of its
            # context, so a turn change may rebuild it — what must
            # survive is the EXPANDED STATE: the list re-opens with its
            # rows, not a collapsed button. The setup form and the
            # camera, by contrast, keep node identity: no rebuild at all.)
            edits_ok2 = cdp.evaluate(
                "(function(){"
                "return document.querySelector('#setseed').value==='43'"
                " && document.querySelector('#setnation').value==='3';"
                "})()")
            setup_mark2 = cdp.evaluate(mark_of("#setupbox"))
            # the re-expansion is an async fetch; wait for it (the
            # property under test is that it converges, even after
            # racing rebuilds).
            t0 = time.time()
            list_txt2 = cdp.evaluate(
                "document.querySelector('#ckplist') ? "
                "document.querySelector('#ckplist').textContent : ''")
            while time.time() - t0 < 20 and ckname not in list_txt2:
                time.sleep(0.5)
                list_txt2 = cdp.evaluate(
                    "document.querySelector('#ckplist') ? "
                    "document.querySelector('#ckplist').textContent : ''")
            zoom3 = cdp.evaluate(
                "document.querySelector('#zoomlabel').textContent")
            assert edits_ok2, "FAIL B: remote revision clobbered the setup edit"
            assert setup_mark2 == "edit-A", \
                "FAIL B: the setup form was rebuilt by a REMOTE revision change"
            assert ckname in list_txt2, \
                "FAIL B: the expanded checkpoint list collapsed on the remote change (%r)" % list_txt2[:80]
            assert zoom3 == zoom1, "FAIL B: the camera jumped on the remote change"
            print("  B PASS: remote turn visible (turn %s, order %s) "
                  "with draft, list and camera intact" % (turn_now, picked))

            cdp.screenshot(os.path.join(SHOTS, "f11-phone-remote-turn.png"))
            cdp.set_metrics(1440, 900, mobile=False)
            cdp.evaluate("window.scrollTo(0,0)")
            time.sleep(1)
            cdp.screenshot(os.path.join(SHOTS, "f11-desktop-remote-turn.png"))
            print("F11 BROWSER PASS")
        finally:
            try:
                cdp.close()
            except Exception:
                pass
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except Exception:
                proc.kill()
    finally:
        g.kill()


if __name__ == "__main__":
    main()
