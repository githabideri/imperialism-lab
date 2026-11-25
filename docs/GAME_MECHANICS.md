# Game mechanics — what the game actually is (verified against source + retail references)

This document is the lab's game-knowledge base. Primary source: the pinned
upstream decompilation (`a46830297`), which is a faithful port of the 1997
retail executable with per-function source comments naming the original C++
methods. Secondary sources: the Imperialism Game Wiki (Fandom) and the
classic GameFAQs strategy guide. Anything measured on the lab instance is
marked *(measured)*.

## The world model

- The strategic map is a 108×60 grid = 6480 tiles, each with a terrain
  kind, an owner (a nation tag), an optional province, optional
  secondary owner / gate flags. *(measured: all 6480 tiles serialize;
  owner 82 ≈ the water/none sentinel.)*
- **Provinces** are pre-populated regions; the world is not generated from
  scratch in a scenario game. Each nation's territory is covered by
  provinces.
- **Towns** are the game's settlement markers. A great power has one
  *city* (its capital) plus any number of towns; the first town is the
  city's home marker. In the source, a newly *constructed* town
  (`TownState::constructed`) is born with an **empty name string** — names
  come from the naming dialog (player) or from name pools (random games /
  AI). The pre-existing towns of a loaded scenario already carry names.
- **Depots and ports** are transport infrastructure. From the GameFAQs
  strategy guide (triplefox): *"The capital counts as both port and depot.
  A port can be put down on both the ocean and rivers. A port or depot
  connects what's adjacent (i.e. you connect a town when it's on top of or
  adjacent to a port). A port can be blockaded but a depot can't."*
  Building a depot or port on a tile without a town **constructs a new
  town there** (upstream `queue_depot_construction` /
  `queue_port_construction` → `push_new_town`).

## Town naming (the "weird bare thing")

- Only **human** nations go through the naming dialog: the construction
  path sets `needs_naming = auto.is_none()` — i.e. exactly when the owner
  is not AI. AI nations' towns are never asked for a name.
- `needs_naming` is explicitly *view-lifecycle state, not a persisted
  field* (source comment): it exists so the turn driver can stop the game
  and present the dialog.
- The turn driver checks "any human town needs naming?" **before** the
  phase dispatch on every `advance_turn` — so a pending naming shadows
  every other action, whatever the current phase. *(measured: the driver
  parked on town_naming three times in a row at tutorial boot.)*
- The retail dialog shows the town's raw resource yields (computed when
  the dialog opens, upstream `prepare_pending_town_naming`) and a
  **suggested name**. The decompiled dialog picks one of eight entries of
  STR group 0x1C52 ("STR# 7250") via one RNG draw
  (`roll_pending_town_name_suggestion` = `rng % 8 + 1`).
- **The English retail assets do not contain that group** *(measured with
  a probe against `/srv/imperialism/retail`: ids 4104–4115 all
  `StringNotFound`; the 16-bit `group*100` arithmetic is why the ids land
  there)*. So the lab's `use_suggestion` path falls back to the game's own
  random-game name pool (`RandomGameNames.province_names_by_nation`), and
  finally to `New Town <n>` *(measured: first suggestion on the live
  tutorial returned "Faliro")*. The RNG draw for the dialog index still
  happens (one draw, at naming time, matching retail timing) — the
  determinism contract is unchanged.
- **Why the tutorial hits you with this at start:** the tutorial scenario
  scripts pre-build several of *your* towns as part of their setup; each
  comes out of the construction path unnamed, so the driver parks on each
  in turn. This is not worldgen — it is the same "your new town needs a
  name" flow you'd hit mid-game after completing depot/port construction.

## Scenarios vs tutorials (file numbering)

- From the Imperialism Game Wiki (Fandom), Scenario (Imp1): *"Your
  standard game opening screen links (from a book) to a screen containing
  a few scenario options along with tutorials. The scenario and tutorial
  files are in separately-numbered groups … s0, s1, s3 (the three that are
  listed in the Manual), and s9-s15 (tutorials)."*
- Concretely: **s0–s6 are content scenarios** (s0 = "Recovery of France
  1820", s1 = "Naval Competition 1882", …) where you pick your great
  power; **s9–s15 are tutorials** with a fixed nation (the preview
  nation) and scripted setups. The retail assets ship seven single-player
  scenarios in this tree, which are **the tutorials s9–s15** — the
  gateway's `IMPERIALISM_SCENARIO_INDEX=0` therefore boots *tutorial one*
  ("Tutorial One: Civilian Units", fixed nation Prussia), which is the
  correct starting point for a lab.
- **Sea zones in scenario maps (patch 0003):** the scenario map files
  carry prebuilt water-region ids that are not contiguous (the classic
  map used by s0/s1/s3/s13/s14 has 42 distinct tags with a range of 56).
  The retail scenario map load path renumbers the present ids to a
  dense 0..N sequence (first-seen tile order) at load time, and the
  reconstruction's `create_scenario_game` does the same before deriving
  zone links/markers — that is why all 10 existing scenario maps boot
  (`tests/run_scenario_boot.sh`). The raw-id boot path is
  `IMPERIALISM_SCENARIO_ID=<n>` (the content scenarios are not in the
  helper's enumeration).
- Tutorials have **no nation choice** (wiki: *"except in the tutorials,
  where there is no choice"*).

## Town naming — corrected model (final, 2026-11-24)

Depot and port markers are the game's transport/infrastructure
*markers*, not cities: retail `TTown` records sit on **nation-owned,
undeveloped tiles** (a depot extends transport infrastructure inside
your own territory; "unclaimed land" is the wrong phrase — the tile is
owned, just not built up). Three distinct original UI components exist
around town-related decisions, and none of them is a naming prompt for
these markers:

- **Capital placement** (`TPlaceCityDialog`) — choosing where the
  capital goes at game start; information-only, no name editing.
- **Town name dialog** (`TTownNameDialog`) — an edit box pre-filled
  from an 8-name string-list pool (resource 0x1c52, a different
  namespace from the `STR#` group table); its DYNCREATE resource has no
  reconstructed caller.
- **New town view** (`TNewTownView`) — a fuller view with a name edit;
  also DYNCREATE-only, no reconstructed caller.

The depot/port builders (`TMapMgr::BuildRailhead`/`BuildPort`) create
the marker with an **empty name and no UI**, in both the load path and
`TCivMgr::CompletedOrders` (engineer completion); the manual (pp.
94–97) documents a depot completion with no naming step, and the
owner's retail experience agrees. The reconstruction's generalized
"new human marker must be named" rule is therefore removed by lab
patch **0001** (`patches/imperialism-decomp/`): no code path sets the
naming flag on depot/port markers, so no `TownNaming` stop can come
from construction — scenario-initialized or engineer-built. The
pending-naming *driver mechanism* and the gateway's
name/suggestion commands remain in place and harmless (nothing
currently triggers them in normal play; the suggested-name fallback —
random-game name pool, then "New Town <n>" — is a documented
compatibility function, and its single RNG draw only ever occurs on an
explicit suggestion request, never in observations). Capital placement
UI is untouched.


## Random game fixture (reference fixture, 2026-11-24)

The lab boots two fixture classes:

- **Tutorial** (regression fixture): `IMPERIALISM_MODE=scenario` (default)
  with `IMPERIALISM_SCENARIO_INDEX` into `single_player_scenarios()`
  (ids 9..15).
- **Random** (primary reference): `IMPERIALISM_MODE=random` with
  `IMPERIALISM_RANDOM_SEED` (seed text — retail hashes it),
  `IMPERIALISM_RANDOM_CLOCK` (the retail clock value feeding the
  sea-zone-marker CRT; fixed for reproducibility), `IMPERIALISM_NATION`
  (0=France … 6=Sicily), `IMPERIALISM_DIFFICULTY` (normal by default —
  the reference difficulty, which *requires* capital-site selection), and
  `IMPERIALISM_SEED` (runtime seed). Boot goes through the upstream
  `generate_random_setup_preview` (wrapping topology) +
  `create_random_game`, i.e. exactly the retail Accept path; the game
  then starts at the capital-selection stop (phase 2) on Normal+.

A run is identified by the full tuple
`(mode, scenario-index|seed-text, clock, nation, difficulty, runtime
seed)`; checkpoints and paired comparisons must record it.

Checkpoint/restore inherits these rules: the checkpoint document is a
full `GameState` serialization at a PlayerOrders boundary (RNG
included). Version 2 additionally carries the live region-marker
counter as document metadata (the retail save format does not save
`g_nNextRegionMarkerId` and a loaded process would restart it at 1,
re-issuing ids of existing regions; the marker is a region identity
key), so a lab restore reproduces the continuation bit-for-bit.
V1 checkpoints remain restorable with the retail-faithful reset.

## Capital placement (patch 0002, 2026-11-24)

Retail `TMapMgr::PlaceCity` is more than a flag write. Before writing
the `0x37` tile state it calls `SetTileSubtype`, which **re-binds the
province's city tile** to the newly placed city (retiring the previous
marker: flags cleared, edge-0 grain, gate recomputed; the city-marker
bit cleared from the province's remaining tiles; the new tile's gate
subtype written). It then flood-fills and develops the opening
grain/fruit ring (same-region neighbors with a qualifying gate, low
development nibble to 1) and registers the capital's port (a nameless
port town marker — in the reconstruction the FrogCity rebind already
encodes that marker). **The fort level is not touched by placement** —
in the decomp the only writes are the table reset and `BuildFort`'s
`++fortLevel` — so a capital's fort level comes from the generated map
data.

The reconstruction's generation-time AI path (`place_ai_capital`) did
all of this against its generation buffer, but the player
confirmation path only wrote flags and flood-filled: a chosen capital
was left unbound (measured: province still pointing at the generated
candidate after placement), so everything keyed on `ProvinceState.
city_tile` used the wrong tile. Lab patch **0002** makes
`confirm_capital_site` run the same bookkeeping (reusing the
generation path's own translation — single source of truth).

The opening turn then completes the picture: the militia step
(`initial_militia`, the reconstruction of retail `TCountry::
InitialMilitia`) garrisons each owned province and calls the
equivalent of `TMapMgr::BuildFort` on it — advancing the fort level
and setting the fortification bit on the province's city tile.
Pre-0002 that step silently skipped the human capital (its city tile
pointed at the old candidate, which had no base transport);
post-0002 the placed capital ends the opening turn as a complete
retail city: port + depot markers, level-1 fort, garrison (measured:
2 regulars + 1 artillery for Normal), opening militia. The
fort/depot construction option at the capital only appears once
technology raises the fort cap above one — the original's rule.

## The turn machine

- `GameState.turn.phase` is the retail `TSimMgr` phase code:
  CapitalSelection (2) → PreMap (3) → HomePlacement (4) → StrategicMap /
  PlayerOrders (5) → Diplomacy (6) → Trade (7) → CityAndTransport (8) →
  Civilians (9) → Military (10) → … → Newspaper (0x0f) → SeasonAdvance
  (0x10) → … per economic turn.
- Every driver call returns a `TurnStop` — the point where the game wants
  an external decision: PlayerOrders, **TownNaming**, DiplomacyOffer,
  DiplomacyWarJoin, TradeOffer, LandBattle, NavalBattle, DealBook,
  TechnologyAdvance, Newspaper, TurnAlerts, GreatPowerLoss,
  PostCombatReports, DecadeCinematic, CouncilOfGovernors,
  PlayerEliminated, Victory, GameScore, HighScores, SessionEnded.
- **The phase code lags the stop.** `advance_turn` checks pending town
  naming and active continuations *before* the phase dispatch, so while
  parked on a stop the phase can still read the previous value (e.g.
  CapitalSelection while a town awaits a name). Treat `stop_after` from
  commands and `pending_decision`/`continuation_active` from observation
  as the fine-grained truth; the phase is the coarse one. *(measured
  throughout the 3-turn playthrough.)*
- `advance` (the generic "run the driver" command) is safe in **every**
  phase: the driver re-checks continuations first and returns the same
  stop unchanged when a specific answer is required, so it degenerates to
  a no-op while parked. The gateway's phase gate therefore exempts it;
  all *other* actions are gated to their legal phases and a
  wrong-phase call is a clean 409, never an upstream panic.

## Turn machine: the parking behavior (measured 2026-11-24)

The driver parks at the `PlayerOrders` stop, and a bare `advance`
from there is accepted but does NOT progress the turn: the phase
stays `PlayerOrders` and no turn processing runs (measured: six
consecutive advances, no change). The per-turn processing —
`do_civilians` (clears `Redeploy` orders, counts down
construction work, runs AI civilians), the quarter/season gates, the
newspaper — only runs when the turn actually completes. In the lab
that means: `finish_player_orders` starts the cycle, then the
resulting interactive stops (deal book, quarter gate, newspaper,
season advance, ...) must be closed one by one until the driver
returns to `PlayerOrders`; that round trip is one economic turn.
Practical corollaries: a moved civilian carries a `Redeploy`
work order until the next completed turn (construction options are
idle-only, so an engineer that just moved offers none until then);
construction work orders only count down on completed turns.

## City production and the ship fleet (measured 2026-11-25)

City orders (all 47) are set per major nation against the capital
city record. The core's `set_city_order_quantity` is the single
source of truth for limits: it checks the core's own
`city_order_limit` (maximum + binding constraint) and rejects what
the city cannot afford (resources, workforce, treasury, capacity).
Setting a recruit order deducts its recipe from the stockpile and
the workforce; setting a ship order deducts the ship's full material
cost.

Production outcomes resolve on the completed turn: recruit orders
turn into units in the unit tables (observable in the `roster`
endpoint); ship orders launch at the next city phase — the per-type
merchant fleet count on the city grows, the order is consumed with
no refund (see `UPSTREAM_FINDINGS.md`). Warship slots create navy
units; merchant slots do not, which is why the `roster` endpoint
carries a separate `ship_fleet` block (per-type counts by nation).

## The decade-cinematic / council chain (measured 2026-11-25)

At each decade boundary the quarter gate stops at
`DecadeCinematic`, which resumes (via the cinematic close) into the
`CouncilOfGovernors` screen, which on close advances the driver.
All three are continuations: a bare `advance` returns them without
progressing. The gateway's stop dispatch closes them with the fixed
default-vote policy, so autonomous walks (and the agent test
walkers) pass the boundary unattended; a human playing in the
browser sees the two screens and closes them.

## Determinism rules

- A game is identified by (scenario index, human nation, `seed`); the
  seed is a `u32` fed to the core's CRT-RNG shim.
- **RNG draws are observable events.** The town-naming suggestion index,
  name rolls, diplomacy outcomes etc. all consume draws. Anything that
  would change *when* a draw happens (e.g. rolling a suggestion during a
  read-only observation) breaks replay determinism — the gateway only
  draws at the exact point retail would (the naming dialog).
- Checkpoint/restore (M2) must therefore capture the RNG state together
  with the rest of `GameState`.

## What the lab does not model (yet)

- Tactical battles (land/naval stops) are parked, not resolved.
- The deal book is walked through with `advance`; per-deal inspection and
  accept/reject are not exposed yet.
- Production orders, city upgrades, military orders: the core supports
  them; the gateway's action vocabulary (v0) does not yet.

## Sources

- Upstream source (primary): `/srv/imperialism-lab/upstream` @
  `a46830297f984167c4e0bfb9633030b284476e19` — `civilian_work.rs`
  (push_new_town / prepare/roll/name pending town), `turn_flow.rs`
  (phase codes, advance_turn, TurnStop), `city/state.rs` (TownState),
  `create_random_game/` (FrogCity, RandomGameNames), `app/ui/town_naming.rs`
  (the retail dialog).
- Imperialism Game Wiki (Fandom), "Scenario (Imp1)":
  https://imperialism.fandom.com/wiki/Scenario_(Imp1)
- GameFAQs strategy guide (triplefox):
  https://gamefaqs.gamespot.com/pc/197614-imperialism/faqs/80226
- Lab measurements: this repo's `docs/VERIFICATION.md`.'

## Related documents

- `docs/GAMEPLAY_COVERAGE.md` — the six-axis coverage matrix (what the
  engine has, what the lab can see / do / verify per system).
- `docs/UPSTREAM_FINDINGS.md` — the C++ trace, the 0x1C52 audit, the P-1
  patch, and the scenario asset inventory (the GOG tree ships s0, s1, s3
  and s9-s15; the helper enumerates only the tutorials).