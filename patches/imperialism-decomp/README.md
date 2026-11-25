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
the uncommitted diff must be byte-identical to the combined patches
(materialized in a throwaway worktree). **Reverting** to pristine:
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

## Process

New divergences get the next number, a README section stating the
evidence class, and an `apply.sh`/`verify.sh` run before the next
build. The upstream repo stays pinned; the lab repo stays private.
