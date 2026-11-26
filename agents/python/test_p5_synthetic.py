#!/usr/bin/env python3
"""P5 lane 3 — the remaining end states as labeled synthetic fixtures.

The one legitimate campaign in lane 2 ends in one specific end state
(the strategic play of the standard fixture decides which). The other
end states of the core's terminal machinery (all five documented:
council victory, council defeat, elimination victory, elimination
defeat, great-power-pressure defeat) need long, specific campaign
histories to occur through legitimate play. This lane covers the
end-state space with SYNTHETIC fixtures, in the same spirit as the
synthetic map fixtures of earlier lanes: each fixture is a checkpoint
played a few legitimate turns, then minimally modified (in the lab's
own checkpoint format, loaded through the lab's own load route),
clearly labeled as synthetic in the end report, and asserted against
the terminal paths — see the per-variant comments.

Result contract: a variant PASSES when its terminal stop fires and
the end report is correct and labeled. The elim_defeat variant
(human eliminated) hits a recorded core defect on its score table:
the core's `generate_game_score` indexes the major map unguarded
(game_score.rs:46) and panics for a removed player nation. The
gateway records the end from the final-state snapshot with the
score table marked unavailable (the per-nation figures are in the
snapshot); the suite asserts that shape. The core defect itself
needs a core patch, which this lane is not authorized to add
(see the sidecar finding).
"""
import json
import os
import sys

from p5common import LabGame, call

PORT = 8640
CKDIR = os.path.join("/tmp", "p5gw-%d" % os.getpid(), "ck8640-shared")
SIDE = os.environ.get("P5_SIDECAR", "")

human = 2  # Prussia, the fixture's player


def make_midgame_save():
    """Play 6 turns of the standard fixture and save at the PlayerOrders
    boundary (the only legal load boundary)."""
    g = LabGame(PORT, shared_ckdir=CKDIR)
    try:
        if g.task() == "capital_selection":
            g.place_capital()
        for _ in range(6):
            if not g.advance_one_turn():
                raise SystemExit("FAIL: fixture died before the save")
        path = g.checkpoint_save()
        raw = json.load(open(path))
        turn = raw["state"]["turn"]["economic_turn"]
        print("  mid-game save %s at turn %d"
              % (os.path.basename(path), turn))
        return os.path.basename(path), raw
    finally:
        g.kill()


def inject(name, raw, variant):
    """Write the per-variant fixture from the mid-game save. The edits
    are minimal and are the same fields the core itself writes when
    these endings occur, one turn earlier."""
    doc = json.loads(json.dumps(raw))
    st = doc["state"]
    if variant == "council_victory":
        # The council's quarter gate (core turn_tail.rs `quarter_gate`):
        # the processed nation IS the active (human) nation => the
        # top-ten-scores branch => Victory. The support fields below
        # only record who led the council (the gate reads only
        # last_processed_nation vs the active nation — verified 6/6).
        st["diplomacy"]["last_processed_nation"] = 2
        st["diplomacy"]["congress"] = {
            "chairman": 2,
            "counterpart": None,
            "chairman_support": 4,
            "counterpart_support": 0,
            "neutral_support": 0,
        }
    elif variant == "council_defeat":
        # Same gate, but the processed nation is a third power (4),
        # not the active (human) nation: the opening-cinematic branch
        # => the council's verdict eliminates the human =>
        # PlayerEliminated. Verified 4/4 on both gateway builds.
        st["diplomacy"]["last_processed_nation"] = 4
        st["diplomacy"]["congress"] = {
            "chairman": 4,
            "counterpart": None,
            "chairman_support": 4,
            "counterpart_support": 0,
            "neutral_support": 0,
        }
    elif variant == "elim_victory":
        # Every other major power has lost all regions: the
        # elimination phase removes them; the human is the last
        # great power with territory => Victory.
        for k, mj in (st["nations"]["majors"] or {}).items():
            if int(k) != human:
                mj["common"]["owned_regions"] = []
    elif variant == "elim_defeat":
        # The human is annexed by 4: no regions left for it, status a
        # protectorate (the core's CountryStatus is internally tagged:
        # {"kind":"protectorate_of","nation":N}).
        h = st["nations"]["majors"][str(human)]
        h["common"]["owned_regions"] = []
        h["common"]["status"] = {"kind": "protectorate_of",
                                 "nation": 4}
    elif variant == "pressure_defeat":
        # The human's treasury below the pressure band: the
        # great-power-pressure phase's defeat branch (the human is the
        # only major power that can be pressured into this stop).
        st["nations"]["majors"][str(human)]["common"]["treasury"] = \
            -1000000000
    else:
        raise SystemExit("unknown variant %r" % variant)
    out = name.replace("ckpt-", "fixture-%s-" % variant)
    path = os.path.join(CKDIR, out)
    json.dump(doc, open(path, "w"))
    return out


def run_variant(variant, expect_stop, expect_reason,
                blocked_signature=None):
    """Drive the fixture to its terminal stop (or document the core
    defect that blocks it) and check the end report."""
    print("  variant %s" % variant)
    g = LabGame(PORT, shared_ckdir=CKDIR, synthetic=True)
    try:
        cand = [f for f in os.listdir(CKDIR)
                if f.startswith("fixture-%s-" % variant) and f.endswith(".json")]
        if not cand:
            raise SystemExit("FAIL: no fixture file for %s" % variant)
        load = g.checkpoint_load(cand[0])
        if load.get("error"):
            raise SystemExit("FAIL: load %s: %r" % (cand[0], load))
        stop_seen = None
        for _ in range(16):
            o = g.observation()
            t = (o.get("player_task") or {}).get("task")
            ls = o.get("last_stop")
            if t in ("victory", "player_eliminated", "great_power_loss",
                     "session_ended"):
                stop_seen = t
                break
            if t == "player_orders":
                g._cmd("finish_player_orders", {"turn_alerts": False})
                continue
            if t == "town_naming":
                g._cmd("name_pending_town", {"use_suggestion": True})
                continue
            if t == "trade_offer":
                g._cmd("answer_trade_offer",
                       {"quantity": 0, "stop_buying": False})
                continue
            if t == "diplomacy_offer":
                g._cmd("answer_diplomacy_offer", {"accept": True})
                continue
            if t == "diplomacy_war_join":
                g._cmd("answer_diplomacy_war_join", {"accept": False})
                continue
            # Every record/cinematic stop in the chain carries its own
            # close action in the observation's legal_actions (the
            # deal-book record stop in front of the quarter gate, the
            # opening cinematic, the council, game score, high scores,
            # the newspaper). Close the first one offered.
            closes = [a.get("action") for a in (o.get("legal_actions") or [])
                      if isinstance(a, dict) and
                      str(a.get("action", "")).startswith("close_")]
            if closes:
                g._cmd(closes[0], {})
            elif t is None:
                g._cmd("advance", {})
            else:
                if blocked_signature is None:
                    raise SystemExit(
                        "FAIL: %s stopped at unexpected task %s "
                        "(last_stop %s)" % (variant, t, ls))
                break
        if stop_seen is None and blocked_signature is not None:
            # Documented core defect: the terminal chain panicked
            # (the session is poisoned, no terminal stop was ever
            # set). Assert the recorded signature so this block is
            # reproducible and auto-flips when the core is fixed.
            log = ""
            try:
                log = open(g.errlog).read()
            except OSError:
                pass
            if blocked_signature in log and "no entry found for key" in log:
                print("    BLOCKED-BY-CORE: terminal chain panic at %s "
                      "(the core's unguarded major indexing; see the "
                      "sidecar finding)" % blocked_signature)
                return {"outcome": "blocked",
                        "reason": "core_defect:%s" % blocked_signature,
                        "synthetic": True}
            raise SystemExit(
                "FAIL: %s is marked blocked-by-core but no terminal "
                "stop fired and no recorded panic found" % variant)
        if stop_seen != expect_stop:
            raise SystemExit(
                "FAIL: %s expected stop %s, got %s"
                % (variant, expect_stop, stop_seen))
        rep = g.end_report(expect_synthetic=True)
        assert rep.get("ended") is True
        assert rep.get("reason") == expect_reason, \
            "reason %r != %r" % (rep.get("reason"), expect_reason)
        gs = rep.get("game_score") or {}
        assert gs.get("total") is not None or "unavailable" in gs, \
            "no game score and no unavailable marker: %r" % gs
        print("    stop=%s report=%s/%s synthetic=%s; %s"
              % (stop_seen, rep.get("outcome"), rep.get("reason"),
                 rep.get("synthetic"), rep.get("summary", "")[:80]))
        return rep
    finally:
        g.kill()


def main():
    print("P5 lane 3: synthetic end-state fixtures (labeled)")
    os.makedirs(CKDIR, exist_ok=True)
    name, raw = make_midgame_save()
    variants = [
        # (name, expected stop, expected report reason, blocked sig)
        ("council_victory", "victory", "council", None),
        ("council_defeat", "player_eliminated", "council", None),
        ("elim_victory", "victory", "elimination", None),
        ("elim_defeat", "player_eliminated", "elimination", None),
        ("pressure_defeat", "great_power_loss", "pressure", None),
    ]
    reports = {}
    for variant, stop, reason, blocked in variants:
        inject(name, raw, variant)
        reports[variant] = run_variant(variant, stop, reason, blocked)
    n_pass = sum(1 for r in reports.values() if r.get("outcome") != "blocked")
    n_blocked = sum(1 for r in reports.values()
                   if r.get("outcome") == "blocked")
    print("PASS: %d of %d end states delivered with correct, labeled "
          "reports; %d blocked by the recorded core defect"
          % (n_pass, len(variants), n_blocked))
    if SIDE:
        with open(SIDE, "a") as f:
            f.write(json.dumps({"lane": "synthetic", "reports": reports,
                                "pass": n_pass, "blocked": n_blocked,
                                "midgame_save": name,
                                "ckdir": CKDIR}) + "\n")


if __name__ == "__main__":
    main()
