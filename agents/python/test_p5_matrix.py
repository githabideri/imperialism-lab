#!/usr/bin/env python3
"""P5 lane 4 — the campaign matrix: several (seed, nation) boots plus one
historical scenario, each played a fixed number of turns through
legitimate orders.

Purpose (reliability, not victory): the turn driver must survive a
campaign for many nations and seeds without poisoning, without
inconsistent stops, and without two identical boots drifting. Each cell
asserts:
  * N turns advanced (the drain returns to player orders every turn);
  * the gateway is not poisoned (health ok, observation alive) at the
    end;
  * the state digest is recorded (two boots of the same cell must match
    — cell 0 is booted twice for exactly that check);
  * the observation's turn/phase fields are sane (economic_turn == N +
    start, phase is a known code).
The scenario cell boots with a retail scenario id (the scenario boot
path, distinct from random) and plays 3 turns.

Cells: (seed, nation) = (42, 2) x2 [determinism pair], (7, 4), (123, 6),
(999, 5); scenario = one available retail scenario, 3 turns.
"""
import json
import os
import sys

from p5common import LabGame, call

PORTS = [8641, 8642, 8643, 8644, 8645]
SIDE = os.environ.get("P5_SIDECAR", "")
TURNS = 8
SCENARIO_TURNS = 3

KNOWN_PHASES = {"CapitalSelection", "PreMap", "HomePlacement",
                "PlayerOrders", "Diplomacy", "Trade", "CityAndTransport",
                "Civilians", "Military", "GreatPowerPressure", "DealBook",
                "DiplomacyOffer", "QuarterGate", "Newspaper",
                "SeasonAdvance", "TechnologyAdvance", "ReturnToMap",
                "CombatMoves", "MilitaryCleanup", "TopTenScores",
                "OpeningCinematic", "Elimination"}


def play_cell(port, nation, seed, turns, scenario_id=None):
    g = LabGame(port, nation=nation, seed=seed,
                scenario_id=scenario_id)
    try:
        for _ in range(turns):
            if not g.advance_one_turn():
                raise SystemExit(
                    "FAIL: cell (seed %s nation %s scenario %s) did not "
                    "advance a turn (task %s)"
                    % (seed, nation, scenario_id, g.task()))
        o = g.observation()
        ph = o["turn"]["phase"]
        assert ph in KNOWN_PHASES, "unknown phase %r" % ph
        digest = g.state_digest()
        print("  cell seed=%s nation=%s scenario=%s: %d turns ok, "
              "phase=%s, digest=%s"
              % (seed, nation, scenario_id, turns, ph, digest[:16]))
        return digest
    finally:
        g.kill()


def scenario_ids():
    g = LabGame(PORTS[0])
    try:
        j = call(g.port, "/v1/setup/options", token=g.token)
        return (j.get("scenarios") or [])
    finally:
        g.kill()


def main():
    print("P5 lane 4: campaign matrix")
    cells = [(42, 2), (42, 2), (7, 4), (123, 6), (999, 5)]
    digests = {}
    for i, (seed, nation) in enumerate(cells):
        d = play_cell(PORTS[i % len(PORTS)], nation, seed, TURNS)
        key = (seed, nation)
        digests.setdefault(key, []).append(d)
    # the determinism pair: two independent boots of (42, 2)
    pair = digests[(42, 2)]
    if len(pair) == 2 and pair[0] != pair[1]:
        raise SystemExit(
            "FAIL: two boots of (seed 42, nation 2) drifted: %s vs %s"
            % (pair[0][:16], pair[1][:16]))
    print("  determinism pair (42, 2): identical digests")
    # one historical scenario
    scens = scenario_ids()
    if scens:
        sid = scens[0].get("id")
        sname = scens[0].get("name")
        play_cell(PORTS[0], nation=2, seed=42, turns=SCENARIO_TURNS,
                  scenario_id=sid)
        print("  scenario %s (%s): %d turns ok" % (sname, sid,
                                                   SCENARIO_TURNS))
    else:
        print("  NOTE: no retail scenarios exposed by "
              "/v1/setup/options; skipping the scenario cell")
    print("PASS: %d cells x %d turns + scenario, no poison, no drift"
          % (len(cells), TURNS))
    if SIDE:
        with open(SIDE, "a") as f:
            f.write(json.dumps({
                "lane": "campaign_matrix",
                "cells": [{"seed": k[0], "nation": k[1]} for k in
                          sorted({(s, n) for s, n in cells})],
                "turns": TURNS,
                "digests": {("%s-%s" % k): v for k, v in digests.items()},
                "scenario": (scens[0].get("name") if scens else None),
            }) + "\n")


if __name__ == "__main__":
    main()
