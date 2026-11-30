#!/usr/bin/env python3
"""P6 baseline policy 2 — DIPLOMATIC.

Objective (measured against what the core's diplomacy mechanics allow
inside the horizon — see the P6 receipt for the measurement): keep the
campaign at peace for the whole horizon (no declared war, no accepted
war join) AND end with the standing improved by at least 10 points to
100 or better with at least two great powers (standings run 0-255 and
start at 90 in a random game). Alliances with great powers are scored
as a bonus: the core's AI strength gate (diplomacy_phase/scores.rs,
measured) rejects early offers from a small power — 80 direct offers
drawn zero alliances on the random fixtures — so a baseline that
relied on them would have nothing to show.

Strategy (player-visible input only, from the diplomacy view — the
country-intel screen: per-nation mission, relationship, standing,
military band, territory; and the incoming decision cards, which carry
the core's own accept/refuse consequences):

  1. Standing investment: for the two weakest non-war great powers, a
     recurring $1,000 grant plus the top subsidy ladder step (95) while
     the standing stays below the offer threshold — the retail levers
     that move the standing (measured: about +0.3 per turn on the
     baseline fixture, 90 -> 102 in 40 turns). T5: the investment state
     is OBSERVED from the diplomacy view each turn (the row's active
     grant and trade policy are the core's own tables) — a ledger entry
     is added only when the post was accepted or is observed active, and
     stopping the investment actually cancels it (the core's toggle
     semantics), verified by re-reading the view.
  2. Alliance offers once the standing reaches 110 (every fifth turn,
     to keep the offer rate low); a treaty needing an entanglement
     confirmation is NOT confirmed (it would inherit wars, which this
     objective forbids).
  3. Peaceful by rule: incoming peace offers and non-aggression pacts
     are accepted; war-join requests refused; wars never start from
     this policy.

No machine learning: a fixed rule, run identically on every fixture.
"""
from p6common import BasePolicy

ACCEPT_POLICIES = ("peace_treaty", "non_aggression_pact", "alliance")
STANDING_OFFER_AT = 110   # start offering alliances above this
STANDING_GOAL = 100       # the objective's floor per target
IMPROVEMENT_GOAL = 10     # and at least this far above the start


class Diplomatic(BasePolicy):
    name = "diplomatic"
    objective = ("keep the campaign at peace for the horizon and end "
                 "with the standing improved by at least 10 points to "
                 "100 or better with at least two great powers "
                 "(alliances scored as bonus)")
    horizon = 40

    def began(self, view):
        self.alliances = 0
        self.grants_posted = 0
        self.subsidies_posted = 0
        self.grants_cancelled = 0
        self.subsidies_cancelled = 0
        # T5: the ledger is a shadow of the OBSERVED core state (the
        # diplomacy row's active grant / trade policy), not of the
        # commands we issued: a rejected post leaves no ledger entry,
        # and a stop actually cancels (the core's toggle) instead of
        # just forgetting.
        self.active_grants = set()
        self.active_subsidies = set()
        self._reconcile(view)
        self.alliance_offers = 0
        self.wars_declared = 0
        self.any_war = False
        dip = view.diplomacy() or {}
        self.standing_start = {n["nation"]: (n.get("standing") or 0)
                               for n in dip.get("nations") or []
                               if n.get("kind") == "great_power"
                               and not n.get("us")}

    def _investments_observed(self, row):
        """(grant active, subsidy active) from the core's own tables as
        the diplomacy view exposes them: the active grant object, and a
        non-neutral trade policy (the subsidy ladder sets the trade
        policy score; 100 is neutral)."""
        has_grant = row.get("grant") is not None
        has_subsidy = (row.get("trade_policy") or 100) != 100
        return has_grant, has_subsidy

    def _reconcile(self, view):
        """Rebuild the ledger from the observed view (called at began
        and after every post/cancel round)."""
        dip = view.diplomacy() or {}
        for n in dip.get("nations") or []:
            if n.get("us") or n.get("kind") != "great_power":
                continue
            has_grant, has_subsidy = self._investments_observed(n)
            t = n["nation"]
            if has_grant:
                self.active_grants.add(t)
            else:
                self.active_grants.discard(t)
            if has_subsidy:
                self.active_subsidies.add(t)
            else:
                self.active_subsidies.discard(t)

    def _targets(self, view):
        dip = view.diplomacy() or {}
        out = []
        for n in dip.get("nations") or []:
            if n.get("us"):
                continue
            if n.get("kind") != "great_power":
                continue
            if n.get("relationship") == "war":
                continue
            if (n.get("status") or {}).get("kind") != "independent":
                continue
            out.append(n)
        # weakest first: the core's strength gate (measured in
        # diplomacy_phase/scores.rs) makes a weak receiver more
        # willing to ally than a strong one
        out.sort(key=lambda n: ((n.get("military_band") or 9),
                                n.get("territory") or 99, n["nation"]))
        return out

    def _alliance_count(self, view):
        dip = view.diplomacy() or {}
        return sum(1 for n in dip.get("nations") or []
                   if not n.get("us") and n.get("kind") == "great_power"
                   and n.get("relationship") == "alliance")

    def turn(self, view):
        dip = view.diplomacy() or {}
        standing_of = {n["nation"]: (n.get("standing") or 0)
                       for n in dip.get("nations") or []}
        self.any_war = self.any_war or any(
            n.get("relationship") == "war"
            for n in dip.get("nations") or [] if not n.get("us"))
        turn_no = self.turn_count + 1
        changed = False
        for n in self._targets(view)[:2]:
            target = n["nation"]
            standing = standing_of.get(target, 90)
            if n.get("relationship") == "alliance":
                # the alliance is the terminal state of the
                # investment: actually cancel what is still active
                # (the core keeps a grant running until it is toggled
                # off; an un-cancelled grant keeps draining the
                # treasury for a target we no longer invest in)
                has_grant, has_subsidy = self._investments_observed(n)
                if has_grant:
                    r = self._cmd_checked(view, "diplomacy_order",
                                          {"target": target,
                                           "kind": "grant",
                                           "grant_amount": 1000,
                                           "recurring": True})
                    if r.get("status") == "accepted":
                        self.grants_cancelled += 1
                        changed = True
                if has_subsidy:
                    r = self._cmd_checked(view, "diplomacy_order",
                                          {"target": target,
                                           "kind": "subsidy",
                                           "policy_score": 95})
                    if r.get("status") == "accepted":
                        self.subsidies_cancelled += 1
                        changed = True
                continue
            has_grant, has_subsidy = self._investments_observed(n)
            if standing < STANDING_OFFER_AT:
                # F19/T5: diplomacy_order is a TOGGLE in the core —
                # posting the same grant/subsidy again cancels it. The
                # observation is the source of truth: post only when
                # the view shows the investment is NOT active, record
                # a ledger entry only when the post was accepted, and
                # never re-post something the core already carries.
                if not has_grant:
                    r = self._cmd_checked(view, "diplomacy_order",
                                          {"target": target,
                                           "kind": "grant",
                                           "grant_amount": 1000,
                                           "recurring": True})
                    if r.get("status") == "accepted":
                        self.grants_posted += 1
                        self.active_grants.add(target)
                        changed = True
                if not has_subsidy:
                    r = self._cmd_checked(view, "diplomacy_order",
                                          {"target": target,
                                           "kind": "subsidy",
                                           "policy_score": 95})
                    if r.get("status") == "accepted":
                        self.subsidies_posted += 1
                        self.active_subsidies.add(target)
                        changed = True
            else:
                # standing recovered: stop investing — which means
                # actually cancelling (the core's toggle), not just
                # forgetting, so the treasury stops bleeding.
                if has_grant:
                    r = self._cmd_checked(view, "diplomacy_order",
                                          {"target": target,
                                           "kind": "grant",
                                           "grant_amount": 1000,
                                           "recurring": True})
                    if r.get("status") == "accepted":
                        self.grants_cancelled += 1
                        self.active_grants.discard(target)
                        changed = True
                if has_subsidy:
                    r = self._cmd_checked(view, "diplomacy_order",
                                          {"target": target,
                                           "kind": "subsidy",
                                           "policy_score": 95})
                    if r.get("status") == "accepted":
                        self.subsidies_cancelled += 1
                        self.active_subsidies.discard(target)
                        changed = True
            if standing >= STANDING_OFFER_AT and turn_no % 5 == 0:
                r = self._cmd_checked(view, "diplomacy_order",
                                      {"target": target,
                                       "kind": "alliance"})
                self.alliance_offers += 1
                if r.get("result") == "entanglement_confirmation_required":
                    # the target is entangled in other wars: confirming
                    # would inherit them, which this objective forbids
                    pass
        if changed:
            self._reconcile(view)
        self.alliances = self._alliance_count(view)

    def answer_stop(self, view, task, decision):
        if task == "diplomacy_offer":
            policy = (decision or {}).get("raw", {}).get("policy", "")
            accept = policy in ACCEPT_POLICIES
            self._cmd_checked(view, "answer_diplomacy_offer",
                              {"accept": accept})
            return True
        if task == "diplomacy_war_join":
            self._cmd_checked(view, "answer_diplomacy_war_join",
                              {"accept": False})
            return True
        return super().answer_stop(view, task, decision)

    def score(self, view, harness):
        self.alliances = self._alliance_count(view)
        dip = view.diplomacy() or {}
        final = {n["nation"]: (n.get("standing") or 0)
                 for n in dip.get("nations") or []
                 if n.get("kind") == "great_power" and not n.get("us")}
        improved = sum(
            1 for n, s in final.items()
            if s >= STANDING_GOAL and s >=
            self.standing_start.get(n, 90) + IMPROVEMENT_GOAL)
        at_war = any(n.get("relationship") == "war"
                     for n in dip.get("nations") or [] if not n.get("us"))
        achieved = (not at_war and not self.any_war
                    and not self.wars_declared and improved >= 2)
        return {
            "objective": "peace for the horizon + >=2 great powers at "
                         "standing >=100 improved by >=10",
            "achieved": achieved,
            "alliances": self.alliances,
            "alliance_offers": self.alliance_offers,
            "grants_posted": self.grants_posted,
            "subsidies_posted": self.subsidies_posted,
            "grants_cancelled": self.grants_cancelled,
            "subsidies_cancelled": self.subsidies_cancelled,
            "standing_improved_count": improved,
            "standing_final": final,
            "any_war_during_run": self.any_war,
            "at_war_at_end": at_war,
            "rejections": self.rejections,
        }
