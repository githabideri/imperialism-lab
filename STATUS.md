# Implementation status (updated at the end of each working session)

## Done (verified on the lab LXC unless noted)

- A (first evidence): multi-turn headless play on tutorial s9 — three
  economic turns completed (44 → 47), full phase cycle per season, park
  at a real diplomacy-offer decision (see docs/VERIFICATION.md).
- M0 (upstream side): pinned upstream builds and passes check/test/fmt/clippy
  on Rust 1.97.1 (see docs/UPSTREAM_FINDINGS.md).
- M0 (assets): owned GOG retail tree loads via `RetailAssets::open`;
  7 scenarios; s0 boots to CapitalSelection.
- Gateway v0: health/observation/map/events/commands, bearer auth, loopback
  bind, phase gates, revision tracking, request-id replay, bounded events.
- Browser v0: map canvas (108x60), turn panel, typed action buttons
  (incl. town naming with suggested/custom name), event feed;
  desktop + mobile layout; browser-verified with agent-browser.
- Agent v0: `agents/python/labcli.py` (observe/map/events/command/play-turns).
- Deployment: systemd unit (Restart=no), Tailscale Serve on the tailnet.

## In progress / next

1. M1 completion: per-stop detailed DTOs (diplomacy offer details —
   `pending_decision` currently carries the offer prompt only), land/naval
   battle handling or an explicit "parked" readout, crash boundary tests.
2. New: `docs/GAME_MECHANICS.md` — the game-knowledge base (world model,
   town naming incl. the missing English name pool, turn machine,
   scenario/tutorial numbering, determinism rules), source- and
   retail-cited; the estate `imperialism-lab` skill wraps operating it.
2. Deal-book inspection (list pending deals; accept/reject per deal) instead
   of walking through with `advance`.
3. M2 (DONE 2026-11-25): checkpoint/restore - full-state
   serialization at a PlayerOrders boundary (RNG included); restore is
   a boot mode; continuation proven bit-for-bit except region ordinals
   created after the restore (retail save-format property). Flipping
   `Restart=` on the unit stays deferred until the owner wants crash
   auto-restart (restore is not automatic; the checkpoint file is a
   manual artifact).
4. M3: hex-correct map rendering, city inspector, production orders UI.
5. M4: agent SDK polish (compact observations, attribution, notifications).

## Blockers

- (none current)'

## 2026-11-24 (ChatGPT amendment round)

- **Fidelity**: TownNaming investigation complete (three distinct C++
  components traced; construction paths are UI-free in the original).
  Local patch P-1 removes initialization-time naming stops (documented
  divergence from the pinned checkout). In-game naming stop kept but
  flagged unverified.
- **Fixtures**: random-game boot implemented (`IMPERIALISM_MODE=random`;
  Normal difficulty as reference; deterministic from seed text + clock +
  nation + difficulty + runtime seed). Tutorial stays the regression
  fixture.
- **Inventory**: GOG scenario assets verified on disk (s0/s1/s3 content +
  s9-s15 tutorials; helper enumerates only 9..15).
- **Coverage**: `docs/GAMEPLAY_COVERAGE.md` matrix in place (engine /
  observable / controllable / browser / agent / retail-verified).
- **Agent**: simple_econ completes 10 economic turns with production
  orders set (see docs/VERIFICATION.md); the sessionless trade-offer gap
  is a clean 409, documented as an open retail question.
- **Open**: locating the 0x1C52 name pool in the retail assets;
  checkpoint/restore (M2); military + recruit order commands; do_select
  enemy tracing (M5).

## 2026-11-24 (evening) — construction fidelity follow-up

The owner confirmed retail never names engineer-built depots/ports, and
the reconstruction + manual (pp. 94–97) independently agree. The
divergence is now a single hunk in `push_new_town` (the shared
depot/port marker constructor for scenario init AND engineer
completion), packaged reproducibly under `patches/imperialism-decomp/`
(pin-checked `apply.sh`, byte-identical `verify.sh`, README with the
evidence class). The earlier P-1 call-site patch was superseded and
reverted; `scenario.rs` is pristine.

Measured: tutorial boot 10 turns with zero naming stops; engineer
rail/fort construction runs to completion with zero naming (19 events);
random Normal and Introductory boots run 3 turns with zero naming
stops (the Introductory advice path is not confused with naming). New
gateway surface: `GET /v1/games/local/engineers` (the construction
dialog's option list, read-only) and the `engineer_construct` command
(choice names follow the retail dialog; `fort` builds a depot). New
boot path: `IMPERIALISM_SCENARIO_ID=<raw id>` for the content
scenarios the helper does not enumerate.

Open: (1) engineer-built **depot/port** completion as a runtime test
(the fixture's engineers need a position offering that option; the
civilian-movement command is the prerequisite — the shared constructor
covers the path structurally); (2) **content scenarios (s0/s1/s3)
panic at boot** in the pinned core (`sea_zones.rs:444`
TryFromIntError NegOverflow on a fresh-map sea zone) — an upstream
bug independent of the naming patch; the raw-id boot path is in place
for when it is fixed.

## 2026-11-24 (night) — transport-development milestone (ChatGPT follow-up)

The milestone ChatGPT specified is met: **an engineer was moved,
ordered to build infrastructure, completed the work, and the resulting
transport and economic state was verified** — in a Normal random game,
deterministically, with zero TownNaming.

- **Civilian movement is now a first-class surface.** New gateway
  routes: `GET /v1/games/local/civilians` (full roster: stable id,
  type, owner, tile, order), `GET /v1/games/local/civilians/{unit}/
  action/{tile}` (the core's own 12-class `civilian_tile_action`
  classification), and the `move_civilian` command, which executes
  **only** the `MoveUnit` class — every other class (prospect,
  develop, rail-direction, purchase, select) is reported with a
  plain-language explanation and never executed, per the implementation
  trap ChatGPT flagged. Minor-owned units are refused up front
  (panic-prone diplomatic paths). Movement is immediate in this engine
  (same turn); the resulting `Redeploy` order clears only when a turn
  actually completes (measured: a bare `advance` parks the driver at
  PlayerOrders and runs no processing — only `finish_player_orders`
  plus the stop walk completes a turn). Browser: unit select + map
  click with action-preview feedback. Python: `labcli
  civilians/civilian-action/move-civilian`.
- **Port cycle measured end to end** (seed 42, Normal, Prussia):
  engineer moved to a coastal owned tile (the original's exact
  hex sea-scan for water adjacency), the port option appeared once the
  redeploy cleared (cost 3000), ordered — available cash 12000 -> 9000
  (exact delta) — and the PORT marker (activeFlags bit 4) appeared on
  the tile after 3 completed turns. Two identical runs produce the
  identical SHA-256 outcome digest (`a83a0657159d217e`).
- **Two findings** (docs/UPSTREAM_FINDINGS): (1) the confusing
  construction-dialog mapping (fort button creates the depot work
  order, rail button creates the fort) is **the original's own** —
  decomp-verified 1:1, so the reconstruction is faithful and the lab's
  surfaces describe effects, not labels; (2) `place_city` sets the
  city flag but never binds the province's `city_tile`, so a freshly
  placed capital offers no depot/fort option (the original's
  PlaceCity re-binds the city record) — depot completion stays covered
  by the tutorial scenario-script regression.
- **`/v1/games/local/engineers` now reports the nation's cash**
  (treasury, diplomacy budget base, available = treasury + budget/10,
  matching the construction check).

All regressions pass: tutorial construction, no-naming boots (Normal +
Introductory), smoke 17/17, patch 0001 integrity OK. Production
restarted on the final binary.

Remaining backlog (per the follow-up): content-scenario boot crash
(sea-zone seed NegOverflow; separate workstream), robust checkpoints,
then trade/diplomacy/military breadth.

## 2026-11-24 (late night) — capital fidelity + city economy (ChatGPT
## directive: "a functionally complete capital, then usable recruitment
## and shipbuilding")

- **Patch 0002 (capital placement fidelity)**: the player
  confirmation path now runs the same `SetTileSubtype` bookkeeping the
  generation-time AI path runs (reused, not duplicated): the province's
  city tile is re-bound to the chosen tile, the old generated candidate
  is retired, the city-marker bit is cleared from the province's other
  tiles, the gate subtype is written, and the opening grain/fruit
  harvest ring is developed. The fort level is untouched (retail
  `PlaceCity` never writes it — decomp-verified; only `BuildFort`
  increments it). Packaged as `0002-capital-placement-fidelity.patch`
  (apply.sh now applies 0001+0002; verify.sh materializes the combined
  expected diff in a throwaway worktree).
- **Measured fix**: chosen capital's province `city_tile` now == the
  chosen tile (was: stuck on the generated candidate); the opening
  militia step now takes effect for the human capital (fort level
  one, fortification bit on the placed tile, 2 regulars + 1 artillery
  garrison, opening militia) — pre-patch it silently skipped the
  unbound capital. The capital is a complete retail city from the
  start (port + depot markers, level-1 fort); the fort/depot
  construction option correctly stays hidden until the fort cap is
  raised by technology.
- **Full city-order vocabulary**: `set_city_order` now covers all 47
  retail orders (9 items, 4 city-economy, 9 civilian recruits, 8
  military recruits, 8 ship slots, 2 training, 7 facility expansions).
  New read endpoints: `/v1/games/local/city-orders` (quantity + limit
  + binding constraint per row), `/v1/games/local/roster` (unit counts
  by type and owner for civilian/military/ships),
  `/v1/games/local/towns` (all markers), `/v1/games/local/port-zones`
  (the ocean's port zones), `/v1/games/local/provinces` (city tile
  binding, fort level, development). All read-only, no RNG.
- **Browser**: the home-city panel is now the full grouped vocabulary
  with per-row − / value / + controls; the action-box select is
  populated from the same data. labcli: `city-orders`,
  `set-city-order`, `roster`.
- **Stop-gate extension**: the gateway's gate now honors the full
  interactive-stop vocabulary (newspaper, deal book, technology
  report, diplomacy offer/war-join, trade offer, land/naval battle,
  post-combat reports, great-power loss, opening/decade cinematic,
  council of governors, game score, high scores): a pending stop is a
  modal in the original game and its close/answer action is legal at
  whatever driver phase it appears in. Two new actions
  (`close_post_combat_reports`, `acknowledge_great_power_loss`) plus
  `close_council_of_governors` / `close_game_score` /
  `close_high_scores` cover the end-of-session chain. Measured: the
  first decade-cinematic boundary (the 1920s) passes in a random game
  without any human input — the walker closes cinematic → council →
  continue.
- **Tests (final, all passing, two-run digest comparison)**:
  `test_city_economy.py` — recruit (civilian miner 0→1 by turn 2) +
  ship (merchant order launches at the next city phase: fleet 2→3
  traders, order consumed, resources spent, zero refund) — identical
  digest `8dc663a2e6217ba5`; `test_transport.py` — engineer move +
  port cycle with downstream assertions (nameless port-town marker,
  port-zone contract) — digest `e0a1af7992ebdadb`; construction
  (tutorial), nz boot (normal + introductory, zero naming), smoke
  23/23, patch 0001+0002 integrity — all green.
- **Ship-fleet semantics (measured, documented)**: non-navy ships are
  per-type city counts in the original, not units in the fleet
  table; the roster endpoint now exposes `ship_fleet` accordingly.
  A completed ship order is observable as the fleet count growing —
  no refund, cost consumed (the original `TShipOrder::LaunchShip`).
- **Browser playtest verified** (agent-browser, live session): map
  click placed the capital (province bound, fort level one, named
  "Berac"); the recruit + control produced a miner through a
  completed turn (roster 0→1); finish_player_orders / deal-book /
  advance all work from the action box. Production was switched to
  the random fixture (Normal, Prussia, seed 42, clock 0) for the
  owner; the current in-memory game (turn 2, PlayerOrders) is the
  owner's pickup point — a service restart resets it (no checkpoint
  yet: the next workstream).
- Next (per the directive, without stopping): the content-scenario
  (s0/s1/s3) sea-zone boot crash as a tracked separate workstream,
  then robust checkpoint/restore.

## 2026-11-25 — content-scenario boot fixed (patch 0003, decomp-verified)

The scenario boot crash is resolved as a faithful reconstruction fix,
not a workaround.

- **Root cause (measured + decomp-verified).** The retail scenario
  map files carry prebuilt water-region ids that are not contiguous:
  the classic map (s0, s1, s3, s13, s14) stamps 42 distinct region
  tags whose range reaches 56, leaving 14 ids with no tiles (measured
  by scanning the shipped `.map` files). The reconstruction derived
  the zone count from the highest present tag and selected one seed
  tile per zone index; an absent index never found a tile and the
  sentinel -1 hit `u16::try_from` (the `NegOverflow` panic). The
  retail executable has no such problem: its scenario map load path
  runs `TMapMaker::NumberProvincesAndBuildBorders(1)`, which
  renumbers every present water-region id to a dense 0..N sequence
  (first-seen tile order) and rewrites the tile grid in place before
  `TOcean::CreateZones`.
- **Fix (patch 0003).** `densify_sea_zone_owner_tags` ports that
  mode-1 pass; one call at the top of `create_scenario_game`'s zone
  derivation. Two small files, no new rule logic. (The later
  decompiled `MergeSmallCityRegionsAndCompactIds` re-labels again in
  flood-fill discovery order; that order depends on runtime seed
  state, so the port keeps the stable first-seen numbering. Zone tile
  sets and the adjacency graph are identical under either numbering.)
- **Verification.** New `tests/run_scenario_boot.sh`: all 10 existing
  scenario maps (s0, s1, s3, s9-s15) boot to CapitalSelection with a
  live listener; the 6 absent map files (s2, s4-s8) fail cleanly with
  file-not-found, never a panic. (Pre-patch: s0/s1/s3/s13/s14
  panicked — including two *tutorials*, which the earlier
  "all tutorials boot" note had not actually covered.)
- **Docs corrected.** The earlier finding misdiagnosed the crash as a
  data-side signed overflow and claimed the tutorials were unaffected;
  `docs/UPSTREAM_FINDINGS.md` now carries the correct analysis.

## Milestone: checkpoint/restore, v2 exact (2026-11-25)

- Checkpoint v2 carries the live region-marker counter (patch 0004
  accessors; the retail save format is untouched). The restored
  continuation is now **bit-for-bit identical** to the uninterrupted
  game (A == B == C digests, zero field diffs;
  `tests/run_checkpoint.sh`, release).
- Audit of every serde-skipped field done (see UPSTREAM_FINDINGS):
  only the region-marker counter affected gameplay; the rest are
  retail-faithful resets, boundary-invariant flags, or transient
  battle-context structs.
- Ship order slots: `no_ship` (advanced, pre-capability) slots are
  presented as `Locked` (limit 0) and refused with a 422 on
  `set_city_order`; previously they read limit 10000 and accepted
  silent no-ops.
- Milestone outcome verification (recruitment/training/shipbuilding)
  written up in docs/VERIFICATION.md; military recruitment is gated
  by the core's own limits in the fixture (economy precondition).
- Production: in-memory game still resets on service restart (no
  automatic restore); `Restart=no` kept.
