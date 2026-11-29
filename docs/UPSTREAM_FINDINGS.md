# Upstream findings (2026-11-24, measured)

Pin: `github.com/agluszak/imperialism-decomp` @
`a46830297f984167c4e0bfb9633030b284476e19`
("Sync source names into the vendored Ghidra project").

## Build (on Debian 13, Rust 1.97.1 — exactly its declared `rust-version`)

- `cargo check --workspace`, `cargo test --workspace` (**561 passed / 0
  failed**, 141 ignored = C++-oracle-gated), `cargo fmt --check`,
  `cargo clippy --all-targets -- -D warnings`: all green, zero source changes.
- System deps required for the Bevy/GStreamer `imperialism-app` build:
  libglib2.0-dev, libgstreamer1.0-dev, libgstreamer-plugins-base1.0-dev,
  libasound2-dev, libwayland-dev, libxkbcommon-dev, wayland-protocols,
  libfontconfig1-dev, libx11-dev (+ xcb/xcursor/xrandr/xi), libgl1-mesa-dev,
  libegl-dev, libudev-dev.

## Read path

- `GameState` derives `Serialize`/`Deserialize`; **all fields are
  `pub(crate)`** — serde serializes private fields anyway, so
  `serde_json::to_value(&state)` is the supported external read model
  (fields: turn, map, ocean, market, technology, diplomacy, nations,
  military_units, civilian_units, ships, admirals, task_forces, missions,
  news, pending, rng, continuation, …; `data` is `#[serde(skip)]`).
- `turn.phase` is the retail `TSimMgr` phase code (see table below);
  `turn.active_nation` is the current actor; `continuation` is non-null
  while an interruptible phase is in flight.

## Phase codes (retail)

| code | name            | code | name              |
|------|-----------------|------|-------------------|
| 0x02 | CapitalSelection| 0x0d | DiplomacyOffer    |
| 0x03 | PreMap          | 0x0e | QuarterGate       |
| 0x04 | HomePlacement   | 0x0f | Newspaper         |
| 0x05 | StrategicMap (PlayerOrders) | 0x10 | SeasonAdvance |
| 0x06 | Diplomacy       | 0x11 | TechnologyAdvance |
| 0x07 | Trade           | 0x12 | ReturnToMap       |
| 0x08 | CityAndTransport| 0x14 | CombatMoves       |
| 0x09 | Civilians       | 0x15 | MilitaryCleanup   |
| 0x0a | (unused)        | 0x16 | TopTenScores      |
| 0x0b | GreatPowerPressure| 0x17 | OpeningCinematic |
| 0x0c | DealBook        | 0x19 | Elimination       |

## Boot chain (all public APIs)

1. `RetailAssets::open(retail_dir)` — needs `Imperialism.exe`,
   `Data/STR#ENU.GOB`, `Data/pict{enu,paid,wv0,univ}.gob`, optional
   `Data/wave.gob`, news.tab/news.tex, `Scenario/sN.scn`.
2. `RetailAssets::single_player_scenarios()` → `ScenarioInfo`
   (title, description, nation descriptions, `difficulty_by_nation`,
   `preview_nation`). 7 scenarios in the GOG tree.
3. `RetailAssets::scenario_map(id) -> MapMgr` (wraps a `pub(crate)`
   decoder); 108x60 = 6480 tiles.
4. `RetailAssets::scenario_script(id) -> Vec<ScenarioInstruction>`
   (1127 instructions for s0).
5. `create_scenario_game(world, scenario, instructions, human_nation,
   difficulty, runtime_seed) -> GameState` — builds nations/ports, applies
   the `.scn` script. s0 boots at **phase 0x02 (CapitalSelection)** with
   `economic_turn=44`, active nation = preview nation.

## Turn flow (public, all `-> TurnStop`)

`advance_turn`, `finish_player_orders(turn_alerts)`,
`answer_current_diplomacy_offer(accept)`,
`answer_current_diplomacy_war_join(accept)`,
`answer_trade_offer(quantity, stop_buying)`, `close_turn_deal_book`,
`acknowledge_technology_report`, `close_newspaper(music)`,
`close_opening_cinematic`, `close_council_of_governors`,
`close_post_combat_reports`, `close_game_score`, `close_high_scores`.
Reads: `current_diplomacy_offer()`, `current_diplomacy_war_join()`,
`current_technology_report()`.

Capital selection (city_site module): `validate_capital_site_selection
(&state, nation, tile) -> Result<CapitalSite, CitySiteError>`,
`capital_site_report`, `confirm_capital_site(&mut state, site)`,
`enter_strategic_map_without_capital_selection(&mut state, nation)`
(Introductory/Easy path).

`TurnStop` variants: PlayerOrders, TownNaming, DiplomacyOffer,
DiplomacyWarJoin, TradeOffer, LandBattle, NavalBattle, DealBook,
TechnologyAdvance, Newspaper, TurnAlerts, GreatPowerLoss,
PostCombatReports, DecadeCinematic.

## Known gaps (documented, not claimed)

- Tactical battle stops (LandBattle/NavalBattle) are not handled by the
  gateway yet; a turn that reaches one parks until a handler lands (M1).
- **Checkpoint/restore is possible because the core keeps the full
  simulation state serializable** (`GameState` derives `Serialize` /
  `Deserialize`, including `rng: RngState`). The audit of every
  `#[serde(skip)]` field (2026-11-25):

  - `MapMgr.next_region_marker_id` (retail `g_nNextRegionMarkerId`;
    not saved, a loaded process restarts it at 1) is **not cosmetic**:
    the marker is a region *identity* key - town development walks
    (`tile.region == town_region` in `civilian_work.rs`) and AI
    harvest lookups (`ai_civilian.rs`) compare markers to decide
    region membership. A restore that restarts the counter would
    re-issue ids of regions already on the map and conflate distinct
    regions. Patch 0004 therefore exposes the live counter
    (`GameState::region_marker_id()` / `set_region_marker_id()`, no
    logic change) and the lab checkpoint (version 2) carries it as
    document metadata. The retail `.imp` format itself is untouched:
    v1 checkpoints still restore with the retail-faithful reset.
  - `GameState.data` (`GameData`, the news-story-id catalog): both
    real game constructors (`create_random_game`,
    `create_scenario_game`) use `GameData::default()` (empty);
    populated catalogs exist only in unit tests. Restore matches the
    live value exactly.
  - `TownState.needs_naming`: false at every legal checkpoint
    boundary by construction (a true flag means a pending naming
    stop, which the boundary gate refuses).
  - The two AI-minister planning fields
    (`temporary_furniture_substitute_lumber`,
    `previous_item_allocation_by_facility`) reset on retail save
    loads by design. **Corrected 2026-11-25 (patch 0005):** the
    assumption that this is harmless for lab checkpoints was wrong -
    `previous_item_allocation_by_facility` constrains the *next*
    automated pass, so a restore that resets it makes the minister
    re-request work already in flight (measured: after a restore at
    internal turn 11 the restored run re-requested a steel-mill
    expansion, consuming 1 lumber + 1 steel; by turn 14 161 state
    fields diverged from the uninterrupted run, while the checkpoint
    itself stayed non-invasive, A==B). The lab checkpoint v2 document
    now carries both fields per major (like the region-marker
    counter); the retail .imp format is untouched. Checkpoint v2 with
    patch 0005 is exact again (A==B==C, zero field diffs).
  - The tactical-battle skip fields live in transient battle-context
    structs that are not part of `GameState`.

  With the counter carried, the restored continuation is
  **bit-for-bit identical** to the uninterrupted game (measured:
  three identical state digests incl. post-restore region creation;
  zero field-level diffs).
- **Ship order slots: advanced slots are `no_ship` until a
  capability unlock assigns a type** (`technology.rs`
  `update_naval_capability`; the early slots carry trader/indiaman/
  frigate/ship_of_the_line from creation). Setting a quantity on a
  `no_ship` slot is a silent no-op in the core (quantity recorded,
  no materials reserved, nothing launches) while the raw limit reads
  10000 - so the gateway (v2) presents such rows as
  `limit: 0, constraint: "Locked"` and refuses `set_city_order` on
  them with a 422 naming the slot. Measured: AI nations build
  indiamans/traders through the early slots normally; a human
  warship order on a locked advanced slot is now refused instead of
  silently accepted. Minor open thread: which turn boundary
  triggers an advanced-slot type assignment can vary between
  otherwise-identical runs (capability-sync timing in the first
  turns); the early slots and all gameplay-relevant state are
  unaffected.
- Upstream license unresolved: it is referenced by pinned SHA only and
  never vendored into this repo. This repo's own code, patches, tests,
  and docs publish under the MIT license (see `LICENSE`); the upstream
  is credited in `NOTICE`, and no game assets ship with it.

## 2026-11-24 evening: TownNaming investigation (ChatGPT amendment, evidence per hierarchy)

> **Evidence class (2026-11-28, external review): documented extension.** The retail
> town-name dialog offers eight fixed suggestion strings (STR#7250); it does not
> free-generate. The generated names here are a deterministic presentation
> choice, not the original naming mechanism.

The original C++ (decomp/ tree, in the pinned checkout) was traced for the
town-naming question. Findings, with confidence levels:

### Three distinct UI components (verified in decomp C++)

1. **Capital placement** — `TCitySiteView::NormalClick` →
   `TViewMgr::MakeNewTownDialog(pendingTown)` → dialog resource
   `kTurnEventNewCityDialog` (0x03b9), whose 'DLOG' pict is a
   `TPlaceCityDialog` (Mac resource oracle, view 953). It shows resource /
   sustainability information. **No name editing.**
2. **`TNewTownView`** — a full view (`TView`), `StuffValues(TTown*)`
   prepares resource info and focuses a name-edit control; `Close()`
   writes the entered text back via `town->SetName`. It is
   `IMPLEMENT_DYNCREATE` only — **no direct constructor call exists in the
   reconstructed source** (it can be opened only via its dialog resource).
3. **`TTownNameDialog`** — a dialog pict whose `DoPostCreate` fills a name
   edit control with `SetTextWithStrListID(0x1c52, rand() % 8 + 1)` —
   eight candidate names from string list **0x1c52**. Also DYNCREATE-only.
   The Rust app reconstructs this as the modal naming dialog (MapView
   resource **view 3508**), opened by the core's `TownNaming` stop.

### The 0x1c52 audit (delivered finding 6)

`0x1c52` appears in **two different ID namespaces**:
- `kTurnEventTownNamesStringList = 0x1c52` in `turn_event_codes.h` — a
  *turn-event / dialog resource* id (used by `ShowTownNameDialog`, which is
  a *display-only* dialog: `TDeluxeText::LoadTextResource(stringCode)` —
  a "a town was named X" style notice, no edit box).
- The string *list* id `0x1c52` inside `TTownNameDialog` — a retail
  **STR list resource** (eight names), distinct from the `STR#ENU.GOB`
  group table our probe queried (`group*100+idx`, 16-bit wrapping to
  4104+ — that is a different resource scheme entirely; those entries are
  genuinely absent).

Consequence for the gateway: the earlier conclusion "the English retail
lacks the naming pool" is **not refuted but not settled** — the pool
lives in a string-list resource we have not located yet (candidates:
`pictenu.gob` / the MapView resource archive). **The gateway's
suggested-name pool (random-game province names) is therefore a
COMPATIBILITY FALLBACK, not a verified retail behavior.** It consumes one
RNG draw at naming time only (the retail dialog's exact draw point); no
observation path ever draws. Status: *experimental deviation, labeled as
such in the API docs.*

### Construction paths (verified)

`TMapMgr::BuildRailhead` and `TMapMgr::BuildPort` create the `TTown`
record with an **explicitly empty name** (`CString emptyName`) and contain
**no dialog, no PoseModally, no GetDialog** of any kind. The same file's
load-mode check `g_nSaveFormatVersion == -3` suppresses even news
dispatch and redraws during scenario loading — i.e. initialization is
structurally non-interactive in the original.

### Scenario initialization (the fidelity bug)

The Rust `apply_scenario_script` runs `BuildDepot`/`BuildPort`
instructions through the *same* `queue_*_construction` functions as the
player path; those call `push_new_town`, whose
`needs_naming = auto.is_none()` rule then parks the game on `TownNaming`
for every human-owned marker the script creates (the tutorial does this
three times at boot). The original had no such interruption: the
functions are UI-free and the load phase is silent.

### In-game engineer construction (follow-up investigation, 2026-11-24)

The owner's retail experience (no naming dialog when an engineer
completes a depot or port in normal play) turned out to be exactly what
the reconstruction shows:

- `TCivMgr::CompletedOrders` (reconstructed C++): depot completion calls
  `TMapMgr::BuildRailhead`, port completion calls `TMapMgr::BuildPort` —
  the same UI-free, empty-name builders as the load path. Completion
  markers `0x232a` (depot) and `0x232b` (port) feed the completion
  sound and, on **Introductory difficulty only**,
  `THelpMgr::CheckUnitAdvice()` contextual advice — a help message, not
  a naming interface.
- The **retail user manual (pp. 94–97)** documents the tutorial depot
  build (ordered turn 1, complete turn 4) with no naming step.

**Classification (final, 2026-11-24):** the generalized
"new human marker must be named" rule is a reconstruction error for
**all** depot/port marker creation — scenario initialization *and*
engineer completion. Evidence class: **strongly supported by the
reconstructed C++ and the original manual**, not yet by direct
original-executable observation. The conversion case (depot built onto
an existing port marker, or vice versa) never touched naming in either
the original or the reconstruction and remains unchanged.

## Patch 0001 — depot/port naming fidelity (the single lab divergence)

The divergence from the pinned upstream is now **one hunk in one
file** — `rust/crates/imperialism-core/src/civilian_work.rs`,
`push_new_town` (the sole constructor of depot/port town markers,
called only by `queue_depot_construction` / `queue_port_construction`,
which serve both scenario init and `complete_depot_construction` /
`complete_port_construction`). It removes the
`town.needs_naming = auto.is_none()` assignment, leaving the marker
with `TownState::constructed`'s original empty name and `false`
naming flag.

The earlier call-site patch (P-1, in `scenario.rs`, added 2026-11-24
day-one) was **superseded and reverted**: the fundamental fix covers
its cases and more. `scenario.rs` is pristine again.

**Reproducibility** (requirement: never depend on uncommitted state in
the running LXC): the patch lives in this repo at
`patches/imperialism-decomp/`:

- `PIN.sha` — the required upstream commit
  (`a46830297f984167c4e0bfb9633030b284476e19`);
- `0001-depot-port-naming-fidelity.patch` — the named patch;
- `apply.sh` — refuses any HEAD other than the pin and any dirty tree,
  then applies; `verify.sh` — the live checkout's uncommitted diff must
  be byte-identical to the committed patch (drift detector);
- `README.md` — this documentation, plus rebuild notes (a core release
  rebuild is ~30 min on the lab's 4-vCPU box).

Verified 2026-11-24: wipe → verify fails (drift) → apply → verify
passes. Revert to pristine: `git -C /srv/imperialism-lab/upstream
checkout -- .` (then re-apply when needed).

## Scenario asset inventory (GOG retail tree, measured 2026-11-24)

`RetailAssets::single_player_scenarios()` enumerates ids 9..=15 only; the
actual `Scenario/` directory in the GOG tree contains:

| id | .inf | .map | .scn | title (from .inf) | kind |
|----|------|------|------|-------------------|------|
| s0 | yes | yes | yes | Recovery of France 1820 | content (nation choice) |
| s1 | yes | yes | yes | Naval Competition 1882 | content (nation choice) |
| s2 | **absent** | | | | |
| s3 | yes | yes | yes | Unification Movements 1848-1890 | content (nation choice: Sardinia or Prussia) |
| s4–s8 | **absent** | | | | |
| s9 | yes | yes | yes | Tutorial One: Civilian Units | tutorial (fixed nation) |
| s10–s15 | yes | yes | yes | (tutorials two–seven) | tutorial |

So the GOG edition ships **10 loadable scenarios** (3 content + 7
tutorials) — matching the manual's three listed scenarios (s0/s1/s3) and
the Fandom wiki's "s0, s1, s3 … and s9-s15 (tutorials)". The helper
enumerating only 9..15 is a *loader convenience limitation*, not a
statement about asset presence; `scenario_map(id)` / `scenario_script(id)`
accept any id. s0 boots (verified earlier: preview nation 2, 581 military
units); s1/s3 boot tests are part of the random-game fixture work.'

## Additional measured upstream behavior (2026-11-24, random fixture runs)

- `enter_strategic_map_without_capital_selection` **panics on Normal+
  difficulty** (assert: "a town marker must remain on nation-owned
  territory" — the skip path removes the generated home town
  unconditionally, which is only valid below Normal). The gateway
  pre-checks `requires_capital_site_selection(difficulty)` and answers
  409 `capital_selection_required`. Candidate for an upstream fix
  (gate the skip by difficulty) — not applied here; the pin stays as
  patched by 0001 only.
- The capital-site validator rejects non-buildable terrain
  (`UnsupportedTerrain`); retail buildable set = plains, farmland,
  forest, desert (`supports_city_site_terrain`).

## Content scenario maps boot-panic: missing zone-id densification (reconstruction gap, fixed by patch 0003, 2026-11-25)

Booting a content scenario (raw-id path, `IMPERIALISM_SCENARIO_ID`)
panicked in the pinned core's `create_scenario_game`:

```
thread 'main' panicked at
  .../imperialism-core/src/create_random_game/sea_zones.rs:444:42:
fresh-map sea zone has one seed tile: TryFromIntError(NegOverflow)
```

**Root cause (measured + decomp-verified).** The retail scenario map
files carry prebuilt water-region ids that are *not contiguous*: the
classic map (used by s0, s1, s3, s13, s14) stamps 42 distinct region
tags whose range reaches 56, leaving 14 ids with no tiles (measured
by scanning the shipped `.map` files; the five other maps are
contiguous, which is why the tutorials booted). The reconstruction
derived the zone count from the highest present tag and selected one
seed tile per zone index, so an absent index never found a tile and
the sentinel -1 hit `u16::try_from`. The retail executable has no such
problem because its scenario map load path runs
`TMapMaker::NumberProvincesAndBuildBorders(1)`, whose mode-1 pass
renumbers every present water-region id to a dense 0..N sequence
(first-seen tile order, bias 0x17) and rewrites the tile grid in
place *before* `TOcean::CreateZones` — so retail only ever selects
seeds for zones that exist. (An earlier note in this document
misdiagnosed the crash as a data-side signed overflow and speculated
the tutorials were unaffected; both parts were wrong: it is a
missing renumbering pass in the reconstruction, and the two
classic-map tutorials s13/s14 panicked identically.)

**Fix.** Patch 0003 ports the mode-1 pass (`densify_sea_zone_owner_
tags`, one call at the top of the scenario boot's zone derivation).
All 10 existing scenario maps now boot (s0, s1, s3, s9-s15, phase
CapitalSelection, listener live); the six absent map files (s2,
s4-s8) fail cleanly with file-not-found. Zone tile sets and the
zone adjacency graph are unchanged by the renumbering; only the
internal ordinals differ from a specific retail run (retail's later
`MergeSmallCityRegionsAndCompactIds` re-labels in flood-fill
discovery order, whose seed depends on runtime state — see the patch
README). Regression: `tests/run_scenario_boot.sh`.

## Capital placement never bound the province's city tile (fixed by patch 0002, 2026-11-24)

`confirm_capital_site` called `place_city`, which only sets the tile's
`PLACED_CITY_STATE` flag (0x37 = base transport + recruitment-reserved
+ port + depot + city marker) and flood-fills — it never bound
`ProvinceState.city_tile`. Measured on a Normal random boot (seed 42,
nation 2): choosing tile 1774 left the owning province's `city_tile`
pointed at its generated candidate (1991), the chosen tile carried no
fortification bit, and the engineer at the capital reported an empty
construction option list. The original `TMapMgr::PlaceCity` reads the
tile's pre-assigned `cityRecordIndex` and rebinds it via
`SetTileSubtype` — retail city placement does update the
city/province association.

**Resolution (patch 0002).** The generation-time AI path
(`place_ai_capital`) already ran the full `SetTileSubtype` bookkeeping
against its generation buffer; the player path now runs the same
bookkeeping against the live province table (reusing the generation
path's functions, so there is one source of truth), plus the retail
opening-harvest ring. Measured after the patch (same fixture): the
placed capital's province `city_tile` == the chosen tile, the old
candidate is retired (flags 0, grain edge), and the opening militia
step finally takes effect for the human capital: fort level
`none` -> `one`, the fortification bit on the placed tile, and the
garrison (two regulars + one artillery) plus the opening militia. The
fort/depot *construction* option stays absent at the capital until
technology raises the fort cap above one — the original's rule, not a
gap (the capital already carries port + depot from the `0x37` state
and a level-1 fort). Depot completion as an engineer work order
remains covered by the tutorial scenario-script regression.

Note on the fort level: the decomp shows `fortLevel` is written only
by the table reset and `BuildFort`'s `++fortLevel`. `BuildFort` is
reached from two paths — the engineer's fort completion and the
opening militia's per-province fortification — never from the
city-placement dialog itself. In the lab's random fixture the human
province starts at level `None` and reaches `One` during the opening
turn once the city tile is consistent (pre-patch the militia step
silently skipped the human capital — its city tile pointed at the old
candidate, which had no base transport — which is exactly what the
probes measured).

## The construction dialog's confusing mapping is the original's own (decomp-verified 2026-11-24)

`TCivMgr::HandleEngineerConstructionAction` (the pinned decomp):
dialog button **fort** (cost `g_awEngineerFortBuildCostByLevel`) sets
`kUnitOrderBuildDepot`; button **rail** (flat 2000) sets
`kUnitOrderBuildFort`; button **port** (3000) sets
`kUnitOrderBuildPort`. The reconstruction's
`queue_engineer_construction` (Fort→BuildDepot, Rail→BuildFort,
Port→BuildPort) and its option presentation (fort option only on a
city tile with fort headroom; rail option 2000 on a depot-free tile
with free neighbours; port on a coastal tile) reproduce this
1:1 — the misleading names are the original game's, not a
reconstruction artefact. Player-facing surfaces in the lab therefore
describe the EFFECT of each choice, not just the button label.

## Ship orders launch at the city phase; merchants are counts, not units (measured 2026-11-25)

The city production pipeline resolves the Armory and Shipyard orders
after the per-turn potential calculation
(`city/production/pipeline.rs::produce_city_units`, the
reconstruction of the retail `TShipOrder::LaunchShip`):

- `set_city_order_quantity(nation, Ship(slot), q)` reserves the
  order's full material cost in the city stockpile immediately
  (`set_ship_quantity`: stockpile -= cost * delta) and commits the
  quantity.
- At the next `end_city_phase` / `produce_city_units` the slot
  launches: the per-type city count
  (`ship_order_count_by_type`) is increased by the quantity, the
  order is cleared, the reserved materials are **not** refunded
  (consumed), and a navy-growth pending is queued. Warship slots
  additionally create navy unit objects (`insert_named_ship`,
  docked at the city's home port zone); merchant slots do not —
  merchants live only in the count table, which is exactly what the
  original's trade-income and commerce-raid code consumes
  (`city_industry.rs`).

Measured on the Normal fixture: a Trader order (quantity 1) placed
at the opening turn launches at the next city phase — the human
fleet goes 2→3 traders, the order reads quantity 0 with the
fabric/lumber still deducted (no refund). This is why a completed
ship is observable as the `roster` endpoint's `ship_fleet` block,
not as a fleet-table unit. The AI's separate ship-building task
(`city_tasks.rs::execute_ship_building_task`) assembles materials
over multiple turns before launching — that path belongs to the
auto-nations and is not exercised for human cities.

## The decade-cinematic / council chain closes unattended (measured 2026-11-25)

At a decade boundary the quarter gate produces
`TurnStop::DecadeCinematic` (a continuation, so a bare `advance`
returns it forever); `close_opening_cinematic` handles both the
opening and the decade cinematics and resumes into
`CouncilOfGovernors`; `close_council_of_governors` clears and
advances. Measured: a random game walked past its first boundary
(1920s) with the fixed close chain and no human decision — the
reconstruction's default-vote close is the retail dialog's close
button.

## P0 audits, 2026-11-25 (playable-roadmap evidence register)

- **Q04 (calendar display) - confirmed and corrected in the gateway.**
  The browser status line displayed `diplomacy_year_term_raw` as the
  year. Upstream documents that field as not the display calendar: the
  frontend computes `year = 1815 + economic_turn / 4` and the season
  from retail string group 10000 indexed by `economic_turn % 4`
  (`game_shell.rs:99-100`, `newspaper.rs:70-72`, pin a46830297). The
  campaign therefore *begins in Winter 1815*; the 1914 the first
  screen showed is the campaign's end year carried in that internal
  term. The gateway observation now emits `year` and `season`
  (retail strings, with a hardcoded fallback if the archive is
  absent); the raw term stays in the JSON as diagnostics only. No
  simulation chronology was touched.
- **Q02 (recruitment legality) - confirmed and enforced in the
  gateway.** The retail university dialog binds exactly seven
  specialist recruitment rows (`UNIVERSITY_ROWS` in
  `imperialism-app/ui/city/dialogs/university.rs`): miner,
  prospector, farmer, forester, engineer, rancher, driller. Each row
  is additionally gated by the per-kind capability table
  (`city_capabilities_by_nation[<major>].university.available`, a
  normal serialized field). The manual (pp.23/28) states the
  developer is not recruited at the university; it is a diplomatic
  reward. The generic core order API accepts every
  `CivilianRecruit(kind)` variant, so the gateway's player surface
  now filters: non-row kinds get 422 `not_university_row`
  (developer, fisherman), capability-locked kinds get 422
  `capability_locked`; the orders table shows the corresponding
  `NotUniversity` / `CapabilityLocked` constraints. Measured on the
  release: farmer (legal) accepted and materialized in the roster
  within three turns; developer/fisherman/driller refused. The
  city-economy test's dynamic selection already exercised the first
  legal row (miner), so its digest is unchanged by this audit.
- **Q03/Q06/Q08 remain open** (industrial construction workflow,
  fort/rail/depot label mapping, newspaper content) - next in the
  roadmap backlog; this round corrected only the two confirmed
  presentation/legality defects.

## Patch 0009 — the navy-order player-path predicates (lab-only, 2026-11-29)

The retail navy phase validates player orders directly in
`TNavyMgr::ProcessNavyOrder` (IMPERIALISM 0x00550310) and the AI mirror
(`ProcessAinNavyOrders`, 0x00550d30): a 0x01 "sail" must be a
hop-distance-reachable zone for the selected force (worst selected ship
speed, `GetSpeed`), a 0x06 "marines" must be a province with an
established war at the force's nation, and a 0x14 "blockade" requires a
hostile port zone. The original has NO standalone boolean for these
predicates (only the `TZone::navy_order_reachable` flag, set for the
selected force during the phase); the gateway's order surface therefore
gets two thin read-only functions added by patch 0009
(`established_war`, `province_navy_order_reachable` — the last one
reproduces `TZone::LightUp`, IMPERIALISM 0x00560ba0, on a local copy
without touching the stored flag) plus an order/target pairing table
(`navy_order_valid_target`) mirroring the 0x00550310 branches. The
`navy_zone_is_valid_target` hop-reach check (0x00550310:24-47) is
pre-existing. All upstream logic verified against the pinned decomp at
`a46830297f984167c4e0bfb9633030b284476e19`.
