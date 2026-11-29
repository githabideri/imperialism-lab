//! Read models: turn/stop observation and "legal actions right now".
//!
//! Upstream `GameState` exposes its fields as `pub(crate)`, but the struct
//! derives `Serialize` and serde serializes private fields too — so the
//! gateway reads the state through `serde_json::to_value`. That keeps a
//! single representation (the upstream struct) with no mirrored database.

use imperialism_core::{GameState, MajorNationId, TileId};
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
fn stop_actions(state: &GameState, last_stop: Option<&str>) -> Vec<Value> {    let mut out = Vec::new();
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

/// Post-elimination read guard. `Nations::major` indexes the major map
/// (panicking on an absent key), and some core read methods iterate
/// `MajorNationId::all()` without a presence check (the one in this
/// read path is `pending_town_naming` — core `civilian_work.rs`, pin
/// a46830297). Once a major has been eliminated (all regions
/// removed), the campaign is over; the gateway simply does not read
/// the all-majors iterations then. Recorded as a core finding
/// (the turn machinery itself contains the same pattern — advancing
/// past the last elimination is not a supported operation).
pub fn all_majors_present(state: &GameState) -> bool {
    MajorNationId::all().all(|m| state.nations().major_is_present(m))
}

/// Typed, phase-specific legal actions with argument schemas — the discovery
/// surface for agents (names + arg domains, not a raw method list).
fn legal_actions(state: &GameState, phase: i64, last_stop: Option<&str>, naming: bool) -> Value {
    let mut actions: Vec<Value> = Vec::new();
    if naming {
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
            // Army orders (P4): issued from the player's own provinces; they
            // queue and execute in this turn's combat phase.
            actions.push(json!({
                "action": "move_army",
                "args": {"from": "your source province (0..383)", "to": "destination province (0..383)", "hostile": "bool — false = redeploy, true = attack (declare/advance war)"},
                "effect": "issues a land movement/attack order on the idle non-militia units at `from`; the clash and any capture resolve in this turn's combat phase",
            }));
            actions.push(json!({
                "action": "set_army_orders",
                "args": {"province": "0..383", "mode": "sleep|latr|done"},
                "effect": "sets the standing orders of the idle units in the province (sleep = wait, latr = last-arrived-first, done = stop)",
            }));
            actions.push(json!({
                "action": "ready_army_unit",
                "args": {"unit": "military unit id (integer)"},
                "effect": "selects/deselects a single unit for movement (militia cannot be selected)",
            }));
            // Naval orders (P4): queued and executed in this turn's navy-order phase.
            actions.push(json!({
                "action": "navy_order",
                "args": {"force": "task force id", "order": "sail|patrol|marines|blockade|repair|evade", "target": "none|zone|province", "target_id": "integer (zone or province)"},
                "effect": "queues a naval order for the force; it executes in this turn's navy phase (sail moves, marines land, repair restores at a port, patrol/blockade hold)",
            }));
            actions.push(json!({
                "action": "navy_aggression",
                "args": {"force": "task force id", "aggression": "cautious|balanced|aggressive"},
                "effect": "sets the force's engagement level for encounter resolution",
            }));
            actions.push(json!({
                "action": "form_navy_force",
                "args": {"zone": "ocean zone ordinal (integer)"},
                "effect": "organizes your unorganized warships in that zone into a task force (all selected); the player action that makes navy orders possible",
            }));
            // F13: the original's civilian work vocabulary (see below).
            push_civilian_work_actions(&mut actions);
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
            // Battle phases. The NAMED modes (P4 P0): the player sees which
            // combat mode is on offer and chooses to resolve — the gateway
            // never auto-advances a parked battle. The `auto_resolve_*`
            // names are kept as P3-compat aliases for the same resolvers.
            actions.push(json!({
                "action": "resolve_land_battle",
                "args": {},
                "mode": "tactical_delegated",
                "effect": "the named mode: tactical combat delegated to the Defence Minister (the original's tactical-battle preference, headless). Resolves the parked land battle; nothing is hidden.",
            }));
            actions.push(json!({
                "action": "resolve_naval_battle",
                "args": {},
                "mode": "strategic",
                "effect": "the named mode: strategic naval resolution (tier attrition), how the live turn resolves sea encounters.",
            }));
            actions.push(json!({
                "action": "auto_resolve_land_battle",
                "args": {},
                "effect": "alias of resolve_land_battle (P3 compatibility)",
            }));
            actions.push(json!({
                "action": "auto_resolve_naval_battle",
                "args": {},
                "effect": "alias of resolve_naval_battle (P3 compatibility)",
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
            push_civilian_work_actions(&mut actions);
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

/// F13: the original's civilian map-click vocabulary as discovery entries.
/// Every one of these runs the core's own classification of (unit,
/// destination) first; a mismatched destination is a clean refusal that
/// names the classification (the preview endpoint carries it too).
fn push_civilian_work_actions(actions: &mut Vec<Value>) {
    actions.push(json!({
        "action": "move_civilian",
        "args": {"unit": "your civilian unit id (integer)", "tile": "destination tile (0..6480)"},
        "effect": "pure movement of one of your workers (immediate, free, no turn advance)",
    }));
    actions.push(json!({
        "action": "prospect",
        "args": {"unit": "your prospector's id", "tile": "a land tile not yet revealed to you (0..6480)"},
        "effect": "one turn of searching for a hidden deposit (no cost)",
    }));
    actions.push(json!({
        "action": "develop_resource",
        "args": {"unit": "your specialist's id", "tile": "your own tile carrying a developable resource (0..6480)"},
        "effect": "develop the resource to the next class (3 turns; cost 100/1000/5000 by the class it leaves)",
    }));
    actions.push(json!({
        "action": "build_rail",
        "args": {"unit": "your engineer's id", "tile": "the adjacent destination tile (0..6480)"},
        "effect": "lay the rail link between the engineer's tile and the destination (1 turn; cost by destination terrain)",
    }));
    actions.push(json!({
        "action": "purchase_land",
        "args": {"unit": "your developer's id", "tile": "foreign land carrying sellable resources (0..6480)"},
        "effect": "buy the land and develop its visible resources (1 turn; cost from the core's purchase table — the overseas development step)",
    }));
    actions.push(json!({
        "action": "cancel_civilian_work",
        "args": {"unit": "your worker's id (integer)"},
        "effect": "cancel the unit's current work order: it returns to its source tile, the work cost is refunded at the original rate",
    }));
}

/// Pending-decision readout for the current stop (the caller sees the offer
/// and chooses — the gateway never blind-auto-accepts).
fn pending_decision(state: &GameState, phase: i64, last_stop: Option<&str>, human: MajorNationId, v: &Value, naming: Option<(MajorNationId, TileId)>) -> Value {
    if let Some((nation, tile)) = naming {
        return json!({"kind": "town_naming", "nation": nation.get(), "tile": tile.get()});
    }
    if phase == 13 || phase == 6 || last_stop == Some("diplomacy_offer") || last_stop == Some("diplomacy_war_join") {
        if let Some(offer) = state.current_diplomacy_offer() {
            return diplomacy_offer_card(v, &offer);
        }
        if let Some(wj) = state.current_diplomacy_war_join() {
            return diplomacy_war_join_card(v, &wj);
        }
    }
    // Trade offer (P2): the offer sheet as a real player decision —
    // who sells what, at what price, versus the market, and what the
    // buyer can actually afford.
    if phase == 7 || last_stop == Some("trade_offer") {
        if let Some(offer) = state.pending_trade_offer() {
            let res_name = serde_json::to_value(offer.commodity.resource())
                .ok()
                .and_then(|x| x.as_str().map(str::to_owned))
                .unwrap_or_else(|| "?".into());
            let market_price = v["market"]["rows"]
                .get(res_name.as_str())
                .and_then(|r| r.get("price"))
                .and_then(|p| p.as_i64())
                .unwrap_or(i64::from(offer.price));
            let major = v
                .get("nations")
                .and_then(|n| n.get("majors"))
                .and_then(|m| m.get(human.get().to_string().as_str()));
            let cash = major
                .and_then(|m| m.get("common"))
                .and_then(|c| c.get("treasury"))
                .and_then(|x| x.as_i64())
                .unwrap_or(0)
                + major
                    .and_then(|m| m.get("economy"))
                    .and_then(|e| e.get("diplomacy_budget_base"))
                    .and_then(|x| x.as_i64())
                    .map(|b| b / 10)
                    .unwrap_or(0);
            // Retail display names for both sides (majors and minors);
            // the raw national register, not a guess.
            let name_of = |n: u8| nation_display(v, i64::from(n));
            return json!({
                "kind": "trade_offer",
                "buyer": name_of(offer.buyer.get()),
                "seller": name_of(offer.seller.get()),
                "commodity": crate::economy::commodity_name(&res_name),
                "amount": offer.amount,
                "unit_price": offer.price,
                "market_price": market_price,
                "total_cost": i64::from(offer.amount) * i64::from(offer.price),
                "buyer_cash": cash,
            });
        }
    }
    // A parked battle (P4): the NAMED mode, who/where, the stake, and the
    // explicit resolve choice. The player decides to resolve; nothing is
    // auto-advanced. The full per-unit cards live on /v1/games/local/battle.
    if last_stop == Some("land_battle") {
        if let Some(b) = state.pending_land_battle() {
            let prov = b.province.get() as usize;
            let city = v["map"]["provinces"]
                .as_array()
                .and_then(|a| a.get(prov))
                .and_then(|p| p.get("name"))
                .and_then(|n| n.as_str())
                .unwrap_or("an unnamed province");
            let id_num = |u: &imperialism_core::MilitaryUnitId| {
                serde_json::to_value(*u).ok().and_then(|x| x.as_u64()).unwrap_or(0)
            };
            let a_units: Vec<Value> = b
                .attacker_units
                .iter()
                .filter_map(|id| state.military_unit(*id).map(|u| (id, u)))
                .map(|(id, u)| {
                    json!({"id": id_num(id), "name": u.name(), "kind": u.unit_type()})
                })
                .collect();
            let d_units: Vec<Value> = b
                .defender_units
                .iter()
                .filter_map(|id| state.military_unit(*id).map(|u| (id, u)))
                .map(|(id, u)| {
                    json!({"id": id_num(id), "name": u.name(), "kind": u.unit_type()})
                })
                .collect();
            return json!({
                "kind": "land_battle",
                "mode": "tactical_delegated",
                "mode_label": "Tactical combat — delegated to the Defence Minister",
                "attacker": nation_display(v, i64::from(b.attacker_nation.get())),
                "defender": nation_display(v, i64::from(b.defender_nation.get())),
                "province": prov,
                "city": city,
                "attacker_units": a_units,
                "defender_units": d_units,
                "resolve_action": "resolve_land_battle",
                "play_action": "play_tactical_battle",
                "play_label": "Play the tactical battle yourself",
                "play_note": "The manual battlefield: deployment, initiative, opportunity fire, rally, engineer tunneling and dynamite, retreat. The Defence Minister can take over your side at any point (Otto-Play).",
            });
        }
    }
    if last_stop == Some("naval_battle") {
        if let Some(b) = state.pending_naval_battle() {
            let id_num = |t: &imperialism_core::TaskForceId| {
                serde_json::to_value(*t).ok().and_then(|x| x.as_u64()).unwrap_or(0)
            };
            return json!({
                "kind": "naval_battle",
                "mode": "strategic",
                "mode_label": "Strategic naval resolution",
                "attacker": id_num(&b.attacker),
                "defender": id_num(&b.defender),
                "resolve_action": "resolve_naval_battle",
            });
        }
    }
    if last_stop == Some("victory") {
        // P5: the two victory paths, disambiguated by the stop's phase
        // (measured in the core's turn machine): elimination win parks at
        // ELIMINATION (0x19), the council win at TOP_TEN_SCORES (0x16).
        let reason = if phase == i64::from(imperialism_core::PhaseCode::TOP_TEN_SCORES.retail()) {
            "council"
        } else {
            "elimination"
        };
        return json!({"kind": "victory", "reason": reason});
    }
    if last_stop == Some("player_eliminated") {
        // P5: elimination (your nation became a protectorate; the stop
        // parks at ELIMINATION) versus the council loss (a third power won
        // the two-thirds vote; the defeat movie parks at OPENING_CINEMATIC).
        let reason = if phase == i64::from(imperialism_core::PhaseCode::OPENING_CINEMATIC.retail()) {
            "council"
        } else {
            "elimination"
        };
        return json!({"kind": "player_eliminated", "reason": reason});
    }
    if last_stop == Some("great_power_loss") {
        // The pressure defeat: only the human nation's pressure can raise
        // the hard alert, so this stop is always YOUR loss (the core's
        // SorryYouLose path — it reinitializes, it does not continue).
        return json!({"kind": "great_power_loss", "reason": "pressure"});
    }
    if last_stop == Some("session_ended") {
        return json!({"kind": "session_ended"});
    }
    Value::Null
}

/// Player-facing task model (M07): the current situation in player
/// language. Raw phase/stop names stay available, but only inside the
/// `diagnostics` block — the player sees what to do, not which engine
/// phase code is running. Pure: derived from state, phase, last stop.
/// Labels are presentation, not rules: no gameplay logic lives here.
pub fn player_task(
    phase: i64,
    last_stop: Option<&str>,
    pending_town_naming: bool,
    revision: u64,
) -> Value {
    let (task, label, description) = if pending_town_naming {
        (
            "town_naming",
            "Name your new town",
            "A town you built just appeared on the map. Give it a name, then the turn continues.",
        )
    } else {
        match last_stop {
            Some("newspaper") => (
                "newspaper",
                "Read the newspaper",
                "Your quarterly report is ready. Read it, then continue.",
            ),
            Some("deal_book") => (
                "deal_book",
                "Review the deal book",
                "The results of this turn's trade activity are posted. Nothing is decided here; it is a record.",
            ),
            Some("trade_offer") => (
                "trade_offer",
                "A trade offer is waiting",
                "A foreign trader wants to do business with you. Decide how much to trade; you can refuse.",
            ),
            Some("diplomacy_offer") => (
                "diplomacy_offer",
                "A diplomatic offer is waiting",
                "Another power has a proposal for you. Review its terms, then accept or refuse.",
            ),
            Some("diplomacy_war_join") => (
                "diplomacy_war_join",
                "A power asks you to join a war",
                "Accepting commits your nation to that conflict. Review the situation, then decide.",
            ),
            Some("technology_advance") => (
                "technology_report",
                "Review the technology report",
                "New research is available. Review it, then continue.",
            ),
            Some("opening_cinematic") => (
                "opening_cinematic",
                "The campaign is beginning",
                "Acknowledge the opening to start play.",
            ),
            Some("decade_cinematic") => (
                "decade_cinematic",
                "A new decade begins",
                "The campaign has entered a new decade. Acknowledge it to continue.",
            ),
            Some("council_of_governors") => (
                "council_of_governors",
                "The council of governors is in session",
                "Your government reports on the state of the nation. Review it, then continue.",
            ),
            Some("post_combat_reports") => (
                "post_combat_reports",
                "Review the battle reports",
                "The fighting is over. Review the outcomes, then continue.",
            ),
            Some("land_battle") => (
                "land_battle",
                "A land battle is paused for you",
                "Your armies clash at a province. Two explicit choices, both named: resolve it by the original's tactical-delegated mode (the Defence Minister plays the field — the original's Auto), or play the tactical battlefield yourself (deployment, initiative, opportunity fire, rally, engineer work, retreat). Nothing auto-advances.",
            ),
            Some("naval_battle") => (
                "naval_battle",
                "A naval battle is paused for you",
                "Your fleets clash. The named mode here is strategic naval resolution: a tier-based attrition of the two task forces, which is how the live turn resolves sea encounters (there is no tactical naval view in this build). It is not a hidden auto-advance: you choose to resolve it with the explicit resolve choice, and nothing resolves without it.",
            ),
            Some("victory") => (
                "victory",
                "Victory — the campaign is over",
                "The campaign has ended in your victory. The end report below says why (elimination or the council's two-thirds vote), what the final state of the powers was, and your game score. You may review it, then start a new campaign.",
            ),
            Some("player_eliminated") => (
                "player_eliminated",
                "Your nation has fallen — the campaign is over",
                "The campaign has ended in your defeat. The end report below says why (elimination, the council's vote against you, or treasury pressure), what the final state of the powers was, and your final score. You may review it, then start a new campaign.",
            ),
            Some("great_power_loss") => (
                "great_power_loss",
                "Your treasury has collapsed — the campaign is over",
                "Sustained deficit raised your great-power pressure past the point of recovery; the original ends the game here (its SorryYouLose path — the session is over, nothing continues behind this). The end report below shows the final state and your score. You may review it, then start a new campaign.",
            ),
            Some("session_ended") => (
                "session_ended",
                "The campaign has ended",
                "The game has returned to its main menu (the original's reinitialize after an ending). Review the final report, then start a new campaign if you wish.",
            ),
            Some("game_score") => (
                "game_score",
                "The campaign's final score",
                "Your victory ends with the game score — the original's twelve-row results table for your nation, with the difficulty multiplier. Review it, then the final scores.",
            ),
            Some("high_scores") => (
                "high_scores",
                "The final scores",
                "The score table is shown. Close it to finish the session, or start a new campaign.",
            ),
            Some("player_orders") | _ => {
                if phase == 2 {
                    (
                        "capital_selection",
                        "Choose your capital",
                        "This is where your capital city will stand. Click any tile to inspect it (nothing is built until you confirm), compare sites, and establish your capital where you want it.",
                    )
                } else if phase == 5 || last_stop == Some("player_orders") {
                    (
                        "player_orders",
                        "Your orders for the season",
                        "Set your city's orders, move your workers, then end the turn when you are ready.",
                    )
                } else {
                    (
                        "campaign_in_progress",
                        "The campaign is moving",
                        "The world is playing itself for a moment. Nothing needs your decision right now.",
                    )
                }
            }
        }
    };
    json!({
        "task": task,
        "label": label,
        "description": description,
        "diagnostics": {
            "phase": phase_name(phase),
            "phase_code": phase,
            "last_stop": last_stop,
            "revision": revision,
        },
    })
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
    // Post-elimination guard (see all_majors_present): once any major
    // is off the map, the core's all-majors read paths (town naming,
    // city orders for the human) index removed slots and panic. The
    // campaign is over at that point; the report reads the snapshot.
    let all_present = all_majors_present(state);
    let naming = if all_present {
        state.pending_town_naming()
    } else {
        None
    };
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
        "player_task": player_task(phase, last_stop, naming.is_some(), revision),
        "pending_decision": pending_decision(state, phase, last_stop, human, &v, naming),
        "legal_actions": legal_actions(state, phase, last_stop, naming.is_some()),
        "last_stop": last_stop,
        "city_orders": if all_present {
            city_orders(state, human)
        } else {
            Value::Null
        },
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

// ---------------------------------------------------------------------------
// P3 decision cards: the incoming diplomacy decisions, translated.
//
// The core hands the gateway a raw prompt (who, which policy); the card
// below adds what the player can actually see in the state (current
// relationship, the relevant alliances and wars) and the consequences the
// core's own resolution code will apply for each answer. No outcome is
// invented here: every consequence string traces to a branch of
// `accept_diplomacy_offer` / `apply_war_join_decision` in the pinned core
// (diplomacy_phase/{offers,war}.rs).
// ---------------------------------------------------------------------------

pub fn nation_display(v: &Value, id: i64) -> String {
    let table = if id < 7 {
        v["nations"]["majors"].get(id.to_string())
    } else {
        v["nations"]["minors"].get(id.to_string())
    };
    table
        .and_then(|t| t.get("common").and_then(|c| c.get("display_name")))
        .and_then(|n| n.as_str())
        .filter(|s| !s.is_empty())
        .map(str::to_owned)
        .or_else(|| {
            if id < 7 {
                Some(nation_name(id).to_owned())
            } else {
                Some(format!("state {id}"))
            }
        })
        .unwrap_or_else(|| format!("nation {id}"))
}

/// The relationship rows the card can safely quote (the core's own matrix).
fn relationship_rows(v: &Value, nation: i64) -> (Vec<Value>, Vec<Value>) {
    let relationships = &v["diplomacy"]["relationships"];
    let row = relationships
        .get(usize::try_from(nation).unwrap_or(0))
        .and_then(|r| r.as_array());
    let mut allies = Vec::new();
    let mut wars = Vec::new();
    for (other, cell) in row.into_iter().flatten().enumerate() {
        let Some(kind) = cell.as_str() else {
            continue;
        };
        if other == usize::try_from(nation).unwrap_or(0) {
            continue;
        }
        let name = nation_display(v, i64::try_from(other).unwrap_or(i64::MAX));
        match kind {
            "alliance" => allies.push(json!({"nation": other, "name": name})),
            "war" => wars.push(json!({"nation": other, "name": name})),
            _ => {}
        }
    }
    (allies, wars)
}

fn diplomacy_offer_card(v: &Value, offer: &imperialism_core::DiplomacyOfferPrompt) -> Value {
    let human = i64::from(offer.nation.get());
    let source = i64::from(offer.source.get());
    let source_name = nation_display(v, source);
    let relationship = v["diplomacy"]["relationships"]
        .get(human as usize)
        .and_then(|r| r.get(source as usize))
        .and_then(|c| c.as_str())
        .unwrap_or("peace")
        .to_owned();
    let standing = v["diplomacy"]["standings"]
        .get(human as usize)
        .and_then(|r| r.get(source as usize))
        .and_then(|c| c.as_i64())
        .unwrap_or(0);
    let (source_allies, source_wars) = relationship_rows(v, source);
    let (our_allies, our_wars) = relationship_rows(v, human);
    let mut card = json!({
        "kind": "diplomacy_offer",
        "proposal_nation": source,
        "proposal_name": source_name,
        "relationship": relationship,
        "standing": standing,
        "their_allies": source_allies,
        "their_wars": source_wars,
        "our_allies": our_allies,
        "our_wars": our_wars,
    });
    // The consequences, straight from the core's resolution branches.
    let (summary, accept, refuse) = match offer.policy {
        imperialism_core::DiplomacyPolicy::Alliance => (
            format!("{source_name} proposes an alliance."),
            "You become allies. Each side then declares war on the other side's current enemies — check their wars before you accept. Accepting a peace later between your two camps would break the affected alliances.",
            "The proposal lapses. A rejection notice goes to the proposer; nothing else changes.",
        ),
        imperialism_core::DiplomacyPolicy::PeaceTreaty => (
            format!("{source_name} offers a peace treaty."),
            "The relationship becomes peace; the war stamps on both sides are lifted and, between great powers, embassies and the neutral trade policy are restored on both sides. Your own allies who are at war with {source_name} are forced to peace as well.",
            "The offer lapses; the war continues as it is.",
        ),
        imperialism_core::DiplomacyPolicy::NonAggressionPact => (
            format!("{source_name} offers a non-aggression pact."),
            "A non-aggression pact is recorded between you and {source_name} and the relationship improves.",
            "The offer lapses.",
        ),
        imperialism_core::DiplomacyPolicy::JoinEmpire => (
            format!("{source_name} invites you to join its empire."),
            "You become part of {source_name}'s empire (retail only poses this to minor states; you should not receive it as a great power).",
            "The invitation lapses.",
        ),
        imperialism_core::DiplomacyPolicy::JoinEmpireWithWarEntanglements => (
            format!("{source_name} (a minor state at war) will join your empire — if you confirm you also inherit its wars."),
            "The minor state passes to your empire and you enter every war it is currently in.",
            "The minor state stays where it is; the wars are not inherited.",
        ),
        _ => (
            format!("{source_name} has a proposal for you."),
            "Accepting applies the proposal as the core resolves it.",
            "The proposal lapses.",
        ),
    };
    card["summary"] = json!(summary);
    card["accept"] = json!(accept);
    card["refuse"] = json!(refuse);
    card["raw"] = serde_json::to_value(offer).unwrap_or(Value::Null);
    card
}

fn diplomacy_war_join_card(v: &Value, wj: &imperialism_core::DiplomacyWarJoinPrompt) -> Value {
    let nation = i64::from(wj.nation.get());
    let source = i64::from(wj.source.get());
    let target = i64::from(wj.target.get());
    let source_name = nation_display(v, source);
    let target_name = nation_display(v, target);
    let (source_allies, source_wars) = relationship_rows(v, source);
    let (target_allies, target_wars) = relationship_rows(v, target);
    let (summary, accept, refuse) = match wj.kind {
        imperialism_core::DiplomacyWarJoinKind::DefendMinor => (
            format!("{source_name} has attacked {target_name}, your protected state. Defend it?"),
            "You declare war on {source_name} and {target_name} passes to your empire.",
            "Nothing happens; the war continues without you.",
        ),
        imperialism_core::DiplomacyWarJoinKind::AnnexMinor => (
            format!("{target_name} will fall to {source_name}. You may take it for yourself instead."),
            "{target_name} passes to your empire (no new war).",
            "{source_name} takes {target_name}.",
        ),
        imperialism_core::DiplomacyWarJoinKind::JoinTargetAlly => (
            format!("You are allied with {target_name}, and {source_name} has declared war on it. Will you enter the war?"),
            "You declare war on {source_name}.",
            "You make peace with {target_name} — the alliance is broken.",
        ),
        imperialism_core::DiplomacyWarJoinKind::JoinSourceAlly => (
            format!("You are allied with {source_name}, which is at war with {target_name}. Will you continue?"),
            "You declare war on {target_name}.",
            "You make peace with {source_name} — the alliance is broken.",
        ),
    };
    let mut card = json!({
        "kind": "diplomacy_war_join",
        "you": nation,
        "source_nation": source,
        "source_name": source_name,
        "target_nation": target,
        "target_name": target_name,
        "their_allies": source_allies,
        "their_wars": source_wars,
        "target_allies": target_allies,
        "target_wars": target_wars,
        "summary": summary,
        "accept": accept,
        "refuse": refuse,
    });
    card["raw"] = serde_json::to_value(wj).unwrap_or(Value::Null);
    card
}

/// The Council of Governors as the core actually records it (the decade
/// ballot): chairman and counterpart, their support counts, the
/// per-province influence sides, and the last nation processed. Only
/// recorded values — no reconstruction of votes the core did not make.
pub fn council_view(snap: &Value) -> Value {
    let dip = snap.get("diplomacy");
    let congress = dip.and_then(|d| d.get("congress"));
    let name_of = |v: &Value| {
        v.as_u64()
            .map(|id| nation_name(i64::try_from(id).unwrap_or(i64::MAX)).to_owned())
    };
    let chairman = congress
        .and_then(|c| c.get("chairman"))
        .and_then(name_of);
    let counterpart = congress
        .and_then(|c| c.get("counterpart"))
        .and_then(name_of);
    let sides = dip
        .and_then(|d| d.get("influence_sides"))
        .and_then(|v| v.as_array());
    let mut entries = Vec::new();
    let mut chairman_support = congress
        .and_then(|c| c.get("chairman_support"))
        .and_then(|v| v.as_i64())
        .unwrap_or(0);
    let mut counterpart_support = congress
        .and_then(|c| c.get("counterpart_support"))
        .and_then(|v| v.as_i64())
        .unwrap_or(0);
    let mut neutral_support = congress
        .and_then(|c| c.get("neutral_support"))
        .and_then(|v| v.as_i64())
        .unwrap_or(0);
    if let Some(arr) = sides {
        // The recorded support counts can be absent pre-ballot; recount from
        // the per-province sides when they are present.
        chairman_support = 0;
        counterpart_support = 0;
        neutral_support = 0;
        let chairman_id = congress
            .and_then(|c| c.get("chairman"))
            .and_then(|v| v.as_u64());
        let counterpart_id = congress
            .and_then(|c| c.get("counterpart"))
            .and_then(|v| v.as_u64());
        for (i, cell) in arr.iter().enumerate() {
            match cell.as_u64() {
                Some(id) if Some(id) == chairman_id => chairman_support += 1,
                Some(id) if Some(id) == counterpart_id => counterpart_support += 1,
                Some(_) => neutral_support += 1,
                None => neutral_support += 1,
            }
            if let Some(id) = cell.as_u64() {
                entries.push(json!({
                    "province": i,
                    "nation": id,
                    "name": nation_name(i64::try_from(id).unwrap_or(i64::MAX)),
                }));
            }
        }
    }
    json!({
        "convened": chairman.is_some(),
        "chairman": chairman,
        "counterpart": counterpart,
        "chairman_support": chairman_support,
        "counterpart_support": counterpart_support,
        "neutral_support": neutral_support,
        "last_processed_nation": dip
            .and_then(|d| d.get("last_processed_nation"))
            .and_then(|v| v.as_u64())
            .map(|id| nation_name(i64::try_from(id).unwrap_or(i64::MAX)).to_owned()),
        "influence_sides": entries,
    })
}
