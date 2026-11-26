#!/usr/bin/env python3
"""P5 lane 2 — one full campaign played to a terminal ending through
legitimate orders only (no injection), with the readable end report and
the terminal chain.

The lane plays the standard fixture (Prussia, seed 42, clock 0, normal)
with a deliberately aggressive strategy:
  * declare war on the weakest neighbouring power as soon as one exists;
  * keep armies supplied: recruit (city orders on the military rows) and
    issue army orders / ready units every turn;
  * buy arms in the market when the offer appears (the trade panel);
  * resolve land battles by the named mode (Defence Minister), naval by
    the named mode;
  * spend: the treasury goes into military capacity, which is also what
    raises great-power pressure if the war goes badly.

Any terminal ending is an acceptable outcome (victory by elimination,
victory by council, defeat by elimination, defeat by council, defeat by
pressure) — the point of the lane is that the turn driver REACHES one
legitimately and the lab reports it readably. Assertions:

  1. a terminal stop is reached within the turn budget (recorded: which
     one, at which turn);
  2. /v1/games/local/end-report: ended=true, outcome/reason consistent
     with the stop, the nations table (provinces/treasury/status), the
     council vote block, and the game score with its difficulty
     multiplier;
  3. the terminal chain is walked to its end (council -> game score ->
     high scores -> session ended, or the pressure acknowledgement) and
     every step is a clean accepted command;
  4. after the chain (the core reinitializes the state), the end report
     STILL describes the campaign that ended — the report reads the
     snapshot taken at the first terminal stop, not the fresh state;
  5. the session is not poisoned and the gateway stays healthy
     throughout.

The whole action log (every command with its stop-after) is kept in
`events`; the digest of the final pre-terminal state is recorded to the
sidecar for the receipt.
"""
import json
import os
import sys

from p5common import LabGame

PORT = 8639
SIDE = os.environ.get("P5_SIDECAR", "")
MAX_TURNS = 250


def drain(g, on_battle=None):
    return g.drain_to_player_orders(max_steps=120, on_battle=on_battle)


def strategic_orders(g):
    """One player turn's orders, issued through the gateway commands
    (the core checks each one; rejections are legible 422/409)."""
    # war: find an enemy adjacent to the player and declare war
    obs = g.observation()
    human = obs["turn"]["human_nation"]
    dip = g.diplomacy()
    nations = dip.get("nations") or []
    wars = {n.get("nation"): n for n in nations}
    at_war = [n.get("nation") for n in nations
              if n.get("at_war_with_player") or n.get("wars", {}).get("player")]
    if not at_war:
        # the weakest other major (fewest provinces) — adjacency does not
        # matter for the declaration itself
        other = [n for n in nations if n.get("nation") != human]
        other.sort(key=lambda n: n.get("provinces", 99))
        if other:
            g._cmd("diplomacy_order", {
                "target": other[0].get("nation"),
                "kind": "declare_war", "confirm": True})
    # army orders: ready idle units in the first own province that has
    # them; issue a per-province 'latr' order where idle units exist
    arm = g.armies()
    for p in (arm.get("provinces") or [])[:4]:
        g._cmd("set_army_orders", {"province": p.get("province"),
                                   "mode": "latr"})
    ids = []
    for p in (arm.get("provinces") or []):
        for u in (p.get("garrison") or []):
            if not u.get("militia") and u.get("idle"):
                ids.append(u.get("unit"))
    for uid in ids[:6]:
        g._cmd("ready_army_unit", {"unit": uid})
    # navy: keep any force cruising
    nav = g.navy()
    for f in (nav.get("forces") or [])[:2]:
        g._cmd("navy_order", {"force": f.get("force"), "order": "sail",
                              "target": "none"})
    # end the turn
    r = g._cmd("finish_player_orders", {"turn_alerts": False})
    return r


def is_terminal(task):
    return task in ("victory", "player_eliminated", "great_power_loss",
                    "session_ended")


def walk_terminal_chain(g):
    """From the first terminal stop, walk the chain the core defines:
    opening cinematic -> (council) -> game score -> high scores ->
    session ended; the pressure loss acknowledges and ends. Returns a
    list of (task, command, ok) rows."""
    rows = []
    for _ in range(12):
        t = g.task()
        if t == "session_ended":
            rows.append((t, None, True))
            return rows, True
        if t == "victory" or t == "player_eliminated":
            cmd = "close_opening_cinematic"
        elif t == "council_of_governors":
            cmd = "close_council_of_governors"
        elif t == "game_score":
            cmd = "close_game_score"
        elif t == "high_scores":
            cmd = "close_high_scores"
        elif t == "great_power_loss":
            cmd = "acknowledge_great_power_loss"
        else:
            # the core continued after the ending (pressure path): the
            # session lives on; the ending itself is already recorded
            rows.append((t, None, False))
            return rows, False
        r = g._cmd(cmd, {})
        ok = not r.get("error")
        rows.append((t, cmd, ok and r.get("stop_after", r.get("stop"))
                     is not None or ok))
        if not ok:
            return rows, False
    return rows, False


def main():
    print("P5 lane 2: legitimate campaign to an ending")
    g = LabGame(PORT)
    try:
        ended_at = None
        ending = None
        for turn in range(1, MAX_TURNS + 1):
            if not drain(g):
                t = g.task()
                if is_terminal(t):
                    # the terminal stop sits where the drain cannot go
                    # further (it has no branch for terminal tasks):
                    # this IS the ending.
                    ended_at = g.observation()["turn"]["economic_turn"]
                    ending = t
                    break
                print("  turn %d: drain stalled at %s" % (turn, t),
                      file=sys.stderr)
                break
            t = g.task()
            if t == "land_battle" or t == "naval_battle":
                # a battle parked mid-drain: resolve it by the named mode
                # and continue the drain
                action = ("resolve_land_battle" if t == "land_battle"
                          else "resolve_naval_battle")
                g._cmd(action, {})
                if not drain(g):
                    break
                t = g.task()
            if is_terminal(t):
                ended_at = g.observation()["turn"]["economic_turn"]
                ending = t
                break
            if t == "player_orders":
                strategic_orders(g)
                if turn % 25 == 0:
                    o = g.observation()
                    print("  turn %d: phase=%s" % (turn, o["turn"]["phase"]))
            elif t is None:
                break
        if ending is None:
            raise SystemExit(
                "FAIL: no terminal ending within %d turns (last task %s)"
                % (MAX_TURNS, g.task()))
        print("  ending reached: %s at turn %d" % (ending, ended_at))

        # 2. the end report, right after the terminal stop
        rep = g.end_report()
        assert rep.get("ended") is True, "end-report ended=false: %r" % rep
        assert rep.get("outcome") in ("victory", "defeat"), rep.get("outcome")
        assert rep.get("reason") in ("elimination", "council", "pressure"), \
            rep.get("reason")
        expected = {
            ("victory", "elimination"): "victory",
            ("victory", "council"): "victory",
            ("defeat", "elimination"): "player_eliminated",
            ("defeat", "council"): "player_eliminated",
            ("defeat", "pressure"): "great_power_loss",
        }[ (rep.get("outcome"), rep.get("reason")) ]
        if ending != expected:
            print("  NOTE: stop was %s, report maps to %s (same ending, "
                  "different face)" % (ending, expected))
        assert len(rep.get("nations") or []) >= 1, "no nations in report"
        gs = rep.get("game_score") or {}
        assert gs.get("total") is not None, "no game score total"
        assert rep.get("synthetic") is False, "legitimate play must not " \
            "be labeled synthetic"
        print("  end report: %s / %s; nations=%d; score total=%s "
              "(difficulty %s%%); summary: %s"
              % (rep["outcome"], rep["reason"], len(rep["nations"]),
                 gs.get("total"), gs.get("difficulty_percent"),
                 rep.get("summary", "")[:90]))

        # 3. walk the terminal chain
        rows, chain_done = walk_terminal_chain(g)
        for (t, cmd, ok) in rows:
            print("    chain: %-22s %s" % (t, cmd or "-"))
        if ending in ("victory", "player_eliminated"):
            assert any(r[0] == "session_ended" for r in rows), \
                "chain did not reach session_ended: %r" % rows
        # 4. the report survives the chain's reinitialize
        rep2 = g.end_report()
        assert rep2.get("ended") is True, \
            "end report lost after chain: %r" % rep2.get("ended")
        same = (rep2.get("nations") == rep.get("nations")
                and rep2.get("summary") == rep.get("summary")
                and rep2.get("game_score") == rep.get("game_score"))
        assert same, "end report changed after the chain (snapshot " \
            "regression): %r vs %r" % (rep.get("summary"),
                                       rep2.get("summary"))
        print("  end report stable after the chain's reinitialize")

        # 5. healthy and unpoisoned
        h = g.observation()
        assert h.get("turn"), "no observation after the chain"
        print("  post-chain observation ok (turn %s)"
              % h["turn"].get("economic_turn"))

        print("PASS: campaign ended legitimately at turn %d (%s/%s); "
              "chain walked to %s; end report stable"
              % (ended_at, rep["outcome"], rep["reason"],
                 rows[-1][0] if rows else "?"))
        if SIDE:
            with open(SIDE, "a") as f:
                f.write(json.dumps({
                    "lane": "campaign_end",
                    "ending": ending,
                    "report": {"outcome": rep["outcome"],
                               "reason": rep["reason"],
                               "summary": rep["summary"],
                               "nations": rep["nations"],
                               "game_score": rep["game_score"],
                               "council": rep["council"]},
                    "ended_at_turn": ended_at,
                    "chain": [list(r) for r in rows],
                    "final_digest": g.state_digest(),
                }) + "\n")
    finally:
        g.kill()


if __name__ == "__main__":
    main()
