//! Player-language layer for the connected economy (P2).
//!
//! Everything here is PRESENTATION over the core's own state: human names
//! for orders, commodities and constraints; a city-economy view assembled
//! from the serialized snapshot; a port of the core's pure food forecast
//! (the retail "PretendToEat" — `PopulationState::forecast_food` in
//! population.rs of the pinned core); and a humanized deal book from the
//! core's own `deal_book_history`. No gameplay rules live in this file —
//! the numbers are the core's, we only translate them.

use crate::session::GameSession;
use imperialism_core::{
    DealBookEntryKind, DealBookHistory, DealBookHistoryGroup, DealBookTotals, NationId,
};
use serde_json::{json, Value};

/// The 23 resource kinds in enum order (the snapshot's `ResourceTable`
/// arrays are indexed by this order; the first 17 double as the market
/// commodity order).
pub const RESOURCE_KIND_NAMES: [&str; 23] = [
    "cotton", "wool", "timber", "coal", "iron", "horses", "oil", "food", "fabric", "lumber",
    "paper", "steel", "fuel", "clothing", "furniture", "hardware", "arms", "grain", "fruit",
    "fish", "livestock", "gems", "gold",
];

/// Retail resource names as the game prints them (manual + market tables).
/// Input is the serde snake-case name of a ResourceKind or TradeCommodity.
pub fn resource_name(kind: &str) -> String {
    match kind {
        "food" => "canned food".into(),
        "fabric" => "cloth".into(),
        "horses" => "horses".into(),
        _ => kind.to_string(),
    }
}

/// The retail word for a commodity (same vocabulary as the market tables).
pub fn commodity_name(commodity: &str) -> String {
    resource_name(commodity)
}

/// Snake-case serde name of a ResourceKind (its JSON representation),
/// then the retail word.
fn res_name(kind: imperialism_core::ResourceKind) -> String {
    let s = serde_json::to_value(kind)
        .ok()
        .and_then(|v| v.as_str().map(str::to_owned))
        .unwrap_or_else(|| "?".into());
    resource_name(&s)
}

/// What each production order actually does, in the words the retail
/// dialogs use (manual pp. 53-59). The recipes are the core's fixed
/// tables (city/production/specs.rs); this is the visible explanation.
pub fn order_card(name: &str) -> (String, String) {
    let card = match name {
        "item:fabric" => ("Cloth", "Weave cotton into cloth (2 cotton each)."),
        "item:lumber" => ("Lumber", "Saw timber into lumber (2 timber each)."),
        "item:paper" => ("Paper", "Mill timber into paper (2 timber each)."),
        "item:steel" => ("Steel", "Smelt iron into steel (2 iron each)."),
        "item:fuel" => ("Fuel", "Refine coal into fuel (2 coal each)."),
        "item:clothing" => ("Clothing", "Tailor cloth into clothing (2 cloth each)."),
        "item:furniture" => ("Furniture", "Build furniture from lumber (2 lumber each)."),
        "item:hardware" => ("Hardware", "Forge steel into hardware (2 steel each)."),
        "item:arms" => ("Arms", "Arm foundry: steel into arms (4 steel each)."),
        "food_processing" => (
            "Food processing",
            "Cannery: turn grain and animal food into canned food that stores across turns.",
        ),
        "power_plant" => (
            "Power plant",
            "Generate the power that industries consume.",
        ),
        "transport_capacity" => (
            "Transport capacity",
            "Build the wagons and tracks that move resources between tiles and cities.",
        ),
        "population_growth" => (
            "Housing for new citizens",
            "One new citizen consumes furniture, clothing and canned food; the population grows.",
        ),
        "civilian_recruit:miner" => ("Recruit a miner", "A high-skill miner works iron and coal deposits."),
        "civilian_recruit:prospector" => ("Recruit a prospector", "Searches for new mineral deposits."),
        "civilian_recruit:farmer" => ("Recruit a farmer", "Grows grain and fruit on farmland."),
        "civilian_recruit:forester" => ("Recruit a forester", "Works the timber stands."),
        "civilian_recruit:engineer" => ("Recruit an engineer", "Builds depots, forts and ports."),
        "civilian_recruit:rancher" => ("Recruit a rancher", "Raises livestock."),
        "civilian_recruit:fisherman" => ("Recruit a fisherman", "Works the coast and rivers."),
        "civilian_recruit:developer" => ("Recruit a developer", "Develops hidden deposits and town sites."),
        "civilian_recruit:driller" => ("Recruit a driller", "Opens oil wells."),
        "military_recruit:light_infantry" => ("Recruit light infantry", "Cheap, quick to field."),
        "military_recruit:regular_infantry" => ("Recruit regular infantry", "The backbone of the line."),
        "military_recruit:heavy_infantry" => ("Recruit heavy infantry", "Expensive shock troops."),
        "military_recruit:light_cavalry" => ("Recruit light cavalry", "Scouts and screeners; needs horses."),
        "military_recruit:heavy_cavalry" => ("Recruit heavy cavalry", "Cavalry charge; needs horses."),
        "military_recruit:light_artillery" => ("Recruit light artillery", "Field guns."),
        "military_recruit:heavy_artillery" => ("Recruit heavy artillery", "Siege guns."),
        "military_recruit:demolitionist" => ("Recruit a demolitionist", "Engineer corps: attacks forts."),
        "ship:merchant_early_primary" | "ship:merchant_early_secondary" => (
            "Build a merchant ship",
            "A trader: adds cargo capacity for your foreign trade.",
        ),
        "ship:merchant_advanced_primary" | "ship:merchant_advanced_secondary" => (
            "Build an advanced merchant ship",
            "Larger cargo capacity (locked until the capability is unlocked).",
        ),
        "ship:warship_early_primary" | "ship:warship_early_secondary" => (
            "Build a warship",
            "Navy: protects your merchant shipping.",
        ),
        "ship:warship_advanced_primary" | "ship:warship_advanced_secondary" => (
            "Build an advanced warship",
            "Navy (locked until the capability is unlocked).",
        ),
        "training:medium" => (
            "Train workers (medium)",
            "Move low-skill workers into the medium band; they show in the city panel as in training until the change lands.",
        ),
        "training:high" => (
            "Train workers (high)",
            "Move workers into the high-skill band; required for most specialists. They show as in training until the change lands.",
        ),
        "expansion:textile_mill" => ("Build a textile mill", "New capacity to turn wool and cotton into cloth and clothing. Consumes lumber and steel (the mill's foundation)."),
        "expansion:clothing_factory" => ("Build a clothing factory", "New capacity to turn cloth into clothing. Consumes lumber and steel."),
        "expansion:steel_mill" => ("Build a steel mill", "New capacity to smelt iron into steel. Consumes lumber and steel."),
        "expansion:metalworks" => ("Build metalworks", "New capacity for hardware from steel. Consumes lumber and steel."),
        "expansion:lumber_mill" => ("Build a lumber mill", "New capacity for lumber and paper from timber. Consumes lumber and steel."),
        "expansion:furniture_factory" => ("Build a furniture factory", "New capacity for furniture from lumber. Consumes lumber and steel."),
        "expansion:oil_refinery" => ("Build an oil refinery", "New capacity for fuel from oil. Consumes lumber and steel."),
        _ => (name, "An order of this city."),
    };
    (card.0.to_string(), card.1.to_string())
}

/// The core's constraint variants in player words. Kept short: these
/// strings sit in a phone-width row next to the order name.
pub fn constraint_phrase(constraint: &str) -> String {
    match constraint {
        "resources" | "Resources" => "no input resources yet".into(),
        "workforce" | "Workforce" => "not enough workers".into(),
        "capacity" | "Capacity" => "no capacity yet".into(),
        "treasury" | "Treasury" => "not enough cash".into(),
        "locked" | "Locked" | "CapabilityLocked" => "locked (technology)".into(),
        "not_university" | "NotUniversity" => "not a university order".into(),
        _ => constraint.to_string(),
    }
}

/// Port of the pinned core's pure food forecast
/// (`PopulationState::forecast_food`, population.rs): the retail
/// PretendToEat. Inputs: population count, the planned supply of the four
/// food sources for the coming turn, and the canned-food stock.
/// Returns (substituted_workers, starving).
pub fn food_forecast(count: i64, canned: i64, planned: (i64, i64, i64, i64)) -> (i64, i64) {
    let mut grain = planned.0;
    let mut fruit = planned.1;
    let mut animal = planned.2 + planned.3;

    let grain_need = (count + 1) / 2;
    let fruit_need = (count + 2) / 4;
    let animal_need = count / 4;

    let mut unmet = 0;
    for (stock, need) in [
        (&mut grain, grain_need),
        (&mut fruit, fruit_need),
        (&mut animal, animal_need),
    ] {
        if *stock < need {
            unmet += need - *stock;
            *stock = 0;
        } else {
            *stock -= need;
        }
    }

    if unmet > 0 {
        if unmet < canned {
            unmet = 0;
        } else {
            unmet -= canned;
        }
    }
    let mut substituted = 0;
    if unmet > 0 {
        for surplus in [grain, fruit, animal] {
            if unmet == 0 {
                break;
            }
            let moved = surplus.min(unmet);
            unmet -= moved;
            substituted += moved;
        }
    }

    (substituted, unmet.max(0))
}

fn i64_of(v: &Option<Value>, key: &str) -> i64 {
    v.as_ref()
        .and_then(|x| x.get(key))
        .and_then(|x| x.as_i64())
        .unwrap_or(0)
}

fn major_nation_name(majors: &serde_json::Map<String, Value>, id: u8) -> String {
    if id < 7 {
        majors
            .get(id.to_string().as_str())
            .and_then(|m| m.get("common"))
            .and_then(|c| c.get("display_name"))
            .and_then(|n| n.as_str())
            .map(str::to_owned)
            .unwrap_or_else(|| crate::observation::nation_name(id as i64).to_owned())
    } else if id < 23 {
        format!("minor state {}", id - 6)
    } else {
        format!("nation {}", id)
    }
}

/// GET /v1/games/local/city-economy — the human nation's home city as the
/// player needs to see it: people, food, warehouse, money, in-progress
/// work and the production plan. Pure: only reads the state (the food
/// forecast is the core's own pure PretendToEat, ported above).
pub fn city_economy(session: &GameSession) -> Value {
    // R04: one locked read for both (the snapshot and the human nation
    // used to come from two separate locks and could straddle a racing
    // replacement).
    let (snap, human) = session.state_and_human();

    let majors = snap
        .get("nations")
        .and_then(|n| n.get("majors"))
        .and_then(|m| m.as_object())
        .cloned()
        .unwrap_or_default();
    let major = majors.get(human.get().to_string().as_str()).cloned().unwrap_or(Value::Null);
    let city = major.get("city").cloned().unwrap_or(Value::Null);
    let economy = major.get("economy").cloned().unwrap_or(Value::Null);
    let common = major.get("common").cloned().unwrap_or(Value::Null);
    let town = major
        .get("towns")
        .and_then(|t| t.as_object())
        .and_then(|m| m.values().next())
        .and_then(|t| t.get("name"))
        .and_then(|n| n.as_str())
        .map(str::to_string)
        .or_else(|| major.get("display_name").and_then(|v| v.as_str()).map(str::to_string));

    let pop = city.get("population").cloned().unwrap_or(Value::Null);
    let count = pop.get("count").and_then(|v| v.as_i64()).unwrap_or(0);
    let baseline = pop
        .get("baseline_labor")
        .cloned()
        .unwrap_or(Value::Null);
    let pending = pop
        .get("pending_labor_delta")
        .cloned()
        .unwrap_or(Value::Null);

    // The core's own starvation forecast: the planned supply for the
    // coming turn is the economy need-target table (what the retail
    // PretendToEat feeds it); canned food is the city's food stock.
    let stockpile = city.get("stockpile").cloned().unwrap_or(Value::Null);
    let target = economy
        .get("need_target_by_type")
        .cloned()
        .unwrap_or(Value::Null);
    let planned = (
        i64_of(&Some(target.clone()), "grain"),
        i64_of(&Some(target.clone()), "fruit"),
        i64_of(&Some(target.clone()), "fish"),
        i64_of(&Some(target.clone()), "livestock"),
    );
    let canned = i64_of(&Some(stockpile.clone()), "food");
    let (substituted, starving) = food_forecast(count, canned, planned);

    // Warehouse + reservations with human names (zero rows dropped for
    // food; other resources appear when non-zero).
    let mut stock = serde_json::Map::new();
    let mut reserved = serde_json::Map::new();
    if let Some(s) = stockpile.as_object() {
        for (k, v) in s {
            let q = v.as_i64().unwrap_or(0);
            if q != 0 || is_food(k) {
                stock.insert(resource_name(k), json!(q));
            }
        }
    }
    if let Some(r) = city.get("reserved_by_type").and_then(|v| v.as_object()) {
        for (k, v) in r {
            let q = v.as_i64().unwrap_or(0);
            if q != 0 {
                reserved.insert(resource_name(k), json!(q));
            }
        }
    }

    // Production plan: what the nation expects to hold (target) versus
    // what it holds now, per commodity — the "incoming resources" view.
    let current = economy
        .get("need_current_by_type")
        .cloned()
        .unwrap_or(Value::Null);
    let mut plan = Vec::new();
    if let (Some(cu), Some(ta)) = (current.as_object(), target.as_object()) {
        let mut entries: Vec<(&String, &Value)> = ta.iter().collect();
        entries.sort_by(|a, b| a.0.cmp(b.0));
        for (k, tv) in entries {
            let t = tv.as_i64().unwrap_or(0);
            let c = cu.get(k).and_then(|v| v.as_i64()).unwrap_or(0);
            if t != 0 || c != 0 {
                plan.push(json!({
                    "commodity": resource_name(k),
                    "current": c,
                    "planned": t,
                    "change": t - c,
                }));
            }
        }
    }

    // In-progress work (construction, shipbuilding, recruits): remaining
    // effort on the city's task queue.
    let mut tasks = Vec::new();
    if let Some(arr) = city.get("tasks").and_then(|v| v.as_array()) {
        for t in arr {
            let remaining = t
                .get("remaining_attempts")
                .and_then(|v| v.as_i64())
                .unwrap_or(0);
            let requested = t
                .get("requested_amount")
                .and_then(|v| v.as_i64())
                .unwrap_or(0);
            if remaining <= 0 && requested <= 0 {
                continue;
            }
            tasks.push(json!({
                "operation": t.get("operation").cloned().unwrap_or(Value::Null),
                "requested": requested,
                "remaining": remaining,
            }));
        }
    }

    // Cash, as the construction dialog sees it (treasury plus the
    // diplomacy budget share, the same split the retail order check uses).
    let treasury = i64_of(&Some(common.clone()), "treasury");
    let diplo = i64_of(&Some(economy.clone()), "diplomacy_budget_base");

    json!({
        "city": town,
        "population": {
            "count": count,
            "workers": {
                "low": i64_of(&Some(baseline.clone()), "low"),
                "medium": i64_of(&Some(baseline.clone()), "medium"),
                "high": i64_of(&Some(baseline.clone()), "high"),
            },
            "workers_in_training": {
                "low": i64_of(&Some(pending.clone()), "low"),
                "medium": i64_of(&Some(pending.clone()), "medium"),
                "high": i64_of(&Some(pending.clone()), "high"),
            },
            "power_available": i64_of(&Some(city.clone()), "power_available"),
        },
        "food": {
            "stock": {
                "grain": i64_of(&Some(stockpile.clone()), "grain"),
                "fruit": i64_of(&Some(stockpile.clone()), "fruit"),
                "fish": i64_of(&Some(stockpile.clone()), "fish"),
                "livestock": i64_of(&Some(stockpile.clone()), "livestock"),
                "canned": canned,
            },
            "needs_this_turn": {
                "grain": (count + 1) / 2,
                "fruit": (count + 2) / 4,
                "animal": count / 4,
            },
            "planned_supply": {
                "grain": planned.0,
                "fruit": planned.1,
                "fish": planned.2,
                "livestock": planned.3,
            },
            "forecast": {
                "substituted_workers": substituted,
                "starving": starving,
            },
        },
        "warehouse": stock,
        "reservations": reserved,
        "production_plan": plan,
        "transport": {
            "order_quantity": city
                .get("orders")
                .and_then(|o| o.get("transport_capacity"))
                .and_then(|v| v.get("quantity"))
                .and_then(|v| v.as_i64())
                .unwrap_or(0),
            "nation_moved": economy
                .get("transported_items_by_resource")
                .cloned()
                .unwrap_or(Value::Null),
        },
        "money": {
            "treasury": treasury,
            "diplomacy_budget_base": diplo,
            "available": (treasury + diplo / 10).max(0),
        },
        "tasks": tasks,
    })
}

fn is_food(k: &str) -> bool {
    matches!(k, "grain" | "fruit" | "fish" | "livestock" | "food")
}

/// Humanized deal book from the core's own DealBookHistory (pure read).
/// Each commodity group becomes a row list; a deal is either an offer the
/// buyer made (requested) or an executed trade (accept), with the
/// counterparty, amount and price in human names.
pub fn deal_book_view(h: &DealBookHistory, majors: &serde_json::Map<String, Value>) -> Value {
    let name_of = |n: NationId| major_nation_name(majors, n.get());
    let mut sold = Vec::new();
    let mut bought = Vec::new();
    let push = |list: &mut Vec<Value>, g: &DealBookHistoryGroup| {
        let entry = match g {
            DealBookHistoryGroup::Commodity {
                commodity,
                market_price,
                deals,
            } => {
                let rows = deals
                    .iter()
                    .map(|d| {
                        json!({
                            "commodity": res_name(d.commodity.resource()),
                            "counterparty": name_of(d.counterparty),
                            "amount": d.amount,
                            "unit_price": d.unit_price,
                            "market_price": d.market_price,
                            "executed": d.kind == DealBookEntryKind::Accept,
                        })
                    })
                    .collect::<Vec<_>>();
                json!({
                    "commodity": res_name(commodity.resource()),
                    "market_price": market_price,
                    "deals": rows,
                    "aid": false,
                })
            }
            DealBookHistoryGroup::Aid {
                resource,
                market_price,
                lines,
            } => json!({
                "commodity": res_name(*resource),
                "market_price": market_price,
                "deals": lines.iter().map(|l| json!({
                    "commodity": res_name(*resource),
                    "counterparty": name_of(l.nation),
                    "amount": l.amount,
                    "unit_price": 0,
                    "market_price": market_price,
                    "executed": true,
                })).collect::<Vec<_>>(),
                "aid": true,
            }),
            DealBookHistoryGroup::AidHeading => return,
        };
        list.push(entry);
    };
    for g in &h.sold {
        push(&mut sold, g);
    }
    for g in &h.bought {
        push(&mut bought, g);
    }
    json!({
        "sold": sold,
        "bought": bought,
        "totals": totals_view(&h.totals),
    })
}

/// The deal book's totals in player money-language.
pub fn totals_view(t: &DealBookTotals) -> Value {
    json!({
        "military_expenses": t.military_expenses,
        "aid_given": t.aid_total,
        "diplomacy_budget_base": t.diplomacy_budget_base,
        "budget_pool": t.budget_pool_base + t.budget_pool_delta,
        "remaining": t.remaining,
        "escalation": t.escalation_counter,
        "pressure": t.pressure_counter,
        "pending_commitments": t.pending_commitment_cost,
    })
}
