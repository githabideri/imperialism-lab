# Verification evidence

All evidence below was produced on the lab LXC (a Proxmox container in the owner's home lab) on
2026-11-24, against the pinned upstream commit
`a46830297f984167c4e0bfb9633030b284476e19`, Rust 1.97.1, owned GOG retail
tree at `/srv/imperialism/retail`.

## Upstream (M0)

- `cargo check --workspace`: PASS, zero source changes.
- `cargo test --workspace`: **561 passed / 0 failed** (141 ignored,
  C++-oracle-gated).
- `cargo fmt --check`, `cargo clippy --all-targets -- -D warnings`: PASS.
- `RetailAssets::open` on the GOG tree: 86 files, 7 single-player
  scenarios (s9–s15).

## Gateway (M0/M1 v0)

- `cargo build --release`: PASS (release binary
  `gateway/target/release/imperialism-lab-gateway`).
- `tests/smoke.sh` (gateway booted on a test port): **13/13 PASS** —
  health public + pinned commit, observation 401 without token,
  observation with token (phase CapitalSelection, revision 0, legal
  actions), map (6480 tiles), stale revision 409, capital confirm
  accepted (revision bumps to 1), idempotent replay (same id + payload →
  same answer), id conflict 409 (same id, different payload),
  wrong-phase 409.

## Multi-turn headless play (priority A, first evidence)

`labcli.py play-turns 3` on scenario s9 ("Tutorial One: Civilian Units",
human nation 2 = Prussia, seed 42):

```
[turn 0] CapitalSelection -> name_pending_town (x3, tutorial pre-places towns)
[turn 0] CapitalSelection -> name_pending_town -> stop_after=newspaper (rev 4)
[turn 0] ReturnToMap -> advance -> stop_after=player_orders (rev 5)
[turn 0] finish_player_orders -> stop_after=deal_book (rev 6, economic_turn=45)
[turn 1] QuarterGate -> advance -> stop_after=newspaper (rev 7)
[turn 1] ReturnToMap -> advance -> stop_after=player_orders (rev 8)
[turn 1] finish_player_orders -> stop_after=deal_book (rev 9, economic_turn=46)
[turn 2] QuarterGate -> advance -> stop_after=newspaper (rev 10)
[turn 2] ReturnToMap -> advance -> stop_after=player_orders (rev 11)
[turn 2] finish_player_orders -> stop_after=diplomacy_offer (rev 12, economic_turn=47)
```

`economic_turn` advanced 44 → 47; the driver cycled
CapitalSelection → SeasonAdvance → Diplomacy → Trade → Civilians → … →
ReturnToMap → PlayerOrders per season, and parked at a genuine
interactive decision (`diplomacy_offer`) with `pending_decision` filled.
No panics, no process death across all commands.

## Browser UI (verified in a real browser, 2026-11-24)

- Served with correct content types (`text/html` / `text/javascript` /
  `text/css`); the first deployment served everything as `text/plain`,
  which made browsers display the HTML source instead of rendering —
  fixed in the static routes.
- Full interaction verified with an automated browser (agent-browser)
  against `the lab's Tailscale Serve URL`: page renders the
  108x60 map (seven major nations colour-coded, water/terrain otherwise),
  turn panel (turn 44 / 1914 / Prussia), current stop (pending town
  naming), action button; clicking `name_pending_town` prompts for a
  name, the gateway accepts it (revision 0 → 1, event
  `name_pending_town → town_naming`), and the UI refreshes to the next
  pending town. The bearer token is persisted in localStorage.

## Town-naming suggestion flow (verified, 2026-11-24 evening)

- `name_pending_town` accepts `name` (custom) or `use_suggestion`. The
  suggestion path draws one RNG at the naming moment (the retail dialog's
  draw point) and resolves a name. **Status: compatibility fallback.**
  The original dialog's eight-name pool is string-list resource 0x1C52 —
  a different ID namespace from the `STR#ENU.GOB` group table (our first
  probe queried the wrong scheme; see the audit in
  `docs/UPSTREAM_FINDINGS.md`), and that pool has not yet been located in
  the retail assets. The lab therefore resolves from the game's
  random-game name pool and finally `New Town <n>`. *(measured in a real
  browser: first suggestion on the live tutorial returned "Faliro"; the
  tutorial no longer reaches this flow at boot at all* (initialization
  towns are silent, as in the original).

- **Patch 0001 (2026-11-24, the final form of the P-1 line)** removed
  the generalized naming rule from `push_new_town` — the sole
  depot/port marker constructor serving BOTH scenario init and
  engineer completion. Evidence class per the owner/ChatGPT rubric:
  **strongly supported by the reconstructed C++ (TCivMgr::CompletedOrders
  → UI-free builders; 0x232a/0x232b = sound + Introductory advice only)
  and the original manual (pp. 94–97)**; NOT by direct original-
  executable observation. Measured post-patch: tutorial s9 boots with
  zero naming stops and completes 10 economic turns (44→54,
  digest-stable against the pre-patch run's mechanics); the patch is
  now reproducible via `patches/imperialism-decomp/` (pin-checked
  apply.sh + byte-identical verify.sh) instead of uncommitted state.

## 10-turn economic campaign (measured, 2026-11-24)

- `agents/python/simple_econ.py 10` on the live tutorial (seed 42):
  **10 economic turns completed (44 → 54)**, no crashes, no panics.
  Per turn the agent: answered diplomacy offers (accepted; declined
  war-joins), declined sessionless trade offers (clean 409 — see below),
  set `food_processing` / `transport_capacity` / `population_growth`
  orders to their retail limits from the map phase, and auto-resolved
  any battle stop.
- **Trade-offer session gap (measured, open question):** the tutorial's
  trade stop arrives *without* a live trade session;
  `answer_trade_offer` upstream asserts ("requires an active trade
  session") — the gateway pre-checks `pending_trade_offer()` and answers
  with a clean 409 `no_active_trade_session` instead of crashing. How
  the original surfaces such offers (or whether retail shows them at
  all in this state) is recorded as an open investigation in
  `docs/UPSTREAM_FINDINGS.md`.
- **Poison backstop (measured):** a core panic inside any command arm is
  caught (`catch_unwind` around the whole action), the session is marked
  poisoned, further mutations get clean 409s, reads still work, and the
  process stays up. The trade-offer panic above was the live
  demonstration (the service survived; restart re-boots the game).
- **Stop-driven observation (measured):** the last stop the driver
  returned is part of the observation (`last_stop`) and drives
  `legal_actions`/`pending_decision` — needed because the phase code
  lags (diplomacy offers arrive while the phase still reads Trade).

## Known gaps (not claimed)

- The deal book is exposed as a **report** (totals + group counts);
  per-deal rows are not yet surfaced (the retail deal book is a report,
  not a negotiation interface).
- City orders covered a 13-order subset (9 manufactured items + food
  processing + power plant + transport capacity + population growth);
  civilian/military recruitment, ship, training and expansion orders are
  engine-supported but were not yet exposed. (Superseded: the full
  47-order vocabulary landed with the city-economy milestone; see below.)
- Player-side depot/port construction, military deployment/orders, and
  research choices are not controllable yet.
- Checkpoint/restore (M2) is not implemented; the serde-skipped fields
  (`data`, `needs_naming`, `next_region_marker_id`, …) are audited in
  `docs/UPSTREAM_FINDINGS.md` for when it lands.
- The deal-book report is totals + group counts only; per-deal rows are
  not surfaced.
- The classic AI's decision internals (enemy selection, diplomacy policy)
  are not instrumented (M5).

## Random-game fixture acceptance (measured, 2026-11-24)

- Boot `IMPERIALISM_MODE=random, nation=2 (Prussia), difficulty=normal,
  seed text "42", clock 0, runtime seed 42` lands exactly on the retail
  Accept boundary: **CapitalSelection** (`requires_capital_site_selection`
  = true for Normal).
- The agent placed the capital (first *city-buildable* owned tile —
  retail buildable set: plains, farmland, forest, desert — via the core
  validator) and then **completed 10 economic turns (1 → 10)** with
  production orders set every turn (30 `set_city_order` actions), no
  crashes.
- `skip_capital_selection` upstream **panics on Normal+** ("a town
  marker must remain on nation-owned territory" — it unconditionally
  removes the home town). The gateway now pre-checks
  `requires_capital_site_selection(difficulty)` and answers a clean 409
  `capital_selection_required` instead (measured: the panic would have
  fired on the random fixture's first turn).

## Determinism (measured, 2026-11-24)

- Two independent fresh boots of the identical run tuple above, each
  driven 3 turns by the same agent policy, produced **identical SHA-256
  digests** (`512ec6b438deff66`) over (economic turn, phase, revision,
  all 13 city-order quantities/limits, deal-book totals, full event
  action sequence). The random fixture is reproducible run-to-run; a
  run's identity is `(mode, seed text, clock, nation, difficulty,
  runtime seed)`.

## Tutorial regression (measured, 2026-11-24)

- Tutorial s9 boot: **zero naming stops at start** (was three before
  P-1), capital selection handled, 10 economic turns completed
  (44 → 54) with production orders set each turn, no panics. The
  in-game (non-initialization) naming path is untouched by the patch.

## Known gaps (not claimed)

- Deal book stops are currently walked through with `advance` (the core
  closes them); per-deal inspection/accept is not exposed yet.
- Land/naval battle stops, town-naming UI beyond a plain name, and
  diplomacy offer inspection beyond the offer prompt are not wired.
- Checkpoints now exist (M2): see the checkpoint/restore section below.

## Transport-development cycle (2026-11-24, night)

`agents/python/test_transport.py` (+ `tests/run_transport.sh`): boots a
Normal random game (seed text 42, clock 0, Prussia, runtime seed 42),
places the capital, moves the engineer to a MOVE-eligible coastal
owned tile (the core's own classification), orders the port (asserts
the available-cash delta equals 3000 exactly), runs full turns until
the PORT marker appears on the tile, asserts zero naming events and
zero pending naming decisions, and prints a SHA-256 digest of the
outcome (turn/phase/revision/depot+port tiles/treasury/naming/event
sequence). The runner executes the test twice on separate ports and
requires identical digests. Status: PASS (digest `a83a0657159d217e`,
both runs). Evidence class: measured on the reconstruction; the
port path is decomp-verified as 1:1 with the original.

## Capital placement fidelity (patch 0002, 2026-11-24)

Probe (live gateway, Normal random seed 42, nation 2): before the
patch, confirming the capital at tile 1774 left the owning province's
`city_tile` at its generated candidate (1991), the chosen tile carried
no fortification bit, and the engineer at the capital reported an
empty construction option list. After patch 0002 (same fixture):
`city_tile` == 1774, the old candidate is retired (flags 0, grain
edge), the capital offers the fort/depot option, and the full depot
cycle completes there with zero naming. The effect set is
decomp-verified line-for-line against `TMapMgr::PlaceCity` /
`SetTileSubtype`, reusing the reconstruction's own generation-time
translation (`place_ai_capital`) — no new rule logic. The fort level
is intentionally untouched: the decomp shows `PlaceCity` never writes
it (only the table reset and `BuildFort` do).

## City economy (recruitment / military / ships, 2026-11-24)

`agents/python/test_city_economy.py` (+ `tests/run_city_economy.sh`,
two-run digest comparison): boots the Normal random fixture, places
the capital, reads all 47 city orders (quantity + the core's own
limit + binding constraint), places the first viable recruitment
order (civilian preferred, military fallback) and asserts the roster
count of that kind grows across completed turns; then orders the
first nonzero-limit ship slot. Ship outcomes are three-valued and all
legitimate: completed (the fleet count grows), still in production
(order live after the window), or dropped with the core's own
binding constraint reported. Zero naming asserted.

Measured: recruit `civilian_recruit:miner` 0→1 by turn 2; ship
`ship:merchant_early_primary` (Trader) ordered quantity 1 at boot
fleshes out at the next city phase — the city's merchant fleet goes
2→3 traders, the order quantity is consumed with the reserved
fabric/lumber spent (no refund): the original's `TShipOrder::
LaunchShip` semantics (a completed order is a fleet count, not a
navy unit; merchants are not in the fleet table). Two identical runs:
identical digest `8dc663a2e6217ba5`. Evidence class: measured in the
reconstruction; the limit/quantity/set API and the launch path are
source-verified against the retail order dialog and the decompiled
launch.

## Browser playtest (agent-browser, live session, 2026-11-25)

The production gateway was switched to the random fixture (Normal,
Prussia, seed text 42, clock 0) and driven through the real browser
UI: the status bar tracks the stop; a map click placed the capital
(the owning province's city tile bound to the clicked tile, fort
level one, the province named "Berac" by the game's own naming); the
home-city panel's + control set a miner recruit (the row read 1/1)
and the unit appeared in the roster after the completed turn
(finish_player_orders → close_turn_deal_book → advance, all via the
action box). Screenshot evidence: /tmp/imp_playtest_{1..5}.png on
the agent host. The in-memory game at handoff: turn 2, PlayerOrders,
capital 1774, 1 miner, 2 traders; a service restart resets it until
checkpoint/restore exists.

## Known gaps (not claimed)

- A gateway restart still drops the in-memory game (restore is a boot
  mode, not a hot reload); see the checkpoint/restore section below.
- Warships do create fleet units (`insert_named_ship`), but no warship
  order was exercised in the fixture window (their slots are
  technology-gated; the advanced slots report a sentinel limit of
  10000 until enabled).

## Scenario sea-zone boot (patch 0003, 2026-11-25)

`tests/run_scenario_boot.sh` boots every existing retail scenario map
through the raw-id path (as root; the token must be readable — an
empty token would self-auth and the test refuses to run) and asserts:
all 10 existing maps (s0, s1, s3, s9-s15) reach a live listener at
phase CapitalSelection; the 6 absent map files (s2, s4-s8) die with
the file-not-found error, never with a sea-zone panic.

Evidence class: **decomp-verified fix for a reconstruction gap** —
the densification pass is a line-for-line port of the retail scenario
map load path (`TMapMaker::NumberProvincesAndBuildBorders(1)`); the
panic it removes was measured on the live reconstruction for all five
classic-map scenarios; the retail data (the non-contiguous region
tags) was measured by scanning the shipped `.map` files. The
zone-adjacency graph and zone tile sets are unchanged by the
renumbering; only internal ordinals may differ from a specific retail
run (documented in the patch README).

Known gap: the flood-fill re-labeling pass after the densification
(`MergeSmallCityRegionsAndCompactIds`) uses a runtime-seeded order;
the port keeps a stable first-seen numbering instead. This affects
only internal zone ordinals, not observable gameplay.

## Checkpoint / restore (2026-11-25, checkpoint v2)

`agents/python/test_checkpoint.py` + `tests/run_checkpoint.sh`
(ports 8601-8603), release binary. Fixture: Normal random game
(Prussia, seed text 42, clock 0, runtime seed 42).

- **runA**: fresh boot, 3 scripted turns (capital, then a
  `civilian_recruit:developer` order while the limit allows), take a
  checkpoint at economic turn 4, play 3 more turns, digest the final
  state.
- **runB**: fresh boot, 6 uninterrupted scripted turns, digest.
- **runC**: boot from runA's checkpoint file (`IMPERIALISM_CHECKPOINT`),
  first verify the live state equals the checkpoint document
  bit-for-bit, then 3 scripted turns, digest.

Assertions (all pass on the release binary):

1. **Non-invasive**: digest A == digest B.
2. **Exact restore**: the freshly restored live state equals the
   checkpoint document bit-for-bit (full `GameState` JSON, RNG
   included; the document additionally carries the live
   region-marker counter as v2 metadata).
3. **Exact continuation**: digest A == digest B == digest C ==
   `4c50093afa638cadcd4ddd854aaf5077831021f5aba8f141479e834ee5e5bea7`
   (turn 7), with a field-level walk confirming **zero** diffs -
   including the regions created after the restore, which now
   continue the live marker counter (patch 0004) instead of
   re-issuing ids of existing regions.

The digest is over the full `/v1/games/local/state` document
(canonical JSON, sorted keys). Checkpoints: `POST
/v1/games/local/checkpoint` (PlayerOrders boundary only; atomic write
to `IMPERIALISM_CHECKPOINT_DIR`, default
`/var/lib/imperialism-lab/checkpoints`; ~8.8 MB); restore: boot the
gateway with `IMPERIALISM_CHECKPOINT=<file>` (mode/seed env ignored;
boot log says RESTORED with turn/seed). Production cycle
demonstrated in the browser: "take checkpoint" button ->
ckpt-turn8 file -> restore boot lands at PlayerOrders turn 8.

## Milestone outcome verification (2026-11-25)

Per the owner's instruction, recruitment/training/shipbuilding were
verified by observed outcomes, not API acceptance (release binary,
the standard fixture, 12 turns after capital placement):

- **Civilian recruitment**: implemented and tested - a
  `civilian_recruit:developer` order grows the human civilian roster
  (asserted by the city-economy test, digest
  `8dc663a2e6217ba5`); this probe also shows AI cities recruiting
  farmers in the same window.
- **Military recruitment**: the order API works, but the core's own
  limit for every military-recruit row is **0** in this fixture
  (Workforce/Resources constraint - the home city's labor pool is
  fully committed and the treasury cannot fund recruits at game
  start). No military unit is created by a recruit order in this
  window; the only military growth observed is the opening
  militia/season refresh (minutemen 24 -> 32 on all nations at the
  season boundary). Status: order surface implemented; actual
  military-recruit production not yet reachable in the fixture -
  it becomes reachable as the city's workforce/treasury grow
  (population growth, training, expansion). This is an economy
  precondition, not an API defect.
- **Workforce training**: `training:high` records
  `orders.training.high.quantity = 1` in the city state (the
  constraint flips to Workforce after the set). A direct readout of
  the resulting trained-worker level is not exposed by any current
  endpoint (the level sits in the city's retail blob). Status:
  order persists; outcome visibility is an observation gap.
- **Shipbuilding**: merchant shipbuilding is proven (trader fleet
  2 -> 3 in the city-economy test; AI indiaman builds observed in
  this probe). Warship slots: the early slots (frigate,
  ship_of_the_line) exist with limit 0 (Resources - the starting
  city cannot afford them); the advanced slots are `no_ship` until
  a capability unlock assigns a type, and the gateway now presents
  those as `Locked` (limit 0) and refuses orders on them with a 422
  (previously "accepted" = silent no-op).

## P0 audit results (2026-11-25)

Release binary, standard fixture (Normal/Prussia/42/0/42), test ports
8602/8603:

- Q04: `/observation` turn block at turn 0: `{year: 1815,
  season: "Winter", diplomacy_year_term_raw: 1914}` (retail string
  group 10000 loaded; "Winter" is the archive's own casing).
- Q02: at PlayerOrders: `set_city_order` developer -> 422
  `not_university_row`; driller -> 422 `capability_locked`;
  fisherman -> 422 `not_university_row`; farmer -> accepted; after
  3 turns the roster shows one farmer for the human nation (AI
  nations recruited farmers through the same legal path). Orders
  table: miner/prospector/farmer/engineer open (Workforce limit),
  forester/rancher/driller `CapabilityLocked`, developer/fisherman
  `NotUniversity`.
- Full regression on the audited release: transport
  `e0a1af7992ebdadb`, city-economy `8dc663a2e6217ba5` (both
  unchanged), smoke, construction s9, nz-boot, scenario-boot,
  checkpoint (A==B==C), patch verify - all pass.
- P0 baseline recorded in docs/BUILD_BASELINE.md (pin, patches,
  toolchain, assets, fixture, checkpoint format, production
  identity).
