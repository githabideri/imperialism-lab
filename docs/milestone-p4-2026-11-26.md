# Milestone P4: Strategic military — receipt (2026-11-26)

Status: **done (execution lane)** — the four work items are
live-verified on the release build (and the debug build is green);
the named combat mode is disclosed below. Owner acceptance and lead
integration are the remaining steps; this lane does not own them.

## Definition of done

1. **Regiment and warship through legal preconditions.** The
   recruitment mechanism is proven end-to-end on the 1815 random
   fixture (`run_p4_recruit.sh`, port 8632): the
   `military_recruit:regular_infantry` production slot is present in
   the home city's orders, is economy-gated, and — driven through
   ordinary play over 12 turns — produces new units (eight new unit
   ids, 494-501, on turn 6). In the 1815 era the same slot yields
   militia rather than regular regiments: that is the era's own
   capability gate, not a gateway bug, and it is surfaced in player
   words. The warship side is proven on the 1882 fixture
   (`run_p4_navy.sh`, port 8635): six hulls already built by the
   scenario (two paddle-wheelers, one ironclad, three raiders) are
   real warships that a naval order can target; `form_navy_force`
   organizes them into task force 84, and the warship production
   slot is shown gated on its real preconditions (steel/coal
   resources — `limiting_constraint: resources`), which the 1815
   economy cannot satisfy in a bounded window. See "Injection-only"
   below for the honest boundary of what "recruit a warship" proves.
2. **Meaningful land and naval orders.**
   - Land (`run_p4_land.sh`, port 8633): a redeploy between two
     adjacent provinces (29 to 18, `move_army`, accepted, the core's
     own movement budget applied), a single-unit ready toggle
     (`ready_army_unit`, the unit's order code changes and reverts in
     the armies view), and a standing idle order (`set_army_orders`,
     sleep then done).
   - Naval (`run_p4_navy.sh`, port 8635): `form_navy_force` (six
     loose hulls become force 84), aggression set to `aggressive`,
     and a sail order that moves all six ships from zone 19 to zone
     15 (an adjacent zone in the core's ocean table).
3. **A conflict sequence to resolution.** `run_p4_battle.sh`
   (port 8634) on the 1815 random fixture — a **normal-game
   reachability proof**, not a scenario injection — declares war on
   the great power that owns a province adjacent to one of our
   movable provinces (B1, nation 13), issues a hostile attack (B2),
   the turn parks at a land-battle stop, and the lane resolves it
   with the **explicit, named** resolve choice (B3-B4). The battle
   card names the mode, the parties (Prussia vs Nika), the location
   (Yainguk) and both sides' units; resolving changes the state
   (owner digest 74564782f9 to 22304b8882 — a province changes hands
   and units are lost) and play returns to the player-orders screen.
4. **Illegal/unavailable moves refused without mutation.**
   - Land: a militia-only province (30) refused with
     `422 no_movable_units` and an out-of-range province (999)
     refused with a 422 validation error; in both cases the armies
     view is byte-identical before and after (no mutation).
   - Naval: a sail to an unreachable zone (9999) refused with
     `422 target_unreachable` (no ship moved); a naval resolve with
     no pending battle refused with 409.
   - Battle: a land resolve with no pending battle refused with 409.
5. **Full previous battery + the new P4 suites green on the release
   build, digests recorded.** All 13 pre-existing suites (smoke,
   new_game, map_view, city_economy, construction, transport,
   save_load, nz_boot, scenario_boot, diplomacy, war, trade_offer,
   checkpoint) and the four P4 suites pass on the release build.
   Per-suite stdout md5 (run-level fingerprints) are in the table
   below; the in-game determinism (byte-identical view digests
   across two independent boots of the same fixture) is proven by the
   recruit lane (digest `f8683425a0264357550730dd6ea52932` identical
   across boots) and by the battle state-digest check.
6. **Browser at 390px and 1440px.** Headless Chromium 156 on the lab
   box renders the web UI at phone (390x844) and desktop (1440x900)
   against a gateway parked at a land-battle stop. The named-mode
   battle card renders (see "Named combat mode" below), the army and
   navy panels render from live JSON, the map and the city-orders
   panel render, and the `?token=` deep link authenticates without a
   manual paste. Screenshots: `docs/screenshots-p4-browser/`
   (p4_390.png, p4_1440.png). The mobile layout stacks cleanly with
   no horizontal overflow.

## The named combat mode (binding disclosure)

The brief requires the implemented mode to be named in the UI and the
receipt, and forbids a hidden auto-advance. The retail manual (p38)
names two distinct resolution modes; this milestone implements:

- **Land: "Tactical combat — delegated to the Defence Minister"**
  (internal mode `tactical_delegated`). This is the original's
  tactical-battle preference in headless form: the game hands the
  field to its own Defence Minister, who plays both sides. The player
  chooses it with the explicit **Resolve** button on the battle card;
  nothing resolves without that choice. The full manual battlefield
  (placing each unit, initiative, opportunity fire, morale vs health)
  is the P5 tactical minigame and is not built here — but the stop the
  core emits is never suppressed or auto-advanced; it is always shown
  as a named, explicit choice.
- **Naval: "Strategic naval resolution"** (internal mode
  `strategic`). A tier-based attrition of the two task forces — how
  the live turn resolves sea encounters in this build (there is no
  tactical naval view). Also an explicit player choice, never
  auto-advanced.

Both modes are named in three places: the battle decision card
(`pending_decision`), the Resolve button label ("Resolve — <mode
label>"), and the `/v1/games/local/battle` view (`mode`,
`mode_label`). The legacy `auto_resolve_land_battle` /
`auto_resolve_naval_battle` command names are retained only as
P3-compatibility aliases for the same named resolvers; the UI no
longer presents them as "(Auto)".

## What changed and why

All P4 changes are **gateway-only**; the upstream core stays pinned at
`a46830297f984167c4e0bfb9633030b284476e19` with patches 0001-0005. No
new core patch was required — every capability is exposed through the
core's existing public API and its own report models.

- **`commands.rs`**: eight new `ActionKind` variants with full
  parsing — `MoveArmy`, `SetArmyOrders`, `ReadyArmyUnit`,
  `NavyOrder`, `NavyAggression`, `FormNavyForce`, `ResolveLandBattle`,
  `ResolveNavalBattle` — plus `AutoResolveLandBattle` /
  `AutoResolveNavalBattle` kept as named aliases.
- **`session.rs`**: the `run_action` arms for each (each calls the
  core's own public method and surfaces the core's rejection codes in
  player words via `army_order_rejection()`), three read endpoints
  (`armies()`, `navy()`, `battle()`), the `id_u64` helper, and the
  phase gates (resolve actions allowed at their battle stop; army and
  navy orders in the engineer-construction window).
- **`observation.rs`**: the `player_task` wording for the two battle
  stops (naming the mode), the `pending_decision` battle cards
  (attacker, defender, province/city, both sides' units, the named
  mode and label, the resolve action), and the `legal_actions`
  entries.
- **`main.rs`**: three new GET routes — `/v1/games/local/armies`,
  `/navy`, `/battle` — behind the same bearer-token authorization.
- **Web UI (`index.html`, `app.js`)**: the Resolve button now carries
  the named-mode label and calls the named action; a battle decision
  card renders the mode, the parties, the location and both sides'
  units; two new read-only panels (Army, Navy) show the garrisons
  (with militia/idle/upgrade flags, composition, fort level) and the
  fleet (forces with composition, aggression, admiral, target, and
  the loose ships).
- **Test lanes**: `agents/python/p4common.py` (shared boot/drive
  plumbing), and four suites plus runners: `test_p4_{recruit,land,
  battle,navy}.py` and `tests/run_p4_{recruit,land,battle,navy}.sh`;
  `test_p4_browser.py` / `tests/run_p4_browser.sh` for the browser
  check.

## Evidence levels (what is proven at which level)

- **Level 4 (pinned Rust core + its own tests):** the named modes,
  the resolvers, the legality gates and all the report models
  (army roster, garrison, navy roster, fleet report, the pending
  battle structs) are the core's own at the pinned commit. The
  gateway does not re-implement any rule; it calls the core and
  surfaces the core's models verbatim.
- **Level 5 (headless gateway observation):** every suite assertion —
  recruitment, the land/navy orders, the conflict to resolution, the
  rejections, the digests, the browser render.
- **Level 3 (retail manual):** the two named resolution modes (p38).
- **Levels 1-2 (original executable / reconstructed C++):** not
  exercised in this lane; the pinned reconstruction is the authority.

## Injection-only (not ordinary play)

- **A warship recruited through the full steel/coal precondition
  chain is not completed in a bounded test window on the 1815
  fixture** — the slot is correctly gated on resources the 1815
  economy cannot produce fast enough. The warship end-state is proven
  with the 1882 scenario's already-built fleet (fixture-provided
  hulls), and the *mechanism* (the gated slot, the orderability of
  built hulls) is proven on the 1815 economy. A from-scratch warship
  build would take many more turns and is left to a longer campaign
  run, not this milestone.
- **The 1815 land battle is opening-scale** (a couple of regulars and
  one artillery battery against militia minutemen — the only
  non-militia units available in the 1815 opening). It is a genuine
  conflict to resolution, but a regiment-vs-regiment battle of
  realistic scale needs a scenario/checkpoint fixture or many turns
  of buildup (a P5 follow-up, using the s10 "Tutorial Two" pattern).

## What the core models vs does not (readiness / supply / attrition)

- **Modeled:** unit readiness as the garrison's standing state (the
  `idle` flag and the `militia` flag — militia cannot be ordered to
  move; only idle non-militia units are movable), and upgrade
  availability (`can_upgrade` per unit). Naval **tier attrition**
  during a naval battle (`apply_naval_attrition`) is the combat
  model.
- **Not modeled:** there is **no land supply system** — no supply
  lines, no attrition for being out of supply, no morale/health
  stat on land units outside the (P5) tactical battle. "Supply" in
  the core source refers only to the trade/economy phase. Land losses
  occur only through combat resolution, not through attrition over
  time.

## Open (P5)

- The tactical decision minigame (deployment, initiative, opportunity
  fire, morale vs health, rally, breaching, retreat) —
  `tactical_battle.rs` exists in the core and its stop is handled and
  named here, but the full decision set is not built.
- Victory/defeat outcomes and campaign endings.
- The full military **order UI** in the browser: province selection,
  issuing movement/attack orders, naval missions, repair,
  escort/blockade/interception. The Army and Navy panels are
  read-only in this milestone; those orders are exercised through the
  API/agent lanes. A follow-up turns them into interactive controls.
- Larger battles from a scenario/checkpoint fixture.

## Ports used

8632 (recruit), 8633 (land), 8634 (battle), 8635 (navy), 8636
(browser). All released at suite exit. The production instance (8587)
and the lead test service (8601) were never touched; the run scripts
carry a kill guard that only touches their own declared port.

## Digests (release build, 2026-11-26)

Per-suite stdout md5 (run-level fingerprints; a green run is
reproducible because the fixtures and the drive sequence are
deterministic):

| suite | marker | stdout md5 |
|---|---|---|
| run_smoke.sh | PASS | 38a35c109ed55ee006fb29b74a8673e2 |
| run_new_game.sh | NEW GAME TEST PASS | 07c76685f6fb60f45c201e961ca59650 |
| run_map_view.sh | MAP VIEW TEST PASS | 38cb2efaf505a4ed143c15966e47f9d3 |
| run_city_economy.sh | CITY-ECONOMY TEST PASS | 2851f375693ad13d6548c7c61f578b25 |
| run_construction.sh | PASS | 1f4146729f6d934e877b67584e04dcf2 |
| run_transport.sh | TRANSPORT TEST PASS | 7e0dea3e698af2eb115232e59432185f |
| run_save_load.sh | SAVE/LOAD TEST PASS | 95f8e289fd2d39c356b988627e82f15f |
| run_nz_boot.sh | NZ-BOOT TEST PASS | e892ac0a50a855a5a145778197c49c8d |
| run_scenario_boot.sh | OK | 6ae18bf9feef91df3a395b2883557f28 |
| run_diplomacy.sh | DIPLOMACY TEST PASS | b638bee3f8115f7e3eb369bf12a9e74e |
| run_war.sh | WAR TEST PASS | 13a430bee7d301600f18b264070fe229 |
| run_trade_offer.sh | TRADE OFFER TEST PASS | 4dadc147adf6ad8df2d9365eb97fa20d |
| run_checkpoint.sh | CHECKPOINT TEST PASS | 54fafe60268298403b2f5aa201c68a32 |
| run_p4_recruit.sh | P4 RECRUIT TEST PASS | 62eab16c7ad8c3c3f240b5e707aa88cf |
| run_p4_land.sh | P4 LAND TEST PASS | 094e04ce6ade8f4c61f2f19e9320b82e |
| run_p4_battle.sh | P4 BATTLE TEST PASS | 52913615740bb5a0f49f466c5ff0c331 |
| run_p4_navy.sh | P4 NAVY TEST PASS | 9ddeb9df6f958564dfe7cfc7866387a3 |

In-game determinism (the stronger claim): two independent boots of
the same 1815 recruit fixture produce the byte-identical view digest
`f8683425a0264357550730dd6ea52932`; the battle lane confirms a
deterministic state digest before and after the resolved conflict.


## Correction (2026-11-28, finding F18): the item-1 receipt wording is wrong

The definition-of-done item 1 above described the eight new unit
ids (494-501, turn 6) as "the era's own" output of the recruit
slot. That explanation is wrong on both counts. Established by code
trace of the pinned core plus measurement (diagnostic log
/tmp/f18_diag.log on the CT: an ordered arm and a no-order arm of
the same fixture were byte-identical in every observable, and both
gained exactly those eight units at turn 6):

1. **Those eight units are not the slot's output.** They are the
   ambient seasonal militia pass: the core's `grow_militia`
   fires on the quarter tick (economic tick mod 8 == 6) and adds one
   militia unit per owned province whose garrison is below four. In
   the 1815 era that kind is Minutemen. The pass runs in every
   game, with or without any recruit order.
2. **The order itself was refused, and the refusal was invisible.**
   The opening 1815 city has zero arms in stock, and the slot's
   1815 recipe (Regulars) costs one arms per unit
   (`military_recruitment_spec`), so the row's limit is 0 and
   `set_city_order_quantity` returns
   `Rejected(limit 0 / Resources)` (later ticks: Workforce). The
   gateway still answers the HTTP request with
   `{"status": "accepted"}` for a refused order: the verdict is
   recorded only in the event stream (finding F16). The old lane
   asserted the envelope, so the refusal never surfaced. And the
   slot's unit_kind is Regulars while the pass produces
   Minutemen, so "the same slot yields militia" misread two
   separate mechanisms as one.

The lane was rewritten (`agents/python/test_p4_recruit.py`) to prove
a genuine recruit on the same 1815 Prussia fixture, the way retail
runs the chain:

- t0: `expansion:metalworks` (event result "applied") raises the
  arms factory from 0 to 1 capacity; the warship order is posted at
  t0 as the live F16 witness (envelope "accepted", event
  "rejected (limit 0 / Resources)", slot `limiting_constraint`
  "resources").
- t1: `item:arms` (event result "applied") produces one arm per
  production cycle while steel lasts.
- turn 4 (first cycle with 3 arms in stock and 3 low workers):
  `military_recruit:regular_infantry` quantity 3, event result
  "applied" (the lane asserts the event, not the envelope).
- Measured consequences: exactly 3 new units of kind "regulars"
  (ids 478-480) at the next cycle (turn 5, the core's
  `produce_city_units`); treasury exactly -1500 (3 x 500 cash),
  stockpile arms -3, low workers -3; the slot's ordered
  quantity consumed 3 -> 0. A same-fixture no-order control arm
  grows 0 new regulars; its ambient pass is the ordered arm's
  ambient pass (eight minutemen) with the ids shifted down by
  exactly the three ordered units (shared global id sequence).
  Two independent boots of the ordered arm are byte-identical:
  in-game armies+navy digest 4d0a90780642212c040372d005be7a3d,
  runner stdout md5 41250b5cf08575b23dcac22a7690085d
  (2026-11-28 release build).

The `run_p4_recruit.sh` row in the digest table above is the
fingerprint of the superseded (false) lane and is kept as history.
The F16 envelope defect is outside this lane (the gateway belongs
to another session); the exact change being requested is written
up at /tmp/f18-gateway-need.md on the CT.
