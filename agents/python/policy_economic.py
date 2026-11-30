#!/usr/bin/env python3
"""P6 baseline policy 1 — ECONOMIC.

Objective: grow the treasury to at least 130% of its value at the start
of the campaign, within the horizon.

Strategy (player-visible input only, from the board-of-trade,
city-orders and city-economy views — the same screens a player in the
browser has):

  1. Merchant marine: keep the early merchant ship slots at the core's
     own limits — ships launch at the city phase and each one carries
     the board-of-trade sales; without them the sellable limit is a
     handful of units per turn no matter how much stock there is.
  2. Sell the finished goods: post sell orders for every finished
     commodity in stock (the initial stockpile is finished goods,
     priced at roughly triple the raw materials in the market rows —
     measured on the baseline fixture: fabric 291 / lumber 292 /
     paper 279 / steel 322 vs cotton 94 / wool 100 / timber 93).
  3. Buy the raw inputs: standing buy bids on the three raw materials
     that have live offers (cotton, wool, timber) so the factories can
     keep producing once the initial stock is gone.
  4. Capacity: build at most one factory per turn, and only while the
     treasury stays above a floor of 60% of the start value (measured:
     an unrestricted build-everything strategy empties the treasury
     inside three turns — the factories cost roughly 1,400 each on
     this fixture).

  5. Peace: the inherited default stop answers — no wars. Incoming
     trade offers for the raw inputs we bid on are ACCEPTED (a
     sustained supply loop: selling the one-shot initial stock alone
     is not proof of sustained purchasing and production); offers
     for anything else are still declined (a sale is better done on
     our own terms).
     R07: the offer card is the gateway's player-language card
     (gateway/src/observation.rs, the trade_offer arm): the fields
     `commodity`, `amount`, `unit_price`, `total_cost`, `buyer_cash`
     live at the card's TOP LEVEL — the `raw` key only exists on the
     diplomacy decision cards. The purchase is capped so the cost
     never exceeds the buyer's cash as the card reports it.

No machine learning: a fixed rule, run identically on every fixture.
"""
from p6common import BasePolicy

# The manufactured items in the order the retail dialog lists them.
ITEMS = [
    "item:arms",
    "item:fabric",
    "item:hardware",
    "item:furniture",
    "item:steel",
]
# The factory expansions in a fixed build order (textiles first).
FACTORIES = [
    "expansion:textile_mill",
    "expansion:steel_mill",
    "expansion:metalworks",
    "expansion:furniture_factory",
    "expansion:lumber_mill",
]
# The early (buildable from turn one) merchant slots.
MERCHANT_SHIPS = [
    "ship:merchant_early_primary",
    "ship:merchant_early_secondary",
]
# The raw inputs to keep a standing buy bid on (max four simultaneous
# buy bids in the core; three here leaves one free).
RAW_INPUTS = ["cotton", "wool", "timber"]

KEEP_BUFFER = 2               # stock kept unsold per commodity
TREASURY_FLOOR_FRACTION = 0.6   # no building below 60% of the start


class Economic(BasePolicy):
    name = "economic"
    objective = ("grow the treasury to at least 130% of its starting "
                 "value within the horizon (merchant marine + selling "
                 "finished goods + buying raw inputs; no wars)")
    horizon = 40

    def began(self, view):
        self.treasury_start = view.treasury() or 0
        self.sales_posted = 0
        self.orders_issued = 0
        self.ships_ordered = 0
        self.factories_built = 0
        self.trade_accepts = 0
        self.trade_declines = 0
        self.trade_purchased_units = 0
        self.trade_cost_spent = 0

    def answer_stop(self, view, task, decision):
        """F19/R07: the policy's intended purchases are the raw inputs.

        The decision card is the gateway's player-language trade card
        (observation.rs trade_offer arm): `commodity`, `amount`,
        `unit_price`, `total_cost`, `buyer_cash` at the TOP level —
        the `raw` key does not exist on trade cards (it is a diplomacy
        card field), so reading it is how the old version silently
        declined every offer (550 recorded answers, zero quantity).

        An offer selling a raw input is accepted with a quantity the
        buyer's cash can pay (qty * unit_price <= buyer_cash, the
        card's own numbers; the core clamps the reply further) and a
        per-decision cap of 64 units, so a single decision can never
        drain the campaign's treasury. Every other offer is declined,
        keeping the policy's documented sell-on-our-own-terms
        principle. If the raw input is offered but the buyer cannot
        afford a unit, the offer is declined (buying nothing is not
        a purchase)."""
        if task == "trade_offer":
            card = decision if isinstance(decision, dict) else {}
            commodity = card.get("commodity") or ""
            amount = int(card.get("amount") or 0)
            unit_price = int(card.get("unit_price") or 0)
            total_cost = card.get("total_cost")
            if total_cost is None:
                total_cost = amount * unit_price
            buyer_cash = int(card.get("buyer_cash") or 0)
            if commodity in RAW_INPUTS and amount > 0 and unit_price > 0:
                affordable = buyer_cash // unit_price
                qty = min(amount, 64, affordable)
                if qty > 0:
                    self._cmd_checked(view, "answer_trade_offer",
                                      {"quantity": qty,
                                       "stop_buying": False})
                    self.trade_accepts += 1
                    self.trade_purchased_units += qty
                    self.trade_cost_spent += qty * unit_price
                    return True
            self._cmd_checked(view, "answer_trade_offer",
                              {"quantity": 0, "stop_buying": False})
            self.trade_declines += 1
            return True
        return super(Economic, self).answer_stop(view, task, decision)

    def _orders(self, view):
        return {o["order"]: o
                for o in (view.city_orders().get("orders") or [])}

    def turn(self, view):
        orders = self._orders(view)
        treasury = view.treasury() or 0
        floor = max(2000, int(self.treasury_start * TREASURY_FLOOR_FRACTION))

        # 1. merchant marine at the core's own limits
        for name in MERCHANT_SHIPS:
            o = orders.get(name)
            if not o:
                continue
            maximum = o.get("limit") or 0
            quantity = o.get("quantity") or 0
            if (maximum > quantity
                    and o.get("constraint") not in ("Locked",
                                                    "NotUniversity",
                                                    "CapabilityLocked")):
                r = self._cmd_checked(view, "set_city_order",
                                      {"order": name, "quantity": maximum})
                if r.get("status") == "accepted":
                    self.ships_ordered += 1

        # 2. capacity: at most one factory this turn, above the floor,
        # while no item line has production capacity yet
        item_lines_open = any((orders.get(n) or {}).get("limit", 0) > 0
                              for n in ITEMS)
        if treasury >= floor and not item_lines_open:
            for name in FACTORIES:
                o = orders.get(name)
                if not o:
                    continue
                maximum = o.get("limit") or 0
                quantity = o.get("quantity") or 0
                if maximum > quantity:
                    r = self._cmd_checked(view, "set_city_order",
                                          {"order": name,
                                           "quantity": quantity + 1})
                    if r.get("status") == "accepted":
                        self.orders_issued += 1
                        self.factories_built += 1
                    break

        # 3. production: item orders at the core's own limits
        for name in ITEMS:
            o = orders.get(name)
            if not o:
                continue
            maximum = o.get("limit") or 0
            quantity = o.get("quantity") or 0
            if (maximum > quantity
                    and o.get("constraint") not in ("Locked",
                                                    "NotUniversity",
                                                    "CapabilityLocked")):
                r = self._cmd_checked(view, "set_city_order",
                                      {"order": name, "quantity": maximum})
                if r.get("status") == "accepted":
                    self.orders_issued += 1

        # 4. the board of trade: sell the surplus, buy the raw inputs
        bot = view.board_of_trade() or {}
        for row in bot.get("rows") or []:
            if row.get("locked"):
                continue
            stock = row.get("stock") or 0
            limit = row.get("sell_limit") or 0
            qty = min(limit, stock - KEEP_BUFFER)
            if qty > 0:
                r = self._cmd_checked(view, "set_trade_order",
                                      {"commodity": row["commodity"],
                                       "order": "sell", "quantity": qty})
                self.sales_posted += 1
        for row in bot.get("rows") or []:
            if row.get("commodity") not in RAW_INPUTS:
                continue
            if row.get("locked"):
                continue
            if (row.get("top_offers") and row.get("order") != "buy"):
                r = self._cmd_checked(view, "set_trade_order",
                                      {"commodity": row["commodity"],
                                       "order": "buy", "quantity": 1})
                if r.get("status") == "accepted":
                    self.orders_issued += 1

    def score(self, view, harness):
        end = harness.get("treasury_end", 0)
        start = self.treasury_start or harness.get("treasury_start", 0)
        achieved = bool(start > 0 and end >= start * 1.3)
        return {
            "objective": "treasury >= 130% of start",
            "achieved": achieved,
            "turns_to_objective": self.turn_count,
            "treasury_start": start,
            "treasury_end": end,
            "treasury_change": end - start,
            "ships_ordered": self.ships_ordered,
            "factories_built": self.factories_built,
            "orders_issued": self.orders_issued,
            "sales_posted": self.sales_posted,
            # R07: what the policy actually bought from incoming offers
            # (accepted quantity at the offer price; the core clamps the
            # reply, so the filled quantity can only be lower — the
            # treasury delta in this row is the measured cross-check).
            "trade_accepts": self.trade_accepts,
            "trade_declines": self.trade_declines,
            "trade_purchased_units": self.trade_purchased_units,
            "trade_cost_spent": self.trade_cost_spent,
            "rejections": self.rejections,
        }
