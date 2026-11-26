#!/usr/bin/env python3
"""P6 lane 1 — READ-ONLY INVARIANCE PROOF.

Design invariant under test: observing a live session must never change
the game. Measured, not assumed:

  A  (read-batched):  boot the standard fixture, play 6 turns, then N=20
     read batches at varied cadences over the five observation routes
     the brief names (state, observation, diplomacy, board-of-trade,
     map), then 2 more turns.
  B  (control):       boot the fixture identically, 6 turns, no reads,
     2 more turns.

Assertions (all digests are sha256 over canonical JSON):
  1. the six-turn boundary state digests of A and B are identical
     (reads before the boundary changed nothing);
  2. after each of the 20 read batches, A's state/observation/
     diplomacy/board-of-trade/map digests and its revision are exactly
     the baseline values captured before the batches;
  3. the final (turn-8) state digests of A and B are identical: every
     RNG draw the intervening turns made landed on the same state —
     the read-only claim holds for RNG-derived outcomes, not just
     stored bytes;
  4. any town-naming suggestions A used during the run equal B's
     (the naming suggestion is the core's own RNG draw, player-visible);
  5. the session after the read batches is still mutable (the final
     turn was played through commands on A, not just read).

Port: 8656 (A) / 8657 (B) — inside the declared P6 range 8656-8666.
"""
import json
import sys
import time

from p4common import call
from p6common import boot_fixture, digest, state_digest_of


def boot(port):
    from p6common import fixture_env_dict
    g = boot_fixture(fixture_env_dict("random", nation=2, seed_text="42",
                                      clock=0, difficulty="normal"),
                     port)
    if g.task() == "capital_selection":
        g.place_capital()
    return g

PORT_A = 8656
PORT_B = 8657
WARM = 6
CONT = 2
BATCHES = 20
CADENCES = [0.0, 0.01, 0.05, 0.2, 0.5, 0.001, 0.1, 0.3, 0.005, 0.4,
            0.02, 0.15, 0.002, 0.25, 0.08, 0.35, 0.015, 0.003, 0.12, 0.06]

ROUTES = [
    "/v1/games/local/state",           # the omniscient debug read
    "/v1/games/local/observation",
    "/v1/games/local/diplomacy",
    "/v1/games/local/board-of-trade",
    "/v1/games/local/map",
]


def read_set(g):
    out = {}
    for r in ROUTES:
        out[r] = call(g.port, r, token=g.token)
    return out


def digests_of(reads, g):
    d = {r: digest(v) for r, v in reads.items()}
    d["revision"] = reads["/v1/games/local/observation"].get("revision")
    d["turn"] = (reads["/v1/games/local/observation"].get("turn") or {}) \
        .get("economic_turn")
    return d


def play_turns(g, n, log=None):
    """Play n player turns with the neutral walk (p4common's drain
    answers stops, including naming via use_suggestion)."""
    if g.task() == "capital_selection":
        g.place_capital()
    for _ in range(n):
        g.drain_to_player_orders()
        if g.task() != "player_orders":
            raise SystemExit("FAIL: drain stalled at %r" % g.task())
        g._cmd("finish_player_orders", {"turn_alerts": False})
        if not g.drain_to_player_orders():
            raise SystemExit("FAIL: drain stalled at %r after finish"
                             % g.task())


def main():
    a = boot(PORT_A)
    b = boot(PORT_B)

    play_turns(a, WARM)
    play_turns(b, WARM)

    d_a = state_digest_of(a)
    d_b = state_digest_of(b)
    print("boundary after %d turns: A=%s B=%s" % (WARM, d_a[:12], d_b[:12]))
    if d_a != d_b:
        raise SystemExit("FAIL: read batches are not the only difference: "
                         "six-turn digests differ")

    baseline = digests_of(read_set(a), a)
    print("baseline digests (20 read batches at varied cadences follow)")
    drift = []
    for i, cad in enumerate(CADENCES):
        time.sleep(cad)
        reads = read_set(a)
        d = digests_of(reads, a)
        for k in sorted(baseline):
            if d[k] != baseline[k]:
                drift.append((i, cad, k, baseline[k], d[k]))
    if drift:
        for row in drift[:8]:
            print("  DRIFT batch %d cad %s %s: %s -> %s" % row)
        raise SystemExit("FAIL: %d read batches drifted the state"
                         % len(drift))
    print("  20/20 read batches: state/observation/diplomacy/"
          "board-of-trade/map digests and revision unchanged")

    play_turns(a, CONT)
    play_turns(b, CONT)

    f_a = state_digest_of(a)
    f_b = state_digest_of(b)
    print("final after %d+%d turns: A=%s B=%s"
          % (WARM, CONT, f_a[:12], f_b[:12]))
    if f_a != f_b:
        raise SystemExit("FAIL: final state digests differ; the reads "
                         "changed RNG-derived outcomes")
    # Player-visible confirmation: the named towns the two lineages
    # built (town names are the core's RNG suggestion pool) match.
    ta = [t.get("name") for t in call(a.port, "/v1/games/local/towns",
                                       token=a.token).get("towns") or []]
    tb = [t.get("name") for t in call(b.port, "/v1/games/local/towns",
                                       token=b.token).get("towns") or []]
    if ta != tb:
        raise SystemExit("FAIL: player-visible town names differ: %r vs %r"
                         % (ta, tb))
    print("  player-visible town names match (%d towns)" % len(ta))

    print("VERDICT: read-only invariance holds — %d read batches "
          "(cadences %g..%gs) left the %d route digests, revision and "
          "RNG-derived outcomes unchanged; the session stayed mutable"
          % (BATCHES, min(CADENCES), max(CADENCES), len(ROUTES)))
    a.kill()
    b.kill()


if __name__ == "__main__":
    main()
