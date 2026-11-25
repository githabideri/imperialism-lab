# P1 milestone — browser-playable opening workflow (2026-11-25)

**Status: P1 complete. H1 (human playtest: choose a capital deliberately) is
invited.**

This document is the readiness receipt for the human test card H1 in
`playable-roadmap/imperialism-playable-roadmap-v1/HUMAN_TEST_CARDS.md`, and
the closeout of P1 (M02, M03, M07, M08, M09).

## What was built and verified this session

All work is in the lab gateway (`gateway/`) on top of the pinned upstream
(`a46830297` + patches 0001-0004); no core source changes this session —
the two core-fidelity items below are gateway-level use of the core's own
public API.

1. **M02 — Readable zoomable map.** Canvas map with the exact staggered-row
   108x60 projection and its inverse shared by drawing and picking, six zoom
   steps, pan, coast/border adjacency masks, terrain colors, ownership
   tints, resource letters (viewer-relative visibility), town/capital/
   fort/railway markers, river dots, nation labels, legend, minimap with
   viewport rectangle. `tests/run_map_view.sh` re-verifies the masks by
   exact recomputation over all 38,880 tile-edges and proves preview
   purity and boot determinism.
2. **M03 — New game from the browser.** Setup form (random world or
   historical scenario, nation, difficulty, seed, marker clock) wrapping
   `POST /v1/games/local/new-game`; the created session is verified to
   match the chosen config; scenario boot (all 11 scenario maps that ship
   with the assets) and player-readable rejects verified.
   `tests/run_new_game.sh`.
3. **M07 — Player task language.** The turn state is presented as a task
   ("Your orders for the season", "Choose your capital", "Read the
   newspaper", "Review the deal book") with a plain-language description
   and an action button; raw phase/stop names live only in the optional
   diagnostics view. The newspaper endpoint renders the retail news
   templates (three columns, headline + body + date + prime rate).
4. **M08 — Save/load in the browser.** Checkpoints at the PlayerOrders
   boundary (409 with a player-facing explanation while a decision is
   pending), a checkpoint list, and load-on-boot of any saved file on the
   session-enabled test instance. `tests/run_save_load.sh` proves
   non-invasiveness, bit-for-bit restore, and
   restored-continuation == uninterrupted.
5. **M09 — Rehearsal on two geographies, two viewport sizes.**
   - Random world, Prussia (seed 42 / clock 0), 1920x1080 production
     and 1366x768 test: capital selection (two legal candidates
     compared, one illegal site refused, cancel, deliberate placement,
     return-to-capital), newspaper, deal book, walked to turn 18
     (screenshots 01-07).
   - Scenario s0 "Recovery of France 1820" (France, hard), 1366x768
     test: the same rehearsal on a different geography (different
     coast/river/border conditions), through turn 24 with the deal book
     and a retail-filled newspaper (screenshots 08-15).
6. **Core-fidelity fixes found and fixed along the way (evidence:
   measured against the app's own source):**
   - **`GameData` (the retail news story-id catalog) was never
     re-injected on create or restore.** Every create/load path in the
     retail Rust app re-injects it (`ui/random_setup.rs`,
     `ui/scenario_setup.rs`, `ui/load_save.rs`, `lib.rs`); the gateway
     did none of that, so *no game the gateway started or restored could
     ever place a newspaper story*. Fixed in `gamefactory::create_game`
     and both restore paths. Effect: newspapers now fill with real
     retail stories (visible in screenshot 12); the checkpoint
     regression digest moved (`4c5009…` → `9a188a…`) because story
     placement consumes the game RNG in longer windows — transport and
     city-economy digests are unchanged.
   - **`fill_brackets` port was missing the `continue` after consuming a
     `]` bracket** (the original advances the scan index and continues);
     fixed, now matches the retail string filler.
   - **Site-preview rejections leaked the engine's variant name
     (`NotOwned`) into the player view.** The preview endpoint now
     returns a player sentence ("this tile is not under your nation's
     control") plus the raw code under `reason_code` for the
     diagnostics surface.

## Regression state at this commit

Run as the `imperialism` user on CT 118 against the release build:

| suite | result |
|---|---|
| `tests/run_transport.sh` | PASS — digest `e0a1af7992ebdadb` (unchanged) |
| `tests/run_city_economy.sh` | PASS — digest `8dc663a2e6217ba5` (unchanged) |
| `tests/smoke.sh` | PASS — 23/23 |
| `tests/run_construction.sh` | PASS |
| `tests/run_nz_boot.sh` | PASS (normal + introductory, zero naming) |
| `tests/run_scenario_boot.sh` | PASS (all scenario maps boot; missing maps fail cleanly) |
| `tests/run_checkpoint.sh` | PASS — A == B == C (`9a188a…`), restore exact: 0 diffs |
| `tests/run_map_view.sh` | PASS (mask recomputation, purity, determinism) |
| `tests/run_new_game.sh` | PASS |
| `tests/run_save_load.sh` | PASS (legs A-E) |
| `patches/imperialism-decomp/verify.sh` | OK — pin `a46830297` + 0001-0004 |
| `gateway` unit test `newspaper_renders_retail_stories_without_leftover_brackets` | PASS |

## Readiness receipt for H1

Checked against the card's hard agent prerequisites (evidence class in
brackets; "measured" = verified in the deployed browser this session,
"inspected" = read in source, "known-good" = prior verified session):

- [x] Initial screen names the nation and locates its territory before
  any consequential click (measured: both geographies; nation label
  "France (you)" / "Prussia (you)", ownership tints, legend).
- [x] Political ownership has labels and a legend (measured).
- [x] Useful local scale (34px zoom step), movement, and return to the
  home area / capital ("go to home", "go to capital") (measured).
- [x] Terrain, visible resources, towns, rivers and coasts remain
  distinguishable (measured: legend + rendering; resource letters are
  viewer-relative).
- [x] Hit testing agrees with the game's topology (measured: one shared
  projection/inverse pair; mask suite re-derives all 38,880 edges).
- [x] Selecting a candidate is reversible inspection; placement is a
  separate deliberate action ("establish capital here" / "cancel")
  (measured, both geographies).
- [x] The candidate panel explains legality and initial consequences,
  including the resource collection area (7-tile footprint yields),
  total local food, and sustainable population, with the assumption
  stated ("local site estimate … not a promise about later transport
  allocations") (measured).
- [x] The placed capital has an unmistakable marker (white cross), a
  selected-state explanation, and a reliable way to find it again
  (measured).
- [x] Rehearsed: two legal candidates, one illegal candidate,
  cancellation, deliberate placement, return to capital (measured,
  both geographies).
- [x] Inspection and zooming do not mutate the game or consume RNG
  (measured: `run_map_view.sh` digest/revision checks).
- [x] Preview quantities checked against placement results
  (known-good: prior session's capital-preview work; the panel numbers
  above are produced by the same `capital_site_report` the placement
  uses).
- [x] Second geography exposing different coast/river/border conditions
  (measured: scenario s0, 1820 map).

### Known limits to state up front (not omissions)

- The site report is a *local* estimate (this tile + six neighbors,
  current development/visibility). Later-turn allocation, trade and
  migration are not predicted by it, and the panel says so.
- The home-city orders panel still shows engine identifiers for some
  order/constraint names (`item:fabric`, `CapabilityLocked`, …). That
  is P2 economy work (making orders legible end-to-end), not a P1
  capital-selection defect; H1's stop conditions do not depend on it,
  but playtesters should expect it and report it.

## H1 — invitation

> **Playtest invitation — "Choose a capital deliberately"** (10-15
> minutes, browser, ~2026-11-25).
>
> URL: `the lab's test instance (Tailscale Serve, /labtest/ path)` (Tailscale
> network; paste the lab token into the "bearer token" field). Use the
> "New game" box: pick *historical scenario s0 — Recovery of France
> 1820* (France) — or a random world if you prefer your own nation.
>
> Explore your country, compare at least two possible capital
> locations, and choose one for reasons that make sense to you. After
> placement, check where the capital is and what it can draw on. Tell
> us where the information or controls left you guessing.
>
> Stop conditions (please note the moment you hit any of these): the
> first need to click randomly; inferring ownership from error
> messages; guessing a resource icon; searching blindly for the
> capital. H1 succeeds when you can make and explain the choice
> independently; an optimized opening is unnecessary.

## What is next (P2)

Connected economy: food/workforce visibility, civilian development,
transport and trade offers as player decisions; making the orders panel
legible end-to-end (order names, constraint reasons); the P2 human
card H2 ("make a small economy work") follows the same gate.

## Addendum 2026-11-25 (evening) - independent verification + harness incident

The lead session re-ran the full battery independently (as the
imperialism user, fresh debug build, current source):

- transport, city-economy, smoke, construction, nz-boot, scenario-boot,
  patch verify: PASS, digests as recorded.
- map-view, new-game, save/load: PASS after two harness fixes (below).
- checkpoint: A == B == C (9a188a...), zero diffs - the exact-continuation
  invariant holds in the current code.

Two test-harness defects found and fixed (lab commit to follow):

1. run_checkpoint.sh used ports 8601-8603, which collided with the
   deployed test instance (8601). Its port scrub silently no-ops for a
   non-root caller, and the python health check then passed against the
   FOREIGN running process - the test's commands were executed against
   the live 8601 playtest instance, replacing the game in it. The test
   now uses reserved ports 8621-8623 and REFUSES to run if anything
   else is listening there. (The affected 8601 game was a disposable
   fresh playtest, not a player save; the production game on 8587 was
   never touched. A non-root `ss -p` not showing pids is why the scrub
   looked healthy while doing nothing.)
2. The three new .sh wrappers wrote to fixed /tmp paths, which fail
   when a root run created the file first (permission denied for the
   service user) - they now use per-run mktemp files.

Operational rule (in runtime-notes): build the debug binary from
current source before running the checkpoint test; never run lab tests
on ports that a deployed instance occupies; test scripts must refuse,
not absorb, port collisions.
