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
- Upstream license unresolved: this repo stays private.
