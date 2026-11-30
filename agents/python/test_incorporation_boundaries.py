#!/usr/bin/env python3
"""P4B lane — controlled boundary tests for the incorporation gate (R05).

The engine's acceptance rule (upstream `diplomacy_phase/mod.rs`,
`minor_would_accept_join_empire`, consumed by `diplomacy_phase/offers.rs`
at the diplomacy phase of the turn that resolves the posted offer):

    accept  iff  the minor is independent
         and  the minor's standing toward the human >= 250
         and  for every PRESENT major other than the human, the minor's
              standing toward it differs from that toward the human by
              >= 10 (abs).

This lane measures the ACTUAL ENGINE VERDICT at each boundary by
constructing the exact state: boot the ordinary fixture once, save the
v2 checkpoint at the PlayerOrders boundary, EDIT the state document
(standings, missions, wars, major presence — the checkpoint decoder
carries no content hash, and provenance is informational on read), boot
a fresh gateway from the edited document (IMPERIALISM_CHECKPOINT), post
the incorporation order, resolve the turn, and read the outcome from
the authoritative state document. The incorp_oracle prediction on the
same document must equal the engine's verdict in every case; any
mismatch is a lane failure.

Cases (human = major 2, target minor = 13, constraining rival major =
0; the other majors 1/3/4/5/6 sit at a non-constraining 200):

  c249          standing 249 toward the human      -> rejected (floor)
  c250_240      250 vs rival 240 (gap exactly 10)  -> accepted
  c250_241      250 vs rival 241 (gap 9)           -> rejected (gap)
  c255_245      255 vs rival 245 (gap exactly 10)  -> accepted
  c255_246      255 vs rival 246 (gap 9)           -> rejected (gap)
  cmissing      250 vs 240, but the rival major has
                no entry in the nation maps        -> accepted (the
                engine's loop skips absent majors)
  cnoembassy    acceptable standings, no embassy   -> refused at
                SUBMISSION (the retail gate, before the engine)
  cwar          acceptable standings; the minor at
                war with another major (not the
                human)                             -> accepted by the
                minor but entangled: the human gets
                a JoinEmpireWithWarEntanglements
                decision, the minor stays independent

One port (the lane boots sequentially; the runner declares it). The
lane never touches the production instance.
"""
import json
import os
import sys
import uuid

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import p4common as P  # noqa: E402
import p5common  # noqa: E402
import incorp_oracle  # noqa: E402

HUMAN = 2
MINOR = 13
RIVAL = 0
OTHER_MAJORS = (1, 3, 4, 5, 6)
FAR = 200  # non-constraining: |200 - 249..255| >= 45

SCRATCH = "/var/tmp/imp-p4b"


class CaseOutcome(dict):
    pass


def minor_row(st):
    return st["diplomacy"]["standings"][MINOR]


def prepare_case(base_doc, case):
    """Return a new doc dict with the case's state edits applied."""
    doc = json.loads(json.dumps(base_doc))  # deep copy
    st = doc["state"]
    row = minor_row(st)
    rel = st["diplomacy"]["relationships"]
    rt = st["diplomacy"]["relationship_turns"]
    turn = (doc.get("turn") or {}).get("economic_turn", 1)

    row[HUMAN] = FAR  # overwritten per case below
    row[RIVAL] = FAR
    for m in OTHER_MAJORS:
        row[m] = FAR
    # the fixture starts with no mission at the minor; set it explicitly
    # (embassy is the submission gate) — cnoembassy keeps it "none".
    st["diplomacy"]["mission_levels"][HUMAN][MINOR] = "embassy"
    rel[HUMAN][MINOR] = "peace"
    rel[MINOR][HUMAN] = "peace"

    if case == "c249":
        row[HUMAN] = 249
        row[RIVAL] = 200
    elif case == "c250_240":
        row[HUMAN] = 250
        row[RIVAL] = 240
    elif case == "c250_241":
        row[HUMAN] = 250
        row[RIVAL] = 241
    elif case == "c255_245":
        row[HUMAN] = 255
        row[RIVAL] = 245
    elif case == "c255_246":
        row[HUMAN] = 255
        row[RIVAL] = 246
    elif case == "cmissing":
        row[HUMAN] = 250
        row[RIVAL] = 240
        # the rival major has no entry in the nation maps: the engine's
        # all-majors loop skips nations that are not present.
        st["nations"]["majors"].pop(str(RIVAL), None)
        doc["interior_planning"] = [e for e in doc["interior_planning"]
                                    if e[0] != RIVAL]
    elif case == "cnoembassy":
        row[HUMAN] = 250
        row[RIVAL] = 240
        st["diplomacy"]["mission_levels"][HUMAN][MINOR] = "none"
    elif case == "cwar":
        row[HUMAN] = 250
        row[RIVAL] = 240
        # the minor is at war with another major (3); the war was
        # established BEFORE the current turn (relationship_turns
        # strictly older than the turn), and the human is not at war
        # with that major — the exact has_alliance_guard shape.
        k = 3
        rel[k][MINOR] = "war"
        rel[MINOR][k] = "war"
        rt[k][MINOR] = max(0, turn - 1)
        rt[MINOR][k] = max(0, turn - 1)
    else:
        raise SystemExit("unknown case %r" % case)
    return doc


def boot_from(path, port, ckdir, case):
    return p5common.LabGame(
        port, nation=HUMAN, seed="42", difficulty="normal", mode="random",
        shared_ckdir=ckdir,
        extra_env={"IMPERIALISM_CHECKPOINT": path})


def minor_state(st):
    common = st["nations"]["minors"][str(MINOR)]["common"]
    return common["status"]


def posted_policy(st):
    return (st["nations"]["majors"][str(HUMAN)]["economy"]
            .get("diplomacy_policy_by_nation"))


def walk(g, stop_on_diplomacy_offer=False):
    """Close every stop until PlayerOrders (or, in the cwar case, until
    the human's pending decision is up — observed, not answered)."""
    for _ in range(80):
        t = g.task()
        if t == "player_orders":
            return g.observation()
        if t is None:
            g._cmd("advance", {})
            continue
        if t == "diplomacy_offer" and stop_on_diplomacy_offer:
            return g.observation()
        if t == "diplomacy_offer":
            g._cmd("answer_diplomacy_offer", {"accept": False})
            continue
        if t == "diplomacy_war_join":
            g._cmd("answer_diplomacy_war_join", {"accept": False})
            continue
        if t == "trade_offer":
            g._cmd("answer_trade_offer", {"quantity": 0, "stop_buying": False})
            continue
        if t == "deal_book":
            g._cmd("close_turn_deal_book", {})
            continue
        if t in ("newspaper",):
            g._cmd("close_newspaper", {"music": False})
            continue
        if t in ("council_of_governors",):
            g._cmd("close_council_of_governors", {})
            continue
        if t in ("land_battle", "naval_battle"):
            g._cmd("resolve_" + t, {})
            continue
        if t == "town_naming":
            g._cmd("name_pending_town", {"use_suggestion": True})
            continue
        raise SystemExit("unhandled stop %r in %s" % (t, g.task()))
    raise SystemExit("walk did not reach a stable boundary")


def run_case(base_doc, case, port, ckdir, out):
    os.makedirs(SCRATCH, exist_ok=True)
    path = os.path.join(SCRATCH, "p4b-%s-%d.json" % (case, os.getpid()))
    doc = prepare_case(base_doc, case)
    with open(path, "w") as f:
        json.dump(doc, f)
    g = boot_from(path, port, ckdir, case)
    res = {"case": case, "pass": False,
           "oracle": None, "engine": None, "detail": {}}
    try:
        assert g.task() == "player_orders", \
            "restore did not land at PlayerOrders (got %r)" % g.task()
        # the oracle on the EXACT document the engine is about to read
        res["oracle"] = incorp_oracle.evaluate(g.full_state(), MINOR, HUMAN)
        r = g._cmd("diplomacy_order", {"target": MINOR, "kind": "incorporate",
                                       "confirm": True})
        res["detail"]["submission"] = r
        if case == "cnoembassy":
            # the engine verdict for this case is the submission refusal
            # (the retail gate runs before the diplomacy phase)
            res["engine"] = "refused:submission"
            res["pass"] = (r.get("status") != "accepted"
                           and "embassy" in json.dumps(r).lower())
            print("  %-12s refused at submission: %s"
                  % (case, json.dumps(r)[:150]))
            return res
        if r.get("status") != "accepted":
            raise SystemExit("submission unexpectedly refused: %r" % r)
        g._cmd("finish_player_orders", {"turn_alerts": False})
        walk(g, stop_on_diplomacy_offer=(case == "cwar"))
        st = g.full_state()
        status = minor_state(st)
        res["detail"]["minor_status"] = status
        if case == "cwar":
            # the decision can surface as its own stop task or as the
            # pending decision on the player-orders screen; either way
            # the observation carries it — observe, do not answer.
            obs = g.observation()
            pd = obs.get("pending_decision")
            pol = ((pd or {}).get("raw") or {}).get("policy", "")
            res["detail"]["pending_decision"] = pd
            res["detail"]["obs_task"] = (obs.get("player_task") or {}).get("task")
            if pol == "join_empire_with_war_entanglements" and \
                    status.get("kind") == "independent":
                res["engine"] = ("accepted:entanglement_decision"
                                 "(minor stays independent until the "
                                 "human decides)")
                # the peace policy: the human declines the entanglement;
                # the minor must still be independent afterwards
                g._cmd("answer_diplomacy_offer", {"accept": False})
                st2 = g.full_state()
                res["detail"]["after_refusal"] = minor_state(st2)
                if minor_state(st2).get("kind") != "independent":
                    res["engine"] = "UNEXPECTED:" + json.dumps(minor_state(st2))
            else:
                res["engine"] = ("UNEXPECTED:%s/pol=%s" % (status, pol))
        elif status.get("kind") == "colony_of" and status.get("nation") == HUMAN:
            res["engine"] = "accepted:colony"
        else:
            p = posted_policy(st)
            consumed = p is None or not any(p or [])
            res["detail"]["posted_consumed"] = consumed
            res["engine"] = "rejected:stayed_independent"
        ok = (res["engine"] == "accepted:colony"
              and res["oracle"]["verdict"] == "accepted") or \
             (res["engine"] == "rejected:stayed_independent"
              and res["oracle"]["verdict"].startswith("rejected")) or \
             (case == "cwar"
              and res["engine"].startswith("accepted:entanglement_decision")
              and res["oracle"]["verdict"] == "accepted")
        res["pass"] = ok
        print("  %-12s engine=%s oracle=%s %s"
              % (case, res["engine"], res["oracle"]["verdict"],
                 "ok" if ok else "MISMATCH"))
    finally:
        g.kill()
    out.append(res)
    return res


def main():
    port = int(sys.argv[1])
    cases = sys.argv[2:] or [
        "c249", "c250_240", "c250_241", "c255_245", "c255_246",
        "cmissing", "cnoembassy", "cwar"]
    out = []

    # 1. the base fixture: one boot, the checkpoint document
    base_ckdir = os.path.join(SCRATCH, "ck-base")
    os.makedirs(base_ckdir, exist_ok=True)
    g = p5common.LabGame(port, nation=HUMAN, seed="42",
                         difficulty="normal", mode="random",
                         shared_ckdir=base_ckdir)
    if not g.drain_to_player_orders():
        raise SystemExit("fixture never reached player_orders")
    base_path = g.checkpoint_save()
    base_doc = json.load(open(base_path))
    g.kill()
    print("base fixture at PlayerOrders, checkpoint:", base_path)
    print("  turn=%s human=%s" % (base_doc.get("turn", {}).get("economic_turn"),
                                  base_doc.get("human_nation")))

    # 2. the cases: sequential boots from edited documents
    for i, case in enumerate(cases):
        ckdir = os.path.join(SCRATCH, "ck-%s-%d" % (case, i))
        os.makedirs(ckdir, exist_ok=True)
        run_case(base_doc, case, port, ckdir, out)

    failed = [r["case"] for r in out if not r["pass"]]
    with open(os.path.join(SCRATCH, "p4b-results-%d.json" % os.getpid()), "w") as f:
        json.dump({"fixture": "Prussia/nation2/seed42/normal",
                   "checkpoint_turn": base_doc.get("turn"),
                   "cases": out}, f, indent=2)
    if failed:
        print("P4B BOUNDARY LANE: %d/%d cases FAIL: %s"
              % (len(failed), len(out), failed))
        sys.exit(1)
    print("P4B BOUNDARY LANE PASS: %d/%d cases match the engine's verdict"
          % (len(out), len(out)))


if __name__ == "__main__":
    main()
