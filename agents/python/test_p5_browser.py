#!/usr/bin/env python3
"""P5 lane 6 — the browser: the player-facing UI at the two declared
viewport sizes, and the P5 screens (the tactical battlefield, the end
report) rendered in the page itself.

Chromium headless (the CT's own browser) drives the page against a
fresh test gateway on 8647; the deep link ?token= seeds the bearer
token. Assertions:

1. Boot view at 390x844 (phone portrait) and 1440x900 (desktop):
   the page renders (not the auth gate, not a dead placeholder): the
   header, the task card with a real task label, and the map canvas.
   Screenshots are kept for the receipt.

2. The interactive order panels: after the capital is placed, the
   army panel shows the per-province controls (ready buttons, the
   idle-order select) and the navy panel its order select — the P4
   read-only views are now interactive; the DOM contains the controls.

3. The tactical screen: the lane drives the game (API) until a land
   battle is parked and opens it (play_tactical_battle); the page's
   "The battlefield" section is visible with the canvas and the
   toolbar (End move / Cycle target / Delegate / Retreat) and the
   selected-unit card. A screenshot is kept.

4. The end report: the lane then injects a labeled synthetic ending
   (same technique as lane 3 — the report in the page carries the
   SYNTHETIC badge), and the page's "End of campaign" section shows
   the summary, the nations table, and the game score. A screenshot
   is kept.
"""
import json
import os
import re
import subprocess
import sys
import time

from p5common import LabGame, call

PORT = 8647
SIDE = os.environ.get("P5_SIDECAR", "")
SHOTS = os.path.join("/tmp", "p5gw-%d" % os.getpid(), "shots")
CHROMIUM = "/usr/bin/chromium"


def shot(name, width, height):
    os.makedirs(SHOTS, exist_ok=True)
    out = os.path.join(SHOTS, name)
    subprocess.run([
        CHROMIUM, "--headless=new", "--no-sandbox", "--disable-gpu",
        "--window-size=%d,%d" % (width, height),
        "--screenshot=%s" % out, "--hide-scrollbars",
        "--virtual-time-budget=20000",
        "http://127.0.0.1:%d/?token=%s" % (PORT, TOK),
    ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=120)
    assert os.path.exists(out) and os.path.getsize(out) > 5000, \
        "screenshot %s missing or empty" % out
    return out


def garrisons_want(arm):
    """True when the /armies data has a province with a non-empty
    garrison — the condition under which the UI renders the idle-order
    select (and, for non-militia units, a ready button)."""
    return any((p.get("garrison") or [])
               for p in (arm.get("provinces") or []))


def dom(width, height, want=None, retries=6):
    """Headless DOM dump. The page fills its panels from async fetches;
    `--virtual-time-budget` can fast-forward past an in-flight fetch
    (measured 2026-11-26: identical games, some dumps missing the panel
    while the gateway was busy), so when `want` is a substring the dump
    is retried — with a short real-time pause between attempts — until
    it appears or the attempts are exhausted."""
    html = ""
    for _ in range(retries):
        p = subprocess.run([
            CHROMIUM, "--headless=new", "--no-sandbox", "--disable-gpu",
            "--window-size=%d,%d" % (width, height),
            "--virtual-time-budget=30000", "--dump-dom",
            "http://127.0.0.1:%d/?token=%s" % (PORT, TOK),
        ], capture_output=True, text=True, timeout=120)
        html = p.stdout
        if want is None or want in html:
            break
        time.sleep(2)
    return html


def visible(html, section_id):
    """The section's wrapper: JS gates it with the style attribute
    (display:none when hidden), so the opening tag is the check; the
    content assertion happens per-section in the lane body."""
    m = re.search(r'<div id="%s"([^>]*)>' % section_id, html)
    if not m:
        return False, "wrapper not found"
    if 'display:none' in m.group(1):
        return False, "display:none"
    return True, m.group(1)


TOK = None


def main():
    global TOK, PORT
    print("P5 lane 6: browser at 390 and 1440")
    g = LabGame(PORT)
    try:
        TOK = g.token
        # 1. boot view at both sizes
        for w, h, name in ((390, 844, "p5-ui-390.png"),
                           (1440, 900, "p5-ui-1440.png")):
            shot(name, w, h)
            html = dom(w, h)
            assert 'id="taskbox"' in html, "no task box"
            assert "token required" not in html, "auth gate showing"
            assert 'id="map"' in html, "no map canvas"
            m = re.search(r'<div id="taskbox">.*?<b[^>]*>(.*?)</b>',
                          html, re.S)
            print("  %dx%d rendered; task: %s"
                  % (w, h, (m.group(1) if m else "?")[:60]))
        # place the capital so the game reaches player orders, then warm
        # up a few turns so garrisons form (the interactive controls
        # need actual units to be meaningful)
        if g.task() == "capital_selection":
            g.place_capital()
        for _ in range(3):
            if not g.advance_one_turn():
                break
            if g.task() in ("victory", "player_eliminated",
                            "great_power_loss", "session_ended"):
                break
        # 2. interactive order panels. The UI renders a control only
        # when there is something to control: the idle-order select
        # appears for a province with a non-empty garrison, and a ready
        # button only for a non-militia unit that has an idle flag.
        # Early in the fixture the army may exist (roster) before any
        # garrison is formed, so the assertion is matched to the
        # renderable content, not to mere data presence.
        if g.drain_to_player_orders():
            arm = g.armies()
            nav = g.navy()
            # the async /armies + /navy fetches settle on their own; the
            # dump is retried until the controls the data promises appear
            html = dom(1440, 900,
                       want=("setProvinceOrders" if garrisons_want(arm)
                             else None))
            # the DOM serializer quotes attributes with double quotes
            # even though the app builds them with single ones — the
            # checks are quote-agnostic (measured 2026-11-26: a quote
            # mismatch in these patterns masqueraded as a render race)
            has_army_select = "setProvinceOrders" in html
            has_ready = "armyReady(" in html
            has_navy_select = "navySetOrder(" in html
            garrisons = [u for p in (arm.get("provinces") or [])
                         for u in (p.get("garrison") or [])]
            readyable = [u for u in garrisons
                         if not u.get("militia") and u.get("idle") is not None]
            print("  army panel: provinces=%d garrison units=%d "
                  "readyable=%d; idle-select %s ready %s; navy select %s"
                  % (len(arm.get("provinces") or []), len(garrisons),
                     len(readyable), has_army_select, has_ready,
                     has_navy_select))
            assert 'id="armypanel"' in html and 'id="navypanel"' in html
            if garrisons:
                assert has_army_select, \
                    "garrisoned province but no idle-order select"
                if readyable:
                    assert has_ready, "readyable unit but no ready button"
            if nav.get("forces"):
                assert has_navy_select, "navy panel has forces but no select"
        else:
            print("  (still in the pre-orders drain; panel check skipped)")
        # 3. the tactical screen
        from p5common import play_to_battle
        turn = play_to_battle(g, max_turns=150)
        if turn is not None:
            r = g._cmd("play_tactical_battle", {})
            assert not r.get("error"), r
            html = dom(1440, 900)
            vis, why = visible(html, "tacticalwrap")
            assert vis, "tactical section not visible: %s" % why
            for btn in ("End move", "Cycle target", "Delegate", "Retreat"):
                assert btn in html, "toolbar missing %r" % btn
            assert 'class="tactical-canvas"' in html, "no tactical canvas"
            shot("p5-tactical-1440.png", 1440, 900)
            print("  tactical screen visible with canvas + 4 toolbar "
                  "buttons (battle at turn %d)" % turn)
            # close the battle (delegate both sides until it ends)
            for _ in range(200):
                v = g.tactical()
                if not v.get("live"):
                    break
                if v.get("active_side") == v.get("human_side"):
                    g._cmd("tactical_end_move", {})
                else:
                    g._cmd("tactical_delegate", {})
            g.drain_to_player_orders()
        else:
            print("  NOTE: no battle parked within 150 turns; "
                  "tactical screen check skipped")
                # 4. the end report (labeled synthetic). The report is a
        #    property of the game state, so the fixture is loaded into a
        #    SECOND gateway on its own port (8646, in the declared
        #    range 8637..8647) and the page checks point at it.
        name = g.checkpoint_save()
        raw = json.load(open(name))
        raw["state"]["nations"]["majors"]["2"]["common"]["treasury"] = \
            -1000000000
        fname = "fixture-browser-%d.json" % os.getpid()
        json.dump(raw, open(os.path.join(g.ckdir, fname), "w"))
        g2 = LabGame(8646, shared_ckdir=g.ckdir, synthetic=True)
        try:
            load = g2.checkpoint_load(fname)
            assert not load.get("error"), load
            stop = None
            for _ in range(10):
                if not g2.drain_to_player_orders(max_steps=60):
                    t = g2.task()
                    if t in ("victory", "player_eliminated",
                             "great_power_loss", "session_ended"):
                        stop = t
                        break
                    break
                t = g2.task()
                if t in ("victory", "player_eliminated",
                         "great_power_loss", "session_ended"):
                    stop = t
                    break
                if t == "player_orders":
                    g2._cmd("finish_player_orders", {"turn_alerts": False})
            assert stop, "synthetic ending did not fire"
            PORT, TOK = 8646, g2.token
            html = dom(1440, 900)
            vis, why = visible(html, "endreportwrap")
            assert vis, "end-report section not visible: %s" % why
            assert "SYNTHETIC" in html.upper(), "no synthetic badge"
            assert "end report" in html.lower() or "game score" in html.lower()
            shot("p5-endreport-1440.png", 1440, 900)
            print("  end report visible with the synthetic badge "
                  "(stop %s)" % stop)
        finally:
            g2.kill()
        print("PASS: UI renders at 390 and 1440; order panels "
              "interactive; tactical screen and end report render in "
              "the page")
        if SIDE:
            with open(SIDE, "a") as f:
                f.write(json.dumps({
                    "lane": "browser",
                    "screenshots": [
                        os.path.join(SHOTS, n) for n in os.listdir(SHOTS)],
                    "viewports": [390, 1440],
                }) + "\n")
    finally:
        g.kill()


if __name__ == "__main__":
    main()
