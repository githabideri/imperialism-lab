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
- No checkpoint/restore yet (M2): restart = fresh scenario.
- Upstream license unresolved: this repo stays private.'

## 2026-11-24 evening: TownNaming investigation (ChatGPT amendment, evidence per hierarchy)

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
functions are UI-free and the load phase is silent. **Classification:
fidelity bug in the generalized rule, confirmed for initialization; for
ordinary in-game construction the retail behavior is UNVERIFIED** (no
reconstructed caller of the naming dialog was found, but DYNCREATE
resources can be opened through paths Ghidra left indirect).

## Local patch P-1 (explicit divergence from the pin)

The pinned checkout at `/srv/imperialism-lab/upstream` carries exactly one
local patch, applied 2026-11-24 (this lab only; it is NOT upstream code
and is NOT committed to the lab repo — the checkout is gitignored):

- File: `rust/crates/imperialism-core/src/scenario.rs`, inside
  `apply_scenario_script`, both `BuildDepot` and `BuildPort` arms: after
  the construction call,
  ```rust
  if let Some(town) = self.nations.major_mut(nation).towns.get_mut(&*tile) {
      town.needs_naming = false;
  }
  ```
- Effect: scenario-initialization markers keep their (empty) name and
  never create a player-facing `TownNaming` stop — matching the original
  silent load. In-game construction behavior is unchanged (the stop
  remains, flagged unverified above).
- Revert: `git -C /srv/imperialism-lab/upstream checkout --
  rust/crates/imperialism-core/src/scenario.rs` (the checkout keeps its
  own .git; the patch shows in `git diff` there).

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
units); s1/s3 boot tests are part of the random-game fixture work.