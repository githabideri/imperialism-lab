# Upstream patches (imperialism-decomp, pinned)

The lab runs the decompiled Imperialism 1997 core from
`agluszak/imperialism-decomp` at the pin in `PIN.sha`
(`a46830297f984167c4e0bfb9633030b284476e19`). The checkout is a separate
git repository, gitignored by the lab repo (`upstream/`). Any lab
divergence from the pin lives **here, as named patches**, never as
ad-hoc uncommitted state: a fresh clone + `apply.sh` reproduces the
exact build.

## 0001-depot-port-naming-fidelity

One hunk, `rust/crates/imperialism-core/src/civilian_work.rs`,
`push_new_town` — the single constructor for depot/port town markers
(called only by `queue_depot_construction` / `queue_port_construction`,
which serve both the scenario-init path and the
`TCivMgr::CompletedOrders` equivalent `complete_depot_construction` /
`complete_port_construction`).

**What it changes.** The reconstructed code set `town.needs_naming =
auto.is_none()` — i.e. every marker born for a human nation demanded a
player-facing naming stop. That rule does not exist in the original
for these markers:

- The reconstructed `TMapMgr::BuildRailhead` / `BuildPort` create the
  `TTown` with an **explicitly empty name and no user interface of any
  kind** (no dialog, no pose), both in load mode and in normal
  operation.
- In load mode (`g_nSaveFormatVersion == -3`) even news dispatch is
  suppressed, so scenario-initialized markers were never player-visible
  as naming prompts.
- When an engineer *completes* depot/port construction, the original
  `TCivMgr::CompletedOrders` calls those same builders; the completion
  markers (`0x232a` depot, `0x232b` port) are used only for the
  completion sound and, on Introductory difficulty, contextual advice
  (`THelpMgr::CheckUnitAdvice`) — not a naming interface.
- The retail **user manual (pp. 94–97)** documents a depot built over
  turns 1–4 with no naming step at completion (owner's retail
  experience concurs: no naming dialog in normal play).

Evidence class: **strongly supported by the reconstructed C++ and the
original manual** — not yet verified by direct original-executable
observation.

**What it preserves.** The `TTown` records themselves (with their
original empty names), tile flags, `flood_fill_region_marker` region
marking, treasury accounting, `apply_town_transport_links`, port zones,
and every other effect of both queue functions. The conversion case
(depot on an existing port marker, and vice versa) never touched
naming and is unchanged. The pending-naming driver mechanism, the
capital-site placement UI, and the suggestion fallback in the gateway
all remain in place; no code path currently sets the flag on a
depot/port marker. No RNG draw is involved (the flag is set at
construction; the gateway's one suggestion draw only ever fires on an
explicit suggestion request, which nothing triggers anymore in normal
play).

**Application.** From a pristine checkout at the pin:
`./apply.sh [checkout-dir]`. The script applies 0001 then 0002 (they
refuse any HEAD other than the pin and any dirty working tree).
**Verification** of a running checkout: `./verify.sh [checkout-dir]` —
the checkout is replayed into a temporary index (pin tree plus the whole
working tree: staged, unstaged and untracked non-ignored files, minus the
documented build-output excludes) and its git tree-object hash is compared
to the manifest\u2019s `expected_tree`. This is a content-addressed comparison,
independent of git\u2019s abbreviated-hash width and of staged-vs-unstaged
state (an unrelated staged edit can no longer hide behind a plain
`git diff`). `expected_tree` was computed once from a throwaway
materialization of the pin plus the ordered patch set. **Reverting** to pristine:
`git -C <checkout> checkout -- .`. A core release rebuild after
changing a patch takes roughly 30 minutes on the lab's 4-vCPU box.

## 0002-capital-placement-fidelity

`city_site.rs` (two new helpers + the `confirm_capital_site` call
sequence), `territory.rs` (one `pub(crate)` accessor), and three
visibility bumps so the player path can reuse the generation-time
bookkeeping (module declarations in `lib.rs` /
`create_random_game/mod.rs`; `GATE_FLAG_QUALIFIES`,
`place_city_harvest_tiles`, `resolve_region_tile_subtype_code`).

**What it changes.** Retail `TMapMgr::PlaceCity` first calls
`SetTileSubtype(cityRecordIndex, tile)` — which re-binds the province's
city tile to the newly placed city, retires the previous marker tile
(flags cleared, edge-0 grain, gate recomputed), writes the new tile's
gate subtype, clears the city-marker bit from the province's remaining
tiles, and rebuilds tile links — before writing the `0x37` flag state
and flood-filling. The reconstruction's **generation-time AI path**
(`place_ai_capital`) already performed all of this against its
generation buffer; the **player confirmation path never did** — it only
wrote the flags and flood-filled. Measured consequence (Normal random
boot, seed 42, choosing tile 1774 while the province's generated
candidate was 1991): after `confirm_capital_site` the province's
`city_tile` still pointed at 1991, so every system keyed on
`ProvinceState.city_tile` (fort/depot construction, army-order anchors,
navy reachability, city production) kept using the wrong tile — and a
fort completion could never set the capital's fortification bit because
it resolves the fort onto the unbound (wrong) tile. The patch makes the
player path run the same bookkeeping the AI path runs, plus the
retail `PlaceCity` opening-harvest step (same-region grain/fruit ring
decomposed to level 1 — also present in `place_ai_capital`, absent from
the player path).

**What it does not change.** The fort level: the original `PlaceCity`
never advances `fortLevel` (the decomp shows only the table reset and
`BuildFort`'s `++fortLevel` as writes), so the patch leaves it
untouched. The fort level of a placed capital therefore still comes
from the generated map data, exactly as in retail. Scenario loading,
the Introductory/Easy no-selection path (`enter_strategic_map_without_
capital_selection`), the AI generation path, naming behavior (patch
0001), and all economy/turn mechanics are untouched.

Evidence class: **decomp-verified** — the effect set mirrors the
reconstructed `TMapMgr::PlaceCity` / `SetTileSubtype` line for line,
reusing the reconstruction's own already-verified generation-time
translation of the same functions (single source of truth, no new rule
logic). The unbound-capital behavior it fixes was measured on the live
reconstruction (probes: province `city_tile` 1991 after placing 1774,
no fortification bit on the placed tile).

**Verification.** `tests/run_transport.sh` (Normal random game: the
placed capital ends the opening turn as a complete retail city —
port + depot markers, level-1 fort from the opening militia step,
garrison; the port cycle runs to completion on the coast with port-
town and port-zone downstream assertions; a fort/depot construction
order is only expected once the fort cap is raised) and
`tests/run_city_economy.sh` (recruitment/shipbuilding outcomes
through completed turns). Both require identical outcome digests
across two identical boots.

## 0003-scenario-sea-zone-densify

Two small changes: `create_random_game/sea_zones.rs` (one new helper
`densify_sea_zone_owner_tags`) and `create_random_game/mod.rs` (one
call in `create_scenario_game`, before the zone-link derivation).

**What it changes.** The retail scenario map files carry prebuilt
water-region ids that are *not contiguous*: the classic map (used by
scenarios s0, s1, s3, s13, s14) stamps 42 distinct region tags whose
range reaches 56, leaving 14 ids with no tiles. The reconstruction
derived the zone count from the highest present tag and then selected
one seed tile per zone index; for an absent index the scan found no
tile and the sentinel -1 hit `u16::try_from` — the boot panic
(`TryFromIntError(NegOverflow)`, `sea_zones.rs:444`) that made all
five classic-map scenarios unbootable.

Retail's own handling (decomp-verified): `TMapMgr::GenerateMap`'s
scenario branch loads the map file and then calls
`TMapMaker::NumberProvincesAndBuildBorders(1)`; that mode-1 pass walks
the tile grid in tile order and renumbers every present water-region
id to a dense 0..N sequence (bias `kRegionIdBias` = 0x17), rewriting
the tiles in place. This patch ports exactly that pass. A later
decompiled pass (`MergeSmallCityRegionsAndCompactIds`) re-labels the
water regions again in flood-fill discovery order; that order depends
on runtime seed state, so the port keeps the stable first-seen
numbering. The zone tile sets and the zone adjacency graph are
identical under either numbering — only the internal ordinals may
differ from a specific retail run (they are not observable in
gameplay beyond zone-linked bookkeeping).

**What it does not change.** The random-map path (`create_random_game`
stamps contiguous tags itself and is not renumbered), the zone
geometry/adjacency derivation, seed-tile selection, the scenario
scripts, and everything downstream of the zone table. It runs before
the zone-link loop, so links, markers, port-zone allocation and AI
targets all see the dense ids.

Evidence class: **decomp-verified** (the mode-1 renumbering pass is
port line for line from `NumberProvincesAndBuildBorders`; the panic it
removes was measured on the live reconstruction for all five
classic-map scenarios; the first-seen-order deviation of the later
flood-fill pass is documented above).

**Verification.** `tests/run_scenario_boot.sh`: boots every existing
scenario map (s0, s1, s3, s9-s15) through the raw-id boot path and
requires the boot to complete (phase CapitalSelection, listener up)
for all of them; missing map files (s2, s4-s8) must fail with the
file-not-found error, not a panic. The pre-patch baseline panicked on
s0/s1/s3/s13/s14. Random-game boots are unaffected (the densify pass
is scenario-only), which the two-run digest tests
(`run_transport.sh`, `run_city_economy.sh`) re-confirm.

## 0004-region-marker-checkpoint

File: `rust/crates/imperialism-core/src/game.rs` (one hunk). Adds two
public accessors on `GameState`: `region_marker_id()` and
`set_region_marker_id()` for the existing
`MapMgr::next_region_marker_id` field. No logic change: the field,
its `skip_serializing`/default-1 serde behavior, and the
`allocate_region_marker` consumption are all untouched, so retail
save semantics are exactly as before.

Evidence class: **measured divergence + identity-key audit.**
The checkpoint/restore test (v1 format) produced bit-identical
continuations except for `map.tiles[*].region` of regions created
after the restore: the uninterrupted game allocated markers 8/9
(counter had advanced past the generation-time allocations) while the
restored game re-allocated 1/2 (the deserialization default). The
marker is not a cosmetic ordinal: `civilian_work.rs` (town
development region walk, `tile.region == town_region`) and
`ai_civilian.rs` (harvest-tile region lookup) compare markers to
decide region membership, so re-issued ids conflate distinct
regions. The accessors let the lab checkpoint layer carry the live
counter as checkpoint-document metadata (version 2) without changing
what the core writes to retail-format saves. v1 checkpoints remain
restorable with the retail-faithful reset.

Audit of every other `#[serde(skip)]` in the core (2026-11-25):
`GameState.data` (news-story-id catalog) is `GameData::default()` in
both real game constructors, so restore matches the live value (the
populated catalogs exist only in unit tests); `TownState.needs_naming`
is false at every checkpoint boundary by construction (a true flag
means a pending naming stop, which the boundary gate rejects); the
two AI-minister planning fields
(`temporary_furniture_substitute_lumber`,
`previous_item_allocation_by_facility`) reset on retail save loads by
design and are rebuilt by the next automated city pass; the
tactical-battle skip fields live in transient battle-context structs
that are not part of `GameState`.

**Verification.** `tests/run_checkpoint.sh` now asserts the restored
continuation is bit-for-bit identical to the uninterrupted one
(region creation after the restore included): identical digests,
zero state diffs.

## 0005-interior-planning-checkpoint

File: `rust/crates/imperialism-core/src/game.rs` (one hunk). Adds two
public methods on `GameState`: `interior_planning()` (per major nation:
the two planning fields the retail format does not carry) and
`restore_interior_planning(&items)` (writes them back). No logic
change: the fields are the existing `#[serde(skip)]` fields on
`InteriorCivilianState` (`temporary_furniture_substitute_lumber`,
`previous_item_allocation_by_facility`), their consumption by the
automated city pass, and their reset-on-retail-load behavior are all
untouched, so retail save semantics are exactly as before. The lab
checkpoint layer carries the live values as v2 document metadata, the
same way it carries the region-marker counter (patch 0004); v1
documents (no `interior_planning` field) restore with the
retail-faithful reset, as before.

Evidence class: **measured divergence, root-caused.** The
checkpoint/restore test on the pinned core (identical result on the
pre-P2 and P2 gateway builds; deterministic across runs: A==B
`e46553de...`, C `65322ff6...` at internal turn 14) showed the
checkpoint non-invasive, the restore exact at the restore point, but
the continuation diverging: at the first automated city pass after
the restore (turn 12) the restored major re-requested a steel-mill
expansion that the uninterrupted game did not (consuming 1 lumber +
1 stockpile; worker stack order followed), growing to 161 diverging
fields by turn 14 (budget pool, purchase priorities, trade partners,
deal books). The reset field is the constraint the minister applies
from its own previous pass (`orderShortTableBA` in the original);
without it the pass re-plans work already in flight. The 0004 audit
had classified these fields as "rebuilt by the next automated city
pass" and assumed harmless; the rebuild is not idempotent, which is
what this patch corrects. With the fields carried, the suite is
A==B==C with zero field diffs again (verified on this patch).

## 0006-eliminated-major-guards

Files (16 edits, 10 files): `civilian_work.rs`
(`pending_town_naming`, `civilian_nation_is_eligible`),
`city_transport_phase.rs` (`nation_eligible_for_optional_phase`),
`technology.rs` (`nation_slot_eligible_for_event_processing`),
`trade_phase/mod.rs` (`is_human`, `major_is_trade_eligible`,
`initialize_deal_books`), `trade_phase/deals.rs`
(`end_trade_offers`), `news.rs` (`construct_newspaper_pages`),
`trade.rs` (`add_aid_allocation`,
`reset_diplomacy_commitments`),
`diplomacy_phase/offers.rs`
(`reply_to_diplomacy_offers_from`), `territory.rs`
(`do_nation_territories_share_region_class`,
`are_nations_border_linked`), `game_score.rs`
(`generate_game_score`).

**What it changes.** A great power that loses every region is
eliminated by `do_elimination_phase` (`turn_tail.rs`):
`remove_nation_slot` **removes its key from `Nations.majors`**
(the reconstruction of retail's nullable live-slot table). After
that, every index of the removed slot panics — `Nations::major()`
is `self.majors[&nation]`, and a census of the core finds 79
`MajorNationId::all()` iterations, 85 `.major(` calls and 526
`majors[` index sites. The core authors had already guarded the
sites on the elimination path itself; the unguarded remainder
spans the per-turn phase drivers, and a campaign in which any
major falls panics inside a few turns of ordinary play (measured:
a legitimate 1815 campaign panics in `pending_town_naming` on the
first `advance_turn` after a major's elimination;
`generate_game_score` panics for a removed target). This patch
guards, one edit per reachable-and-panicking site:

- the **panic-prone eligibility/identity helpers** gain a
  `major_is_present` precondition (a removed slot is *ineligible*,
  not an error — retail has no notion of asking a dead slot for
  its status): `civilian_nation_is_eligible`,
  `nation_eligible_for_optional_phase`,
  `nation_slot_eligible_for_event_processing`,
  `major_is_trade_eligible`, `is_human`. Each guard makes every
  loop caller of that helper safe in one edit.
- **direct-index loops** get the presence check the core itself
  uses at its own guarded sites (`if !self.nations
  .major_is_present(nation) { continue; }`): `pending_town_naming`
  (checked at the top of *every* `advance_turn`),
  `initialize_deal_books`, `end_trade_offers`,
  `construct_newspaper_pages`.
- **`add_aid_allocation`** returns early for a removed slot (a
  dead nation cannot receive aid; its treasury is gone with the
  slot), which also covers stale aid links left by a minor's
  allocation table after an elimination.
- **`generate_game_score`** returns a zero row (difficulty percent
  still live) for a removed slot — the only value a present-return
  signature can give; no core code path calls it for a removed
  nation (the lab gateway marks the score *unavailable* in that
  case and does not read the row).
- **`reset_diplomacy_commitments`** returns early for a removed
  slot, and **`reply_to_diplomacy_offers_from`** (the fixed
  `MajorNationId::all()` loop of the diplomacy reply phase) skips
  a removed slot and drops its pending proposals. Both were added
  in the patch's second pass after the lab's elimination lane
  (an injected hole in the majors table, ordinary play) panicked
  in `reset_diplomacy_commitments` at `trade.rs:544` on the first
  turn after load — a site the first-pass census missed because it
  indexes inside a helper whose loop caller iterates the fixed
  slot table, not the map. The lane is the oracle for
  the patch's scope: any further reachable-and-panicking site
  on a normal-turn trajectory is found by running it, not by
  re-reading the census. Third pass (the oracle's second hit):
  **`do_nation_territories_share_region_class`** and
  **`are_nations_border_linked`** return false when either
  nation's slot is gone — a removed nation holds no territory,
  so a false comparison is the only value a present-return
  signature can give. The reachable caller is the per-turn
  military-cleanup pressure loop (`military_cleanup.rs`), which
  scores every fixed `MajorNationId::all()` peer of a present
  nation without a presence filter (the other two callers, the
  diplomacy planner and the war-beatable check, already filter
  on the 0006-guarded `event_eligible`).

**What it does not change.** No retail save field, no turn-machine
case, no RNG draw, no arithmetic of the guarded paths for
*present* nations (the guards are conjunctive preconditions that
behave identically for every present slot; for a present
independent major every changed helper returns exactly what it
returned before). Patches 0001-0005 and everything downstream of
the slot table are untouched.

**Known/accepted (not guarded by this patch).** The remaining
pattern sites fall in three classes, documented so a future patch
can pick them up without re-deriving the census:

1. **Already presence-safe in the core:** `turn_tail.rs` 145/172
   (`do_great_power_pressure_phase`, `do_elimination_phase`),
   `turn_flow.rs` 612/620, `diplomacy_phase/mod.rs` 105/266/290/
   352/384/400, `military_phase.rs` 51, `council.rs` 79/244/289
   (the ballot ranks fixed slot tables; eligibility via
   `event_eligible`, which is present-safe), `pending.rs` 95,
   `military_cleanup.rs` (all six loops gate on the
   NationId-based `nation_is_eligible_for_optional_phase`),
   `trade_phase/bids.rs` 363 (`nation_present`),
   `trade_phase/deals.rs` 307 (fixed arrays only),
   `ai_civilian.rs` 736 (fixed standings arrays),
   `navy_orders/*` (NationId-based), `civilian_phase.rs` 291
   (fixed arrays).
2. **Generation / boot / one-shot paths** (all majors exist by
   construction when they run): `create_random_game/*` (incl.
   `seed_town_tiles`, `for_random_start`, the scenario boot
   `apply_scenario_script`, `apply_scenario_technology`,
   `ensure_port_zone_for_tile`), `tables.rs` 142 (constructor),
   `city_site.rs` 691 (Introductory-difficulty opening only).
3. **Test-only:** `keep_all_majors_alive` (`turn_tail.rs`),
   `create_random_game/tests.rs`, `diplomacy_phase/tests.rs`.

**Evidence class.** The elimination-mechanism facts are
decomp-consistent and measured on the live reconstruction
(elimination removes the key; the two panics above are measured,
not inferred). The guards are the same idiom the core already
uses at its own guarded sites; the retail original iterates a
nullable slot table, for which "slot gone" is not an error.

**Verification.** `tests/run_p5_elimination.sh` (labeled
injection-only fixture: an AI great power eliminated, then
ordinary play across the town-naming, trade, civilian, city and
technology paths with no panic and deterministic digests) and the
full 18-suite P3/P4 battery plus the six P5 suites, all green on
the release build (digests in the session handoff and the lane
sidecar).

## Process

"""
New divergences get the next number, a README section stating the
evidence class, and an `apply.sh`/`verify.sh` run before the next
build. The upstream repo stays pinned; the lab repo stays private.
## 0007-shipid-key-deserialize

Files (1 edit, 1 file): `ids.rs`
(`ShipId`).

**What it changes.** `ShipId` is a transparent
`u32` newtype used as the key of the mission ships maps
(`NavyMissionState.ships`, `TaskForceState.ships`). The
mission-data enum is **internally tagged**
(`#[serde(tag = "kind")]`), so serde buffers its variant content
and replays it through the private `Content` deserializer. In that
replay, JSON object keys are delivered to the key visitor as
*strings*; the derived `u32` visitor has no `visit_str` and fails
with `invalid type: string "N", expected u32`. The direct
`serde_json` value/text paths have a numeric-string key fallback,
which is why the same map round-trips fine everywhere else and why
the defect only bites on scenario checkpoints (their pre-seeded
invade missions carry a non-empty ships map; random-game
checkpoints reach a non-empty ships map only late in play, which
none of the pre-existing fixtures did).

The fix is an additive manual `Deserialize` for `ShipId` that
accepts the plain number **and** its decimal string form
(`visit_u32`/`visit_u64`/`visit_str`); the `Serialize` side is
unchanged, so no previously loadable or saved document changes
shape. Precedent for manual Deserialize impls in this file: the
retail-ordinal ids just above.

**Known/accepted.** The other internally-tagged enums
(`TaskForceTarget`, `BattleReportUnitKind`, the units/territory/
ai/news/diplomacy content enums) carry plain values, not maps,
in their content — the P3/P4/P5 suites round-trip them on every
run. The internal-tag + ID-keyed-map pattern is the general shape
to check in any future patch that adds a map to such an enum.

**Proven by.** The 1820 'Recovery of France' (s0) checkpoint, which
carries a pre-seeded invade mission with a 15-ship beachhead map:
load failed with the error above before this patch and loads
after it; the regression lane
(`agents/python/test_p5_saveload.py`) boots the scenario fresh,
checks it mid-campaign, restores on a fresh gateway, and continues
N turns against an unbroken control.
