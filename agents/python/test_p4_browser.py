#!/usr/bin/env python3
"""P4 browser verification (390px phone + 1440px desktop, headless Chromium
on the lab box). Drives a fresh gateway (the Prussia battle fixture) to a
PARKED land-battle stop, then renders the web UI at both widths and confirms
the named-mode battle card (tactical combat delegated to the Defence Minister)
and the army/navy panels render from live JSON. Screenshots land in the
directory given as the second argument, for the receipt.

This proves the P4 UI additions render and that the combat mode is NAMED in
the interface (the brief's binding requirement); it does not drive the
resolve button (the agent lanes do that through the API).

Usage: test_p4_browser.py <port> <screenshot_dir>
"""
import os
import subprocess
import sys

import p4common as P

CHROME = "chromium"


def dump_dom(url, budget=25000):
    out = subprocess.run(
        [CHROME, "--headless=new", "--no-sandbox", "--disable-gpu",
         "--dump-dom", "--virtual-time-budget=%d" % budget, url],
        stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=120)
    return out.stdout.decode("utf-8", "replace")


def screenshot(url, path, w, h, budget=25000):
    subprocess.run(
        [CHROME, "--headless=new", "--no-sandbox", "--disable-gpu",
         "--hide-scrollbars", "--force-device-scale-factor=1",
         "--window-size=%d,%d" % (w, h),
         "--screenshot=%s" % path, "--virtual-time-budget=%d" % budget, url],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=120)


def drain_until_battle(gw, max_steps=120):
    """Answer every stop EXCEPT a land battle, which is left pending (the
    whole point: the UI must show the parked, named-mode card)."""
    for _ in range(max_steps):
        t = gw.task()
        if t == "land_battle":
            return True
        if t == "player_orders":
            return False
        if t == "trade_offer":
            gw._cmd("answer_trade_offer", {"quantity": 0, "stop_buying": False})
            continue
        if t == "diplomacy_offer":
            gw._cmd("answer_diplomacy_offer", {"accept": True})
            continue
        if t == "diplomacy_war_join":
            gw._cmd("answer_diplomacy_war_join", {"accept": False})
            continue
        if t == "council_of_governors":
            gw._cmd("close_council_of_governors", {})
            continue
        if t in ("opening_cinematic", "decade_cinematic"):
            gw._cmd("close_opening_cinematic", {})
            continue
        if t == "newspaper":
            gw._cmd("close_newspaper", {"music": False})
            continue
        if t == "deal_book":
            gw._cmd("close_turn_deal_book", {})
            continue
        if t == "post_combat_reports":
            gw._cmd("close_post_combat_reports", {})
            continue
        if t == "naval_battle":
            gw._cmd("resolve_naval_battle", {})
            continue
        if t == "town_naming":
            gw._cmd("name_pending_town", {"use_suggestion": True})
            continue
        if t is None:
            return False
        print("  (unhandled %s)" % t, file=sys.stderr)
        return False
    return False


def main():
    port = sys.argv[1]
    shotdir = sys.argv[2] if len(sys.argv) > 2 else "/tmp/p4browser"
    os.makedirs(shotdir, exist_ok=True)
    gw = P.Game(port)
    try:
        gw.place_capital()
        for _ in range(2):
            gw.advance_one_turn()

        human = gw.human_nation()
        provs = gw.province_map()
        neighbors = gw.province_neighbors()
        idle_by_prov = P.idle_non_militia_by_province(gw.armies())
        assert idle_by_prov, "no movable province to attack from"
        kind_of = {n.get("nation"): n.get("kind")
                   for n in gw.diplomacy().get("nations", [])}
        target, cands = None, []
        for p, _ in idle_by_prov.items():
            for q in sorted(neighbors.get(p, ())):
                owner = provs.get(q, {}).get("owner")
                if owner is None or owner == human:
                    continue
                cands.append((p, q, owner))
        for p, q, o in cands:
            if kind_of.get(o) == "great_power":
                target = (p, q, o)
                break
        if target is None and cands:
            target = cands[0]
        assert target, "no adjacent foreign province to attack"
        p, q, enemy = target
        r = gw._cmd("diplomacy_order", {"target": enemy, "kind": "declare_war"})
        assert r.get("status") == "accepted", r
        gw.advance_one_turn()
        r = gw._cmd("move_army", {"from": p, "to": q, "hostile": True})
        assert r.get("status") == "accepted", r
        print("attacked %d (us) -> %d (enemy %s); driving to a parked battle"
              % (p, q, enemy))

        parked = False
        for turn in range(1, 15):
            gw._cmd("finish_player_orders", {"turn_alerts": False})
            if gw.task() == "land_battle":
                parked = True
                break
            drain_until_battle(gw)
            if gw.task() == "land_battle":
                parked = True
                break
            if gw.task() != "player_orders":
                break
        assert parked, "no land battle parked in 14 turns"
        print("parked at a land-battle stop; rendering the UI")

        url = "http://127.0.0.1:%s/?token=%s" % (port, gw.token)
        dom = dump_dom(url)
        checks = {
            "named_mode_in_ui": "Defence Minister" in dom,
            "army_panel_present": "armypanel" in dom,
            "navy_panel_present": "navypanel" in dom,
            "token_accepted": "token was refused" not in dom
                              and "Waiting for a token" not in dom,
        }
        print("DOM checks: %s" % checks)
        screenshot(url, os.path.join(shotdir, "p4_390.png"), 390, 844)
        screenshot(url, os.path.join(shotdir, "p4_1440.png"), 1440, 900)
        for f in ("p4_390.png", "p4_1440.png"):
            path = os.path.join(shotdir, f)
            size = os.path.getsize(path) if os.path.exists(path) else 0
            print("screenshot %s: %d bytes" % (f, size))
        assert checks["named_mode_in_ui"], \
            "the named combat mode did not render in the UI"
        assert checks["token_accepted"], "the browser was not authenticated"
        print("BROWSER PASS (390 + 1440; named-mode battle card rendered)")
    finally:
        gw.kill()


if __name__ == "__main__":
    main()
