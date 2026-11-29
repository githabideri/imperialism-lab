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
     recurring $1,000 grant plus the top subsidy ladder step (95) every
     turn — the retail levers that move the standing (measured: about
     +0.3 per turn on the baseline fixture, 90 -> 102 in 40 turns).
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
        # F19: per-target ledger of investments currently active in
        # the core (diplomacy_order is a toggle; see turn()).
        self.active_grants = set()
        self.active_subsidies = set()
        self.alliance_offers = 0
        self.wars_declared = 0
        self.any_war = False
        dip = view.diplomacy() or {}
        self.standing_start = {n["nation"]: (n.get("standing") or 0)
                               for n in dip.get("nations") or []
                               if n.get("kind") == "great_power"
                               and not n.get("us")}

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
        for n in self._targets(view)[:2]:
            target = n["nation"]
            standing = standing_of.get(target, 90)
            if n.get("relationship") == "alliance":
                # the alliance is the terminal state of the
                # investment; re-arm the ledger for a later breakdown
                self.active_grants.discard(target)
                self.active_subsidies.discard(target)
                continue
            if standing < STANDING_OFFER_AT:
                # F19: diplomacy_order is a TOGGLE in the core —
                # posting the same grant/subsidy again cancels it, so
                # the old every-turn re-post alternated
                # invest/cancel. The ledger keeps the investment
                # continuous: post once, hold while standing stays
                # low, clear (re-arm) once it recovers.
                if target not in self.active_grants:
                    self._cmd_checked(view, "diplomacy_order",
                                      {"target": target, "kind": "grant",
                                       "grant_amount": 1000,
                                       "recurring": True})
                    self.grants_posted += 1
                    self.active_grants.add(target)
                if target not in self.active_subsidies:
                    self._cmd_checked(view, "diplomacy_order",
                                      {"target": target, "kind": "subsidy",
                                       "policy_score": 95})
                    self.subsidies_posted += 1
                    self.active_subsidies.add(target)
            else:
                self.active_grants.discard(target)
                self.active_subsidies.discard(target)
            if standing >= STANDING_OFFER_AT and turn_no % 5 == 0:
                r = self._cmd_checked(view, "diplomacy_order",
                                      {"target": target,
                                       "kind": "alliance"})
                self.alliance_offers += 1
                if r.get("result") == "entanglement_confirmation_required":
                    # the target is entangled in other wars: confirming
                    # would inherit them, which this objective forbids
                    pass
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
            "standing_improved_count": improved,
            "standing_final": final,
            "any_war_during_run": self.any_war,
            "at_war_at_end": at_war,
            "rejections": self.rejections,
        }
