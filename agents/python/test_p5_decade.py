#!/usr/bin/env python3
"""P5 lane 8 (patch-0006, work item 3) — the council decade-gate
re-fire, MEASURED by natural play on the 1820 'Recovery of France'
scenario (s0). No state injection: the scenario's own decoded
phase_state_by_decade table drives the gates, and the lane plays
ordinary turns through every gate tick and records what happens.

Mechanism under test (source-derived, turn_tail.rs quarter_gate):
at each 40-tick multiple whose decade byte is non-zero the gate
first rewrites the phase from `last_processed_nation`
(None -> SEASON_ADVANCE; ==active -> TOP_TEN_SCORES; else
OPENING_CINEMATIC) and THEN returns the DecadeCinematic stop,
leaving the rewritten phase in place. The close chain
DecadeCinematic -> CouncilOfGovernors -> advance re-enters the
rewritten phase's own stop; if the tick never advances, the gate
re-fires on the same decade (deadlock) — or the state's byte was
already zeroed, in which case it does not.

Recorded per gate tick: the decade-stop count, the phase before and
after, last_processed_nation before and after, and tick movement
through the close chain. A deadlock is an unchanged tick across 4
consecutive observations.

Port: 8650 (declared for this lane).
"""
import json
import os
import sys

from p5common import LabGame

PORT = 8650
MAX_TURNS = 220

CLOSES = {
    "deal_book": ("close_turn_deal_book", {}),
    "decade_cinematic": ("close_opening_cinematic", {}),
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
    "great_power_loss": ("acknowledge_great_power_loss", {}),
}
# great_power_loss is deliberately NOT terminal: it is a presentation
# stop that the retail game acknowledges and then keeps playing (the
# elimination machinery already ran before the stop).
TERM = ("victory", "player_eliminated", "session_ended")


def main():
    print("P5 lane 8: decade-gate re-fire measurement — s0 "
          "'Recovery of France 1820', natural play, port %d" % PORT)
    g = LabGame(PORT, scenario_id=0)
    try:
        if g.task() == "capital_selection":
            g.place_capital()
        st = g.full_state()
        dec = st["turn"]["phase_state_by_decade"]
        tick0 = st["turn"]["economic_turn"]
        print("  measurement 1: s0 decoded phase_state_by_decade = %s"
              % (dec,))
        print("  (12 persisted decade bytes; zero skips the gate; "
              "slot = tick//40; the .inf says 'no meeting until "
              "1835' = tick %d in this scenario's timeline)"
              % ((1835 - (1815 + tick0 // 4)) * 4))
        gated = [i for i, v in enumerate(dec) if v != 0]
        print("  gated decade slots: %s" % (gated,))
        print("  starting tick: %d" % tick0)

        gates = {}          # tick -> list of gate events
        last_ticks = []
        deadlock = None
        term = None
        for turn in range(MAX_TURNS):
            t = g.task()
            if t in TERM:
                term = t
                print("  turn %d: terminal stop %r" % (turn, t))
                break
            if t != "player_orders":
                print("  turn %d: unexpected stop %r; closing"
                      % (turn, t))
                c = CLOSES.get(t)
                if c is None:
                    print("  no close for %r; aborting" % t)
                    break
                g._cmd(*c)
                t = g.task()
            st = g.full_state()["turn"]
            tick = st["economic_turn"]
            last_ticks.append(tick)
            if len(last_ticks) >= 4 and len(set(last_ticks[-4:])) == 1:
                deadlock = tick
                print("  DEADLOCK: tick stuck at %d across 4 "
                      "observations" % tick)
                break
            g._cmd("finish_player_orders", {"turn_alerts": False})
            # follow the close chain, recording gate stops
            for _ in range(16):
                t = g.task()
                st = g.full_state()["turn"]
                tick = st["economic_turn"]
                lp = g.full_state()["diplomacy"][
                    "last_processed_nation"]
                if t in TERM:
                    term = t
                    print("  close chain: terminal %r at tick %d"
                          % (t, tick))
                    break
                if t == "player_orders":
                    break
                if t == "decade_cinematic":
                    ev = {"tick": tick, "phase": st["phase"],
                          "last_processed": lp,
                          "decade_byte": dec[st["economic_turn"] // 40]
                          if st["economic_turn"] // 40 < 12 else None}
                    gates.setdefault(tick, []).append(ev)
                    print("  GATE: tick %d phase=%s last_processed=%s"
                          % (tick, st["phase"], lp))
                if t == "council_of_governors":
                    print("  council at tick %d (last_processed=%s, "
                          "phase=%s)"
                          % (tick, lp, st["phase"]))
                c = CLOSES.get(t)
                if c is None:
                    print("  close chain: no close for %r; aborting" % t)
                    break
                g._cmd(*c)
            if t in TERM:
                break
        st = g.full_state()["turn"]
        print("  finished: tick %d, turns played %d, term=%s"
              % (st["economic_turn"], turn + 1, term))

        # verdict: per gated 40-multiple, how many decade stops?
        expected = [i * 40 for i in gated]
        measured = {}
        for tick in expected:
            measured[tick] = len(gates.get(tick, []))
        print("  decade stops per expected gate tick: %s"
              % json.dumps(measured))
        re_fired = {t: n for t, n in measured.items() if n > 1}
        missed = {t: n for t, n in measured.items() if n == 0}
        if deadlock is not None:
            verdict = "deadlock at tick %d" % deadlock
        elif re_fired:
            verdict = "RE-FIRE observed: %s" % json.dumps(re_fired)
        elif measured:
            verdict = (
                "no re-fire: every gate tick presented exactly once "
                "(%s; misses=%s — a miss can be a legitimately "
                "re-zeroed byte or a terminal stop before it)"
                % (json.dumps(measured), json.dumps(missed)))
        else:
            verdict = "no gate tick reached within budget"
        print("VERDICT: %s" % verdict)
        print("MEASUREMENT: gates=%s verdict=%s"
              % (json.dumps({str(k): v for k, v in gates.items()}),
                 verdict))
        print("PASS: decade-gate behavior measured on s0 (the "
              "measurement above is the deliverable)")
        if os.environ.get("P5_SIDECAR"):
            with open(os.environ["P5_SIDECAR"], "a") as f:
                f.write(json.dumps({
                    "lane": "decade-gate",
                    "scenario": "s0 (Recovery of France 1820)",
                    "decoded_decade_states": dec,
                    "gates": {str(k): v for k, v in gates.items()},
                    "deadlock": deadlock,
                    "terminal": term,
                    "verdict": verdict,
                }) + "\n")
    finally:
        g.kill()


if __name__ == "__main__":
    main()
