//! Game session: the single authoritative core state, serialized mutation
//! (revision + replay cache), phase gating, and a bounded event log.

use std::collections::{HashMap, VecDeque};
use std::sync::{Arc, Mutex};

use axum::http::StatusCode;
use imperialism_formats::RetailAssets;
use imperialism_core::{
    MajorNationId, PhaseCode, TurnStop,
    capital_site_report, confirm_capital_site, enter_strategic_map_without_capital_selection,
    validate_capital_site_selection, GameState, TileId,
};
use serde_json::{Value, json};

use crate::commands::{ActionKind, CommandRequest};
use crate::observation::{self, phase_of};

const EVENT_CAP: usize = 1024;
const REPLAY_CAP: usize = 4096;

#[derive(Clone)]
pub struct GameSession {
    human_nation: MajorNationId,
    seed: u32,
    token: Arc<Mutex<String>>,
    /// Retail string tables (name pools, headlines). Shared, read-only.
    assets: Arc<RetailAssets>,
    core: Arc<Mutex<Core>>,
}

struct Core {
    state: GameState,
    revision: u64,
    events: VecDeque<Value>,
    seq: u64,
    replay_order: Vec<String>,
    replay: HashMap<String, (u64, Value)>, // request_id -> (fingerprint, response body)
}

impl GameSession {
    pub fn booted(
        state: GameState,
        human_nation: MajorNationId,
        seed: u32,
        assets: Arc<RetailAssets>,
    ) -> Self {
        Self {
            human_nation,
            seed,
            token: Arc::new(Mutex::new(String::new())),
            assets,
            core: Arc::new(Mutex::new(Core {
                state,
                revision: 0,
                events: VecDeque::new(),
                seq: 0,
                replay_order: Vec::new(),
                replay: HashMap::new(),
            })),
        }
    }

    pub fn set_token(&mut self, token: String) {
        *self.token.lock().unwrap() = token;
    }

    pub fn token(&self) -> String {
        self.token.lock().unwrap().clone()
    }

    pub fn human_nation(&self) -> MajorNationId {
        self.human_nation
    }

    pub fn seed(&self) -> u32 {
        self.seed
    }

    pub fn revision(&self) -> u64 {
        self.core.lock().unwrap().revision
    }

    /// Single-lock read: the whole observation document built in one pass so
    /// the JSON can never show a half-applied state.
    pub fn observation(&self) -> Value {
        let c = self.core.lock().unwrap();
        observation::build_observation(&c.state, c.revision)
    }

    /// Single-lock read of the serialized `turn` table (health route).
    pub fn turn_json(&self) -> Value {
        let c = self.core.lock().unwrap();
        observation::turn_json(&c.state)
    }

    /// Single-lock read of the compact map projection.
    pub fn map_view(&self) -> Value {
        let c = self.core.lock().unwrap();
        let snapshot = serde_json::to_value(&c.state).expect("GameState serializes");
        crate::mapview::build_map_view(&snapshot)
    }

    pub fn events_json(&self) -> Value {
        let c = self.core.lock().unwrap();
        json!({
            "revision": c.revision,
            "events": c.events.iter().cloned().collect::<Vec<_>>(),
        })
    }

    /// Apply one command. The core mutation runs on a blocking thread with the
    /// session lock held for the whole mutation, so commands are fully
    /// serialized and no observation can interleave mid-mutation.
    pub async fn apply(&self, req: CommandRequest) -> (StatusCode, Value) {
        let req_id = req.request_id.clone();
        let human = self.human_nation;
        let core = self.core.clone();
        let assets = self.assets.clone();
        let out = tokio::task::spawn_blocking(move || {
            let mut c = core.lock().unwrap();
            let result = apply_locked(&mut c, human, &req, &assets);
            (c.revision, result)
        })
        .await;
        match out {
            Ok((revision, Ok(body))) => (
                StatusCode::OK,
                json!({
                    "status": "accepted",
                    "revision": revision,
                    "previous_revision": revision - 1,
                    "request_id": req_id,
                    "body": body,
                }),
            ),
            Ok((_, Err((status, body)))) => (status, body),
            Err(_) => (
                StatusCode::INTERNAL_SERVER_ERROR,
                json!({"error": "internal", "detail": "worker thread failed"}),
            ),
        }
    }
}

fn apply_locked(
    c: &mut Core,
    human: MajorNationId,
    req: &CommandRequest,
    assets: &RetailAssets,
) -> Result<Value, (StatusCode, Value)> {
    let action = ActionKind::try_from(req).map_err(|e| {
        (
            StatusCode::UNPROCESSABLE_ENTITY,
            json!({"error": "invalid_command", "detail": e}),
        )
    })?;

    // Idempotency: same id + same payload is replayed; same id with a
    // different payload is a conflict. (Evicted ids may be reused.)
    let fp = fingerprint(req);
    if !req.request_id.is_empty() {
        if let Some(&(prev_fp, _)) = c.replay.get(req.request_id.as_str()) {
            if prev_fp == fp {
                let id = req.request_id.clone();
                let (prev_rev, body) = c.replay.get(&id).unwrap().clone();
                return Ok(json!({
                    "status": "accepted",
                    "replayed": true,
                    "revision": prev_rev,
                    "request_id": id,
                    "body": body,
                }));
            }
            return Err((
                StatusCode::CONFLICT,
                json!({"error": "request_id_reused_with_different_payload"}),
            ));
        }
    }

    // Stale revision: the caller's view is older than ours.
    if let Some(expected) = req.expected_revision {
        if expected != c.revision {
            return Err((
                StatusCode::CONFLICT,
                json!({"error": "stale_revision", "expected": expected, "actual": c.revision}),
            ));
        }
    }

    // Phase gate: wrong-phase commands die here with a clean 409 instead of
    // tripping an upstream assert and killing the process. `advance` is
    // exempt: the core's advance_turn() checks the continuation first and
    // returns the same stop unchanged when a specific answer is required, so
    // it is safe to call in every phase.
    let phase = phase_of(&c.state);
    if !matches!(action, ActionKind::Advance) && !permitted_phases(&action).contains(&phase) {
        return Err((
            StatusCode::CONFLICT,
            json!({
                "error": "wrong_phase",
                "action": action.name(),
                "phase": observation::phase_name(phase),
            }),
        ));
    }

    let stop = match &action {
        ActionKind::ConfirmCapitalSite { tile } => {
            let tile16 = u16::try_from(*tile).map_err(|_| {
                (
                    StatusCode::UNPROCESSABLE_ENTITY,
                    json!({"error": "validation", "detail": "tile out of range (0..6480)"}),
                )
            })?;
            let tile = TileId::try_new(tile16).ok_or_else(|| {
                (
                    StatusCode::UNPROCESSABLE_ENTITY,
                    json!({"error": "validation", "detail": "tile out of range (0..6480)"}),
                )
            })?;
            let site = validate_capital_site_selection(&c.state, human, tile)
                .map_err(|e| -> (StatusCode, Value) {
                    (
                        StatusCode::UNPROCESSABLE_ENTITY,
                        json!({"error": "validation", "detail": format!("{e:?}")}),
                    )
                })?;
            let report = capital_site_report(&c.state, site);
            let body = json!({
                "tile": tile16,
                "total_food": report.total_food,
                "sustainable_population": report.sustainable_population,
                "visible_resource_count": report.visible_resource_count(),
            });
            let stop = confirm_capital_site(&mut c.state, site);
            record(c, req, &action, &body, &stop);
            stop
        }
        ActionKind::NamePendingTown { name, use_suggestion } => {
            let (nation, tile) = c.state.pending_town_naming().ok_or_else(|| {
                (
                    StatusCode::UNPROCESSABLE_ENTITY,
                    json!({"error": "validation", "detail": "no town awaiting a name"}),
                )
            })?;
            // Retail timing: the naming dialog computes the town's yields and
            // draws one name suggestion; we do the same, here, exactly once.
            c.state.prepare_pending_town_naming();
            let name = match (name.clone(), *use_suggestion) {
                (Some(n), _) => n,
                (None, true) => {
                    // Retail-faithful order: the dialog's STR#7250 pool first
                    // (absent from the English retail assets — verified), then
                    // the game's own random-game name pool, then a plain
                    // fallback. Deterministic: no extra RNG draws.
                    let index = c.state.roll_pending_town_name_suggestion();
                    let id = imperialism_formats::StringGroup::new(0x1c52).entry(u16::from(index));
                    let mut name = assets.string(id).unwrap_or_default();
                    if name.is_empty() {
                        if let Ok(names) = assets.random_game_names() {
                            let pool = &names.province_names_by_nation[nation.nation()];
                            if !pool.is_empty() {
                                name = pool[tile.get() as usize % pool.len()].clone();
                            }
                        }
                    }
                    if name.is_empty() {
                        name = format!("New Town {}", tile.get());
                    }
                    name
                }
                (None, false) => {
                    return Err((
                        StatusCode::UNPROCESSABLE_ENTITY,
                        json!({"error": "validation", "detail": "provide name or use_suggestion"}),
                    ))
                }
            };
            let body = json!({"name": name, "nation": nation.get(), "tile": tile.get()});
            c.state.name_pending_town(name);
            let stop = c.state.advance_turn();
            record(c, req, &action, &body, &stop);
            stop
        }
        ActionKind::SkipCapitalSelection => {
            let body = json!({});
            let stop = enter_strategic_map_without_capital_selection(&mut c.state, human);
            record(c, req, &action, &body, &stop);
            stop
        }
        ActionKind::CloseNewspaper { music } => {
            let body = json!({"music": *music});
            let stop = c.state.close_newspaper(*music);
            record(c, req, &action, &body, &stop);
            stop
        }
        ActionKind::FinishPlayerOrders { turn_alerts } => {
            let body = json!({"turn_alerts": *turn_alerts});
            let stop = c.state.finish_player_orders(*turn_alerts);
            record(c, req, &action, &body, &stop);
            stop
        }
        ActionKind::AnswerDiplomacyOffer { accept } => {
            let body = json!({"accept": *accept});
            let stop = c.state.answer_current_diplomacy_offer(*accept);
            record(c, req, &action, &body, &stop);
            stop
        }
        ActionKind::AnswerDiplomacyWarJoin { accept } => {
            let body = json!({"accept": *accept});
            let stop = c.state.answer_current_diplomacy_war_join(*accept);
            record(c, req, &action, &body, &stop);
            stop
        }
        ActionKind::AnswerTradeOffer {
            quantity,
            stop_buying,
        } => {
            let body = json!({"quantity": *quantity, "stop_buying": *stop_buying});
            let stop = c.state.answer_trade_offer(*quantity, *stop_buying);
            record(c, req, &action, &body, &stop);
            stop
        }
        ActionKind::CloseTurnDealBook => {
            let body = json!({});
            let stop = c.state.close_turn_deal_book();
            record(c, req, &action, &body, &stop);
            stop
        }
        ActionKind::AcknowledgeTechnologyReport => {
            let body = json!({});
            let stop = c.state.acknowledge_technology_report();
            record(c, req, &action, &body, &stop);
            stop
        }
        ActionKind::CloseOpeningCinematic => {
            let body = json!({});
            let stop = c.state.close_opening_cinematic();
            record(c, req, &action, &body, &stop);
            stop
        }
        ActionKind::Advance => {
            let body = json!({});
            let stop = c.state.advance_turn();
            record(c, req, &action, &body, &stop);
            stop
        }
    };

    c.revision += 1;
    if !req.request_id.is_empty() {
        let id = req.request_id.clone();
        c.replay.insert(
            id.clone(),
            (fp, json!({"stop_after": stop_name(&stop), "revision": c.revision})),
        );
        c.replay_order.push(id);
        while c.replay_order.len() > REPLAY_CAP {
            if let Some(old) = c.replay_order.first().cloned() {
                c.replay_order.remove(0);
                c.replay.remove(&old);
            } else {
                break;
            }
        }
    }

    Ok(json!({"stop_after": stop_name(&stop)}))
}

fn record(c: &mut Core, req: &CommandRequest, action: &ActionKind, body: &Value, stop: &TurnStop) {
    c.seq += 1;
    c.events.push_back(json!({
        "seq": c.seq,
        "request_id": req.request_id,
        "action": action.name(),
        "body": body,
        "stop_after": stop_name(stop),
        "revision": c.revision + 1,
    }));
    while c.events.len() > EVENT_CAP {
        c.events.pop_front();
    }
}

/// Phase gate. Retail phase codes: 2 CapitalSelection, 3 PreMap, 4
/// HomePlacement, 5 StrategicMap (player orders), 6 Diplomacy, 7 Trade, 8
/// CityAndTransport, 9 Civilians, 10 Military, 0x0b GreatPowerPressure,
/// 0x0c DealBook, 0x0d DiplomacyOffer, 0x0e QuarterGate, 0x0f Newspaper,
/// 0x10 SeasonAdvance, 0x11 TechnologyAdvances, 0x12 ReturnToMap, 0x14
/// CombatMoves, 0x15 MilitaryCleanup, 0x17 OpeningCinematic, 0x19 Elimination.
fn permitted_phases(action: &ActionKind) -> &'static [i64] {
    const CAPITAL_SELECTION: &[i64] = &[PhaseCode::CAPITAL_SELECTION.retail() as i64];
    const TOWN_NAMING: &[i64] = &[
        PhaseCode::CAPITAL_SELECTION.retail() as i64,
        PhaseCode::CIVILIANS.retail() as i64,
    ];
    const OPENING_CINEMATIC: &[i64] = &[PhaseCode::OPENING_CINEMATIC.retail() as i64];
    const NEWSPAPER: &[i64] = &[PhaseCode::NEWSPAPER.retail() as i64];
    const STRATEGIC_MAP: &[i64] = &[PhaseCode::STRATEGIC_MAP.retail() as i64];
    const DIPLOMACY_AND_OFFER: &[i64] = &[
        PhaseCode::DIPLOMACY_OFFER.retail() as i64,
        PhaseCode::DIPLOMACY.retail() as i64,
    ];
    const DIPLOMACY_AND_TRADE: &[i64] = &[
        PhaseCode::DIPLOMACY.retail() as i64,
        PhaseCode::DIPLOMACY_OFFER.retail() as i64,
    ];
    const DEAL_BOOK: &[i64] = &[PhaseCode::DEAL_BOOK.retail() as i64];
    const TECHNOLOGY: &[i64] = &[PhaseCode::TECHNOLOGY_ADVANCES.retail() as i64];
    const ADVANCEABLE: &[i64] = &[
        PhaseCode::PRE_MAP.retail() as i64,
        PhaseCode::HOME_PLACEMENT.retail() as i64,
        PhaseCode::DIPLOMACY.retail() as i64,
        PhaseCode::TRADE.retail() as i64,
        PhaseCode::CITY_AND_TRANSPORT.retail() as i64,
        PhaseCode::CIVILIANS.retail() as i64,
        PhaseCode::MILITARY.retail() as i64,
        PhaseCode::GREAT_POWER_PRESSURE.retail() as i64,
        PhaseCode::COMBAT_MOVES.retail() as i64,
        PhaseCode::MILITARY_CLEANUP.retail() as i64,
        PhaseCode::RETURN_TO_MAP.retail() as i64,
    ];
    match action {
        ActionKind::ConfirmCapitalSite { .. } | ActionKind::SkipCapitalSelection => {
            CAPITAL_SELECTION
        }
        ActionKind::NamePendingTown { .. } => TOWN_NAMING,
        ActionKind::CloseOpeningCinematic => OPENING_CINEMATIC,
        ActionKind::CloseNewspaper { .. } => NEWSPAPER,
        ActionKind::FinishPlayerOrders { .. } => STRATEGIC_MAP,
        ActionKind::AnswerDiplomacyOffer { .. }
        | ActionKind::AnswerDiplomacyWarJoin { .. } => DIPLOMACY_AND_OFFER,
        ActionKind::AnswerTradeOffer { .. } => DIPLOMACY_AND_TRADE,
        ActionKind::CloseTurnDealBook => DEAL_BOOK,
        ActionKind::AcknowledgeTechnologyReport => TECHNOLOGY,
        ActionKind::Advance => ADVANCEABLE,
    }
}

fn stop_name(stop: &TurnStop) -> &'static str {
    match stop {
        TurnStop::PlayerOrders => "player_orders",
        TurnStop::TownNaming => "town_naming",
        TurnStop::DiplomacyOffer => "diplomacy_offer",
        TurnStop::DiplomacyWarJoin => "diplomacy_war_join",
        TurnStop::TradeOffer => "trade_offer",
        TurnStop::LandBattle => "land_battle",
        TurnStop::NavalBattle => "naval_battle",
        TurnStop::DealBook => "deal_book",
        TurnStop::TechnologyAdvance => "technology_advance",
        TurnStop::Newspaper => "newspaper",
        TurnStop::TurnAlerts(_) => "turn_alerts",
        TurnStop::GreatPowerLoss => "great_power_loss",
        TurnStop::PostCombatReports => "post_combat_reports",
        TurnStop::DecadeCinematic => "decade_cinematic",
        TurnStop::CouncilOfGovernors => "council_of_governors",
        TurnStop::PlayerEliminated => "player_eliminated",
        TurnStop::Victory => "victory",
        TurnStop::GameScore => "game_score",
        TurnStop::HighScores => "high_scores",
        TurnStop::SessionEnded => "session_ended",
    }
}

/// FNV-1a over action name, canonical args and expected revision
/// (request_id is deliberately excluded: it identifies the caller, not the
/// operation).
fn fingerprint(req: &CommandRequest) -> u64 {
    let s = format!("{}|{}|{:?}", req.action, req.args, req.expected_revision);
    let mut h: u64 = 0xcbf29ce484222325;
    for b in s.as_bytes() {
        h ^= *b as u64;
        h = h.wrapping_mul(0x100000001b3);
    }
    h
}
