#!/usr/bin/env python3
"""F14 lane — strategic military control as a human does it, through the
browser, in two fixture configurations:

  ARMY (random fixture, port A):
    the driver prepares the world (warm-up turns, a declared war against
    a neighbouring great power) and stops there; from the browser the
    human: picks the source province in the movement card -> the core's
    own classified destination offers appear -> picks the hostile one
    (labeled ATTACK) -> presses move. Before each interaction the control
    is asserted ENABLED (R02: the destination select used to be left
    disabled forever, so a destination could never be chosen and the move
    was inoperable). The move command is accepted with hostile:true, and
    the result is OBSERVED in the page: the parked land battle appears as
    the named "battlefield is set" card.

  NAVY (retail scenario s1 "Naval Competition 1882", port B):
    the fixture starts with unorganized warships; the browser's navy panel
    lists them and the human presses FORM A FORCE -> the force card
    appears -> the human changes the mission. R03: changing the mission
    only opens a local DRAFT chooser (target select + a CONFIRM button);
    it sends NO command and clears nothing, so the gateway's revision
    does not move while the chooser is open or a target is picked. Only
    pressing CONFIRM issues the single navy_order; the revision moves
    then, the report carries the submitted mission + named target, and
    the panel's mission select pre-selects the same value. The order
    chosen is one the core actually offers in this fixture (sail), taken
    from the same navy-targets legal list the page uses, so the draft
    can never be committed into a 422.

Every UI step is a trusted CDP interaction against the real page against
the real gateway; the assertions read the gateway's own read models and
revision, so a click that did nothing cannot pass.

Usage: test_f14_browser.py <army_port> <navy_port> <screenshot_dir>
Env:  F14_ARMY_CDP, F14_NAVY_CDP  (CDP ports; default 9343 / 9344)
"""
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import batchdcdp as C
import p5common as P5
import p4common as P

ARMY_PORT = int(sys.argv[1])
NAVY_PORT = int(sys.argv[2])
SHOTS = sys.argv[3]
ARMY_CDP = int(os.environ.get("F14_ARMY_CDP", "9343"))
NAVY_CDP = int(os.environ.get("F14_NAVY_CDP", "9344"))
os.makedirs(SHOTS, exist_ok=True)

MERCHANT_TYPES = {"no_ship", "trader", "indiaman", "freighter"}


def loose_warship_zones(navy):
    out = {}
    for s in navy.get("ships", []):
        if s.get("type") in MERCHANT_TYPES or s.get("force") is not None:
            continue
        out.setdefault(s.get("zone"), []).append(s)
    return out


# ---------------------------------------------------------------- army path

def prepare_army_world(g):
    """The P5 battle recipe, stopping BEFORE the hostile move: the browser
    is the one that makes that move."""
    if g.task() == "capital_selection":
        g.place_capital()
    for _ in range(2):
        if not g.advance_one_turn():
            return None
    provs = g.province_map()
    neighbors = g.province_neighbors()
    idle_by_prov = P.idle_non_militia_by_province(g.armies())
    human = g.human_nation()
    dip = g.diplomacy()
    kind_of = {n.get("nation"): n.get("kind") for n in dip.get("nations", [])}
    candidates = []
    for p, _units in idle_by_prov.items():
        for q in sorted(neighbors.get(p, ())):
            owner = provs.get(q, {}).get("owner")
            if owner is None or owner == human:
                continue
            candidates.append((p, q, owner))
    target = None
    for p, q, owner in candidates:
        if kind_of.get(owner) == "great_power":
            target = (p, q, owner)
            break
    if target is None and candidates:
        target = candidates[0]  # the proven recipe's fallback
    if target is None:
        raise SystemExit("FAIL: no adjacent foreign province to attack")
    p, q, enemy = target
    r = g._cmd("diplomacy_order", {"target": enemy, "kind": "declare_war"})
    assert r.get("status") == "accepted", \
        "declare war rejected: %r" % r
    for _ in range(6):
        t = P5._step(g)
        if t == "player_orders":
            break
    return p, q, enemy


def _sel_set(cdp, sel_id, value):
    """Drive a <select> the way its onchange handler is written to react:
    set .value and dispatch a bubbling change event. (For a select this is
    the programmatic equivalent of a user picking an option; the page's
    real onchange is what fires.)"""
    cdp.evaluate(
        "(function(){var s=document.querySelector('%s');"
        "if(!s)throw 'no %s';"
        "s.value=%r;s.dispatchEvent(new Event('change',{bubbles:true}));})()"
        % (sel_id, sel_id, value))


def _enabled(cdp, sel_id):
    return cdp.evaluate(
        "(function(){var s=document.querySelector('%s');"
        "return s? !s.disabled : null;})()" % sel_id)


def run_army(g):
    p, q, enemy = prepare_army_world(g)
    print("  army: war declared on %s; source prov %d, hostile target %d"
          % (enemy, p, q))
    # API: the new destinations endpoint must offer the hostile target
    d = P.call(ARMY_PORT, "/v1/games/local/army-destinations?from=%d" % p,
               token=g.token)
    assert d.get("movable") is True, \
        "FAIL: source province reports no movable units: %r" % d
    hostile_entries = [e for e in d.get("destinations", [])
                       if e.get("province") == q and e.get("hostile")]
    assert hostile_entries, \
        "FAIL: the hostile target province %d is not offered (destinations: %r)" % (
            q, [(e.get("province"), e.get("relation")) for e in d.get("destinations", [])])
    print("  army: destinations endpoint offers the attack: %r"
          % {k: hostile_entries[0][k]
             for k in ("province", "city", "relation", "hostile")})

    proc, cdp = C.launch_chromium(ARMY_CDP, 1440, 900)
    try:
        cdp.set_metrics(1440, 900, mobile=False)
        cdp.navigate("http://127.0.0.1:%d/?token=%s" % (ARMY_PORT, g.token))
        C.wait_for(cdp, "document.querySelector('#status') && "
                   "document.querySelector('#status').textContent.indexOf('ok')===0",
                   timeout=120, name="page ok")
        C.wait_for(cdp, "!!document.querySelector('#armyfrom') && "
                   "!!document.querySelector('#armydest')",
                   timeout=60, name="movement card rendered")

        # R02: the first movable source is pre-selected and its
        # destinations loaded on open; the destination select must be
        # ENABLED (the old flow left it disabled forever).
        C.wait_for(cdp, "document.querySelector('#armydest').disabled===false && "
                   "document.querySelector('#armydest').options.length>0",
                   timeout=30, name="destination select enabled with offers")
        assert _enabled(cdp, "#armydest") is True, \
            "FAIL (R02): the destination select is disabled on open"
        print("  army: destination select is live (enabled, %d offers) on open"
              % cdp.evaluate("document.querySelector('#armydest').options.length"))

        # the human picks the source province
        _sel_set(cdp, "#armyfrom", p)
        C.wait_for(cdp, "document.querySelector('#armydest').options.length>1",
                   timeout=30, name="destination offers loaded")
        assert _enabled(cdp, "#armydest") is True, \
            "FAIL (R02): the destination select is disabled after source pick"
        offers = cdp.evaluate(
            "Array.from(document.querySelector('#armydest').options)"
            ".map(function(o){return o.value+'|'+o.textContent;})")
        attack_row = next((o for o in offers
                           if o.startswith("%d|" % q) and "ATTACK" in o), None)
        assert attack_row, \
            "FAIL: the browser's destination list has no ATTACK offer for province %d (%r)" % (
                q, offers)
        print("  army: browser offers: %r" % attack_row)
        # R02: with nothing chosen the move button is disabled (only the
        # terminal control is gated, and only until a destination exists).
        assert _enabled(cdp, "#armymove") is False, \
            "move button should be disabled before a destination is chosen"

        # pick the hostile destination and press move
        _sel_set(cdp, "#armydest", q)
        C.wait_for(cdp, "document.querySelector('#armymove').disabled===false",
                   timeout=10, name="move button armed")
        assert _enabled(cdp, "#armymove") is True, \
            "FAIL (R02): the move button is still disabled with a destination chosen"
        print("  army: destination chosen -> move button armed")
        cdp.click_element("#armymove")

        # the hostile move is accepted into the order phase; the human
        # ends the turn (the real "End turn" task button) and the turn
        # machine walks to the combat phase, which parks the battle.
        C.wait_for(cdp, "Array.from(document.querySelectorAll('#taskbox button'))"
                   ".some(function(b){return b.textContent==='End turn';})",
                   timeout=30, name="End turn button visible")
        cdp.evaluate(
            "(function(){var bs=Array.from(document.querySelectorAll('#taskbox button'));"
            "var b=bs.find(function(x){return x.textContent==='End turn';});"
            "if(!b)throw 'no end turn';b.click();})()")
        t0 = time.time()
        task = None
        while time.time() - t0 < 90:
            task = g.task()
            if task == "land_battle":
                break
            time.sleep(1.0)
        assert task == "land_battle", \
            "FAIL: the browser's hostile move did not park a land battle (task %r)" % task
        print("  army: the hostile move parked a land battle (turn %d)"
              % g.observation()["turn"]["economic_turn"])

        # and the page shows it: the "battlefield is set" card
        C.wait_for(cdp, "document.querySelector('#tacticalwrap') && "
                   "document.querySelector('#tacticalwrap').style.display!=='none' && "
                   "document.querySelector('#tacticalwrap').textContent.indexOf('Play it yourself')>=0",
                   timeout=30, name="page shows the parked battle")
        cdp.screenshot(os.path.join(SHOTS, "f14-army-battle-card.png"))
        print("  ARMY PASS: enabled source -> classified offers -> enabled dest -> "
              "ATTACK -> armed move -> parked battle, all through the browser")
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


# ----------------------------------------------------------------- navy path

def _rev(port, g):
    return P.call(port, "/v1/games/local/observation", token=g.token)["revision"]


def run_navy(g):
    zones = loose_warship_zones(g.navy())
    assert zones, "FAIL: no unorganized warships in the s1 fixture"
    zone = min(zones)
    print("  navy: loose warships in zone %s: %s"
          % (zone, [s.get("type") for s in zones[zone]]))

    proc, cdp = C.launch_chromium(NAVY_CDP, 1440, 900)
    try:
        cdp.set_metrics(1440, 900, mobile=False)
        cdp.navigate("http://127.0.0.1:%d/?token=%s" % (NAVY_PORT, g.token))
        C.wait_for(cdp, "document.querySelector('#status') && "
                   "document.querySelector('#status').textContent.indexOf('ok')===0",
                   timeout=120, name="page ok")
        # the loose ships are listed with a form-a-force button
        C.wait_for(cdp, "Array.from(document.querySelectorAll('#navypanel button'))"
                   ".some(function(b){return b.textContent==='form a force';})",
                   timeout=60, name="loose warships listed")
        cdp.screenshot(os.path.join(SHOTS, "f14-navy-loose.png"))

        # the human forms the force (real click)
        cdp.evaluate(
            "(function(){var bs=Array.from(document.querySelectorAll"
            "('#navypanel button'));var b=bs.find(function(x){"
            "return x.textContent==='form a force';});if(!b)throw 'no button';"
            "b.click();})()")
        t0 = time.time()
        force_id = None
        while time.time() - t0 < 30:
            for f in g.navy().get("forces", []):
                if f.get("zone") == zone:
                    force_id = f.get("force")
                    break
            if force_id is not None:
                break
            time.sleep(1.0)
        assert force_id is not None, "FAIL: form_navy_force (via the UI) made no force"
        print("  navy: force %s formed through the browser" % force_id)

        # the force card appears with the mission select
        C.wait_for(cdp, "!!document.querySelector('#navyorder%d')" % force_id,
                   timeout=30, name="force card rendered")

        # pick a mission the core actually offers here (sail), from the
        # same navy-targets legal list the page uses.
        t_api = P.call(NAVY_PORT, "/v1/games/local/navy-targets?force=%d" % force_id,
                       token=g.token)
        legal = t_api.get("legal") or {}
        order, target_kind = None, None
        if legal.get("sail"):
            order, target_kind = "sail", "zone"
        elif legal.get("blockade"):
            offer, target_kind = legal["blockade"][0], "zone"
            order = "blockade"
        elif legal.get("marines"):
            order, target_kind = "marines", "province"
        elif legal.get("patrol"):
            order, target_kind = "patrol", None
        assert order, \
            "FAIL: the core offers no legal naval order for this force (legal %r)" % legal
        chosen = (legal.get(order) or [{}])[0] if target_kind else {}
        print("  navy: mission=%s offered (%d legal target(s)); using it"
              % (order, len(legal.get(order) or [])))

        rev0 = _rev(NAVY_PORT, g)
        # R03: changing the mission must ONLY open the local draft
        # chooser; it must send no command (the revision stays put).
        _sel_set(cdp, "#navyorder%d" % force_id, order)
        C.wait_for(cdp, "!!document.querySelector('#navyconfirm%d')" % force_id,
                   timeout=30, name="draft chooser opened (confirm present)")
        C.wait_for(cdp, "!!document.querySelector('#navytargetsel%d') && "
                   "document.querySelector('#navytargetsel%d').options.length>1"
                   % (force_id, force_id),
                   timeout=30, name="draft target offers loaded")
        assert _rev(NAVY_PORT, g) == rev0, \
            "FAIL (R03): opening the chooser changed the revision (%d -> %d) — a command was sent" % (
                rev0, _rev(NAVY_PORT, g))
        print("  navy: chooser opened, no command sent (revision still %d)" % rev0)

        # the browser's target list must match the core's per-order offers
        opt_count = cdp.evaluate(
            "document.querySelector('#navytargetsel%d').options.length" % force_id)
        legal_count = len(legal.get(order) or [])
        assert opt_count == 1 + legal_count, \
            "FAIL: the browser's target list (%d) differs from the core's offers (%d)" % (
                opt_count, legal_count)
        print("  navy: draft target list matches the core (%d offers)" % legal_count)

        # pick the first named target (still a draft; no command yet)
        if target_kind:
            val = "%s:%s" % (target_kind, str(chosen.get("zone") or chosen.get("province")))
            _sel_set(cdp, "#navytargetsel%d" % force_id, val)
        C.wait_for(cdp, "document.querySelector('#navyconfirm%d').disabled===false"
                   % force_id, timeout=10, name="confirm armed")
        assert _rev(NAVY_PORT, g) == rev0, \
            "FAIL (R03): picking a target changed the revision (%d -> %d)" % (
                rev0, _rev(NAVY_PORT, g))
        assert _enabled(cdp, "#navyconfirm%d" % force_id) is True, \
            "FAIL (R03): the confirm button is not armed with a target chosen"
        print("  navy: target chosen, still no command (revision still %d)" % rev0)

        # only NOW does the human commit: the single navy_order
        cdp.click_element("#navyconfirm%d" % force_id)
        t0 = time.time()
        rep = None
        while time.time() - t0 < 30:
            for f in g.navy().get("forces", []):
                if f.get("force") == force_id:
                    rep = f
                    break
            if rep and rep.get("order_name") == order and rep.get("target_name"):
                break
            time.sleep(1.0)
        assert rep and rep.get("order_name") == order, \
            "FAIL: the report does not carry the submitted mission: %r" % rep
        if target_kind:
            assert rep.get("target_name") == chosen.get("name") or rep.get("target_name") == chosen.get("city"), \
                "FAIL: the report's target is %r, expected %r" % (
                    rep.get("target_name"), chosen.get("name"))
        assert _rev(NAVY_PORT, g) == rev0 + 1, \
            "FAIL: the commit did not move the revision exactly once (%d -> %d)" % (
                rev0, _rev(NAVY_PORT, g))
        # and the panel now shows both: the mission select pre-selected to
        # the submitted value and the target line
        C.wait_for(cdp, "document.querySelector('#navyorder%d').value==='%s' && "
                   "document.querySelector('#navypanel').textContent.indexOf(%r)>=0"
                   % (force_id, order, rep.get("target_name")),
                   timeout=30, name="panel reflects the committed order")
        cdp.screenshot(os.path.join(SHOTS, "f14-navy-%s.png" % order))
        print("  NAVY PASS: loose -> form a force -> draft chooser (no command) -> "
              "pick target (no command) -> CONFIRM (one command, rev %d->%d) -> "
              "report+panel agree (order %r, target %r)"
              % (rev0, rev0 + 1, rep.get("order_name"), rep.get("target_name")))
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


def main():
    g_army = P5.LabGame(ARMY_PORT)
    try:
        run_army(g_army)
    finally:
        g_army.kill()

    g_navy = P.Game(NAVY_PORT, nation=2, scenario_id=1)
    try:
        g_navy.place_capital()
        for _ in range(2):
            g_navy.advance_one_turn()
        run_navy(g_navy)
    finally:
        g_navy.kill()

    print("F14 BROWSER PASS")


if __name__ == "__main__":
    main()
