# Upstream implementation research — Imperialism browser roadmap

Inspected 2026-11-25. Public repository: https://github.com/agluszak/imperialism-decomp . Observed main commit: **a46830297f984167c4e0bfb9633030b284476e19** (commit date 2026-10-07). This is source inspection, not a build/run or verification of private lab commits. The private lab's reported pin/patch series must be checked locally.

## Most important findings

### 1. Capital selection already has an upstream, information-rich decision workflow

The public Rust frontend does much more than send a placement command. `ui/city_site.rs` binds a detailed map and minimap, highlights legal candidates on hover, validates clicks, opens a New City dialog, computes `capital_site_report(&GameState, CapitalSite)`, shows per-resource yields, total food, and sustainable population, and offers confirm/cancel. Only confirmation calls `confirm_capital_site`.

The core report and validator take shared references. The report calls `calculate_city_resources`, which scans the six geometry neighbors plus the center, considers owned land/water, development/capability levels, and river fish. The food support calculation distinguishes food types; it is not simply the sum of all food. Reuse this report as the first implementation anchor. Do not create a second frontend rule for food support or substitute an arbitrary radius in screen pixels.

Source:
- [Core capital selection and report](https://github.com/agluszak/imperialism-decomp/blob/a46830297f984167c4e0bfb9633030b284476e19/rust/crates/imperialism-core/src/city_site.rs)
- [Frontend capital decision workflow](https://github.com/agluszak/imperialism-decomp/blob/a46830297f984167c4e0bfb9633030b284476e19/rust/crates/imperialism-app/src/ui/city_site.rs)
- [City resource calculation](https://github.com/agluszak/imperialism-decomp/blob/a46830297f984167c4e0bfb9633030b284476e19/rust/crates/imperialism-core/src/create_random_game/city_placement.rs)

Limit: the unpatched core `place_city` remains incomplete relative to the lab's reported patch 0002. Reports must be checked against the actual patched placement outcome and documented as local-site estimates, not guarantees against future starvation, transport bottlenecks, or growth.

### 2. The reported Developer recruitment test is a likely player-legality defect

The frontend University has an explicit seven-row table: Miner, Prospector, Farmer, Forester, Engineer, Rancher, Driller. Developer is absent. The frontend additionally applies each type's `university.available[kind]` technology gate. The generic core `city_order_limit` and `set_city_order_quantity` accept `CivilianRecruit(kind)` for any enum kind and apply resource/workforce/treasury mechanics without this University row filter.

Combined with the manual's rule that Developers are not recruited at university, the reported successful `civilian_recruit:developer` must not count as proof of a faithful player recruitment loop. It is evidence that an internal primitive can be invoked. The gateway should expose the legal player action set and reject disallowed kinds even when the arithmetic limit is positive. Re-prove recruitment with an allowed, currently unlocked specialist. Review all enum-derived rows for the same pattern, including hidden advanced hulls/other UI gates.

Source:
- [University rows and capability gates](https://github.com/agluszak/imperialism-decomp/blob/a46830297f984167c4e0bfb9633030b284476e19/rust/crates/imperialism-app/src/ui/city/dialogs/university.rs)
- [Generic order API](https://github.com/agluszak/imperialism-decomp/blob/a46830297f984167c4e0bfb9633030b284476e19/rust/crates/imperialism-core/src/city/production/api.rs)
- [Recruitment arithmetic](https://github.com/agluszak/imperialism-decomp/blob/a46830297f984167c4e0bfb9633030b284476e19/rust/crates/imperialism-core/src/city/production/order_recruitment.rs)

This is an evidence-backed discrepancy between the local report and original player rules. We have not inspected the private implementation or assumed intent.

### 3. Screenshot year 1914 at turn 1 likely reflects a mislabeled internal field

`TurnState.diplomacy_year_term_raw` is documented explicitly as **not** the display calendar, and random/scenario constructors initialize it to 1914. The frontend's status bar instead renders season from `economic_turn % 4` and year from `1815 + economic_turn / 4`. Reconstructed C++ toolbar uses the same calendar. The screenshot is consistent with a gateway mapping mistake, but the private serializer/UI must be inspected before declaring the cause. Do not mutate game state or change start year to “fix” a display issue.

Source:
- [Turn state field contract](https://github.com/agluszak/imperialism-decomp/blob/a46830297f984167c4e0bfb9633030b284476e19/rust/crates/imperialism-core/src/turn_flow.rs)
- [Frontend status/calendar projection](https://github.com/agluszak/imperialism-decomp/blob/a46830297f984167c4e0bfb9633030b284476e19/rust/crates/imperialism-app/src/ui/game_shell.rs)
- [Random/scenario construction](https://github.com/agluszak/imperialism-decomp/blob/a46830297f984167c4e0bfb9633030b284476e19/rust/crates/imperialism-core/src/create_random_game/mod.rs)

### 4. Training/food outcome visibility has available typed core accessors

`CityState.population` is public. `PopulationState` exposes `count()`, `strength()`, `baseline_labor()`, `production_labor()`, `pending_labor_delta()`, and predicted needs. The frontend training/armory screen reads these directly. Thus “it sits in the retail blob” is not an upstream limitation at this pin. The lab may lack the observation endpoint.

`CityState::forecast_population_food(&self, nation_need_targets)` explicitly models the retail forecast without mutating inputs and returns substitution/starvation counts. Unit test source includes a non-mutation check. Expose this with clearly stated inputs and forecast horizon; it is not a universal simulation of all future trade/events.

Source:
- [Population observations and forecast](https://github.com/agluszak/imperialism-decomp/blob/a46830297f984167c4e0bfb9633030b284476e19/rust/crates/imperialism-core/src/population.rs)
- [Training/armory presentation](https://github.com/agluszak/imperialism-decomp/blob/a46830297f984167c4e0bfb9633030b284476e19/rust/crates/imperialism-app/src/ui/city/dialogs/training_armory.rs)
- [City state](https://github.com/agluszak/imperialism-decomp/blob/a46830297f984167c4e0bfb9633030b284476e19/rust/crates/imperialism-core/src/city/state.rs)

## Map implementation inventory

| Need | Upstream reference | Practical reuse |
|---|---|---|
| Correct neighbors, horizontal wrap and vertical boundary | `imperialism-core/src/map_geometry.rs` | 108×60 odd-row topology; six directions. Use core geometry as truth for hover footprint, rail direction, movement preview, and hit-testing. |
| Large, navigable local detail | `app/ui/strategic_map/map_projection.rs` | Detailed map renders 64px square tile sprites with a half-tile stagger on odd rows. The six-neighbor topology matters; literal regular-hex polygons are not required. Own projection and inverse hit-test must agree. |
| Separate detail and world overview | `map_interaction.rs`, `minimap.rs` | View origin, center-on, zoom toggle, bounded/wrapped overview, minimap viewport marker/drag/click. |
| Terrain/rivers/coasts | `terrain.rs` | Sprite transitions use actual tile terrain/rendering fields; river and coast relations are meaningful to capital/port choices. |
| Nation/province/sea boundaries | `borders.rs` | Ownership is a border layer, not an opaque fill that removes terrain information. |
| Resources and infrastructure | `overlays.rs` | Development and discovery affect displayed resources; distinct capital/city/depot/port/fort/rail markers and transport-connected variants. |
| Selected units and action modes | `map_click.rs`, `civilian_toolbar.rs`, `army_toolbar.rs`, `navy_toolbar.rs` | Reuse legality/presentation contracts; do not make all tile clicks generic movement. |
| Capital footprint/hover | `strategic_map/mod.rs` + `ui/city_site.rs` | Draw candidate and neighbor outline, then preview before commit. |

Map source links:
- https://github.com/agluszak/imperialism-decomp/blob/a46830297f984167c4e0bfb9633030b284476e19/rust/crates/imperialism-core/src/map_geometry.rs
- https://github.com/agluszak/imperialism-decomp/blob/a46830297f984167c4e0bfb9633030b284476e19/rust/crates/imperialism-app/src/ui/strategic_map/map_projection.rs
- https://github.com/agluszak/imperialism-decomp/blob/a46830297f984167c4e0bfb9633030b284476e19/rust/crates/imperialism-app/src/ui/strategic_map/map_interaction.rs
- https://github.com/agluszak/imperialism-decomp/blob/a46830297f984167c4e0bfb9633030b284476e19/rust/crates/imperialism-app/src/ui/strategic_map/minimap.rs
- https://github.com/agluszak/imperialism-decomp/blob/a46830297f984167c4e0bfb9633030b284476e19/rust/crates/imperialism-app/src/ui/strategic_map/terrain.rs
- https://github.com/agluszak/imperialism-decomp/blob/a46830297f984167c4e0bfb9633030b284476e19/rust/crates/imperialism-app/src/ui/strategic_map/borders.rs
- https://github.com/agluszak/imperialism-decomp/blob/a46830297f984167c4e0bfb9633030b284476e19/rust/crates/imperialism-app/src/ui/strategic_map/overlays.rs

### Visibility is a game rule

The overlay code checks per-major `resource_visible_to_majors` for undeveloped prospectable resources (coal, iron, oil, gems, gold). Developed extractive resources are rendered differently. Sending raw tile resource arrays to every player would reveal information absent from the original UI. A player observation projection should apply those rules for both browser and agent; put any omniscient debugging endpoint outside the normal play contract.

### State purity has to be deliberate

The upstream capital validator/report take shared references and are natural read-only endpoint sources. Some native UI entry handlers are not pure: `bind_transport_screen` invokes `rebuild_nation_resource_yields` before drawing. Do not blindly move that call into a GET endpoint. Determine which refresh belongs at a domain transition, or compute a derived snapshot without committing changes. Repeated GET/hover/zoom/inspection should not consume RNG, advance phase, recalculate gameplay state differently, or mutate checkpoints.

## Player workflow integration

The upstream frontend already has explicit screens for Trade, OfferSheet, DealBook, Diplomacy, Transport, TechnologyStore, LandBattle, NavalBattle, Newspaper, BattleReport, CouncilOfGovernors and score/endgame. `ui/session.rs::apply_turn_stop` maps engine stops to these player presentations.

The browser need not mimic every 1997 window pixel-for-pixel. It must preserve the decision: present offer terms before accept/reject; show news content before closing; show a work order, duration/cost/progress and eventual result; make End Turn route through `finish_player_orders`; pause at actual choices; use plain player text, with raw phase ids only in optional diagnostics.

Reference:
- [Turn stop → screen dispatch](https://github.com/agluszak/imperialism-decomp/blob/a46830297f984167c4e0bfb9633030b284476e19/rust/crates/imperialism-app/src/ui/session.rs)
- [Core continuation and turn operations](https://github.com/agluszak/imperialism-decomp/blob/a46830297f984167c4e0bfb9633030b284476e19/rust/crates/imperialism-core/src/turn_flow.rs)
- [Transport screen bindings](https://github.com/agluszak/imperialism-decomp/blob/a46830297f984167c4e0bfb9633030b284476e19/rust/crates/imperialism-app/src/ui/transport.rs)
- [Architecture boundaries](https://github.com/agluszak/imperialism-decomp/blob/a46830297f984167c4e0bfb9633030b284476e19/rust/docs/ui-architecture.md)

Core owns typed deterministic operations, with no universal command bus. Browser/API adapters should call these; the frontend should own camera/selection/layout, not a duplicate simulation model. Affordability is only one layer of player legality: UI/capability/phase gates must also be preserved.

## Assets and reusable non-code resources

The repository README separates C++ reconstruction, independent Rust implementation, and retail fixtures. The Rust README says normal launch requires an explicit English GOG installation; asset loaders read original resources directly. Inspected loader expects:
- `Imperialism.exe`
- `Data/pictenu.gob`, `Data/pictpaid.gob`, `Data/pictwv0.gob`, `Data/pictuniv.gob`
- `Data/STR#ENU.GOB`
- newspaper `news.tab` / `news.tex` through their loader
- scenario `Scenario/sN.scn`, `sN.map`, `sN.inf` where present
- optional audio `Data/wave.gob`, music and movie files.

The loader supplies pictures, palettes, localized names/strings, help text, scenarios, and newspaper catalogs. These are gameplay information, not only decoration: labels and news ids matter. Prefer a manifest and local extraction/build route against the user's installed assets. Do not assume public source includes all retail art or an asset redistribution grant. A root LICENSE request returned404, and the full inspected tree had third-party licenses but no general top-level license file; this is an inventory observation, not a legal conclusion. Verify project and asset terms before any public redistribution. For the private research handoff, link code and asset-loader paths; do not bundle retail binaries/art absent an explicit need.

The repository also has `decomp/docs/reference/` with manual text, recovered string tables and UI resources, and generated Bevy UI scenes. Treat these as source evidence/navigation aids; the user-supplied manual and actual executable remain distinct authorities.

Reference:
- [Root README](https://github.com/agluszak/imperialism-decomp/blob/a46830297f984167c4e0bfb9633030b284476e19/README.md)
- [Rust README / launch / evidence classes](https://github.com/agluszak/imperialism-decomp/blob/a46830297f984167c4e0bfb9633030b284476e19/rust/README.md)
- [Asset loader](https://github.com/agluszak/imperialism-decomp/blob/a46830297f984167c4e0bfb9633030b284476e19/rust/crates/imperialism-formats/src/retail_assets.rs)

## Meaningful automated proof before inviting the human

These are proposed acceptance gates, not claims of tests executed here:

1. Two legal capital candidates have readable resource reports; selecting/canceling/hovering changes no authoritative state or RNG; confirmation at the chosen tile yields matching identity/placement and visible report outcome.
2. Core neighbor ↔ displayed selected tile ↔ inverse hit-testing agrees at alternating rows, wrap seams and map boundaries.
3. Hidden prospectable resource does not leak through JSON/tooltips/agent observation; discovery produces consistent UI and API changes.
4. Legal specialist appears after real completed turns; Developer/unavailable specialist rejects and leaves state unchanged.
5. Known training order changes the relevant population bands; UI totals agree with state before and after.
6. Food forecast inputs are explicit; before/after food stocks, workforce substitution/starvation and production constraints can be explained from actual transitions.
7. End Turn walks all needed internal transitions and stops for player decisions with enough context; no unexplained raw `advance` requirement.
8. Replay with the same full initial runtime state and command sequence matches including post-restore identities; observation polling makes no difference.

The repository's Rust README explicitly distinguishes `retail_fixture_oracle` (agreement with reconstructed C++ from a retail-derived fixture) from `retail_differential` (checked against original executable). Preserve that separation in every milestone report. Test source existing is not proof it passes in the lab; nor is a successful generic primitive proof that the action is a legal player choice.

