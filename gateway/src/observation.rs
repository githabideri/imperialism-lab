//! Read models: turn/stop observation and "legal actions right now".
//!
//! Upstream `GameState` exposes its fields as `pub(crate)`, but the struct
//! derives `Serialize` and serde serializes private fields too — so the
//! gateway reads the state through `serde_json::to_value`. That keeps a
//! single representation (the upstream struct) with no mirrored database.

use imperialism_core::GameState;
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

/// Typed, phase-specific legal actions with argument schemas — the discovery
/// surface for agents (names + arg domains, not a raw method list).
fn legal_actions(state: &GameState, phase: i64) -> Value {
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
        p if p == 13 || p == 6 => {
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
        p if p == 17 => {
            actions.push(json!({"action": "acknowledge_technology_report", "args": {}}));
        }
        _ => {
            // Non-interactive phases: the only legal move is to run the driver.
            actions.push(json!({"action": "advance", "args": {}}));
        }
    }
    json!(actions)
}

/// Pending-decision readout for the current stop (the caller sees the offer
/// and chooses — the gateway never blind-auto-accepts).
fn pending_decision(state: &GameState, phase: i64) -> Value {
    if let Some((nation, tile)) = state.pending_town_naming() {
        return json!({"kind": "town_naming", "nation": nation.get(), "tile": tile.get()});
    }
    if phase == 13 || phase == 6 {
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
pub fn build_observation(state: &GameState, revision: u64) -> Value {
    let phase = phase_of(state);
    let v = serde_json::to_value(state).unwrap_or_else(|_| json!({}));
    let turn = v.get("turn").cloned().unwrap_or(Value::Null);
    let active = turn["active_nation"].as_i64().unwrap_or(-1);
    let has_continuation = v.get("continuation").map(|c| !c.is_null()).unwrap_or(false);
    json!({
        "turn": {
            "economic_turn": turn["economic_turn"],
            "diplomacy_year_term_raw": turn["diplomacy_year_term_raw"],
            "phase_code": phase,
            "phase": phase_name(phase),
            "active_nation": active,
            "active_nation_name": nation_name(active),
            "difficulty": turn["difficulty"],
            "scenario_map": turn["scenario_map"],
        },
        "pending_decision": pending_decision(state, phase),
        "legal_actions": legal_actions(state, phase),
        "continuation_active": has_continuation,
        "revision": revision,
    })
}
