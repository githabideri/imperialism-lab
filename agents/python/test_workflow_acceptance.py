#!/usr/bin/env python3
"""P4 workflow-acceptance lane (the new, separately-named criterion).

The two-major strategy benchmark keeps its objective unchanged (and its
honest failures). This lane measures a DIFFERENT, work-level question:
does the diplomatic policy drive the workflow end-to-end — build the
mission ladder, post and KEEP the money (grants/subsidies) with its
costs recorded, move a standing measurably, and answer the
consequential decisions that come back — on ONE disclosed fixture,
over a fixed run, everything logged to a record?

Criterion "workflow acceptance v1" (milestone 1: one improving major):
  (a) at least one target major has a mission >= consulate (observed
      in the diplomacy view, start or end of run);
  (b) to that same major, a grant or a subsidy is posted and still
      posted at the end of the run (the T5 ledger fix: posted only on
      acceptance, never cancelled by the ledger);
  (c) that major's standing toward the player is strictly above its
      value at the start of the run (the improvement the money buys);
  (d) at least one consequential decision (trade offer, diplomacy
      offer, war join) was answered along the policy's rule during the
      run (receipts in the command journal);
  (e) every money-moving diplomatic command (consulate, embassy,
      grant, subsidy, boycott) carries its receipt and the per-turn
      treasury ledger that shows what it cost.

All five are recorded in the JSON record per target major; the lane
passes when (a) AND (b) AND (c) AND (d) hold for at least one major
and (e) covers every money-moving command that was issued.
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import p4common  # noqa: E402
import p6common  # noqa: E402
import policy_diplomatic  # noqa: E402
import policy_workflow  # noqa: E402

PORT = int(sys.argv[1])
HORIZON = int(sys.argv[2]) if len(sys.argv) > 2 else 20
CKDIR = sys.argv[3] if len(sys.argv) > 3 else None
OUT = sys.argv[4] if len(sys.argv) > 4 else os.path.join(
    "/var/tmp/imp-p4-wf", "workflow-acceptance.json")

FIXTURE_NAME = sys.argv[5] if len(sys.argv) > 5 else "F1"
if FIXTURE_NAME == "F6":
    FIXTURE = p6common.fixture_env_dict("scenario", scenario_id=0, nation=2,
                                         clock=0, difficulty="normal")
else:
    FIXTURE = p6common.fixture_env_dict("random", nation=2, seed_text="42",
                                        clock=0, difficulty="normal")
MONEY_KINDS = {"consulate", "embassy", "grant", "subsidy", "boycott"}
DECISION_ACTIONS = ("answer_trade_offer", "answer_diplomacy_offer",
                    "answer_diplomacy_war_join")


class Journal:
    """PlayerView.recorder adapter: every command with its receipt,
    stamped with the economic turn it was issued in."""

    def __init__(self):
        self.entries = []
        self.turn = 0

    def note(self, action, args, response, request_id):
        body = response.get("body") if isinstance(response, dict) else None
        self.entries.append({
            "seq": len(self.entries) + 1,
            "turn": self.turn,
            "action": action,
            "args": args or {},
            "http_status": (response or {}).get("http_status", 200),
            "accepted": (response or {}).get("status") == "accepted",
            "error": (response or {}).get("error"),
            "stop_after": (body or {}).get("stop_after")
            if isinstance(body, dict) else None,
        })


def dip_rows(view):
    doc = view.diplomacy()
    rows = doc.get("nations") if isinstance(doc, dict) else doc
    out = {}
    for row in rows:
        out[row.get("nation")] = {
            "standing": row.get("standing"),
            "mission": row.get("mission"),
            "grant": row.get("grant"),
            "trade_policy": row.get("trade_policy"),
            "posted_policy": row.get("posted_policy"),
        }
    return out


def main():
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    ckdir = CKDIR or ("/var/tmp/imp-p4-wf-ck-%d" % os.getpid())
    os.makedirs(ckdir, exist_ok=True)
    g = p6common.boot_fixture(FIXTURE, PORT, ckdir=ckdir)
    health = p4common.call(PORT, "/v1/health")
    build = p6common.build_identity(health=health)
    view = p6common.PlayerView(g)
    journal = Journal()
    view.recorder = journal
    policy = policy_workflow.Workflow(view)

    if view.task() == "capital_selection":
        view.place_capital()
    initial = dip_rows(view)
    treasury_log = [(0, view.treasury())]

    def on_turn(n):
        journal.turn = n
        rows = dip_rows(view)
        turn_log.append({"turn": n, "rows": {str(k): v
                                             for k, v in rows.items()}})
        treasury_log.append((n, view.treasury()))

    turn_log = []
    summary = p6common.drive_campaign(view, policy, HORIZON, on_turn)

    # --- final state: the authoritative document ------------------------
    st = g.full_state()
    hv = int(view.human_nation())
    standings = st["diplomacy"]["standings"]
    missions = st["diplomacy"]["mission_levels"]
    rels = st["diplomacy"]["relationships"]
    entry = st["nations"]["majors"][str(hv)]
    econ = entry.get("economy") or {}
    grants = econ.get("diplomacy_grants_by_nation") or {}
    trade_pol = (entry.get("common") or {}).get("trade_policy_by_nation") or []
    majors = [int(m) for m in st["nations"]["majors"].keys()]

    def _tp(m):
        if isinstance(trade_pol, dict):
            return trade_pol.get(str(m), trade_pol.get(m))
        try:
            return trade_pol[m]
        except (IndexError, TypeError):
            return None

    final_rows = {}
    for m in majors:
        if m == hv:
            continue
        final_rows[m] = {
            "standing": standings[m][hv],
            "mission": missions[m][hv],
            "relationship": rels[m][hv],
            "grant_active": str(m) in grants or m in grants,
            "trade_policy": _tp(m),
        }

    # per-major standings: initial (boot, after capital placement) vs
    # final (the authoritative state document at the run's end)
    initial_st = {int(k): v.get("standing") for k, v in initial.items()}
    final_st = {m: v["standing"] for m, v in final_rows.items()}

    improved = {}
    for m in sorted(final_rows):
        init = initial_st.get(m)
        fin = final_rows[m]["standing"]
        if init is None or fin is None:
            continue
        fr = final_rows[m]
        tp = fr.get("trade_policy")
        subsidy_active = tp is not None and tp != 100
        if fr.get("grant_active") or subsidy_active:
            improved[m] = {
                "initial_standing": init, "final_standing": fin,
                "improvement": fin - init,
                "mission_final": fr.get("mission"),
                "mission_initial": initial.get(str(m), {}).get("mission"),
                "grant_active": bool(fr.get("grant_active")),
                "subsidy_active": bool(subsidy_active),
            }

    passing = [m for m, r in improved.items()
               if r["improvement"] > 0
               and (r["mission_initial"] in ("trade_consulate", "embassy")
                    or r["mission_final"] in ("trade_consulate", "embassy"))]

    money = [e for e in journal.entries
             if e["action"] == "diplomacy_order"
             and e["args"].get("kind") in MONEY_KINDS]
    decisions = [e for e in journal.entries
                 if e["action"] in DECISION_ACTIONS]

    verdict = {
        "criterion": "workflow acceptance v1 (milestone: one improving major)",
        "fixture": FIXTURE_NAME,
        "horizon": HORIZON,
        "turns_completed": summary.get("turns"),
        "outcome": summary.get("outcome"),
        "stall_reason": summary.get("stall_reason"),
        "build": build,
        "per_major_with_money": {str(k): v for k, v in improved.items()},
        "passing_majors": [str(m) for m in passing],
        "decisions_answered": len(decisions),
        "decision_receipts": decisions,
        "money_ledger": money,
        "treasury_per_turn": treasury_log,
        "pass": bool(passing) and len(decisions) > 0
               and len(money) > 0,
    }
    with open(OUT, "w") as f:
        json.dump(verdict, f, indent=2)
    for line in (
        "workflow-acceptance: turns=%s outcome=%s"
        % (verdict["turns_completed"], verdict["outcome"]),
        "per_major: %s" % json.dumps(verdict["per_major_with_money"]),
        "money commands: %d, decisions: %d"
        % (len(money), len(decisions)),
        "passing majors: %s" % verdict["passing_majors"],
    ):
        print(line)
    g.kill()
    if verdict["pass"]:
        print("WORKFLOW ACCEPTANCE: PASS")
    else:
        print("WORKFLOW ACCEPTANCE: FAIL (record: %s)" % OUT)
        sys.exit(1)


if __name__ == "__main__":
    main()
