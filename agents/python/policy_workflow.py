"""Workflow-acceptance composite policy (P4 criterion, 2026-11-30).

A single policy object for the workflow lane: it runs the economic
policy's trade-offer rules (criterion d: consequential decisions
answered with receipts - the random fixtures generate trade offers,
not diplomatic ones) and the diplomatic policy's money logic
(criteria a-c: missions, held grants/subsidies, improving
standings). It composes the two existing policies unchanged; the
strategy benchmark keeps its own single-domain policies.
"""
import policy_economic
import policy_diplomatic

DECISION_TASKS = {"trade_offer", "diplomacy_offer", "diplomacy_war_join"}


class Workflow:
    name = "workflow"
    objective = ("workflow acceptance v1: within the horizon, at least "
                 "one major's mission reaches >= trade_consulate with a "
                 "grant or subsidy held active and an improved standing, "
                 "while >=1 consequential decision is answered under the "
                 "policies' rules")
    horizon = 40

    def __init__(self, view):
        self.econ = policy_economic.Economic(view)
        self.dip = policy_diplomatic.Diplomatic(view)
        # mirror the attributes the driver touches (bound, not the
        # raw function: an instance-attribute function does not self-bind)
        import types
        self._cmd_checked = types.MethodType(
            policy_economic.BasePolicy._cmd_checked, self)
        self.view = view
        self.turn_count = 0
        self.rejections = {}


    def turn(self, view):
        # Sales/purchases first (they make and need the cash), then the
        # diplomatic money orders (cheap, low-risk).
        self.econ.turn(view)
        self.dip.turn(view)

    def answer_stop(self, view, task, decision):
        if task == "trade_offer":
            return self.econ.answer_stop(view, task, decision)
        if task in ("diplomacy_offer", "diplomacy_war_join"):
            return self.dip.answer_stop(view, task, decision)
        # everything else: the shared neutral/peaceful walk
        return policy_economic.BasePolicy.answer_stop(
            self, view, task, decision)
