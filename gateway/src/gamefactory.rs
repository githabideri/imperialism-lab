//! Game creation shared by boot and the in-session `new_game` command.
//!
//! One code path builds every game this gateway can run, from an explicit
//! setup: the retail random start (seed text + clock + nation +
//! difficulty, exactly as `main.rs`'s boot branch did), or a named
//! scenario (`.inf` metadata decoded from the retail assets, nation and
//! difficulty taken from it). A boot-time restore of a saved checkpoint
//! stays in `main.rs` (it is a boot-only path).

use std::path::PathBuf;

use imperialism_core::{
    Difficulty, GameData, GameState, MajorNationId, MapTopology, RetailCrtRng,
    ScenarioMapId, create_random_game, create_scenario_game,
    generate_random_setup_preview,
};
use imperialism_formats::RetailAssets;

pub struct CreatedGame {
    pub state: GameState,
    pub human: MajorNationId,
    pub seed: u32,
}

/// The seven player-selectable major nations (retail order 0..6).
pub const NATION_NAMES: [&str; 7] = [
    "France", "Britain", "Prussia", "Russia", "Austria", "Ottoman Empire", "Sicily",
];

pub fn difficulty_name(d: Difficulty) -> &'static str {
    match d {
        Difficulty::Introductory => "introductory",
        Difficulty::Easy => "easy",
        Difficulty::Normal => "normal",
        Difficulty::Hard => "hard",
        Difficulty::NighOnImpossible => "nigh_on_impossible",
    }
}

#[derive(Debug, Clone)]
pub enum GameSetup {
    /// Boot-time restore of a saved checkpoint file (env path; boot-only —
    /// in-session loading goes through `GameSession::load_checkpoint`).
    Checkpoint { path: String },
    Random {
        seed_text: String,
        clock: u32,
        nation: u8,
        difficulty: Difficulty,
    },
    /// `nation: None` = the scenario's own preview nation.
    Scenario { id: u8, nation: Option<u8> },
}

impl GameSetup {
    /// Parse the browser's setup form. Returns player-readable errors.
    pub fn from_json(v: &serde_json::Value) -> Result<Self, String> {
        let mode = v["mode"].as_str().unwrap_or("");
        match mode {
            "random" => {
                // R10: checked narrowing at the boundary. The old code
                // cast FIRST (`as u8`) and only then range-checked, so
                // an oversized value wrapped silently (258 became 2 and
                // started a game as a different nation than requested).
                let nation = match v["nation"].as_u64() {
                    None => 2,
                    Some(n) => {
                        let n8 = u8::try_from(n).map_err(|_| "nation must fit u8")?;
                        if n8 > 6 {
                            return Err(
                                "nation must be 0..=6 (the seven player nations)".to_owned(),
                            );
                        }
                        n8
                    }
                };
                let difficulty = match v["difficulty"].as_str().unwrap_or("normal") {
                    "introductory" => Difficulty::Introductory,
                    "easy" => Difficulty::Easy,
                    "normal" => Difficulty::Normal,
                    "hard" => Difficulty::Hard,
                    "nigh_on_impossible" => Difficulty::NighOnImpossible,
                    other => {
                        return Err(format!(
                            "unknown difficulty `{other}` (introductory, easy, normal, hard, nigh_on_impossible)"
                        ))
                    }
                };
                // R10: checked narrowing (the old `as u32` wrapped
                // silently for values above u32::MAX).
                let clock = match v["random_clock"].as_u64() {
                    Some(c) => u32::try_from(c).map_err(|_| "random_clock must fit u32")?,
                    None => 0,
                };
                Ok(Self::Random {
                    seed_text: v["seed_text"].as_str().unwrap_or("42").to_owned(),
                    clock,
                    nation,
                    difficulty,
                })
            }
            "scenario" => {
                let id = v["scenario_id"].as_u64().ok_or("scenario_id is required".to_owned())?;
                if id > 15 {
                    return Err("scenario_id must be 0..=15".into());
                }
                // R10: checked narrowing (the old `n as u8` wrapped
                // silently).
                let nation = match v["nation"].as_u64() {
                    None => None,
                    Some(n) => {
                        let n8 = u8::try_from(n).map_err(|_| "nation must fit u8")?;
                        if n8 > 6 {
                            return Err("nation must be 0..=6 (the seven player nations)".into());
                        }
                        Some(n8)
                    }
                };
                // `id` is range-checked above to 0..=15.
                let id8 = u8::try_from(id).map_err(|_| "scenario_id must fit u8")?;
                Ok(Self::Scenario {
                    id: id8,
                    nation,
                })
            }
            _ => Err(format!("unknown mode `{mode}` (random, scenario)")),
        }
    }
}

/// Post-battery fix: every new-game request is validated BEFORE the
/// pre-replace auto-snapshot gate. These are the cheap checks that do
/// not need the map generator: an invalid request (bad nation, missing
/// scenario, non-selectable scenario nation) is a 422 and must never
/// reach the gate — the gate's 409 is reserved for valid requests in
/// an unsavable phase.
pub fn validate_new_game(assets: &RetailAssets, setup: &GameSetup) -> Result<(), String> {
    match setup {
        GameSetup::Checkpoint { .. } => Err(
            "checkpoint restore is the boot path; use the checkpoint load command in-session".into(),
        ),
        GameSetup::Random {
            seed_text: _,
            clock: _,
            nation,
            difficulty: _,
        } => {
            MajorNationId::try_new(*nation)
                .map(|_| ())
                .ok_or_else(|| format!("nation {nation} out of range (0..6)"))
        }
        GameSetup::Scenario { id, nation } => {
            let smid = ScenarioMapId::new(*id as u16);
            assets
                .scenario_map(smid)
                .map_err(|e| format!("missing scenario s{id}: {e:?}"))?;
            assets
                .scenario_script(smid)
                .map_err(|e| format!("missing scenario s{id}: {e:?}"))?;
            let info = read_scenario_info(assets, *id)?;
            if let Some(n) = nation {
                let h = MajorNationId::try_new(*n)
                    .ok_or_else(|| format!("nation {n} out of range (0..6)"))?;
                if info.difficulty_by_nation[h].is_none() {
                    return Err(format!(
                        "nation {n} is not selectable in scenario s{id} (the scenario's own metadata does not list it)"
                    ));
                }
            }
            Ok(())
        }
    }
}

pub fn create_game(
    assets: &RetailAssets,
    runtime_seed: u32,
    setup: &GameSetup,
) -> Result<CreatedGame, String> {
    match setup {
        GameSetup::Checkpoint { .. } => Err(
            "checkpoint restore is the boot path; use the checkpoint load command in-session".into(),
        ),
        GameSetup::Random {
            seed_text,
            clock,
            nation,
            difficulty,
        } => {
            let human = MajorNationId::try_new(*nation)
                .ok_or_else(|| format!("nation {nation} out of range (0..6)"))?;
            let mut sea_crt = RetailCrtRng::from_state(*clock);
            // The retail setup screen draws one clock value for the sea-zone
            // marker CRT before the map generation; the lab does the same so
            // runs are fully reproducible from (seed text, clock, nation,
            // difficulty, runtime seed).
            let _ = sea_crt.next_rand();
            let preview = generate_random_setup_preview(
                seed_text.as_bytes(),
                MapTopology::Wrapping,
                sea_crt,
            )
            .map_err(|e| format!("random setup preview: {e:?}"))?;
            let names = assets
                .random_game_names()
                .map_err(|e| format!("random game names: {e:?}"))?;
            let mut state = create_random_game(
                &preview,
                human,
                *difficulty,
                NATION_NAMES[human.get() as usize],
                false,
                runtime_seed,
                &names,
            );
            // The app re-injects the retail story-id catalog on every game
            // creation (ui/random_setup.rs); without it the news manager
            // has no templates and no newspaper story can ever be placed.
            state.set_game_data(GameData::from_news_story_ids(
                assets.news_table().story_ids().to_vec(),
            ));
            Ok(CreatedGame {
                state,
                human,
                seed: runtime_seed,
            })
        }
        GameSetup::Scenario { id, nation } => {
            let smid = ScenarioMapId::new(*id as u16);
            let map = assets
                .scenario_map(smid)
                .map_err(|e| format!("scenario map s{id}: {e:?}"))?;
            let instructions = assets
                .scenario_script(smid)
                .map_err(|e| format!("scenario script s{id}: {e:?}"))?;
            // The retail scenario chooser metadata (the .inf file): title,
            // per-nation difficulty and the preview nation.
            let info = read_scenario_info(assets, *id)?;
            let human = match nation {
                Some(n) => {
                    let h = MajorNationId::try_new(*n)
                        .ok_or_else(|| format!("nation {n} out of range (0..6)"))?;
                    if info.difficulty_by_nation[h].is_none() {
                        return Err(format!(
                            "nation {} is not selectable in scenario s{id} (the scenario's own metadata does not list it)",
                            NATION_NAMES[h.get() as usize]
                        ));
                    }
                    h
                }
                None => info.preview_nation,
            };
            let difficulty = info
                .difficulty_by_nation[human]
                .unwrap_or(Difficulty::Normal);
            let mut state =
                create_scenario_game(map, smid, &instructions, human, difficulty, runtime_seed);
            // Same catalog re-injection as the random path (ui/scenario_setup.rs).
            state.set_game_data(GameData::from_news_story_ids(
                assets.news_table().story_ids().to_vec(),
            ));
            Ok(CreatedGame {
                state,
                human,
                seed: runtime_seed,
            })
        }
    }
}

fn read_scenario_info(
    assets: &RetailAssets,
    id: u8,
) -> Result<imperialism_formats::ScenarioInfo, String> {
    let path = assets.root().join(format!("Scenario/s{id}.inf"));
    let bytes = std::fs::read(&path)
        .map_err(|e| format!("scenario metadata {path:?}: {e}"))?;
    imperialism_formats::decode_scenario_info(ScenarioMapId::new(id as u16), &bytes)
        .map_err(|e| format!("scenario metadata {path:?}: {e}"))
}

/// The setup options for the browser's new-game form: every scenario the
/// retail tree actually carries (the `.inf` files that decode), with the
/// nations each one lets you play, plus the random-mode vocabulary.
pub fn setup_options(assets: &RetailAssets) -> serde_json::Value {
    let mut scenarios = Vec::new();
    for id in 0u8..16 {
        let path: PathBuf = assets.root().join(format!("Scenario/s{id}.inf"));
        if !path.exists() {
            continue;
        }
        let Ok(info) = read_scenario_info(assets, id) else {
            continue;
        };
        let nations: Vec<serde_json::Value> = (0u8..7)
            .filter_map(|n| {
                let major = MajorNationId::try_new(n)?;
                let Some(diff) = info.difficulty_by_nation[major] else {
                    return None;
                };
                Some(serde_json::json!({
                    "id": n,
                    "name": NATION_NAMES[n as usize],
                    "difficulty": difficulty_name(diff),
                }))
            })
            .collect();
        if nations.is_empty() {
            // The scenario decodes but lists no player nation: it can only
            // run with its preview nation (the current boot behavior).
            let preview = info.preview_nation;
            scenarios.push(serde_json::json!({
                "id": id,
                "title": info.title,
                "description": info.description,
                "preview_nation": preview.get(),
                "nations": [serde_json::json!({
                    "id": preview.get(),
                    "name": NATION_NAMES[preview.get() as usize],
                    "difficulty": "fixed",
                })],
            }));
        } else {
            scenarios.push(serde_json::json!({
                "id": id,
                "title": info.title,
                "description": info.description,
                "preview_nation": info.preview_nation.get(),
                "nations": nations,
            }));
        }
    }
    serde_json::json!({
        "random": {
            "seed_text": "any text (the retail random world generator's seed)",
            "random_clock": "integer (the sea-zone marker clock; 0 = default)",
            "nations": (0u8..7).map(|n| serde_json::json!({
                "id": n,
                "name": NATION_NAMES[n as usize],
            })).collect::<Vec<_>>(),
            "difficulties": [
                "introductory", "easy", "normal", "hard", "nigh_on_impossible"
            ],
        },
        "scenarios": scenarios,
    })
}
