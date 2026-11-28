#!/usr/bin/env python3
"""F08 stop-gate lane: while a decision is pending, the STOP is the
only authority; a wrong stop is a clean 409 with the state, the RNG
and the revision untouched and the session NOT poisoned.

Boots the Prussia/seed-42 fixture, drives to the deal-book stop, and
verifies:

  S1  every session-end / other-decision close answered at the
      deal-book stop is refused 409 wrong_phase, the 409 body names
      the stop, the state digest and revision are byte-identical, and
      the session is still alive (the lane ends with the deal book
      answered normally).
      The discriminating cases are the ones the OLD OR-gate let
      through: with the deal book parked at a SESSION_END phase
      (QuarterGate / SeasonAdvance / Elimination), close_game_score,
      close_high_scores and close_council_of_governors passed the
      phase fallback and hit the core's assert (the recorded F08
      incident: poisoned session). The lane asserts the phase that
      was parked and flags those cases explicitly.
  S2  an ordinary player order (move_army) is also refused while the
      decision is pending (the phase fallback is suppressed).
  S3  the legal command (close_turn_deal_book) is accepted, and the
      next stop in the sequence (newspaper, when it appears) accepts
      its own legal close: the gate does not over-reject.

Usage: test_f08_stop_gate.py <port>
"""
import hashlib
import json
import sys

import p4common as P

SESSION_END_NAMES = {"QuarterGate", "SeasonAdvance", "Elimination"}


def state_digest(port, token):
    st = P.call(port, "/v1/games/local/state", token=token)
    return hashlib.sha256(
        json.dumps(st, sort_keys=True).encode()).hexdigest()


def revision(port, token):
    return P.call(port, "/v1/games/local/observation",
                  token=token).get("revision")


def check(label, cond, info=""):
    if not cond:
        raise SystemExit("FAIL %s: %s" % (label, info))
    print("  ok  %s" % label)


def advance_until(g, target, max_steps=120):
    """Advance loop that STOPS at the named stop instead of answering
    it (advance_one_turn answers everything; the lane needs the
    decision parked)."""
    for _ in range(max_steps):
        t = g.task()
        if t == target:
            return True
        if t == "player_orders":
            g._cmd("finish_player_orders", {"turn_alerts": False})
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
        if t in ("opening_cinematic", "decade_cinematic"):
            g._cmd("close_opening_cinematic", {})
            continue
        if t == "newspaper":
            g._cmd("close_newspaper", {"music": False})
            continue
        if t == "deal_book":
            g._cmd("close_turn_deal_book", {})
            continue
        if t in ("council_of_governors", "post_combat_reports"):
            g._cmd("close_%s" % t, {})
            continue
        if t in ("land_battle", "naval_battle"):
            g._cmd("resolve_%s" % t, {})
            continue
        return False
    return False


def main():
    port = sys.argv[1]
    g = P.Game(port)
    try:
        g.place_capital()
        for _ in range(2):
            g.advance_one_turn()
        check("drive to the deal-book stop",
              advance_until(g, "deal_book"),
              "no deal-book stop reached")

        phase = g.observation().get("turn", {}).get("phase")
        print("  deal book parked at phase %r (session-end phases: %s)"
              % (phase, ", ".join(sorted(SESSION_END_NAMES))))
        discriminating = phase in SESSION_END_NAMES
        print("  discriminating (old OR-gate would have let the "
              "session-end closes through): %s" % discriminating)

        human = g.human_nation()
        provs = g.province_map()
        own = [p for p, i in sorted(provs.items()) if i.get("owner") == human]
        army = g.armies()
        src = next(iter(P.idle_non_militia_by_province(army)), None)
        if src is not None and len(own) > 1:
            dest = next(p for p in own if p != src)
        else:
            src, dest = None, None

        # -- S1: wrong-stop closes at the deal book -------------------
        wrong = [
            ("close_game_score", {}),
            ("close_high_scores", {}),
            ("close_council_of_governors", {}),
            ("close_newspaper", {"music": False}),
            ("acknowledge_technology_report", {}),
            ("answer_trade_offer", {"quantity": 0, "stop_buying": False}),
            ("resolve_land_battle", {}),
        ]
        d0 = state_digest(port, g.token)
        r0 = revision(port, g.token)
        for action, args in wrong:
            r = g._cmd(action, args)
            check("S1 %s refused 409" % action,
                  r.get("http_status") == 409
                  and r.get("error") == "wrong_phase",
                  "got %r" % r)
            check("S1 %s names the stop" % action,
                  r.get("stop") == "deal_book", "got %r" % r.get("stop"))
        check("S1 state and revision untouched",
              state_digest(port, g.token) == d0
              and revision(port, g.token) == r0)
        if discriminating:
            print("  ok  S1 the discriminating set (close_game_score, "
                  "close_high_scores, close_council_of_governors) was "
                  "refused at a session-end phase: the old OR-gate "
                  "asserted and poisoned here")

        # -- S2: an ordinary order is also refused --------------------
        if src is not None:
            r = g._cmd("move_army",
                       {"from": src, "to": dest, "hostile": False})
            check("S2 move_army refused 409 while the decision is "
                  "pending",
                  r.get("http_status") == 409
                  and r.get("error") == "wrong_phase",
                  "got %r" % r)
        else:
            print("  skip S2 (no idle own unit)")

        # -- S3: the legal command still works (not poisoned) ---------
        r = g._cmd("close_turn_deal_book", {})
        check("S3 close_turn_deal_book accepted",
              r.get("status") == "accepted", "got %r" % r)
        # walk the following stops; if a newspaper appears it must
        # accept its own close (stop authority in the positive
        # direction), otherwise the drain ends at player orders.
        for _ in range(120):
            t = g.task()
            if t == "player_orders":
                break
            if t == "newspaper":
                r = g._cmd("close_newspaper", {"music": False})
                check("S3 close_newspaper accepted at its own stop",
                      r.get("status") == "accepted", "got %r" % r)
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
            if t in ("opening_cinematic", "decade_cinematic"):
                g._cmd("close_opening_cinematic", {})
                continue
            if t in ("council_of_governors", "post_combat_reports"):
                g._cmd("close_%s" % t, {})
                continue
            if t in ("land_battle", "naval_battle"):
                g._cmd("resolve_%s" % t, {})
                continue
            raise SystemExit("S3 unexpected stop %r" % t)
        check("S3 returned to player orders (session alive)",
              g.task() == "player_orders")

        print("F08 STOP GATE PASS (port %s)" % port)
    finally:
        g.kill()


if __name__ == "__main__":
    main()
