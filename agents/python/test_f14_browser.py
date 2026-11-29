#!/usr/bin/env python3
"""F14 lane — strategic military control as a human does it, through the
browser, in two fixture configurations:

  ARMY (random fixture, Prussia/42, port A):
    the driver prepares the world (warm-up turns, a declared war against
    a neighbouring great power) and stops there; from the browser the
    human: picks the source province in the movement card -> the core's
    own classified destination offers appear (the hostile one labeled
    ATTACK with the enemy's name) -> picks it -> presses move. The
    command is accepted with hostile:true (the flag the old UI never
    sent), and the result is OBSERVED in the page: the parked land
    battle appears as the named "battlefield is set" card.

  NAVY (retail scenario s1 "Naval Competition 1882", Prussia, port B):
    the fixture starts with unorganized warships; the browser's navy
    panel lists them and the human presses FORM A FORCE (the command
    with no browser caller before) -> the force card appears -> the
    human changes the mission to blockade -> the core's reachable
    targets load -> picks a named zone -> the submitted order comes back
    in the report with order_name "blockade" and the zone's display
    name, and the panel's mission select pre-selects the same value
    (the numeric-vs-string mismatch that always read back as "sail").

Every UI step is a trusted CDP click/change event against the real page
against the real gateway; the assertions read the gateway's own read
models, so a click that did nothing cannot pass.

Usage: test_f14_browser.py <army_port> <navy_port> <screenshot_dir>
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


def run_army(g, dbg):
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

    proc, cdp = C.launch_chromium(dbg, 1440, 900)
    try:
        cdp.set_metrics(1440, 900, mobile=False)
        cdp.navigate("http://127.0.0.1:%d/?token=%s" % (ARMY_PORT, g.token))
        C.wait_for(cdp, "document.querySelector('#status') && "
                   "document.querySelector('#status').textContent.indexOf('ok')===0",
                   timeout=120, name="page ok")
        C.wait_for(cdp, "!!document.querySelector('#armyfrom')",
                   timeout=60, name="movement card rendered")

        # the human picks the source province
        cdp.evaluate(
            "(function(){var s=document.querySelector('#armyfrom');"
            "s.value=%d;s.dispatchEvent(new Event('change',{bubbles:true}));"
            "})()" % p)
        C.wait_for(cdp, "document.querySelector('#armydest') && "
                   "document.querySelector('#armydest').options.length>1",
                   timeout=30, name="destination offers loaded")
        offers = cdp.evaluate(
            "Array.from(document.querySelector('#armydest').options)"
            ".map(function(o){return o.value+'|'+o.textContent;})")
        attack_row = next((o for o in offers
                           if o.startswith("%d|" % q) and "ATTACK" in o), None)
        assert attack_row, \
            "FAIL: the browser's destination list has no ATTACK offer for province %d (%r)" % (
                q, offers)
        print("  army: browser offers: %r" % attack_row)

        # pick the hostile destination and press move
        cdp.evaluate(
            "(function(){var s=document.querySelector('#armydest');"
            "s.value=%d;s.dispatchEvent(new Event('change',{bubbles:true}));"
            "})()" % q)
        cdp.click_element("#armymove")

        # the hostile move is accepted into the order phase; the human
        # now ends the turn (the real "End turn" task button) and the
        # turn machine walks to the combat phase, which parks the battle.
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
        print("  ARMY PASS: source -> classified offers -> ATTACK -> move -> "
              "parked battle, all through the browser")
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

def run_navy(g, dbg):
    zones = loose_warship_zones(g.navy())
    assert zones, "FAIL: no unorganized warships in the s1 fixture"
    zone = min(zones)
    print("  navy: loose warships in zone %s: %s"
          % (zone, [s.get("type") for s in zones[zone]]))

    proc, cdp = C.launch_chromium(dbg, 1440, 900)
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
        # change the mission to blockade: the reachable targets load
        cdp.evaluate(
            "(function(){var s=document.querySelector('#navyorder%d');"
            "s.value='blockade';s.dispatchEvent(new Event('change',{bubbles:true}));"
            "})()" % force_id)
        C.wait_for(cdp, "document.querySelector('#navytargetsel%d') && "
                   "document.querySelector('#navytargetsel%d').options.length>1" % (force_id, force_id),
                   timeout=30, name="targets loaded")
        # what the core offered (same API the page called):
        t_api = P.call(NAVY_PORT, "/v1/games/local/navy-targets?force=%d" % force_id,
                       token=g.token)
        zone_offers = t_api.get("zones") or []
        prov_offers = t_api.get("provinces") or []
        assert zone_offers or prov_offers, \
            "FAIL: the core offered no reachable targets for the force"
        opt_count = cdp.evaluate(
            "document.querySelector('#navytargetsel%d').options.length" % force_id)
        assert opt_count == 1 + len(zone_offers) + len(prov_offers), \
            "FAIL: the browser's target list (%d) differs from the core's offers (%d zones + %d provinces)" % (
                opt_count, len(zone_offers), len(prov_offers))
        print("  navy: mission=blockade; core offers %d zone(s) + %d province(s); "
              "the browser list matches" % (len(zone_offers), len(prov_offers)))

        # pick the first named zone target (the browser's options[1])
        if zone_offers:
            chosen = zone_offers[0]
            kind, cval = "zone", str(chosen["zone"])
        else:
            chosen = prov_offers[0]
            kind, cval = "province", str(chosen["province"])
        cdp.evaluate(
            "(function(){var s=document.querySelector('#navytargetsel%d');"
            "s.value=%r;s.dispatchEvent(new Event('change',{bubbles:true}));"
            "})()" % (force_id, "%s:%s" % (kind, cval)))
        t0 = time.time()
        rep = None
        while time.time() - t0 < 30:
            for f in g.navy().get("forces", []):
                if f.get("force") == force_id:
                    rep = f
                    break
            if rep and rep.get("order_name") == "blockade" and rep.get("target_name"):
                break
            time.sleep(1.0)
        assert rep and rep.get("order_name") == "blockade", \
            "FAIL: the report does not carry the submitted mission: %r" % rep
        assert rep.get("target_name") == chosen.get("name"), \
            "FAIL: the report's target is %r, expected %r" % (
                rep.get("target_name"), chosen.get("name"))
        # and the panel now shows both: the select pre-selected to the
        # submitted mission (the numeric-vs-string fix) and the target line
        C.wait_for(cdp, "document.querySelector('#navyorder%d').value==='blockade' "
                   "&& document.querySelector('#navypanel').textContent.indexOf(%r)>=0"
                   % (force_id, chosen.get("name")),
                   timeout=30, name="panel reflects the submitted order")
        cdp.screenshot(os.path.join(SHOTS, "f14-navy-blockade.png"))
        print("  NAVY PASS: loose -> form a force -> mission -> named target -> "
              "report and panel agree (order_name %r, target %r)"
              % (rep.get("order_name"), rep.get("target_name")))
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
        run_army(g_army, 9361)
    finally:
        g_army.kill()

    g_navy = P.Game(NAVY_PORT, nation=2, scenario_id=1)
    try:
        g_navy.place_capital()
        for _ in range(2):
            g_navy.advance_one_turn()
        run_navy(g_navy, 9362)
    finally:
        g_navy.kill()

    print("F14 BROWSER PASS")


if __name__ == "__main__":
    main()
