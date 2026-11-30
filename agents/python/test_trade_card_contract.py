#!/usr/bin/env python3
"""R07 contract test — the economic policy consumes the trade-offer card
in the shape the GATEWAY produces (top-level `commodity`/`amount`/
`unit_price`/`total_cost`/`buyer_cash`; no `raw` key — that key exists
only on the diplomacy cards).

Pure python, no gateway: the policy is fed a fake view whose card
matches the observation.rs serialization, and the lane asserts:
  1. a gateway-shaped cotton offer buys a POSITIVE quantity (the
     pre-fix code read `raw` and could not even see the commodity, so
     it declined every card — 550 answers, zero quantity bought);
  2. the per-decision cap (64) binds when the offer is larger;
  3. the affordability cap (buyer_cash // unit price) bounds the
     request when it sits below the per-decision cap;
  4. the request never costs more than the card reports the buyer can
     pay;
  5. a non-raw commodity (steel) is declined (the policy sells on its
     own terms via the deal book, it does not buy finished goods);
  6. an offer the buyer cannot even afford one unit of is declined
     (buying nothing is not a purchase);
  7. a card in the old/unknown shape (commodity only in `raw`)
     declines cleanly (quantity 0) without crashing — the exact
     failure mode the review measured (550 declines).
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import policy_economic  # noqa: E402


class FakeView:
    def __init__(self, card, cash=10000):
        self.card = card
        self.cash = cash
        self.commands = []

    def cmd(self, action, args=None, request_id=None):
        self.commands.append((action, args))
        return {"status": "accepted"}

    def observation(self):
        return {"pending_decision": self.card, "turn": {"economic_turn": 1}}

    def treasury(self):
        return self.cash


def make_card(commodity, amount, unit_price, market_price, buyer_cash,
              raw=None):
    card = {
        "kind": "trade_offer", "buyer": "Prussia", "seller": "Austria",
        "commodity": commodity, "amount": amount,
        "unit_price": unit_price, "market_price": market_price,
        "total_cost": unit_price * amount, "buyer_cash": buyer_cash,
    }
    if raw is not None:
        card["raw"] = raw
    return card


def run(card, cash=10000):
    view = FakeView(card, cash)
    policy = policy_economic.Economic(view)
    policy.answer_stop(view, "trade_offer", card)
    ans = [a for (act, a) in view.commands if act == "answer_trade_offer"]
    if not ans:
        raise SystemExit("no answer_trade_offer command issued")
    return ans[-1]


def check(label, cond):
    print(("PASS " if cond else "FAIL ") + label)
    return bool(cond)


def main():
    ok = True

    # 1. the gateway-shaped cotton offer: positive quantity, exactly
    #    the offered amount when affordable
    a = run(make_card("cotton", 3, 100, 100, 10000))
    ok &= check("gateway-shaped cotton offer buys a positive quantity "
                "(got %r)" % a, a.get("quantity", 0) > 0)
    ok &= check("it buys the offered amount when affordable (got %r)" % a,
                a.get("quantity") == 3)

    # 2. the per-decision cap: a 200-unit offer at an affordable price
    #    is clamped to 64
    a = run(make_card("cotton", 200, 100, 100, 100000))
    ok &= check("the 64-unit per-decision cap binds on a 200-unit offer "
                "(got %r)" % a, a.get("quantity") == 64)

    # 3. the affordability cap below the per-decision cap: 300 units
    #    at 200 cost 60000 but the buyer has 10000 -> at most 50
    a = run(make_card("cotton", 300, 200, 200, 10000))
    ok &= check("the affordability cap (buyer_cash // unit price) "
                "bounds the request (got %r)" % a, a.get("quantity") == 50)

    # 4. the request never exceeds the card's buyer_cash
    ok &= check("the request never costs more than the card says the "
                "buyer has (got %r, cost %d vs cash %d)"
                % (a, a["quantity"] * 200, 10000),
                a["quantity"] * 200 <= 10000)

    # 5. a finished good (steel) is declined
    a = run(make_card("steel", 50, 300, 300, 10000))
    ok &= check("a non-raw commodity (steel) is declined (got %r)" % a,
                a.get("quantity", 0) == 0)

    # 6. cannot afford a single unit: decline
    a = run(make_card("cotton", 10, 100, 100, 50))
    ok &= check("an offer the buyer cannot afford a unit of is "
                "declined (got %r)" % a, a.get("quantity", 0) == 0)

    # 7. the old shape (commodity only inside `raw`) declines cleanly:
    #    this is the exact input the pre-fix policy saw and misread
    a = run({"kind": "trade_offer", "buyer": "Prussia", "seller": "Austria",
             "raw": {"commodity": "cotton", "amount": 3,
                     "unit_price": 100}})
    ok &= check("a card with no top-level commodity declines cleanly "
                "(got %r)" % a, a.get("quantity", 0) == 0)

    if not ok:
        print("TRADE CARD CONTRACT TEST: FAIL")
        sys.exit(1)
    print("TRADE CARD CONTRACT TEST: PASS (7/7)")


if __name__ == "__main__":
    main()
