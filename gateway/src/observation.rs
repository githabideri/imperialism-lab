//! Read models: turn/stop observation and "legal actions right now".
//!
//! Upstream `GameState` exposes its fields as `pub(crate)`, but the struct
//! derives `Serialize` and serde serializes private fields too — so the
//! gateway reads the state through `serde_json::to_value`. That keeps a
//! single representation (the upstream struct) with no mirrored database.

use imperialism_core::{GameState, MajorNationId};
use serde_json::{Value, json};

/// The raw retail phase code of the state (from the serialized `turn`).
pub fn phase_of(state: &GameState) -> i64 {
    serde_json::to_value(state)
        .ok()
        .and_then(|v| v["turn"]["phase"].as_i64())
        .unwrap_or(-1)
}

/// The serialized `turn` table (used by the health route).
pub fn turn_json(state: &GameState) -> Value {
    serde_json::to_value(state)
        .unwrap_or_else(|_| json!({}))
        .get("turn")
        .cloned()
        .unwrap_or(Value::Null)
}

pub fn phase_name(code: i64) -> &'static str {
    match code {
        2 => "CapitalSelection",
        3 => "PreMap",
        4 => "HomePlacement",
        5 => "PlayerOrders",
        6 => "Diplomacy",
        7 => "Trade",
        8 => "CityAndTransport",
        9 => "Civilians",
        10 => "Military",
        11 => "GreatPowerPressure",
        12 => "DealBook",
        13 => "DiplomacyOffer",
        14 => "QuarterGate",
        15 => "Newspaper",
        16 => "SeasonAdvance",
        17 => "TechnologyAdvance",
        18 => "ReturnToMap",
        20 => "CombatMoves",
        21 => "MilitaryCleanup",
        22 => "TopTenScores",
        23 => "OpeningCinematic",
        25 => "Elimination",
        _ => "Unknown",
    }
}

/// Classic major-nation display names (retail order 0..6).
pub fn nation_name(id: i64) -> &'static str {
    match id {
        0 => "France",
        1 => "Britain",
        2 => "Prussia",
        3 => "Russia",
        4 => "Austria",
        5 => "Ottoman Empire",
        6 => "Sicily",
        _ => "unknown",
    }
}

/// Stop-driven legal actions: the last stop the driver returned is the
/// fine-grained truth (the phase code lags it). A stop that carries a
/// decision produces its answering actions even when the raw phase has not
/// caught up (measured: diplomacy offers arrive while the phase still reads
/// Trade).
fn stop_actions(state: &GameState, last_stop: Option<&str>) -> Vec<Value> {
    let mut out = Vec::new();
    match last_stop {
        Some("diplomacy_offer") | Some("diplomacy_war_join") => {
            if state.current_diplomacy_offer().is_some() {
                out.push(json!({
                    "action": "answer_diplomacy_offer",
                    "args": {"accept": "bool"},
                }));
            }
            if state.current_diplomacy_war_join().is_some() {
                out.push(json!({
                    "action": "answer_diplomacy_war_join",
                    "args": {"accept": "bool"},
                }));
            }
        }
        Some("trade_offer") => {
            out.push(json!({
                "action": "answer_trade_offer",
                "args": {"quantity": "int16 (0 rejects)", "stop_buying": "bool, default false"},
            }));
        }
        Some("newspaper") => {
            out.push(json!({"action": "close_newspaper", "args": {"music": "bool, default false"}}));
        }
        Some("technology_advance") => {
            out.push(json!({"action": "acknowledge_technology_report", "args": {}}));
        }
        Some("deal_book") => {
            out.push(json!({"action": "close_turn_deal_book", "args": {}}));
        }
        Some("post_combat_reports") => {
            out.push(json!({"action": "close_post_combat_reports", "args": {}}));
        }
        Some("great_power_loss") => {
            out.push(json!({"action": "acknowledge_great_power_loss", "args": {}}));
        }
        Some("decade_cinematic") | Some("opening_cinematic") => {
            out.push(json!({"action": "close_opening_cinematic", "args": {}}));
        }
        Some("council_of_governors") => {
            out.push(json!({"action": "close_council_of_governors", "args": {}}));
        }
        Some("game_score") => {
            out.push(json!({"action": "close_game_score", "args": {}}));
        }
        Some("high_scores") => {
            out.push(json!({"action": "close_high_scores", "args": {}}));
        }
        Some("player_orders") => {
            out.push(json!({
                "action": "finish_player_orders",
                "args": {"turn_alerts": "bool, default false"},
            }));
        }
        _ => {}
    }
    out
}

/// Typed, phase-specific legal actions with argument schemas — the discovery
/// surface for agents (names + arg domains, not a raw method list).
fn legal_actions(state: &GameState, phase: i64, last_stop: Option<&str>) -> Value {
    let mut actions: Vec<Value> = Vec::new();
    if state.pending_town_naming().is_some() {
        // The turn driver checks this before anything else: naming shadows
        // every other action until it is answered.
        return json!([{
            "action": "name_pending_town",
            "args": {"name": "non-empty string"},
            "effect": "names the pending town; the turn driver then continues",
        }]);
    }
    match phase {
        p if p == 2 => {
            actions.push(json!({
                "action": "confirm_capital_site",
                "args": {"tile": "integer 0..6479; owned by your nation; city-buildable terrain"},
                "effect": "places the capital city; the turn then runs to the next stop",
            }));
            actions.push(json!({
                "action": "skip_capital_selection",
                "args": {},
                "effect": "Introductory/Easy path: uses the generated home town",
            }));
        }
        p if p == 23 => {
            actions.push(json!({"action": "close_opening_cinematic", "args": {}}));
        }
        p if p == 15 => {
            actions.push(json!({
                "action": "close_newspaper",
                "args": {"music": "bool, default true"},
            }));
        }
        p if p == 5 => {
            actions.push(json!({
                "action": "finish_player_orders",
                "args": {"turn_alerts": "bool, default false"},
                "effect": "runs the turn until the next interactive stop",
            }));
        }
        p if p == 13 || p == 6 || p == 7 => {
            // (diplomacy/trade offers are also offered via the stop-driven
            // list above; the phase list stays for parity)
            if state.current_diplomacy_offer().is_some() {
                actions.push(json!({
                    "action": "answer_diplomacy_offer",
                    "args": {"accept": "bool"},
                }));
            }
            if state.current_diplomacy_war_join().is_some() {
                actions.push(json!({
                    "action": "answer_diplomacy_war_join",
                    "args": {"accept": "bool"},
                }));
            }
        }
        p if p == 7 => {
            actions.push(json!({
                "action": "answer_trade_offer",
                "args": {"quantity": "int16", "stop_buying": "bool, default false"},
            }));
            actions.push(json!({"action": "advance", "args": {}}));
        }
        p if p == 12 => {
            actions.push(json!({"action": "close_turn_deal_book", "args": {}}));
        }
        p if p == 10 || p == 20 || p == 21 => {
            // Battle phases: the faithful headless auto-resolvers (retail
            // "Auto"). They only act while a battle is actually pending; a
            // wrong guess is a clean 409 (poisoned backstop in the session).
            actions.push(json!({
                "action": "auto_resolve_land_battle",
                "args": {},
                "effect": "runs the tactical land battle headlessly (retail Auto); no-op if no land battle is pending",
            }));
            actions.push(json!({
                "action": "auto_resolve_naval_battle",
                "args": {},
                "effect": "resolves the naval battle with the existing combat simulation; no-op if none pending",
            }));
            actions.push(json!({"action": "advance", "args": {}}));
        }
        p if p == 8 || p == 9 => {
            actions.push(json!({
                "action": "set_city_order",
                "args": {
                    "order": "one of: item:fabric|item:lumber|item:paper|item:steel|item:fuel|item:clothing|item:furniture|item:hardware|item:arms|food_processing|power_plant|transport_capacity|population_growth",
                    "quantity": "int16, 0..=current limit",
                },
                "effect": "sets the absolute order quantity on your home city; the turn then advances like a closed retail dialog",
            }));
            actions.push(json!({"action": "advance", "args": {}}));
        }
        p if p == 17 => {
            actions.push(json!({"action": "acknowledge_technology_report", "args": {}}));
        }
        _ => {
            // Non-interactive phases: the only legal move is to run the driver.
            actions.push(json!({"action": "advance", "args": {}}));
        }
    }
    // Stop-driven answers first (they are the fine-grained truth), then the
    // phase list, deduplicated by action name.
    for a in stop_actions(state, last_stop) {
        if !actions.iter().any(|x| x["action"] == a["action"]) {
            actions.insert(0, a);
        }
    }
    json!(actions)
}

/// Pending-decision readout for the current stop (the caller sees the offer
/// and chooses — the gateway never blind-auto-accepts).
fn pending_decision(state: &GameState, phase: i64, last_stop: Option<&str>) -> Value {
    if let Some((nation, tile)) = state.pending_town_naming() {
        return json!({"kind": "town_naming", "nation": nation.get(), "tile": tile.get()});
    }
    if phase == 13 || phase == 6 || last_stop == Some("diplomacy_offer") || last_stop == Some("diplomacy_war_join") {
        if let Some(offer) = state.current_diplomacy_offer() {
            return serde_json::to_value(&offer).unwrap_or(Value::Null);
        }
        if let Some(wj) = state.current_diplomacy_war_join() {
            return serde_json::to_value(&wj).unwrap_or(Value::Null);
        }
    }
    Value::Null
}

/// The full /observation document. `state` must be borrowed under the
/// session lock for the whole call (typed getters + one serialization).
pub fn build_observation(
    state: &GameState,
    revision: u64,
    human: MajorNationId,
    last_stop: Option<&str>,
    assets: &imperialism_formats::RetailAssets,
) -> Value {
    let phase = phase_of(state);
    let v = serde_json::to_value(state).unwrap_or_else(|_| json!({}));
    let turn = v.get("turn").cloned().unwrap_or(Value::Null);
    let active = turn["active_nation"].as_i64().unwrap_or(-1);
    let has_continuation = v.get("continuation").map(|c| !c.is_null()).unwrap_or(false);
    // Display calendar (upstream game_shell.rs / newspaper.rs, pin
    // a46830297): year = 1815 + economic_turn/4, season = retail string
    // group 10000 indexed by turn%4. `diplomacy_year_term_raw` is an
    // internal term and NOT the displayed calendar (it reads the
    // campaign end-year at turn 0).
    let econ = turn["economic_turn"].as_i64().unwrap_or(0);
    let year = 1815 + econ / 4;
    // Retail season strings (group 10000, indexed by turn % 4 — the
    // newspaper / status-bar display). Fallback if the archive is absent.
    let season = assets
        .string(imperialism_formats::StringGroup::new(10_000).offset((econ % 4) as u16))
        .unwrap_or_else(|_| match econ % 4 {
            0 => "winter".to_owned(),
            1 => "spring".to_owned(),
            2 => "summer".to_owned(),
            _ => "autumn".to_owned(),
        });
    json!({
        "turn": {
            "economic_turn": turn["economic_turn"],
            "year": year,
            "season": season,
            "diplomacy_year_term_raw": turn["diplomacy_year_term_raw"],
            "phase_code": phase,
            "phase": phase_name(phase),
            "active_nation": active,
            "active_nation_name": nation_name(active),
            "human_nation": human.nation().get(),
            "human_nation_name": nation_name(human.nation().get() as i64),
            "difficulty": turn["difficulty"],
            "scenario_map": turn["scenario_map"],
        },
        "pending_decision": pending_decision(state, phase, last_stop),
        "legal_actions": legal_actions(state, phase, last_stop),
        "last_stop": last_stop,
        "city_orders": city_orders(state, human),
        "continuation_active": has_continuation,
        "revision": revision,
    })
}

/// Current quantities and retail limits for the human nation's home city
/// (the production levers an agent can actually set). Read-only: limits are
/// computed without mutating state.
fn city_orders(state: &GameState, human: MajorNationId) -> Value {
    const NAMES: &[&str] = &[
        "item:fabric", "item:lumber", "item:paper", "item:steel", "item:fuel",
        "item:clothing", "item:furniture", "item:hardware", "item:arms",
        "food_processing", "power_plant", "transport_capacity", "population_growth",
    ];
    let mut out = Vec::new();
    for name in NAMES {
        if let Some(cid) = crate::commands::city_order_ref(name) {
            let limit = state.city_order_limit(human, cid);
            let quantity = state.city_order_quantity(human, cid);
            out.push(json!({
                "order": name,
                "quantity": quantity,
                "maximum": limit.maximum,
                "constraint": limit.constraint,
            }));
        }
    }
    json!(out)
}
