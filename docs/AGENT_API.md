# AGENT_API — the agent contract surface for the Imperialism 1997 lab

Status: **P6 deliverable, 2026-11-26.** This document is written from the
actual code of the frozen build (lab commit, upstream pin `a4683029`,
patches 0001-0007; gateway sources `gateway/src/{main,session,commands,
observation}.rs`, core `imperialism-core`), not from memory. Every
statement that is a measurement from this fleet is marked **measured**.

The contract has three parts:

1. **The player-visible surface** — everything a scripted player may
   read and do, identical to what a human browser sees (section 3-7).
2. **The stop catalogue** — every stop a scripted player can meet and
   the legal replies to each (section 5).
3. **Replay** — the machine-readable record format and the round-trip
   requirement (section 9).

The full serialized core state (`GET /v1/games/local/state`) is the
**omniscient diagnostic surface**. It exists for the lab's own
verification tooling; it is not part of the player-visible contract,
and no baseline policy in this lane reads it (the visibility boundary
is enforced by the route list in `agents/python/p6common.py`).

---

## 1. Instance model

One gateway process = one live game. The gateway binds loopback only
and authenticates with a bearer token. Boot a fresh instance per
fixture: start the gateway binary with the fixture's environment
(`IMPERIALISM_GAME_MODE`, `IMPERIALISM_NATION`, `IMPERIALISM_SEED_TEXT`,
`IMPERIALISM_CLOCK`, `IMPERIALISM_DIFFICULTY`, or
`IMPERIALISM_SCENARIO_ID`), which creates the game in-memory, then
drive it over HTTP.

`GET /v1/health` reports the **build identity**: upstream pin, lab
commit, applied patch set, and the gateway binary sha256. The asset
identity (retail directory content hash) is computed by the lab
tooling (`p6common.build_identity`). A replay record always carries
both (section 9).

**Checkpoint discipline:** the gateway writes its save checkpoints to
`IMPERIALISM_CHECKPOINT_DIR`. The default is a neutral scratch
directory; every boot a scripted agent starts must set this
explicitly to its own per-run directory (an ad-hoc boot that forgets
can land files in the owner's save list).

## 2. Determinism contract (measured)

The core is deterministic: same build identity, same boot fixture
(env tuple), same ordered command sequence = the same final state.
Measured in this lane:

- 88-command economic campaign, recorded and replayed against a
  fresh boot of the same build: **identical final digest**
  (`docs/p6-replay-record.json` / `docs/p6-replay-verify.json`).
- 18 policy x fixture x seed cells, each run twice from two
  independent gateway boots: **identical final digests in all 18
  cells** (`docs/p6-compare-results/`).
- Read-only invariance (section 8): 20 observation batches at varied
  cadences changed neither the state digest nor the revision.

The state digest is the sha256 of the serialized state document
(`GET /v1/games/local/state`, the omniscient view — used here *only
as the measurement instrument*, never as policy input).

## 3. The player-visible route inventory

All routes are `GET` except where marked. `?` = optional query.

| Route | What the player sees |
|---|---|
| `GET /v1/health` | build identity (not game state) |
| `GET /v1/setup/options` | what the new-game form may offer |
| `GET /v1/games/local/observation` | the hub: turn/year/season, the current task card (section 5), the player nation, stop diagnostics |
| `GET /v1/games/local/newspaper` | the pending quarterly newspaper page |
| `GET /v1/observation/deal-book` | this turn's market: prices, bids, sales, the diplomacy budget |
| `GET /v1/games/local/board-of-trade` | the trade desk: standing buy/sell orders per commodity |
| `GET /v1/games/local/diplomacy` | country intelligence: per-nation mission level, relationship, standing (0-255), military band, territory, and the pending decision card when one is waiting |
| `GET /v1/games/local/council` | the recorded Council of Governors vote |
| `GET /v1/games/local/city-economy` | your home city: stockpile, market, prices, factory list with costs, the order vocabulary with limits |
| `GET /v1/games/local/city-orders` | the full order vocabulary with production limits |
| `GET /v1/games/local/civilians` | your civilian units (workers, engineers) and positions |
| `GET /v1/games/local/engineers` | the engineer construction menu per unit |
| `GET /v1/games/local/civilians/{unit}/action/{tile}` | what a civilian click on a tile would do |
| `GET /v1/games/local/provinces` | the province table (ownership, status) |
| `GET /v1/games/local/map` | the map view (tiles, provinces, cities) |
| `GET /v1/games/local/capital-preview?tile=N` | the capital-site preview for one tile |
| `GET /v1/games/local/roster` | unit counts by type and owner |
| `GET /v1/games/local/armies` | your army roster + task force list, with recruitment costs |
| `GET /v1/games/local/navy` | your navy roster and task forces |
| `GET /v1/games/local/battle` | the pending battle card (both named modes, in words) |
| `GET /v1/games/local/tactical` | the live tactical battlefield while one is open |
| `GET /v1/games/local/end-report` | the readable end-of-campaign report (victory/defeat reason, final state, game score) |
| `GET /v1/games/local/towns` | all town markers |
| `GET /v1/games/local/port-zones` | ocean port zones (navy formation sites) |
| `GET /v1/games/local/events` | the bounded event log: every command's per-action result |
| `POST /v1/games/local/commands` | one or a batch of actions (section 4) |
| `POST /v1/games/local/new-game` | replace the in-memory game. Every instance; the current game is auto-snapshotted first (409 if it is mid-turn and unsavable and not an opening game) |
| `POST /v1/games/local/checkpoint` | save the game to a checkpoint file |
| `GET /v1/games/local/checkpoints` | list saved checkpoints |
| `POST /v1/games/local/checkpoints/load` | restore one. Every instance; the current game is auto-snapshotted first (same 409 rule) |
| `GET /v1/games/local/state` | **omniscient diagnostic only** — not part of the player contract |

**measured:** 20 observation batches (5 routes x 4 cadences, 0-0.5 s
gaps) over a live 8-turn campaign left the state digest, the revision
and the turn counter unchanged in every batch
(`tests/run_p6_readonly.sh`).

## 4. Command semantics

`POST /v1/games/local/commands` accepts:

- a single action object: `{"action": "<kind>", ...args}`, or
- a batch: `{"action": [ {action, ...}, {action, ...} ]}` or
  `{"actions": [ ... ]}` — applied in order, one core mutation per
  action, all under the session lock (commands are fully serialized;
  no observation can interleave mid-mutation).

Every command may carry a client-chosen `request_id` for **idempotent
replay**: the same id + same payload returns the stored response
marked `"replayed": true`; the same id with a different payload is a
409 (`request_id_reused_with_different_payload`). A bounded replay
cache keeps recent responses.

Response on acceptance:

```json
{"status": "accepted", "revision": N, "previous_revision": N-1,
 "request_id": "...", "body": {...}}
```

`body` is the action's own result object. **The per-action outcome
(`result`, the core's message) is also appended to the event log** —
read it back from `GET /v1/games/local/events`, because the HTTP
response body is not guaranteed to carry the full per-action detail
(measured: the batch response body carries `stop_after`; the
per-action results are in the events log).

`stop_after` in the response names the stop the game is parked at
after the mutation (section 5) — the scripted player's main control
signal.

**Phase gating:** most actions are legal only in a specific phase
(the player orders phase for city/military/economic orders; the
matching stop for answers to offers). A command in the wrong phase is
a clean 409 `wrong_phase` with a player-word message; the game is not
mutated.

## 5. The stop catalogue

The `observation` document's `player_task` block names the current
task in player words, with the raw engine phase in a `diagnostics`
sub-block. Every stop a scripted player meets, and the legal replies
to it:

| Stop (task name) | When | Legal replies |
|---|---|---|
| `capital_selection` | campaign start, before the first turn | `confirm_capital_site {tile}`, or `skip_capital_selection` (the capital stands where the map placed it) |
| `player_orders` | every economic turn, your nation's phase | the full order vocabulary (sections 6-7), then `finish_player_orders {turn_alerts: bool}` |
| `turn_alerts` | transient, between turns | resolved by `finish_player_orders` (the alerts are informational); the catch-all task name while the turn machine runs is `campaign_in_progress` — no action needed |
| `town_naming` | a town you built just appeared | `name_pending_town {name?, use_suggestion}` |
| `trade_offer` | a foreign trader approaches | `answer_trade_offer {quantity, stop_buying}` (quantity 0 = refuse; the card shows the commodity, the offered quantity and the current market price) |
| `diplomacy_offer` | a foreign power's proposal (consulate, embassy, NPA, alliance, peace) | `answer_diplomacy_offer {accept}` — the card names the policy and the source; an alliance card lists the source's current wars, because accepting inherits them unless you first decline via the entanglement confirmation |
| `diplomacy_war_join` | a power asks you to join its war | `answer_diplomacy_war_join {accept}` — accepting commits your nation to that conflict |
| `newspaper` | each quarter | `close_newspaper {music}` |
| `deal_book` | end of the trade phase, once per turn | `close_turn_deal_book` — a record, nothing is decided here |
| `technology_report` | a research advance landed | `acknowledge_technology_report` |
| `opening_cinematic` / `decade_cinematic` | campaign start / every decade | `close_opening_cinematic` / `close_decade_cinematic` |
| `council_of_governors` | the council session | `close_council_of_governors` |
| `post_combat_reports` | after battles | `close_post_combat_reports` |
| `land_battle` | your armies clash at a province | three named choices: `resolve_land_battle` (the tactical-delegated mode: the Defence Minister plays the field — the original's Auto), `play_tactical_battle` (open the interactive battlefield; then the tactical actions, section 6), or the legacy alias `auto_resolve_land_battle`. Nothing auto-advances. |
| `naval_battle` | your fleets clash | `resolve_naval_battle` (the strategic tier-attrition mode — the only live naval resolution; there is no tactical naval view in this build) or the legacy alias `auto_resolve_naval_battle` |
| `victory` (reason: `elimination` \| `council`) | the campaign ends in your win | `close_game_score` then `close_high_scores`; the end report is readable the whole time |
| `player_eliminated` (reason: `elimination` \| `council`) | the campaign ends in your defeat | same chain as victory |
| `great_power_loss` | your treasury pressure collapsed (the original's SorryYouLose path — the session is over) | `acknowledge_great_power_loss` |
| `session_ended` | after the ending, the original reinitializes to the menu | nothing to answer; start a new campaign (`new-game`) |

The core's turn machine has 20 stop variants; the ones above are all
of them. The entanglement confirmation is not a separate stop: it is
the `confirm` parameter of `diplomacy_order` (kind `alliance`) —
posting the offer first, then confirming, is the two-call pattern
when you *initiate*; answering an *incoming* alliance is
`answer_diplomacy_offer`.

## 6. The action catalogue (the full ActionKind set)

38 kinds. Arguments are the JSON field names of the command object.
"Cost" = what the player sees and pays; "See" = the player-visible
route where the cost/limit is shown. The game's own validation is
the legality gate: an illegal action is a 422 with the core's own
rejection reason — it is never silently clamped beyond what the
original clamps (e.g. sale quantities are clamped to stock and
merchant capacity).

**Session and stops** (section 5 lists when each is legal):
`confirm_capital_site {tile}`, `name_pending_town {name?, use_suggestion}`,
`skip_capital_selection`, `close_newspaper {music}`,
`finish_player_orders {turn_alerts}`, `answer_diplomacy_offer {accept}`,
`answer_diplomacy_war_join {accept}`, `answer_trade_offer {quantity, stop_buying}`,
`close_turn_deal_book`, `acknowledge_technology_report`,
`close_opening_cinematic`, `close_council_of_governors`,
`close_game_score`, `close_high_scores`, `close_post_combat_reports`,
`acknowledge_great_power_loss`, `advance`.

**Land battles** (legal at the `land_battle` stop; tactical ones
only while a tactical battle is open): `resolve_land_battle` (no args;
the named tactical-delegated mode), `auto_resolve_land_battle` (legacy
alias, same mode), `play_tactical_battle` (no args; idempotent),
`tactical_action {hex}` (one click; the core's own hover classifier
decides deploy/move/dig/mine/rally/attack/done for the *selected*
unit — the initiative order does the selecting), `tactical_end_move`
(End Move: ends the active unit's action), `tactical_cycle_target`
(Jump to Target: cycle attack target, does not fire),
`tactical_delegate` (Otto-Play: the Defence Minister takes the
current side), `tactical_retreat` (retreats ALL your forces; the
outcome is the core's — a retreat is a loss of the fight).
Invalid tactical clicks are the core's own rejections: 422, no
mutation.

**Naval battles:** `resolve_naval_battle` (strategic tier-attrition;
no args), `auto_resolve_naval_battle` (legacy alias).

**Army (strategic, player_orders phase):** `move_army {from, to, hostile}`
(province scale; friendly redeploy or hostile move/attack; the core
validates movement budget, port/sea access, sealift),
`set_army_orders {province, mode}` (standing orders for the province's
army), `ready_army_unit {unit}` (recruit/ready one unit of the
army's roster; cost in `armies`).

**Navy (strategic, player_orders phase):** `navy_order {force, order, target, target_id}`,
`navy_aggression {force, aggression}`, `form_navy_force {zone}`
(a port zone; the zone list is `port-zones`).

**City economy (player_orders phase):** `set_city_order {order, quantity}` —
`order` is one of the 47-name vocabulary in `ALL_ORDER_NAMES`
(the `city-orders` view is the single source of truth, with per-item
production limits). Costs are player-visible in the `city-economy`
view. Measured on the baseline fixture: starting stockpile is
finished goods (fabric 10, lumber 24, paper 8, steel 19, clothing 5,
furniture 5), raw inputs near zero; raw market prices run ~94-112,
finished 279-1020; a new factory costs ~1,400 each; item production
requires raw stock and an existing factory's `production_accum`;
the sales cap is the merchant marine capacity.

**Civilian (player_orders phase):** `engineer_construct {unit, choice}`
(the choice list per unit is the `engineers` view — bridges,
docks, roads), `move_civilian {unit, tile}` (tile scale; the
`civilians/{unit}/action/{tile}` view previews each click).

**Trade (player_orders phase):** `set_trade_order {commodity, order, quantity}` —
`order` is `clear` | `buy` (a standing buy bid) | `sell` (clamped to
stock and merchant capacity). Prices and the effect of your bids are
in `deal-book`; your standing orders in `board-of-trade`.

**Diplomacy (player_orders phase):** `diplomacy_order {target, kind, grant_amount?, recurring?, policy_score?, confirm?}` —
`kind` is one of nine:

| kind | cost (player-visible) | gate |
|---|---|---|
| `consulate` | $500 | none |
| `embassy` | $5,000 | consulate must exist |
| `grant` | one of 1,000 / 3,000 / 5,000 / 10,000, one-time or recurring | embassy; replacing a matching grant withdraws it |
| `subsidy` | the seven-step ladder, `policy_score` 95/90/75/50/25/0 (and the middle step) | consulate |
| `boycott` | clears any grant to the target | allied nations cannot be boycotted |
| `non_aggression_pact` | free | minors, after an embassy; minors accept |
| `alliance` | free (the ask costs nothing; the target's AI answers) | great powers; an incoming alliance offer to *you* is a decision card of its own; `confirm: true` is the entanglement confirmation |
| `peace` | free | requires an ongoing war; the target answers |
| `declare_war` | no gate beyond "not already at war" | — |

**measured (baseline fixtures):** major powers start a random
campaign already holding each other's embassies (the mission ladder
begins at alliance offers); the target AI's alliance acceptance is
gated by a strength/standing score (core
`diplomacy_phase/scores.rs`) — 80 direct alliance offers from a small
power drew zero acceptances on the random fixtures; the standing
(0-255, starts 90) moves only ~0.3/turn under a recurring 1,000
grant plus the top subsidy step. The s0 1820 scenario's AI state is
different: one direct alliance offer was accepted there (measured,
direct-offer variant of this lane), while the final grant-first policy
posted one offer and drew none.

## 7. The order vocabulary (47 names)

`GET /v1/games/local/city-orders` is the single source of truth and
lists all of them with limits: the nine `item:*` productions
(fabric, lumber, paper, steel, fuel, clothing, furniture, hardware,
arms), `food_processing`, `power_plant`, `transport_capacity`,
`population_growth`, the `civilian_recruit:*` and
`military_recruit:*` lines, the `ship:*` constructions (warship,
transport, merchant variants), `build_city`, `improve_city`,
`build_town`, and the raw-input productions. A scripted player reads
this view and programs against it; the names here are not a second
vocabulary.

## 8. Error catalogue

| HTTP | error name | meaning (player words) |
|---|---|---|
| 400 | `validation` | the request is malformed or out of range (e.g. a tile outside 0..6479) |
| 401 | (unauthenticated) | the bearer token is missing or wrong |
| 409 | `auto_checkpoint_unavailable` | the current game is mid-turn (or a decision is pending) and cannot be snapshotted yet; complete the turn, then start a new game or load a checkpoint (2026-11-28: new-game/checkpoint-load are no longer test-instance-only) |
| 404 | `not_found` | unknown game / unknown checkpoint / unknown route |
| 404 | (404 body) | an unauthenticated probe of a resource the service does not expose |
| 409 | `wrong_phase` | the action is legal, but not in the current phase (the game did not change) |
| 409 | `stale_revision` | the client's expected revision is behind the live one (concurrent writer); the body carries `expected` and `actual` |
| 409 | `request_id_reused_with_different_payload` | idempotency cache collision |
| 409 | `save_unavailable` | checkpointing is only available at the end of the orders phase with no decision pending; resolve the pending choice first |
| 409 | `unsupported_version` / `bad_checkpoint` / `bad_state` | the checkpoint file is from another build or is corrupt |
| 422 | `invalid_setup` / `invalid_command` | the command failed validation before the core (unknown action kind, bad argument) |
| 422 | (core rejection) | the game rejected the action with its own reason — e.g. an illegal diplomatic target, an order above its production limit, a tactical click the hover classifier refuses. The body carries the core's message; the state did not change |
| 422 | `entanglement_confirmation_required` (action result, 200) | an alliance-style treaty with a war-entangled target needs a second, explicit `confirm: true` before it takes effect (the card shows which wars you would inherit) |
| 500 | `internal` | the worker thread failed |
| 500 | `poisoned` / `core_panic` | a core panic; the session is marked poisoned — reads keep working, mutations are refused, the service must be restarted (the game state is unknown) |

Rejections are recorded by the baseline policies as "refusals hit"
in the scoring report; they are normal contract feedback, not
incidents.

## 9. The replay record

A replay record is one JSON document (reference implementation:
`agents/python/replay_cli.py`; committed example:
`docs/p6-replay-record.json`, produced by `tests/run_p6_replay.sh`):

```
{
  "record_version": 1,
  "fixture":   {mode, nation, seed_text, clock, difficulty | scenario_id},
  "build":     {lab_commit, upstream_commit, patches[], binary_sha256, assets_sha256},
  "initial":   {state_sha256, revision, turn, phase, last_stop},
  "commands":  [{action, args, request_id, timestamp, result, stop_after}, ...],
  "final":     {state_sha256, revision, turn, phase, last_stop}
}
```

**The round-trip requirement (measured, passing):** boot a *fresh*
gateway from the record's fixture on a different port; verify the
build identity matches and the initial-state digest matches;
reissue the exact recorded command sequence; the per-command
outcomes and the final-state digest must be identical. The committed
example is an 88-command, 8-turn economic campaign on the Prussia/42
baseline: initial digest reproduced on the fresh boot, final digest
`068c96cf...` identical (full values in `docs/p6-replay-verify.json`).

The record is a campaign-level generalization of the P5-0007
byte-for-byte save/load pattern: the "save" is the recorded command
sequence plus the initial state hash, the "load" is a fresh boot
replaying that sequence.

## 10. Baseline policies that use only this surface

`agents/python/` — each policy subclasses `p6common.BasePolicy` and
reads only the player-visible routes (the 22-route list in
`p6common.py`; `/v1/games/local/state` is absent from it by
construction):

- `policy_economic.py` — grow the treasury to 70% above the start
  within 40 turns (merchant ships, sell finished, buy raw, cautious
  factory building gated by a treasury floor).
- `policy_diplomatic.py` — keep the campaign at peace for the horizon
  and end with the standing improved by >=10 to >=100 with at least
  two great powers; alliances scored as bonus (the measured AI
  strength gate makes raw alliance offers unreliable for a small
  power; see section 6).
- `policy_military.py` — capture at least one new province within 40
  turns with the strategic army orders and the named battle modes.

The comparison harness (`agents/python/test_p6_compare.py`,
`tests/run_p6_compare.sh`) runs all three over the fixture set
(Prussia/42 baseline, Britain/42, France/1234, Russia/77,
Austria/2026, scenario s0) twice per cell (two independent boots) and
reports objective achieved, turns, losses, resource use and refusals
per policy x fixture — with the final digest of each run, so every
cell's determinism is part of the report (`docs/p6-compare-results/`).

---

### Evidence levels

- **code-derived:** everything in sections 3-8 was read from the
  sources of the frozen build (file names and line contexts cited in
  the P6 session sidecars);
- **measured:** the determinism contract (section 2), the read-only
  invariance (section 3), the diplomacy numbers (section 6), the
  replay round-trip (section 9), and the comparison results
  (section 10) were executed against this build in this lane;
- the 47-name order vocabulary and the tactical hover classifier are
  described from the core's own documentation strings, which are the
  source the browser UI reads from.
