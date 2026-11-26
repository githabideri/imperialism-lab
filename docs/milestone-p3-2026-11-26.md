# Milestone P3: International — receipt (2026-11-26)

Status: **done** — all four work items live-verified on the debug and
release builds; private repo pushed.

## Definition of done

1. **A regression suite that passes.** Three suites, each on its own
   gateway instance on a declared test port, each with a kill guard,
   env sanitization, timeout and a machine-checkable PASS marker:
   - `tests/run_trade_offer.sh` (ports 8624/8625, marker
     `TRADE OFFER PASS`): a deterministic fixture (seed 42, nation 2,
     Normal, tile 1774) in which the human posts a standing buy bid on
     every turn; 103 organic offer sheets arrive over 46 turns (the
     first on turn 1); the deal book records the fills; the merchant
     marine grows 4 -> 6; and the per-turn economy digests are
     byte-identical across two independent boots of the same fixture.
   - `tests/run_diplomacy.sh` (port 8626, marker `DIPLOMACY PASS`):
     country intel (D1), the council read (D2), consulate and embassy
     construction (D3, verified in the core's own `mission_levels`
     table), grant payment (D4, treasury and standing deltas match
     the core's rate table), subsidy -> boycott with grant withdrawal
     (D5), NPA resolution (D6), the AI-answer flow for an alliance
     (D7, a refusal is a valid core outcome), and the rejection
     ladder in player words (D8).
   - `tests/run_war.sh` (port 8627, marker `WAR STATE PASS`):
     declaration with both sides at war, bilateral boycott, mission
     reset, grant withdrawal (W2); the incoming decision card fields
     (W3, asserted inside the turn driver on every turn); peace with
     the great-power effects (relationship, policy back to 100,
     standing floored at 50) (W4); the entanglement confirmation
     plumbing (W5).
2. **A browser verification.** `index.html`/`app.js`/`style.css`:
   trade panel (board of trade, standing bids, the offer card with
   accept/refuse), diplomacy panel (23 nations, relation matrix,
   the seven actions, grant/subsidy prompts, player-word
   rejections, the entanglement confirm dialog), decision cards
   enriched with plain-language summaries and accept/refuse buttons.
   Verified in a real browser: headless Chromium 156 on the lab box,
   screenshots at 390px and 1440px of the deterministic fixture
   (Prussia, turn 1, capital FrogCity) with the trade panel, the
   diplomacy panel and the event feed rendered from live JSON; the
   run also surfaced and fixed a render bug (action rows
   stringified into their containers, showing
   [object HTMLDivElement] in the trade and diplomacy panels).
   The ?token= deep link makes the panel linkable without a manual
   paste.
3. **Commits in the private repo, pushed.** `gitea/imperialism-lab`
   (private), pushed from the lab.
4. **The milestone receipt.** This file.

## What changed and why

### The trade bid was never remembered (root cause of the zero-offer scan)

`set_player_trade_order` wrote the per-resource bid but never called
`remember_trade_bids`, so `remembered_trade_offers_by_resource` stayed
zero for the player. Every turn's `recall_trade_bids` restored the
item potentials from that stale snapshot, wiping the posted buy
before the deal phase could see it; the AI nations go through the
step controller, which does remember, so they traded among
themselves while the human was silently invisible to the market.
The fix is one public core call in the gateway's trade-order path.
No core patch; upstream stays pinned at `a4683029` with patches
0001-0005.

### Country intelligence

`GET /v1/games/local/diplomacy` (session.rs): 23 nations with names,
the player's per-nation standing/relationship/mission/policy/grant,
each major's own trade-policy table, the full 23x23 relationship
matrix (to see alliances between other nations), military/industry
bands, export lists, and the council view.

### Diplomacy orders

`diplomacy_order` with kinds consulate, embassy, grant (ladder
1000/3000/5000/10000), subsidy (95/90/75/50/25/0), boycott,
npa, alliance, war, peace; the phase gate; the core's own
rejection codes surfaced in player words; and the entanglement
confirmation as an explicit 409 with a confirm flag, never silently
accepted or retried.

### Decision cards

The decision card now carries a plain-language summary, the
treaty/relation data, and the accept/refuse actions the retail UI
has; the war-join card is asserted field-for-field by the war
suite.

## Facts vs proposals

Facts (verified in this milestone): everything listed under
Definition of done, plus the root-cause analysis above (read from
the core source at the pinned commit).

Proposals (not built): a war combat lane (armies, battles),
annexation/empire mechanics beyond the mission levels, and an
AI-answer visualization (the AI's treaty answers are only visible
through the resulting relationship changes and the decision
cards). The core exposes no public API for the AI's internal
treaty-evaluation state; a patch would be needed if the owner
wants that surfaced.

## Ports used

8624/8625 (trade), 8626 (diplomacy), 8627 (war). All released at
suite exit. The production instance (8587) and the lead test
service (8601) were never touched.
