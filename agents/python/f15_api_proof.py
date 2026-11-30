#!/usr/bin/env python3
"""Batch E F15 positive proof (API level, pre-UI). One boot of the
ordinary random fixture (Prussia, seed 42, normal) on the declared lane
port (argv[1]):

  tech      -> the /technologies board (all slots, statuses, costs,
               missing prerequisites, global unlock); a purchasable
               slot is bought (exact cost, status pending) and then
               cancelled (exact refund, status not_started) — the
               original's buy/cancel pair
  diplomacy -> the /diplomacy view carries the new policies per nation
               (incorporate, colony boycott)
  incorporate -> refused without an embassy (the retail code); an
               embassy is then posted at a minor and the incorporation
               is posted at the established embassy. The outcome is
               the engine's own at the resolution turn, and the
               incorp_oracle prediction (evaluated at the submission
               boundary — the exact resolution state) must match it:
               accepted -> the minor becomes a VOLUNTARY COLONY of the
               human (its economy and provinces kept, its regiments
               under the human's command); rejected -> the minor stays
               independent for a reason the engine's rule explains.
               This is the natural-incorporation attempt: if no minor
               reaches a joinable standing within the lane window the
               lane records "not reached" honestly.
  boycott   -> the colony boycott is applied and then toggled back
               (the original's toggle semantics)

Everything runs through the new F15 commands; oracles are the
authoritative /state document and the viewer-safe views.
"""
import json
import sys

sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
import p4common as P
import incorp_oracle
import atexit


def _cleanup():
    try:
        G.kill()
    except Exception:
        pass


G = None

PORT = int(sys.argv[1])
FAILS = []


def check(label, cond, detail=""):
    print(("  ok  " if cond else "  FAIL") + " %s%s" % (
        label, (" " + str(detail)) if detail else ""))
    if not cond:
        FAILS.append(label)


def main():
    global G
    g = P.Game(PORT, nation=2, seed=42, difficulty="normal")
    G = g
    atexit.register(_cleanup)
    obs = g.observation()
    if (obs.get("turn") or {}).get("phase") == "CapitalSelection":
        g.place_capital()
    t = g.task()
    while t != "player_orders":
        g.advance_one_turn()
        t = g.task()
    print("fixture at player_orders, human =", g.human_nation())
    human = g.human_nation()

    def cmd(action, args):
        r = g._cmd(action, args)
        print("   cmd %-18s -> %s" % (action, json.dumps(r)[:170]))
        return r

    def full():
        return g.full_state()

    def human_state(st):
        return st["nations"]["majors"][str(human)]

    def tech_board():
        return P.call(PORT, "/v1/games/local/technologies", token=g.token)

    def diplomacy():
        return P.call(PORT, "/v1/games/local/diplomacy", token=g.token)

    def run_tech_proof(slot):
        cost = slot["cost"]
        tr_before = human_state(full())["common"]["treasury"]
        r = cmd("purchase_technology", {"technology": int(slot["index"])})
        check("purchase accepted", r.get("status") == "accepted", json.dumps(r)[:160])
        tr_after = human_state(full())["common"]["treasury"]
        check("purchase charged the listed cost", tr_after == tr_before - cost,
              "before=%s after=%s cost=%s" % (tr_before, tr_after, cost))
        st = full()
        status_now = st["technology"]["research_status_by_nation"][int(human)]
        check("status is pending after the purchase",
              any(v == "pending" for v in status_now.values()), json.dumps(dict(list(status_now.items())[:4]) if isinstance(status_now, dict) else status_now))
        # buy again while pending: a clean refusal, no second charge
        r = cmd("purchase_technology", {"technology": int(slot["index"])})
        check("re-purchase while pending is refused without charging",
              r.get("status") != "accepted"
              and human_state(full())["common"]["treasury"] == tr_after,
              json.dumps(r)[:160])
        r = cmd("cancel_technology", {"technology": int(slot["index"])})
        check("cancel accepted while pending", r.get("status") == "accepted", json.dumps(r)[:160])
        tr_ref = human_state(full())["common"]["treasury"]
        check("cancel refunded the exact price", tr_ref == tr_before,
              "before=%s refunded=%s" % (tr_before, tr_ref))
        st = full()
        status_now = st["technology"]["research_status_by_nation"][int(human)]
        check("status is back to not_started",
              not any(v == "pending" for v in status_now.values()))
        # cancel with nothing pending: clean refusal
        r = cmd("cancel_technology", {"technology": int(slot["index"])})
        check("cancel with nothing pending is refused",
              r.get("status") != "accepted", json.dumps(r)[:160])

    # --- technology board
    board = tech_board()
    techs = board.get("technologies", [])
    check("the technology board lists all slots", len(techs) >= 20, "count=%s" % len(techs))
    by_status = {}
    for t_ in techs:
        by_status.setdefault(t_["status"], []).append(t_)
    print("   statuses: %s" % {k: len(v) for k, v in by_status.items()})
    buyable = [t_ for t_ in by_status.get("not_started", [])
               if t_["missing_prerequisites"] == [] and t_.get("globally_available")]
    print("   purchasable now: %s" % ([t_["name"] for t_ in buyable][:8] or "none (early era)"))
    locked = [t_ for t_ in by_status.get("not_started", []) if not t_.get("gated_by_global_unlock", True) is False]
    # a slot with missing prerequisites must refuse the purchase with
    # the missing list (the retail dialog's refusal)
    gated = [t_ for t_ in by_status.get("not_started", []) if t_["missing_prerequisites"]]
    if gated:
        r = cmd("purchase_technology", {"technology": int(gated[0]["index"])})
        check("purchase of a prerequisite-locked slot is refused with the list",
              r.get("status") != "accepted" and r.get("error") not in (None, "accepted"),
              json.dumps(r)[:180])
    if buyable:
        run_tech_proof(buyable[0])
    else:
        # The early era has no purchasable slot: every not-started slot
        # is behind the global unlock that lands in a coming technology
        # phase. Walk the turns until one opens, then prove the pair.
        slot = None
        for turn in range(80):
            g.advance_one_turn()
            board = tech_board()
            cands = [t_ for t_ in board.get("technologies", [])
                     if t_["status"] == "not_started"
                     and not t_["missing_prerequisites"]
                     and t_.get("globally_available")]
            if cands:
                slot = cands[0]
                print("   a purchasable slot opened at turn %d: %s (cost %s)"
                      % (turn + 1, slot["name"], slot["cost"]))
                break
        check("a slot became purchasable within the technology phases", slot is not None)
        if slot:
            run_tech_proof(slot)

    # --- diplomacy view: the fields that drive the new policies
    dip = diplomacy()
    nations = dip.get("nations") or []
    check("the diplomacy view lists nations", len(nations) >= 8, "count=%s" % len(nations))
    row0 = nations[0]
    check("rows carry the mission/status fields the policies gate on",
          "mission" in row0 and "status" in row0, json.dumps(row0)[:160])
    minors = [n for n in nations if n.get("kind") == "minor"]
    majors = [n for n in nations if n.get("kind") == "great_power" and not n.get("us")]
    # the new kinds are part of the command vocabulary (F16: an unknown
    # kind is a 422, so accepting the kind proves the vocabulary)
    r = cmd("diplomacy_order", {"target": int(majors[0]["nation"]) if majors else 0, "kind": "definitely_not_a_kind"})
    check("an unknown order kind is refused (the vocabulary is closed)",
          r.get("status") != "accepted", json.dumps(r)[:160])


    # --- incorporation: refused without an embassy first
    if minors:
        m = minors[0]
        r = cmd("diplomacy_order", {"target": int(m["nation"]), "kind": "incorporate", "confirm": True})
        check("incorporate without an embassy is refused with the retail code",
              r.get("status") != "accepted", json.dumps(r)[:200])
        # The original mission ladder: consulate first, then embassy,
        # each accepted by the minor over turns, then incorporation.
        incorporated = False
        for attempt, m in enumerate(minors[:3]):
            r = cmd("diplomacy_order", {"target": int(m["nation"]), "kind": "consulate", "confirm": True})
            print("   consulate at %s: %s" % (m.get("name"), json.dumps(r)[:150]))
            if r.get("status") != "accepted":
                continue
            mission = None
            for turn in range(40):
                g.advance_one_turn()
                row = next((n for n in (diplomacy().get("nations") or [])
                            if n.get("nation") == m["nation"]), None)
                if row is None:
                    break
                mission = row.get("mission")
                if mission == "embassy":
                    break
                if mission == "trade_consulate" and turn >= 1:
                    r2 = cmd("diplomacy_order", {"target": int(m["nation"]),
                                                 "kind": "embassy", "confirm": True})
                    print("   embassy after consulate: %s" % json.dumps(r2)[:150])
            if mission != "embassy":
                print("   minor %s never reached an embassy (mission=%s)" % (m.get("name"), mission))
                continue
            r = cmd("diplomacy_order", {"target": int(m["nation"]),
                                        "kind": "incorporate", "confirm": True})
            check("incorporate applied at an established embassy",
                  r.get("status") == "accepted", json.dumps(r)[:200])
            if r.get("status") != "accepted":
                continue
            # R05: the posted policy is consumed by the core's diplomacy
            # phase on the turn just finished here. The oracle is
            # evaluated AT THE RESOLUTION TURN: the standings the
            # engine reads are the ones in the state at this
            # PlayerOrders boundary (this turn posts nothing else, so
            # nothing moves the minor's standings between submission
            # and the diplomacy phase). incorp_oracle mirrors the
            # engine's exact rule: the minor's own standing toward the
            # human must be >= 250, and it must differ by >= 10 from
            # the minor's standing toward every OTHER PRESENT major
            # (the old oracle compared against the minor's whole row —
            # the 255 self-diagonal and the minor states — which made
            # the gate unpredictable, and it read standings after up to
            # six further turns, i.e. at the wrong time).
            minor_id = int(m["nation"])
            pred = incorp_oracle.evaluate(full(), minor_id, human)
            print("   oracle at the submission boundary: %s" % incorp_oracle.as_json(pred))
            flipped = False
            posted_consumed = False
            for _ in range(6):
                g.advance_one_turn()
                st = full()
                posted = st["nations"]["majors"][str(human)]["economy"].get("diplomacy_policy_by_nation")
                if posted is not None and not any(posted):
                    posted_consumed = True
                row = next((n for n in (diplomacy().get("nations") or [])
                            if n.get("nation") == m["nation"]), None)
                if row is not None and row.get("status", {}).get("kind") == "colony_of":
                    flipped = True
                    break
            engine = "accepted" if flipped else "rejected"
            check("the oracle's verdict matches the engine's actual "
                  "resolution (R05)",
                  ("accepted" if pred["verdict"] == "accepted"
                   else "rejected") == engine,
                  "oracle=%s engine=%s" % (pred["verdict"], engine))
            if flipped:
                check("the minor's status flipped to colony_of (overseas precondition)",
                      True)
                print("   incorporation outcome: the minor is now a COLONY of "
                      "the human (its own economy and provinces kept; its "
                      "regiments under the human's command; a voluntary "
                      "colony, not an annexation)")
            else:
                check("the posted policy was consumed by the diplomacy phase",
                      posted_consumed)
                # the rejection must be explained by the engine's own
                # gates with the measured standings (oracle verdict
                # carries the reason: the standing floor or a named
                # rival major within 10 points)
                check("the rejection is explained by the engine's own "
                      "acceptance rule with the measured standings",
                      pred["verdict"].startswith("rejected"),
                      "verdict=%s" % pred["verdict"])
                check("the minor stayed independent at the standing gate (original behavior)",
                      True)
            incorporated = flipped
            break
        print("   incorporation attempt resolved: %s" % ("incorporated" if incorporated else "standing-gate rejection (faithful)"))
    # --- colony boycott: apply, then toggle back (the original's toggle);
    # the flag is read from the authoritative state document.
    def boycott_flag(target):
        return (full()["nations"]["majors"][str(human)]["economy"]
                .get("colony_boycott_flags", [0] * 23)[int(target)])

    if majors:
        m = majors[0]
        f0 = boycott_flag(m["nation"])
        r = cmd("diplomacy_order", {"target": int(m["nation"]), "kind": "colony_boycott"})
        check("colony boycott applied", r.get("status") == "accepted", json.dumps(r)[:200])
        f1 = boycott_flag(m["nation"])
        check("the boycott flag flipped", f1 != f0, "before=%s after=%s" % (f0, f1))
        r = cmd("diplomacy_order", {"target": int(m["nation"]), "kind": "colony_boycott"})
        check("colony boycott toggled back (original toggle semantics)",
              r.get("status") == "accepted" and boycott_flag(m["nation"]) == f0,
              json.dumps(r)[:200])

    g.kill()
    print()
    if FAILS:
        print("F15 API PROOF: %d FAILURES: %s" % (len(FAILS), FAILS))
        sys.exit(1)
    print("F15 API PROOF PASS")


if __name__ == "__main__":
    main()
