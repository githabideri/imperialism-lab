//! Game session: the single authoritative core state, serialized mutation
//! (revision + replay cache), phase gating, and a bounded event log.

use std::collections::{HashMap, VecDeque};
use std::sync::{Arc, Mutex};

use axum::http::StatusCode;
use imperialism_formats::RetailAssets;
use imperialism_core::{
    MajorNationId, PhaseCode, TurnStop,
    capital_site_report, confirm_capital_site, enter_strategic_map_without_capital_selection,
    validate_capital_site_selection, CivilianOrderRejection, CivilianTileAction,
    CivilianUnitId, GameState, TileId,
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
    /// The last stop the turn driver returned (or `None` right after boot).
    /// The phase code lags the stop, so this is the fine-grained decision
    /// signal for observations.
    last_stop: Option<String>,
    /// Set after a core panic inside a battle resolver: the state is unknown
    /// from here on; further mutations are refused instead of risking another
    /// panic on corrupted state.
    poisoned: bool,
    revision: u64,
    events: VecDeque<Value>,
    seq: u64,
    replay_order: Vec<String>,
    replay: HashMap<String, (u64, Value)>, // request_id -> (fingerprint, response body)
}

impl GameSession {

/// GET /v1/games/local/civilians — every civilian unit the snapshot carries
/// (stable id, type, owner, tile, order). The `engineers` view is this roster
/// filtered to the human nation's engineers with the construction option
/// list; this one is the movement roster.
pub fn civilians(&self) -> Value {
    let c = self.core.lock().unwrap_or_else(|e| e.into_inner());
    let snap = serde_json::to_value(&c.state).unwrap_or_else(|_| json!({}));
    let mut out: Vec<Value> = Vec::new();
    if let Some(units) = snap["civilian_units"].as_object() {
        for (k, u) in units {
            let tile = u["location"]["OnMap"].as_u64().unwrap_or(0);
            let x = tile % crate::mapview::WIDTH as u64;
            let y = tile / crate::mapview::WIDTH as u64;
            out.push(json!({
                "unit": k,
                "type": u["unit_type"].as_str().unwrap_or("?"),
                "owner": u["owner_nation"].as_u64().unwrap_or(0),
                "tile": tile,
                "x": x,
                "y": y,
                "order": u["order"].as_str().unwrap_or("?"),
            }));
        }
    }
    out.sort_by_key(|v| v["unit"].as_str().unwrap_or("").to_owned());
    json!({"civilians": out, "count": out.len()})
}

/// GET /v1/games/local/civilians/{unit}/action/{tile} — the core's own
/// classification of a (unit, destination) pair (`civilian_tile_action`).
/// Read-only. `is_move` is true only for `MoveUnit`, the single
/// classification the `move_civilian` command executes.
pub fn civilian_action(&self, unit: i32, tile: u32) -> Result<(u64, Value), (u64, Value)> {
    let tile16 = u16::try_from(tile)
        .map_err(|e| (0, json!({"error": "validation", "detail": format!("tile out of range: {e:?}")})))?;
    let tid = TileId::try_new(tile16)
        .ok_or_else(|| (0, json!({"error": "validation", "detail": "tile out of range (0..6480)"})))?;
    let c = self.core.lock().unwrap_or_else(|e| e.into_inner());
    let uid = CivilianUnitId::from_serialized(unit);
    let action = c.state.civilian_tile_action(uid, tid);
    Ok((
        c.revision,
        json!({
            "unit": unit,
            "tile": tile,
            "action": Self::tile_action_name(action),
            "is_move": action == CivilianTileAction::MoveUnit,
            "revision": c.revision,
        }),
    ))
}

fn tile_action_name(a: CivilianTileAction) -> &'static str {
    match a {
        CivilianTileAction::None => "none",
        CivilianTileAction::Blocked => "blocked",
        CivilianTileAction::SelectUnit => "select_unit",
        CivilianTileAction::MoveUnit => "move_unit",
        CivilianTileAction::EngineerSameTile => "engineer_same_tile",
        CivilianTileAction::EngineerDirection14 => "engineer_direction_14",
        CivilianTileAction::EngineerDirection03 => "engineer_direction_03",
        CivilianTileAction::EngineerDirection25 => "engineer_direction_25",
        CivilianTileAction::Prospect => "prospect",
        CivilianTileAction::DevelopResource => "develop_resource",
        CivilianTileAction::ShowOrderReport => "show_order_report",
        CivilianTileAction::PurchaseLand => "purchase_land",
    }
}

/// GET /v1/games/local/engineers — the human nation's engineers with the
/// construction options their current position offers (the contents of
/// the retail construction dialog). Read-only: no order is issued, no
/// RNG draw.
pub fn engineers(&self) -> Value {
    let c = self.core.lock().unwrap_or_else(|e| e.into_inner());
    // Serialize the human nation id with the same impl the snapshot uses,
    // so the comparison below is representation-exact.
    let human = serde_json::to_value(self.human_nation.nation())
        .unwrap_or_else(|_| json!(null));
    let snap = serde_json::to_value(&c.state).unwrap_or_else(|_| json!({}));
    let mut out = Vec::new();
    if let Some(units) = snap["civilian_units"].as_object() {
        for (id, unit) in units {
            if unit["owner_nation"] != human {
                continue;
            }
            // serialized variant names are lowercase (rename_all)
            if unit["unit_type"].as_str() != Some("engineer") {
                continue;
            }
            let uid = match id.parse::<i64>() {
                Ok(v) => imperialism_core::CivilianUnitId::from_serialized(v as i32),
                Err(_) => continue,
            };
            let options = c
                .state
                .engineer_construction_options(uid)
                .iter()
                .map(|o| {
                    let name = match o.choice {
                        imperialism_core::EngineerConstructionChoice::Fort => "fort",
                        imperialism_core::EngineerConstructionChoice::Rail => "rail",
                        imperialism_core::EngineerConstructionChoice::Port => "port",
                    };
                    json!({"choice": name, "cost": o.cost})
                })
                .collect::<Vec<_>>();
            out.push(json!({
                "unit": id,
                "order": unit["order"].clone(),
                "location": unit["location"].clone(),
                "roster_id": unit["roster_id"].as_i64(),
                "options": options,
            }));
        }
    }
    // The construction dialog's cash: the original checks
    // treasury + diplomacyBudgetBase/100 for the order (the reconstruction
    // uses /10 for the civilian-work checks); both numbers are reported so
    // agents can reason about what the player could actually pay.
    let major = snap
        .get("nations")
        .and_then(|n| n.get("majors"))
        .and_then(|m| m.get(human.to_string().as_str()));
    let treasury = major
        .and_then(|m| m.get("common"))
        .and_then(|c| c.get("treasury"))
        .and_then(|v| v.as_i64())
        .unwrap_or(0);
    let diplo = major
        .and_then(|m| m.get("economy"))
        .and_then(|e| e.get("diplomacy_budget_base"))
        .and_then(|v| v.as_i64())
        .unwrap_or(0);
    json!({"engineers": out, "cash": {"treasury": treasury,
                                      "diplomacy_budget_base": diplo,
                                      "available": (treasury + diplo / 10).max(0)}})
}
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
                last_stop: None,
                poisoned: false,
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
        // A poisoned mutex (post-panic) still yields the state: reads are
        // safe, only further mutations are refused.
        let c = self.core.lock().unwrap_or_else(|e| e.into_inner());
        observation::build_observation(&c.state, c.revision, self.human_nation, c.last_stop.as_deref())
    }

    /// Single-lock read of the serialized `turn` table (health route).
    pub fn turn_json(&self) -> Value {
        // A poisoned mutex (post-panic) still yields the state: reads are
        // safe, only further mutations are refused.
        let c = self.core.lock().unwrap_or_else(|e| e.into_inner());
        observation::turn_json(&c.state)
    }

    /// Single-lock read of the deal book (read-only report; the retail
    /// deal book is a report, not a negotiation interface).
    pub fn deal_book(&self) -> Value {
        // A poisoned mutex (post-panic) still yields the state: reads are
        // safe, only further mutations are refused.
        let c = self.core.lock().unwrap_or_else(|e| e.into_inner());
        let h = c.state.deal_book_history(self.human_nation);
        let t = &h.totals;
        json!({
            "totals": {
                "budget_pool_base": t.budget_pool_base,
                "budget_pool_delta": t.budget_pool_delta,
                "military_expenses": t.military_expenses,
                "aid_total": t.aid_total,
                "pressure_counter": t.pressure_counter,
                "escalation_counter": t.escalation_counter,
                "pending_commitment_cost": t.pending_commitment_cost,
                "remaining": t.remaining,
                "diplomacy_budget_base": t.diplomacy_budget_base,
            },
            "sold_groups": h.sold.len(),
            "bought_groups": h.bought.len(),
        })
    }

    /// Single-lock read of the compact map projection.
    pub fn map_view(&self) -> Value {
        // A poisoned mutex (post-panic) still yields the state: reads are
        // safe, only further mutations are refused.
        let c = self.core.lock().unwrap_or_else(|e| e.into_inner());
        let snapshot = serde_json::to_value(&c.state).expect("GameState serializes");
        crate::mapview::build_map_view(&snapshot)
    }

    pub fn events_json(&self) -> Value {
        // A poisoned mutex (post-panic) still yields the state: reads are
        // safe, only further mutations are refused.
        let c = self.core.lock().unwrap_or_else(|e| e.into_inner());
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
    if c.poisoned {
        return Err((
            StatusCode::CONFLICT,
            json!({"error": "poisoned", "detail": "game state is unknown after a core panic; restart the service to re-boot"}),
        ));
    }
    let action = ActionKind::try_from(req).map_err(|e| {
        (
            StatusCode::UNPROCESSABLE_ENTITY,
            json!({"error": "invalid_command", "detail": e}),
        )
    })?;

    // Idempotency: same id + same payload is the replay; same id with a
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
    let last_stop = c.last_stop.as_deref();
    if !matches!(action, ActionKind::Advance)
        && !stop_allows(&action, last_stop)
        && !permitted_phases(&action).contains(&phase)
    {
        return Err((
            StatusCode::CONFLICT,
            json!({
                "error": "wrong_phase",
                "action": action.name(),
                "phase": observation::phase_name(phase),
            }),
        ));
    }

    // Every arm runs inside one catch_unwind: the decompiled core asserts
    // freely, and a panic in any arm (not only the battle resolvers) would
    // otherwise kill the process or leave the state half-mutated. A caught
    // panic poisons the session (further mutations refused) and answers with
    // a clean 409.
    // (the stop is recorded below, once the outcome is known)
    let stop = match std::panic::catch_unwind(std::panic::AssertUnwindSafe(|| {
        run_action(&mut *c, &action, human, req, assets)
    })) {
        Ok(Ok(stop)) => stop,
        Ok(Err(e)) => return Err(e),
        Err(payload) => {
            let msg = payload
                .downcast_ref::<String>()
                .cloned()
                .or_else(|| payload.downcast_ref::<&str>().map(|s| s.to_string()))
                .unwrap_or_else(|| "assertion failed".to_string());
            c.poisoned = true;
            return Err((
                StatusCode::CONFLICT,
                json!({"error": "core_panic", "detail": format!("{}: {msg}; game marked poisoned, restart the service", action.name())}),
            ));
        }
    };

    c.last_stop = Some(stop_name(&stop).to_owned());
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
                c.replay.remove(&old);
                c.replay_order.remove(0);
            } else {
                break;
            }
        }
    }

    Ok(json!({"stop_after": stop_name(&stop)}))
}

/// The action arms. Runs under the session lock and inside the
/// catch_unwind of `apply_locked`; validation failures are `Err`, a core
/// panic unwinds out and is caught there.
fn run_action(
    c: &mut Core,
    action: &ActionKind,
    human: MajorNationId,
    req: &CommandRequest,
    assets: &RetailAssets,
) -> Result<TurnStop, (StatusCode, Value)> {
    match action {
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
            record(c, req, action, &body, &stop);
            Ok(stop)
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
                    let id =
                        imperialism_formats::StringGroup::new(0x1c52).entry(u16::from(index));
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
            record(c, req, action, &body, &stop);
            Ok(stop)
        }
        ActionKind::SkipCapitalSelection => {
            // Retail: skipping capital selection exists only below Normal.
            // The upstream skip panics otherwise ("a town marker must remain
            // on nation-owned territory"), so gate it in the gateway.
            let difficulty = serde_json::to_value(&c.state)
                .ok()
                .and_then(|v| v["turn"]["difficulty"].as_i64())
                .and_then(|d| (d as u8).try_into().ok());
            if let Some(diff) = difficulty {
                if imperialism_core::requires_capital_site_selection(diff) {
                    return Err((
                        StatusCode::CONFLICT,
                        json!({"error": "capital_selection_required", "detail": format!("this game runs at {:?} difficulty: retail requires an explicit capital site (use confirm_capital_site)", diff)}),
                    ));
                }
            }
            let body = json!({});
            let stop = enter_strategic_map_without_capital_selection(&mut c.state, human);
            record(c, req, action, &body, &stop);
            Ok(stop)
        }
        ActionKind::CloseNewspaper { music } => {
            let body = json!({"music": *music});
            let stop = c.state.close_newspaper(*music);
            record(c, req, action, &body, &stop);
            Ok(stop)
        }
        ActionKind::FinishPlayerOrders { turn_alerts } => {
            let body = json!({"turn_alerts": *turn_alerts});
            let stop = c.state.finish_player_orders(*turn_alerts);
            record(c, req, action, &body, &stop);
            Ok(stop)
        }
        ActionKind::AnswerDiplomacyOffer { accept } => {
            // Panic guard: the reply asserts on the offer existing.
            if c.state.current_diplomacy_offer().is_none() {
                return Err((
                    StatusCode::CONFLICT,
                    json!({"error": "no_active_diplomacy_offer", "detail": "the driver reports a diplomacy stop but no offer object is present (upstream limitation)"}),
                ));
            }
            let body = json!({"accept": *accept});
            let stop = c.state.answer_current_diplomacy_offer(*accept);
            record(c, req, action, &body, &stop);
            Ok(stop)
        }
        ActionKind::AnswerDiplomacyWarJoin { accept } => {
            if c.state.current_diplomacy_war_join().is_none() {
                return Err((
                    StatusCode::CONFLICT,
                    json!({"error": "no_active_war_join", "detail": "no war-join decision is pending"}),
                ));
            }
            let body = json!({"accept": *accept});
            let stop = c.state.answer_current_diplomacy_war_join(*accept);
            record(c, req, action, &body, &stop);
            Ok(stop)
        }
        ActionKind::AnswerTradeOffer {
            quantity,
            stop_buying,
        } => {
            // Measured: a TradeOffer stop can be presented without an active
            // trade session (the reply would panic upstream —
            // trade_phase/mod.rs "requires an active trade session"). A clean
            // 409 instead of a crash.
            if c.state.pending_trade_offer().is_none() {
                return Err((
                    StatusCode::CONFLICT,
                    json!({"error": "no_active_trade_session", "detail": "this trade offer has no live session and cannot be answered (upstream limitation); advance instead"}),
                ));
            }
            let body = json!({"quantity": *quantity, "stop_buying": *stop_buying});
            let stop = c.state.answer_trade_offer(*quantity, *stop_buying);
            record(c, req, action, &body, &stop);
            Ok(stop)
        }
        ActionKind::CloseTurnDealBook => {
            let body = json!({});
            let stop = c.state.close_turn_deal_book();
            record(c, req, action, &body, &stop);
            Ok(stop)
        }
        ActionKind::AcknowledgeTechnologyReport => {
            let body = json!({});
            let stop = c.state.acknowledge_technology_report();
            record(c, req, action, &body, &stop);
            Ok(stop)
        }
        ActionKind::CloseOpeningCinematic => {
            let body = json!({});
            let stop = c.state.close_opening_cinematic();
            record(c, req, action, &body, &stop);
            Ok(stop)
        }
        ActionKind::AutoResolveLandBattle => {
            let stop = c.state.auto_resolve_land_battle();
            let body = json!({});
            record(c, req, action, &body, &stop);
            Ok(stop)
        }
        ActionKind::AutoResolveNavalBattle => {
            let stop = c.state.auto_resolve_navy_battle();
            let body = json!({});
            record(c, req, action, &body, &stop);
            Ok(stop)
        }
        ActionKind::SetCityOrder { order, quantity } => {
            let cid = crate::commands::city_order_ref(order).ok_or_else(|| {
                (
                    StatusCode::UNPROCESSABLE_ENTITY,
                    json!({"error": "validation", "detail": format!("unknown order `{order}` (v0 subset: item:{{fabric,lumber,paper,steel,fuel,clothing,furniture,hardware,arms}}, food_processing, power_plant, transport_capacity, population_growth)")}),
                )
            })?;
            let update = c.state.set_city_order_quantity(human, cid, *quantity);
            let result = match update {
                imperialism_core::CityOrderUpdate::Applied => "applied".to_owned(),
                imperialism_core::CityOrderUpdate::Rejected(limit) => {
                    format!("rejected (limit {} / {:?})", limit.maximum, limit.constraint)
                }
            };
            // The retail city-order dialog close advances the phase; mirror it.
            let stop = c.state.advance_turn();
            let body = json!({"order": order, "quantity": quantity, "result": result});
            record(c, req, action, &body, &stop);
            Ok(stop)
        }
        ActionKind::EngineerConstruct { unit, choice } => {
            let choice_name = choice.clone();
            let choice = crate::commands::engineer_choice_ref(choice).ok_or_else(|| (
                StatusCode::UNPROCESSABLE_ENTITY,
                json!({"error": "validation", "detail": format!("unknown construction choice `{choice_name}`")}),
            ))?;
            let uid = imperialism_core::CivilianUnitId::from_serialized(*unit);
            // Pre-check mirroring the retail construction dialog: the unit
            // must exist, be an idle engineer, and the choice must be one
            // of the options its current position offers.
            if !c.state
                .engineer_construction_options(uid)
                .iter()
                .any(|o| o.choice == choice)
            {
                
                return Err((
                    StatusCode::CONFLICT,
                    json!({"error": "no_such_option", "detail": format!("engineer {unit} has no `{choice_name}` construction option from its current position")}),
                ));
            }
            match c.state.queue_engineer_construction(uid, choice) {
                Ok(()) => {
                    // The retail construction dialog close advances the
                    // phase; mirror it (completion runs over the next
                    // turns and is silent — no naming stop).
                    let stop = c.state.advance_turn();
                    let body = json!({"unit": unit, "choice": choice_name, "result": "ordered"});
                    record(c, req, action, &body, &stop);
                    Ok(stop)
                }
                Err(rejection) => Err((
                    StatusCode::CONFLICT,
                    json!({"error": "rejected", "detail": format!("{rejection:?}")}),
                )),
            }
        }
        ActionKind::MoveCivilian { unit, tile } => {
            let tile16 = u16::try_from(*tile).map_err(|_| {
                (
                    StatusCode::UNPROCESSABLE_ENTITY,
                    json!({"error": "validation", "detail": "tile out of range (0..6480)"}),
                )
            })?;
            let tid = TileId::try_new(tile16).ok_or_else(|| {
                (
                    StatusCode::UNPROCESSABLE_ENTITY,
                    json!({"error": "validation", "detail": "tile out of range (0..6480)"}),
                )
            })?;
            let uid = imperialism_core::CivilianUnitId::from_serialized(*unit);
            // A minor-owned unit takes diplomatic-mission code paths that can
            // panic in the reconstruction; movement supports major nations.
            // (The unit's owner is read from the serialized state: the live
            // struct's fields are crate-private.)
            let snap = serde_json::to_value(&c.state).unwrap_or_else(|_| json!({}));
            let unit_value = snap["civilian_units"].get(&unit.to_string()).cloned();
            match unit_value {
                None => {
                    return Err((
                        StatusCode::CONFLICT,
                        json!({"error": "no_such_unit", "detail": format!("unit {unit} not in the state")}),
                    ))
                }
                Some(uv) => {
                    match uv.get("owner_nation").and_then(|v| v.as_u64()) {
                        Some(o) if o < 8 => {}
                        Some(_) => {
                            return Err((
                                StatusCode::CONFLICT,
                                json!({"error": "unsupported_unit",
                                       "detail": "movement supports major-nation units (0-6) only"}),
                            ))
                        }
                        None => {
                            return Err((
                                StatusCode::CONFLICT,
                                json!({"error": "no_such_unit", "detail": format!("unit {unit} has no owner in the state")}),
                            ))
                        }
                    }
                }
            }
            // The core's own classification of (unit, destination). Only
            // `MoveUnit` is executed; every other class (prospecting,
            // development, rail, purchase, selection) is reported.
            let pre = c.state.civilian_tile_action(uid, tid);
            if pre != CivilianTileAction::MoveUnit {
                let detail = match pre {
                    CivilianTileAction::SelectUnit => "a friendly civilian is on that tile (selection, not movement)",
                    CivilianTileAction::ShowOrderReport => "a working friendly civilian is on that tile (order report, not movement)",
                    CivilianTileAction::EngineerSameTile => "that is the engineer's own tile; use engineer_construct for the construction dialog",
                    CivilianTileAction::EngineerDirection14
                    | CivilianTileAction::EngineerDirection03
                    | CivilianTileAction::EngineerDirection25 => "that adjacent tile would start rail construction, not a move",
                    CivilianTileAction::Prospect => "a prospector on that tile would start prospecting, not a move",
                    CivilianTileAction::DevelopResource => "a developer on that tile would start resource development, not a move",
                    CivilianTileAction::PurchaseLand => "a developer on that tile would purchase the land, not a move",
                    _ => "the core does not classify that destination as a move",
                };
                return Err((
                    StatusCode::CONFLICT,
                    json!({"error": "not_a_move",
                           "tile_action": GameSession::tile_action_name(pre),
                           "detail": detail}),
                ));
            }
            match c.state.issue_civilian_tile_order(uid, tid) {
                Ok(_) => {
                    let body = json!({"unit": unit, "tile": tile16, "result": "moved",
                                      "note": "movement is immediate in this engine (same turn); the turn does not advance"});
                    // No advance_turn: retail continues player orders after a
                    // move. The event keeps the driver's current stop so the
                    // stop-driven gates are not clobbered.
                    c.seq += 1;
                    c.events.push_back(json!({
                        "seq": c.seq,
                        "request_id": req.request_id,
                        "action": "move_civilian",
                        "body": body,
                        "stop_after": c.last_stop.clone().unwrap_or_else(|| stop_name(&TurnStop::PlayerOrders).to_string()),
                        "revision": c.revision + 1,
                    }));
                    while c.events.len() > EVENT_CAP {
                        c.events.pop_front();
                    }
                    Ok(stop_from_name(c.last_stop.as_deref()))
                }
                Err(CivilianOrderRejection::Blocked) => Err((
                    StatusCode::CONFLICT,
                    json!({"error": "move_blocked", "detail": "the core refuses that destination"}),
                )),
                Err(CivilianOrderRejection::InsufficientFunds) => Err((
                    StatusCode::CONFLICT,
                    json!({"error": "insufficient_funds"}),
                )),
                Err(other) => Err((
                    StatusCode::CONFLICT,
                    json!({"error": "rejected", "detail": format!("{other:?}")}),
                )),
            }
        }
        ActionKind::Advance => {
            let body = json!({});
            let stop = c.state.advance_turn();
            record(c, req, action, &body, &stop);
            Ok(stop)
        }
    }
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
/// Stop-level permission: an action is allowed when the last stop the
/// driver returned is the one it answers (the phase code lags the stop —
/// measured: diplomacy offers arrive while the phase still reads Trade).
/// The per-arm pre-checks (offer actually present, session live) are the
/// panic guards; the stop match is the semantic guard.
fn stop_allows(action: &ActionKind, last_stop: Option<&str>) -> bool {
    match action {
        ActionKind::AnswerDiplomacyOffer { .. } | ActionKind::AnswerDiplomacyWarJoin { .. } => {
            matches!(last_stop, Some("diplomacy_offer") | Some("diplomacy_war_join"))
        }
        ActionKind::AnswerTradeOffer { .. } => last_stop == Some("trade_offer"),
        _ => false,
    }
}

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
    // Trade offers were observed parked in the Trade phase itself (measured:
    // the tutorial offers one there), so the gate covers Trade as well.
    const DIPLOMACY_AND_TRADE: &[i64] = &[
        PhaseCode::DIPLOMACY.retail() as i64,
        PhaseCode::DIPLOMACY_OFFER.retail() as i64,
        PhaseCode::TRADE.retail() as i64,
    ];
    const DEAL_BOOK: &[i64] = &[PhaseCode::DEAL_BOOK.retail() as i64];
    const TECHNOLOGY: &[i64] = &[PhaseCode::TECHNOLOGY_ADVANCES.retail() as i64];
    const BATTLE: &[i64] = &[
        PhaseCode::MILITARY.retail() as i64,
        PhaseCode::COMBAT_MOVES.retail() as i64,
        PhaseCode::MILITARY_CLEANUP.retail() as i64,
    ];
    // The player sets home-city orders from the map during the strategic
    // (player orders) phase — that is where the retail city dialog lives.
    // The internal CityAndTransport/Civilians driver phases are where the
    // engine processes them.
    const CITY_ORDERS: &[i64] = &[
        PhaseCode::STRATEGIC_MAP.retail() as i64,
        PhaseCode::CITY_AND_TRANSPORT.retail() as i64,
        PhaseCode::CIVILIANS.retail() as i64,
    ];
 
    const ENGINEER_CONSTRUCTION: &[i64] = &[
        PhaseCode::STRATEGIC_MAP.retail() as i64,
        PhaseCode::CITY_AND_TRANSPORT.retail() as i64,
        PhaseCode::CIVILIANS.retail() as i64,
    ];   const ADVANCEABLE: &[i64] = &[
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
        ActionKind::AutoResolveLandBattle | ActionKind::AutoResolveNavalBattle => BATTLE,
        ActionKind::SetCityOrder { .. } => CITY_ORDERS,
        // The retail construction dialog is reached from the strategic
        // map during the player's orders (the internal driver phases are
        // tolerated too, mirroring city orders).
        ActionKind::EngineerConstruct { .. } => ENGINEER_CONSTRUCTION,
        ActionKind::MoveCivilian { .. } => ENGINEER_CONSTRUCTION,
        ActionKind::Advance => ADVANCEABLE,
    }
}

/// Inverse of `stop_name`, for the non-advancing `move_civilian` arm: the
/// action must return the driver's current stop so the stop-driven gates
/// are not clobbered. Unrecognized names fall back to the orders window.
fn stop_from_name(name: Option<&str>) -> TurnStop {
    match name {
        Some("town_naming") => TurnStop::TownNaming,
        Some("diplomacy_offer") => TurnStop::DiplomacyOffer,
        Some("diplomacy_war_join") => TurnStop::DiplomacyWarJoin,
        Some("trade_offer") => TurnStop::TradeOffer,
        Some("land_battle") => TurnStop::LandBattle,
        Some("naval_battle") => TurnStop::NavalBattle,
        Some("deal_book") => TurnStop::DealBook,
        Some("technology_advance") => TurnStop::TechnologyAdvance,
        _ => TurnStop::PlayerOrders,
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
