#!/usr/bin/env python3
"""P6 lane — the comparison harness.

Runs the three baseline policies (player-visible input only) on a fixed
fixture set with varied seeds, twice per cell (independent boots), and
writes a deterministic scoring report: objective achieved or not,
turns to achieve, losses, resource use, refusals hit, per
policy x fixture.

Fixtures (the boot tuple is the run's identity; all normal difficulty,
clock 0):
  F1  Prussia  (nation 2) seed 42     -- the roadmap baseline
  F2  Britain  (nation 1) seed 42
  F3  France   (nation 0) seed 1234
  F4  Russia   (nation 3) seed 77
  F5  Austria  (nation 4) seed 2026
  F6  scenario s0, 1820 'Recovery of France', human nation 2
      (the same boot tuple the P5-0007 save/load lane used)

Scoring is the lab (omniscient) layer: it measures outcomes from the
full state after the fact. The policies never see it. The two runs of
a cell must end at identical state digests (the game is deterministic;
the policies are deterministic functions of the player view) — that
identity IS the determinism proof of the comparison.

Ports: 8660 (run 1) / 8661 (run 2), one gateway at a time, declared
in the P6 range 8656-8666. Results land in the per-run dir the runner
provides; nothing touches the owner's checkpoint dir (per-run ckdir,
the runner's pattern).
"""
import argparse
import json
import hashlib
import os
import shutil
import sys
import time

from p4common import call
from p6common import (PlayerView, ReplayRecorder, boot_fixture,
                      build_identity, digest, drive_campaign,
                      fixture_env_dict, initial_fingerprint,
                      state_digest_of)
from p5common import LabGame
import policy_economic
import policy_diplomatic
import policy_military

# Module-scope build identity: run_once fills it from the booted
# fixture; current_identity reads it when stamping a fresh cell.
build = None


def _file_sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        h.update(f.read())
    return h.hexdigest()


def current_identity(pol, env, horizon):
    """F02: a cached cell is only reusable if build, policy source,
    fixture and horizon all match the current run configuration."""
    mod = sys.modules[pol.__module__].__file__
    return {
        "build": build if build is not None else build_identity(),
        "policy_module": _file_sha(os.path.abspath(mod)),
        "policy": pol.name,
        "fixture_env": env,
        "horizon": horizon,
    }


def verdict(cells):
    """F02-strict + R08: the gate covers two independent failure
    classes. (1) determinism: a cell whose two runs do not reproduce
    identical execution is a verification failure; strategy success
    (achieved) is reported separately and never substitutes for it.
    (2) stalls: a run whose summary carries an unexplained stall
    (finishes that never move the observed turn, or the step budget
    exhausted) is a verification failure of the harness, on every
    policy — including the scenario fixture, where the old harness
    reported zero completed turns for runs that demonstrably
    progressed. Returns (failures, deterministic_count)."""
    failures, det_count = [], 0
    for cell in cells:
        if cell.get("deterministic"):
            det_count += 1
        else:
            r1, r2 = cell["runs"][0]["final"], cell["runs"][1]["final"]
            failures.append(
                "  %s %s: run1(%s/%s/%s) != run2(%s/%s/%s)"
                % (cell["fixture"]["id"], cell["policy"],
                   r1["state_sha256"][:12], r1["economic_turn"],
                   r1["phase"], r2["state_sha256"][:12],
                   r2["economic_turn"], r2["phase"]))
        for run in cell["runs"]:
            s = run.get("summary") or {}
            if s.get("stalled") or s.get("outcome") == "stalled":
                failures.append(
                    "  %s %s %s: unexplained stall (%s)"
                    % (cell["fixture"]["id"], cell["policy"],
                       run.get("label", "?"),
                       s.get("stall_reason", "no reason recorded")))
    return failures, det_count


def _selftest():
    """The gate must fail on divergent execution, pass on identical,
    and fail on an unexplained stall (R08)."""
    a = {"fixture": {"id": "f"}, "policy": "p",
         "runs": [{"final": {"state_sha256": "x" * 32, "economic_turn": 5,
                             "phase": "P", "last_stop": "S",
                             "revision": 1},
                   "summary": {"turns": 5, "outcome": "horizon"}},
                  {"final": {"state_sha256": "x" * 32, "economic_turn": 5,
                             "phase": "P", "last_stop": "S",
                             "revision": 1},
                   "summary": {"turns": 5, "outcome": "horizon"}}],
         "deterministic": True}
    b = dict(a)
    b["runs"] = [a["runs"][0], dict(a["runs"][1],
                                    state_sha256="y" * 32)]
    b["deterministic"] = False
    s = dict(a)
    s["runs"] = [a["runs"][0],
                dict(a["runs"][1],
                     summary={"turns": 5, "outcome": "stalled",
                              "stalled": True,
                              "stall_reason": "budget gone"})]
    s["deterministic"] = True
    fails, det = verdict([a])
    assert fails == [] and det == 1
    fails, det = verdict([a, b])
    assert len(fails) == 1 and det == 1, "must fail on digest divergence"
    fails, det = verdict([s])
    assert len(fails) == 1 and det == 1 and "stall" in fails[0], \
        "must fail on an unexplained stall"
    print("SELFTEST: compare verdict gates divergent execution and stalls")


if "--selftest" in sys.argv:
    _selftest()
    sys.exit(0)


POLICIES = {
    "economic": policy_economic.Economic,
    "diplomatic": policy_diplomatic.Diplomatic,
    "military": policy_military.Military,
}

FIXTURES = [
    ("F1", "Prussia/seed42/normal (baseline)",
     fixture_env_dict("random", nation=2, seed_text="42", clock=0,
                      difficulty="normal")),
    ("F2", "Britain/seed42/normal",
     fixture_env_dict("random", nation=1, seed_text="42", clock=0,
                      difficulty="normal")),
    ("F3", "France/seed1234/normal",
     fixture_env_dict("random", nation=0, seed_text="1234", clock=0,
                      difficulty="normal")),
    ("F4", "Russia/seed77/normal",
     fixture_env_dict("random", nation=3, seed_text="77", clock=0,
                      difficulty="normal")),
    ("F5", "Austria/seed2026/normal",
     fixture_env_dict("random", nation=4, seed_text="2026", clock=0,
                      difficulty="normal")),
    ("F6", "scenario s0 (1820 Recovery of France), nation 2",
     fixture_env_dict("scenario", scenario_id=0, nation=2)),
]


def _state(g):
    return g.full_state()


def _fingerprint(g):
    """(state digest, revision, turn, phase, last_stop) — the lab-layer
    identity of a session, plus the driver's last stop."""
    d = state_digest_of(g)
    obs = call(g.port, "/v1/games/local/observation", token=g.token)
    diag = (obs.get("player_task") or {}).get("diagnostics") or {}
    turn = (obs.get("turn") or {})
    return (d, obs.get("revision"), turn.get("economic_turn"),
            turn.get("phase"), diag.get("last_stop"))


def _own_unit_ids(g, human):
    """The ids of the human nation's own military units in the current
    full state (lab layer; unit ids are unique and never reused, so a
    set difference across snapshots is a real cohort comparison)."""
    st = g.full_state()
    return {u for u, d in (st.get("military_units") or {}).items()
            if isinstance(d, dict) and d.get("nation") == human}


def run_once(fid, env, policy_cls, port, horizon, results_dir, label):
    global build
    g = boot_fixture(env, port)
    health = call(g.port, "/v1/health", token=g.token)
    # R08: the tested binary's identity is the build receipt the booted
    # gateway serves (upstream pin, tree hash, ordered patch hashes,
    # binary sha256), not a git commit name.
    build = build_identity(health=health)
    d0, rev0, turn0, phase0, stop0 = _fingerprint(g)
    rec = ReplayRecorder(env, build, d0, rev0, turn0, phase0)
    view = PlayerView(g)
    view.recorder = rec
    pol = policy_cls(view)
    pol.horizon = horizon
    # C1 (R08): the metrics start AFTER setup. A random fixture boots in
    # CapitalSelection and the human's unit cohort only exists once the
    # capital is placed — the old code snapshotted the roster before
    # that, so m0 was empty and every run's "units_lost" was 0 no
    # matter how many units the campaign actually lost. (The record's
    # initial digest above stays the boot-time one: that is the fresh
    # game's identity for the replay proof.)
    if view.task() == "capital_selection":
        view.place_capital()
    human = int(g.human_nation())
    st0 = _state(g)
    m0 = _snapshot(st0, human)
    # C2 (R08): the loss metric is a real unit history, not a
    # start-vs-end diff: the roster is snapshotted at every observed
    # turn transition (on_turn) and at the final boundary, so units
    # recruited AND later destroyed mid-run are counted. A unit id
    # that is present at any observed turn and absent from the final
    # boundary roster is a loss (destruction or permanent transfer);
    # ids are never reused, so the set difference is exact.
    unit_history = [sorted(_own_unit_ids(g, human))]

    def _on_turn(completed):
        unit_history.append(sorted(_own_unit_ids(g, human)))

    t0 = time.time()
    summary = drive_campaign(view, pol, on_turn=_on_turn)
    duration = round(time.time() - t0, 1)

    # the final boundary roster (after the horizon turn is fully
    # resolved, or at the terminal)
    unit_history.append(sorted(_own_unit_ids(g, human)))
    all_ids = set()
    for ids in unit_history:
        all_ids.update(ids)
    start_ids = set(unit_history[0])
    final_ids = set(unit_history[-1])

    st1 = _state(g)
    m1 = _snapshot(st1, human)
    d1, rev1, turn1, phase1, stop1 = _fingerprint(g)
    rec.finalize(d1, rev1, turn1, phase1, stop1)

    end = view.end_report()
    score = pol.score(view, {
        "treasury_start": m0["treasury"],
        "treasury_end": m1["treasury"],
        # C2: the loss metric with its exact definition in the record.
        "units_lost": len(all_ids - final_ids),
        "units_lost_definition": (
            "own unit ids present at any observed turn (after setup) "
            "and absent from the final boundary roster; unit ids are "
            "never reused, so this is destruction or permanent "
            "transfer, not a net count"),
        "units_recruited": len(all_ids - start_ids),
        "own_military_start": len(start_ids),
        "own_military_end": len(final_ids),
        "military_map_start": m0["military_units"],
        "military_map_end": m1["military_units"],
    })
    rec.to_document()["policy_summary"] = summary
    record_path = os.path.join(results_dir,
                               "%s-%s-%s-record.json"
                               % (fid, policy_cls.name, label))
    with open(record_path, "w") as f:
        json.dump(rec.to_document(), f, indent=2)

    g.kill()
    return {
        "label": label,
        "initial": {"state_sha256": d0, "revision": rev0,
                    "turn": turn0, "phase": phase0},
        "final": {"state_sha256": d1, "revision": rev1,
                  "economic_turn": turn1, "phase": phase1,
                  "last_stop": stop1},
        "duration_s": duration,
        "summary": summary,
        "score": score,
        "metrics": {"start": dict(m0), "end": dict(m1),
                    "unit_history_turns": len(unit_history),
                    "units_ever_observed": len(all_ids),
                    "units_lost": len(all_ids - final_ids),
                    "units_recruited": len(all_ids - start_ids),
                    "units_start": len(start_ids),
                    "units_end": len(final_ids)},
        "terminal": end.get("ended"),
        "record_path": record_path,
    }


def _snapshot(st, human):
    major = st.get("nations", {}).get("majors", {}).get(str(human), {})
    rel = st.get("diplomacy", {}).get("relationships", [])
    wars = []
    if isinstance(rel, list) and human < len(rel) and isinstance(rel[human], list):
        wars = [n for n, r in enumerate(rel[human])
                if r == "war" and n != human]
    return {
        "treasury": major.get("common", {}).get("treasury", 0),
        "military_units": len(st.get("military_units") or {}),
        "ships": len(st.get("ships") or {}),
        "civilian_units": len(st.get("civilian_units") or {}),
        "wars": wars,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port-a", type=int, default=8660)
    ap.add_argument("--port-b", type=int, default=8661)
    ap.add_argument("--fixtures", default=",".join(f[0] for f in FIXTURES))
    ap.add_argument("--policies", default=",".join(sorted(POLICIES)))
    ap.add_argument("--horizon", type=int, default=40)
    ap.add_argument("--results-dir", default="/tmp/p6compare")
    ap.add_argument("--skip-done", action="store_true", default=True)
    args = ap.parse_args()

    fix_map = {fid: (fid, label, env) for fid, label, env in FIXTURES}
    fixtures = [fix_map[f.strip()] for f in args.fixtures.split(",")
                if f.strip()]
    pols = [POLICIES[p.strip()] for p in args.policies.split(",")
            if p.strip()]
    os.makedirs(args.results_dir, exist_ok=True)

    rows = []
    for fid, label, env in fixtures:
        for pol in pols:
            cell = None
            cell_file = os.path.join(
                args.results_dir, "%s-%s.json" % (fid, pol.name))
            if args.skip_done and os.path.exists(cell_file):
                with open(cell_file) as f:
                    cell = json.load(f)
                if cell.get("identity") != current_identity(pol, env,
                                                           args.horizon):
                    print("  (stale cache, re-running) %s %s"
                          % (fid, pol.name))
                    cell = None
                elif cell is not None:
                    print("  (cached) %s %s: achieved=%s deterministic=%s"
                          % (fid, pol.name, cell.get("achieved"),
                             cell.get("deterministic")))
            if cell is None:
                r1 = run_once(fid, env, pol, args.port_a, args.horizon,
                              args.results_dir, "run1")
                r2 = run_once(fid, env, pol, args.port_b, args.horizon,
                              args.results_dir, "run2")
                det = (r1["final"]["state_sha256"] ==
                       r2["final"]["state_sha256"]
                       and r1["final"]["economic_turn"] ==
                           r2["final"]["economic_turn"]
                       and r1["final"]["phase"] == r2["final"]["phase"]
                       and r1["final"]["last_stop"] ==
                           r2["final"]["last_stop"])
                agree = (r1["score"].get("achieved") is not None
                         and r1["score"].get("achieved") ==
                         r2["score"].get("achieved"))
                cell = {
                    "fixture": {"id": fid, "label": label, "env": env},
                    "policy": pol.name,
                    "horizon": args.horizon,
                    "identity": current_identity(pol, env, args.horizon),
                    "runs": [r1, r2],
                    "deterministic": det,
                    "outcomes_agree": agree,
                    "achieved": r1["score"].get("achieved"),
                }
                with open(cell_file, "w") as f:
                    json.dump(cell, f, indent=2)
            with open(cell_file) as f:
                cell = json.load(f)
            s = cell["runs"][0]["score"]
            rows.append((cell["fixture"]["id"], cell["fixture"]["label"],
                         cell["policy"], cell.get("achieved"),
                         cell.get("outcomes_agree",
                                   cell.get("deterministic")),
                         cell["deterministic"], s))
            print("  %s %-38s %-11s achieved=%-5s outcomes-agree=%-5s "
                  "deterministic=%-5s %s"
                  % (cell["fixture"]["id"], cell["fixture"]["label"],
                     cell["policy"], cell.get("achieved"),
                     cell.get("outcomes_agree",
                              cell.get("deterministic")),
                     cell["deterministic"],
                     json.dumps(s, sort_keys=True)[:220]))

    summary = {
        "horizon": args.horizon,
        "cells": rows,
        "achieved_count": sum(1 for r in rows if r[3]),
        "outcomes_agree_count": sum(1 for r in rows if r[4]),
        "total": len(rows),
    }
    with open(os.path.join(args.results_dir, "summary.json"), "w") as f:
        json.dump(summary, f, indent=2)
    all_cells = [dict(fixture={"id": r[0], "label": r[1]}, policy=r[2],
                      deterministic=r[5],
                      runs=[{"final": {}}, {"final": {}}])
                 for r in rows]
    # the strict gate operates on the real cells (with run finals):
    real = []
    for r in rows:
        real.append({"fixture": {"id": r[0], "label": r[1]}, "policy": r[2],
                     "deterministic": r[5],
                     "runs": [{"final": {}}, {"final": {}}]})
    # rows carry no finals; gate on the cell files instead:
    cell_docs = []
    for r in rows:
        with open(os.path.join(args.results_dir,
                               "%s-%s.json" % (r[0], r[2]))) as f:
            cell_docs.append(json.load(f))
    failures, det_count = verdict(cell_docs)
    print("P6 COMPARE: %d cells | deterministic (execution): %d/%d | "
          "objectives achieved (strategy): %d/%d | outcomes agree: %d/%d"
          % (summary["total"], det_count, summary["total"],
             summary["achieved_count"], summary["total"],
             summary["outcomes_agree_count"], summary["total"]))
    if failures:
        for line in failures:
            print("DETERMINISM FAIL:" + line)
        print("P6 COMPARE TEST FAIL: %d cells did not reproduce identical "
              "execution" % len(failures))
        raise SystemExit(1)
    print("P6 COMPARE DONE: %d cells, %d objectives achieved, all "
          "deterministic"
          % (summary["total"], summary["achieved_count"]))


if __name__ == "__main__":
    main()
