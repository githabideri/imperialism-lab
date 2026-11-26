#!/usr/bin/env python3
"""P6 — the replay record tool.

A replay record is a machine-readable capture of one campaign:

  (a) the boot fixture (the exact env tuple: mode, nation, seed text,
      clock, difficulty, or scenario id),
  (b) the build identity (lab commit, pinned upstream commit, applied
      patch set, the gateway binary's sha256, the retail asset dir's
      content hash) and the asset/initial-state identity (sha256 of the
      full state document at boot — the created-state hash),
  (c) the full command sequence (action, args, request id, timestamp,
      outcome, stop_after for every command) and the final-state
      digest.

Subcommands:

  record OUT_JSON PORT [--policy P] [--turns N]
         [--mode random --nation 2 --seed-text 42 --clock 0
          --difficulty normal | --scenario-id N]
      boots a fresh gateway on PORT, plays the policy (or a neutral
      campaign) for N turns, and writes the record.

  replay IN_JSON OUT_JSON PORT
      boots a FRESH gateway from the record's fixture on PORT, verifies
      the build identity and the initial-state digest, reissues the
      exact recorded command sequence, and compares: the per-command
      outcomes and the final-state digest must be identical (the
      hermetic pattern, applied to campaigns).

The policies themselves never see the full state; this tool is the lab
layer that produces the record and the proof.
"""
import argparse
import json
import sys
import time

from p4common import call
from p6common import (PlayerView, ReplayRecorder, boot_fixture,
                      build_identity, digest, drive_campaign,
                      fixture_env_dict, initial_fingerprint, load_record,
                      state_digest_of)
from p5common import LabGame
import policy_economic
import policy_diplomatic
import policy_military

POLICIES = {
    "economic": policy_economic.Economic,
    "diplomatic": policy_diplomatic.Diplomatic,
    "military": policy_military.Military,
}


def parse_fixture(args):
    if args.scenario_id is not None:
        return fixture_env_dict("scenario", scenario_id=args.scenario_id,
                                nation=args.nation if args.nation is not None
                                else None)
    return fixture_env_dict("random", nation=args.nation if args.nation
                            is not None else 2,
                            seed_text=args.seed_text, clock=args.clock,
                            difficulty=args.difficulty)


def _fingerprint(g):
    d, rev, turn, phase = initial_fingerprint(g)
    obs = call(g.port, "/v1/games/local/observation", token=g.token)
    stop = (obs.get("player_task") or {}).get("diagnostics", {}).get(
        "last_stop")
    return d, rev, turn, phase, stop


def do_record(args):
    fixture = parse_fixture(args)
    g = boot_fixture(fixture, args.port)
    health = call(g.port, "/v1/health", token=g.token)
    build = build_identity(upstream_commit=health.get("upstream_commit"))
    d0, rev0, turn0, phase0, stop0 = _fingerprint(g)
    rec = ReplayRecorder(fixture, build, d0, rev0, turn0, phase0)
    view = PlayerView(g)
    view.recorder = rec
    policy = POLICIES.get(args.policy)
    pol = policy(view) if policy else None
    if pol is None:
        # neutral campaign: the default walk, no standing orders
        from p6common import BasePolicy
        pol = BasePolicy(view)
        pol.horizon = args.turns
    else:
        pol.horizon = args.turns
    summary = drive_campaign(view, pol)
    d1, rev1, turn1, phase1, stop1 = _fingerprint(g)
    rec.finalize(d1, rev1, turn1, phase1, stop1)
    doc = rec.to_document()
    doc["policy_summary"] = summary
    with open(args.out, "w") as f:
        json.dump(doc, f, indent=2)
    g.kill()
    print("P6 REPLAY RECORD: %s policy=%s commands=%d initial=%s final=%s "
          "(turn %s, %s)"
          % (args.out, args.policy, len(doc["commands"]),
             d0[:12], d1[:12], turn1, phase1))
    return 0


def do_replay(args):
    doc = load_record(args.in_json)
    fixture = doc["fixture"]
    g = boot_fixture(fixture, args.port)
    health = call(g.port, "/v1/health", token=g.token)
    build = build_identity(upstream_commit=health.get("upstream_commit"))

    def same(a, b):
        return a == b

    for key in ("lab_commit", "upstream_commit", "patches",
                "binary_sha256", "asset_sha256"):
        if not same(build.get(key), doc["build"].get(key)):
            g.kill()
            raise SystemExit("FAIL: build identity drift on %s: record=%r "
                             "live=%r (a replay is only valid against the "
                             "same build)" % (key, doc["build"].get(key),
                                              build.get(key)))
    print("  build identity matches (lab %s, upstream %s, %d patches)"
          % (doc["build"]["lab_commit"][:9],
             doc["build"]["upstream_commit"][:9],
             len(doc["build"]["patches"])))

    d0, rev0, turn0, phase0, stop0 = _fingerprint(g)
    ini = doc["initial"]
    if not (same(d0, ini["state_sha256"]) and same(rev0, ini["revision"])
            and same(turn0, ini["economic_turn"])
            and same(phase0, ini["phase"])):
        g.kill()
        raise SystemExit("FAIL: fresh boot of the recorded fixture does "
                         "not reproduce the initial state: record %r vs "
                         "live %r (fresh-boot determinism broke, or the "
                         "fixture is not the one recorded)"
                         % ((ini["state_sha256"][:12], rev0),
                            (d0[:12], rev0)))
    print("  initial state digest matches (fresh-boot determinism holds)")

    mismatches = []
    for c in doc["commands"]:
        r = call(g.port, "/v1/games/local/commands",
                 {"action": c["action"], "args": c["args"],
                  "request_id": c["request_id"]},
                 token=g.token)
        body = r.get("body") if isinstance(r, dict) else None
        stop = body.get("stop_after") if isinstance(body, dict) else None
        live_status = r.get("status")
        live_error = r.get("error")
        ok = (bool(live_status == "accepted") == bool(c.get("accepted"))
              and (live_error or None) == (c.get("error") or None)
              and stop == c.get("stop_after"))
        if not ok:
            mismatches.append({"seq": c["seq"], "recorded": c,
                               "live": {"http_status": r.get("http_status"),
                                        "error": r.get("error"),
                                        "stop_after": stop}})
    d1, rev1, turn1, phase1, stop1 = _fingerprint(g)
    fin = doc.get("final") or {}
    final_ok = (same(d1, fin.get("state_sha256"))
                and same(rev1, fin.get("revision"))
                and same(turn1, fin.get("economic_turn"))
                and same(phase1, fin.get("phase")))
    g.kill()

    out = {
        "format": "imperialism-lab-replay-verify/v1",
        "record": args.in_json,
        "build_matches": True,
        "initial_matches": True,
        "commands_replayed": len(doc["commands"]),
        "command_mismatches": mismatches,
        "final": {"recorded": fin,
                  "live": {"state_sha256": d1, "revision": rev1,
                           "economic_turn": turn1, "phase": phase1,
                           "last_stop": stop1}},
        "final_digest_identical": final_ok,
    }
    with open(args.out, "w") as f:
        json.dump(out, f, indent=2)
    if mismatches or not final_ok:
        print("P6 REPLAY FAIL: %d command mismatches, final identical=%s"
              % (len(mismatches), final_ok))
        return 1
    print("P6 REPLAY PASS: %d commands replayed against the same build; "
          "final state digest identical (%s)" % (len(doc["commands"]),
                                                d1[:12]))
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("record")
    r.add_argument("out")
    r.add_argument("port", type=int)
    r.add_argument("--policy", default=None,
                   choices=sorted(POLICIES) + [None])
    r.add_argument("--turns", type=int, default=10)
    r.add_argument("--mode", default="random")
    r.add_argument("--nation", type=int, default=None)
    r.add_argument("--seed-text", default="42")
    r.add_argument("--clock", type=int, default=0)
    r.add_argument("--difficulty", default="normal")
    r.add_argument("--scenario-id", type=int, default=None)
    p = sub.add_parser("replay")
    p.add_argument("in_json")
    p.add_argument("out")
    p.add_argument("port", type=int)
    args = ap.parse_args()
    if args.cmd == "record":
        sys.exit(do_record(args))
    sys.exit(do_replay(args))


if __name__ == "__main__":
    main()
