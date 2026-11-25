# P2 milestone — the connected economy in the player's language (2026-11-25)

**Status: P2 presentation layer complete. H2 (human test: play a connected
economy) is invited — see the invitation block in this session's handoff.**

All work is in the lab gateway (`gateway/`) on top of the pinned upstream
(`a46830297` + patches 0001-0004). No core source changes: everything below
is presentation over the core's own state — the numbers are the core's, the
gateway only translates them. The food forecast is a documented port of the
core's own pure PretendToEat (`PopulationState::forecast_food`,
population.rs), verified by the checkpoint and city-economy digest
invariants (unchanged after this work).

## What was built and verified this session

1. **City economy view — `GET /v1/games/local/city-economy`** (new, pure).
   The home city as the player needs to see it: population and the
   low/medium/high worker bands (plus workers in training), food as
   shelf/needs/planned-supply with the game's own starvation and
   substitution forecast for the coming turn, the warehouse and the
   industry reservations on it, cash in the construction dialog's terms,
   the production plan (held now versus expected — the "incoming
   resources" view), in-progress work, and the transport order.
   `tests/smoke.sh` asserts the shape.

2. **Humanized order panel.** Every order row now carries its retail name
   and a one-sentence explanation of what the order does (weaving,
   smelting, the cannery, recruiting, training, expansion), and blocked
   slots say why in player words with phrases short enough to survive a
   360px phone row ("no capacity yet", "locked (technology)"). The raw
   machine names and constraint enum values remain in the data for
   agents.

3. **Trade offer as a real decision.** When a trade offer is pending, the
   observation carries the offer sheet in human terms (who sells what,
   unit price versus the market price, total cost, the buyer's cash), and
   the panel offers the full retail choice set: buy all, buy a smaller
   amount, decline, decline-and-stop-buying. The old two-button
   refusal-only panel is the fallback when no offer data is present.
   Live offer observation awaits a fixture where the trade manager picks
   the human's nation (8 turns of the Prussia seed-42 fixture produced
   none; the card's rendering and button wiring are verified on the live
   page with the offer data injected, and the data path is a field-for-
   field copy of the core's `PendingTradeOffer` plus the market row and
   the construction-dialog cash rule).

4. **Deal book in the player's language.** The turn's deal book (the core's
   own `DealBookHistory`) is presented as sold/bought rows with counter-
   party names, quantities, prices and the executed/missed distinction,
   plus the money totals in plain terms. `tests/smoke.sh` asserts the
   structure; the raw totals block is unchanged for the old consumers.

5. **Phone fit of the new panels.** The economy panel is a compact table
   layout that fits 360-430px with no horizontal overflow; the order rows
   wrap their blocked-reason text instead of crushing the order name
   (verified at 412x915). Screenshots:
   `docs/screenshots-2026-11-25-p2/` (economy phone, humanized orders,
   trade card, economy desktop).

## Verification (all run 2026-11-25 on the CT)

- Full suite green: smoke 24/24, transport, city-economy, nz-boot,
  construction, checkpoint, new-game, map-view, save-load.
- Digest invariants unchanged: transport `e0a1af7992ebdadb`,
  city-economy `8dc663a2e6217ba5`, checkpoint A==B==C
  `9a188ad45c678f78`.
- 8-turn Prussia/seed-42 walk on the test instance: every turn walked
  cleanly through the deal-book and newspaper stops into PlayerOrders.
- H1 flow re-rehearsed on the phone viewport during this session (new
  game, site comparison, capital, turns) — see the session sidecars.

## Known deferrals (deliberate, for H2)

- Industry construction (E02), production-order depth (E03) and civilian
  work orders (E08) are the next P2 sub-items: the city-economy view
  already shows their inputs (power, warehouse, workforce bands, cash),
  so the construction dialog can be exposed with real numbers when the
  card is played.
- The production instance (8587) still runs the previous binary; the new
  presentation ships to it at the next approved restart (it boots from
  the turn-8 checkpoint either way).
- Live trade-offer observation: no early-game fixture has produced an
  offer to the human yet; the H2 play will either show one or confirm
  the deferral.
