#!/usr/bin/env python3
"""P5 lane 7 (patch 0006, work item 2) — regression: a game whose
nations table lost a major must not be poisoned by ordinary play.

This lane is also the ORACLE for the patch's scope: every
reachable-and-panicking site on a normal-turn trajectory reveals
itself here with an exact file:line from the core's panic hook.
The lane FAILS (never passes) when the gateway is poisoned.

Fixture (labeled injection-only): a random game (human 2, seed 42)
at the PlayerOrders boundary with one AI major stripped the way
the core's own remove_nation_slot does (majors key removed; the
lane additionally moves its provinces to a successor and deletes
its units — the stronger of the two real elimination shapes).
Games A/B are determinism pairs from the fixture; game C also
bankrupts the human to force a game_score stop with a hole in
the majors table.

Ports: 8648, 8649 (declared for this lane).
"""
import json
import os
import sys

from p5common import LabGame

PORT = 8648
PORT_B = 8649
WARM_TURNS = 3
PLAY_TURNS = 24
BANKRUPT_HUMAN_TURNS = 20

CLOSES = {
    "deal_book": ("close_turn_deal_book", {}),
    "decade_cinematic": ("close_opening_cinematic", {}),
    "opening_cinematic": ("close_opening_cinematic", {}),
    "council_of_governors": ("close_council_of_governors", {}),
    "newspaper": ("close_newspaper", {"music": False}),
    "technology_advance": ("acknowledge_technology_report", {}),
    "trade_offer": ("answer_trade_offer", {"quantity": 0,
                                           "stop_buying": True}),
    "diplomacy_offer": ("answer_diplomacy_offer", {"accept": False}),
    "diplomacy_war_join": ("answer_diplomacy_war_join",
                           {"accept": False}),
    "post_combat_reports": ("close_post_combat_reports", {}),
    "town_naming": ("name_pending_town", {"use_suggestion": True}),
    "game_score": ("close_game_score", {}),
    "high_scores": ("close_high_scores", {}),
}
TERM = ("victory", "player_eliminated", "great_power_loss",
        "session_ended")


def check_poison(g, r, label):
    if not isinstance(r, dict):
        return
    if r.get("error") in ("poisoned", "core_panic"):
        line = None
        try:
            for l in open(g.errlog).read().splitlines():
                if "panicked at" in l:
                    line = l.strip()
        except Exception:
            pass
        print("  %s: GATEWAY POISONED: %s"
              % (label, json.dumps(r)[:220]))
        if line:
            print("  %s: core panic: %s" % (label, line))
        raise SystemExit("FAIL: core poisoned in %s; %s"
                         % (label, line or r.get("detail") or "?"))


def build_fixture(g, name):
    """Return (path, target_major, successor_major)."""
    path = g.checkpoint_save()
    raw = json.load(open(path))
    st = raw["state"]
    majors = st["nations"]["majors"]
    keys = [int(k) for k in majors]
    assert len(keys) >= 3, "need at least 3 majors, got %s" % keys
    target = next(k for k in keys if k != g.human_nation())
    succ = next((k for k in keys if k > target),
                next(k for k in keys if k != target))
    print("  fixture: removing AI major %d (successor %d); human %d; "
          "majors were %s"
          % (target, succ, g.human_nation(), keys))

    removed = majors.pop(str(target))
    succ_r = majors[str(succ)]["common"]["owned_regions"]
    for r in removed["common"]["owned_regions"]:
        if r not in succ_r:
            succ_r.append(r)
    for p in st["map"]["provinces"]:
        if p.get("owner") == target:
            p["owner"] = succ
    for t in st["map"]["tiles"]:
        if t.get("owner_nation") == target:
            t["owner_nation"] = succ
        if t.get("secondary_owner_nation") == target:
            t["secondary_owner_nation"] = succ

    def purge(d, field):
        for k in [k for k, v in d.items()
                  if isinstance(v, dict) and v.get(field) == target]:
            d.pop(k)
    purge(st["military_units"], "nation")
    purge(st["military_units"], "owner_nation")
    purge(st.get("ships", {}), "nation")
    purge(st.get("ships", {}), "owner_nation")
    for k, v in list(st.get("admirals", {}).items()):
        if isinstance(v, dict) and v.get("nation") == target:
            v["nation"] = succ

    out = os.path.join(g.ckdir, name)
    json.dump(raw, open(out, "w"))
    return out, target, succ


def load_game(port, fixture_path):
    g = LabGame(port, shared_ckdir=os.path.dirname(fixture_path))
    load = g.checkpoint_load(os.path.basename(fixture_path))
    check_poison(g, load, "load")
    assert not load.get("error"), load
    print("  loaded %s -> %s"
          % (os.path.basename(fixture_path), g.task()))
    return g


def play(g, n, label):
    """n ordinary turns with explicit finish + drain; the lane
    FAILS (SystemExit) if the gateway is poisoned at any point.
    Returns (final state digest, stop counts, terminal or
    'live')."""
    stops = {"tactical": 0, "decade": 0, "council": 0}
    term = "live"
    for i in range(n):
        t = g.task()
        if t in TERM:
            print("  %s: terminal stop %r at turn %d" % (label, t, i))
            term = t
            break
        if t == "land_battle" or t == "naval_battle":
            stops["tactical"] += 1
            check_poison(g, g._cmd("end_tactical", {}), label)
            continue
        if t not in (None, "player_orders"):
            c = CLOSES.get(t)
            if c is None:
                print("  %s: unhandled stop %r at turn %d"
                      % (label, t, i))
                raise SystemExit("FAIL: unhandled stop %r in %s"
                                 % (t, label))
            check_poison(g, g._cmd(*c), label)
            t = g.task()
        r = g._cmd("finish_player_orders", {"turn_alerts": False})
        check_poison(g, r, label)
        if not g.drain_to_player_orders():
            t = g.task()
            c = CLOSES.get(t) if t not in TERM else None
            if t in TERM:
                print("  %s: terminal stop %r at turn %d"
                      % (label, t, i))
                term = t
                break
            if c is None:
                print("  %s: drain stalled at stop %r, turn %d"
                      % (label, t, i))
                raise SystemExit("FAIL: drain stalled at %r in %s"
                                 % (t, label))
            check_poison(g, g._cmd(*c), label)
            if not g.drain_to_player_orders():
                raise SystemExit("FAIL: drain stalled twice in %s"
                                 % label)
        t = g.task()
        if t in TERM:
            term = t
            break
    return g.state_digest(), stops, term


def main():
    print("P5 lane 7: eliminated-major regression (patch 0006; "
          "INJECTION-ONLY fixtures, ports %d/%d)" % (PORT, PORT_B))
    g = LabGame(PORT)
    try:
        if g.task() == "capital_selection":
            g.place_capital()
        for _ in range(WARM_TURNS):
            if not g.advance_one_turn():
                assert g.task() == "player_orders", g.task()
        assert g.task() == "player_orders", g.task()
        fx, target, succ = build_fixture(
            g, "elim-AI-by-0006-fix-%d.json" % os.getpid())
        raw = json.load(open(fx))
        for k in raw["state"]["nations"]["majors"]:
            raw["state"]["nations"]["majors"][k]["economy"]["treasury"] = \
                1
        raw["state"]["nations"]["majors"][
            str(g.human_nation())]["economy"]["treasury"] = -2000000
        fx_b = os.path.join(g.ckdir,
                            "elim-bankrupt-human-%d.json" % os.getpid())
        json.dump(raw, open(fx_b, "w"))
    finally:
        g.kill()

    ga = load_game(PORT, fx)
    try:
        da, stops_a, term_a = play(ga, PLAY_TURNS, "A")
        print("  A: after %d turns: term=%s stops=%s"
              % (PLAY_TURNS, term_a, stops_a))
    finally:
        ga.kill()
    gb = load_game(PORT_B, fx)
    try:
        db, stops_b, term_b = play(gb, PLAY_TURNS, "B")
        print("  B: after %d turns: term=%s stops=%s"
              % (PLAY_TURNS, term_b, stops_b))
        assert (da, term_a, stops_a) == (db, term_b, stops_b), \
            "determinism pair diverged: %s vs %s" % (
                (da, term_a, stops_a), (db, term_b, stops_b))
        print("  A/B deterministic pair: MATCH (digest %s)" % da[:12])
    finally:
        gb.kill()

    gc = load_game(PORT, fx_b)
    try:
        dc, stops_c, term_c = play(gc, BANKRUPT_HUMAN_TURNS, "C")
        print("  C: term=%s stops=%s digest %s"
              % (term_c, stops_c, dc[:12]))
    finally:
        gc.kill()

    print("PASS: eliminated AI major (injection) survived %d turns "
          "of ordinary play through the guarded core sites; "
          "determinism holds; game C (bankrupt human) ended %s "
          "without poisoning"
          % (PLAY_TURNS, term_c))
    if os.environ.get("P5_SIDECAR"):
        with open(os.environ["P5_SIDECAR"], "a") as f:
            f.write(json.dumps({
                "lane": "elimination",
                "fixture": os.path.basename(fx),
                "target_major": target,
                "successor_major": succ,
                "game_a": [da, term_a, stops_a],
                "game_b": [db, term_b, stops_b],
                "game_c": [dc, term_c, stops_c],
                "deterministic": True,
            }) + "\n")


if __name__ == "__main__":
    main()
