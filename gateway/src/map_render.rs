//! Original-art map render read model: the per-tile picture-assignment
//! state the retail 1997 strategic-map renderer consumes, exposed to the
//! browser so it can compose the original terrain frames, wedges, coast
//! corners, river masks, borders, settlement/transport markers and
//! resource icons from the retail picture archives (served at runtime
//! from `/art/`, never committed).
//!
//! Pure function over the serialized `GameState` (same contract as
//! `mapview`): no mutation, no RNG, viewer-relative resource visibility
//! only.

use serde_json::{json, Value};

pub const WIDTH: u16 = 108;
pub const HEIGHT: u16 = 60;

fn flag_bits(s: &str) -> u16 {
    let mut v = 0u16;
    for part in s.split('|') {
        v |= match part.trim() {
            "BASE_TRANSPORT" => 1,
            "RECRUITMENT_RESERVED" => 2,
            "PORT" => 4,
            "PROVINCE_CAPITAL_FORTIFICATION" => 8,
            "DEPOT" => 16,
            "CITY_MARKER" => 32,
            _ => 0,
        };
    }
    v
}

fn dir_bits(s: &str) -> u8 {
    let mut v = 0u8;
    for part in s.split('|') {
        v |= match part.trim() {
            "NORTH_EAST" => 1,
            "EAST" => 2,
            "SOUTH_EAST" => 4,
            "SOUTH_WEST" => 8,
            "WEST" => 16,
            "NORTH_WEST" => 32,
            _ => 0,
        };
    }
    v
}

fn res_repr(s: &str) -> Option<u8> {
    let table = [
        "cotton", "wool", "timber", "coal", "iron", "horses", "oil", "food",
        "fabric", "lumber", "paper", "steel", "fuel", "clothing", "furniture",
        "hardware", "arms", "grain", "fruit", "fish", "livestock", "gems",
        "gold",
    ];
    table.iter().position(|t| *t == s).map(|p| p as u8)
}

fn terrain_repr(s: &str) -> u8 {
    match s {
        "plains" => 0,
        "forest" => 1,
        "hills" => 2,
        "mountain" => 3,
        "swamp" => 4,
        "water" => 5,
        "desert" => 6,
        "farmland" => 7,
        _ => 5,
    }
}

fn fort_level(s: &Value) -> u8 {
    match s.as_str().unwrap_or("") {
        "one" => 1,
        "two" => 2,
        "three" => 3,
        _ => 0,
    }
}

fn dev_stage(s: &Value) -> u8 {
    match s.as_str().unwrap_or("") {
        "village" => 1,
        "town" => 2,
        _ => 0,
    }
}

fn nation_or_null(v: &Value, nations_count: u8) -> Value {
    match v.as_u64() {
        Some(n) if n < nations_count as u64 => Value::from(n as u8),
        _ => Value::Null,
    }
}

pub fn build_map_render(state: &Value, human: u8) -> Value {
    let tiles = state["map"]["tiles"].as_array().cloned().unwrap_or_default();
    let topology = state["map"]["topology"]
        .as_str()
        .unwrap_or("wrapping")
        .to_owned();
    let nations_count = state["nations"]["majors"]
        .as_object()
        .map(|m| m.len())
        .unwrap_or(7)
        .saturating_add(state["nations"]["minors"].as_object().map(|m| m.len()).unwrap_or(0))
        .min(u8::MAX as usize) as u8;
    let provinces = state["map"]["provinces"].as_array().cloned().unwrap_or_default();
    let active = state["turn"]["active_nation"].as_u64().unwrap_or(u64::MAX) as u8;

    // Major-nation town tables (tile -> town), for the transport-linked
    // variant of the depot/port markers.
    let mut towns_by_nation: Vec<Option<Vec<Value>>> = vec![None; 7];
    if let Some(majors) = state["nations"]["majors"].as_object() {
        for (n, entry) in majors {
            if let Ok(idx) = n.parse::<usize>() {
                if idx < 7 {
                    if let Some(ts) = entry.get("towns").and_then(Value::as_array) {
                        towns_by_nation[idx] = Some(ts.clone());
                    }
                }
            }
        }
    }
    // `towns` may be an object keyed by tile in some serializations; accept
    // both shapes.
    if let Some(majors) = state["nations"]["majors"].as_object() {
        for (n, entry) in majors {
            if let Ok(idx) = n.parse::<usize>() {
                if idx < 7 {
                    if let Some(to) = entry.get("towns").and_then(Value::as_object) {
                        let mut v: Vec<Value> = to.values().cloned().collect();
                        v.sort_by_key(|t| t["tile"].as_u64().unwrap_or(u64::MAX));
                        towns_by_nation[idx] = Some(v);
                    }
                }
            }
        }
    }

    let rows: Vec<Value> = tiles
        .iter()
        .enumerate()
        .map(|(i, t)| {
            let r = &t["rendering"];
            let dev = &t["development"];
            let vis = dev["resource_visible_to_majors"]
                .as_array()
                .and_then(|a| a.get(human.min(6) as usize))
                .and_then(Value::as_bool)
                .unwrap_or(false);

            let prov = t["province"].as_u64().and_then(|p| provinces.get(p as usize));
            let (fort, stage) = match prov {
                Some(p) => (fort_level(&p["fort_level"]), dev_stage(&p["development_stage"])),
                None => (0, 0),
            };

            // Retail transport-linked test (overlays.rs): an unowned or
            // minor-owned tile is always linked; a major-owned tile is
            // linked per its town record.
            let mut linked = true;
            if let Some(own) = t["owner_nation"].as_u64() {
                if own < 7 {
                    if let Some(ts) = &towns_by_nation[own as usize] {
                        linked = ts.iter()
                            .any(|tw| tw.get("tile").and_then(Value::as_u64) == Some(i as u64))
                            .then(|| {
                                ts.iter()
                                    .find(|tw| tw.get("tile").and_then(Value::as_u64) == Some(i as u64))
                                    .and_then(|tw| tw["transport_linked"].as_bool())
                                    .unwrap_or(true)
                            })
                            .unwrap_or(true);
                    }
                }
            }

            let (r1, r2) = {
                let a = t["edge_resources"].as_array();
                (
                    a.and_then(|a| a.get(0)).and_then(Value::as_str).and_then(res_repr),
                    a.and_then(|a| a.get(1)).and_then(Value::as_str).and_then(res_repr),
                )
            };

            json!([
                terrain_repr(t["terrain"].as_str().unwrap_or("water")),
                t["gate"].as_i64().unwrap_or(0).clamp(0, 15) as u8,
                r["sprite_variant"].as_u64().unwrap_or(0) as u8,
                r["river_sprite"].as_u64().map(Value::from).unwrap_or(Value::Null),
                r["transition_mask"].as_u64().unwrap_or(0) as u8,
                r["coast_or_secondary_mask"].as_u64().unwrap_or(0) as u8,
                t["owner_border_mask"].as_u64().unwrap_or(0) as u8,
                t["city_border_mask"].as_u64().unwrap_or(0) as u8,
                nation_or_null(&t["owner_nation"], nations_count),
                nation_or_null(&t["secondary_owner_nation"], nations_count),
                nation_or_null(&t["former_owner_nation"], nations_count),
                flag_bits(t["flags"].as_str().unwrap_or("")),
                dev["surface"].as_u64().unwrap_or(0) as u8,
                dev["extractive"].as_u64().unwrap_or(0) as u8,
                r1.map(Value::from).unwrap_or(Value::Null),
                r2.map(Value::from).unwrap_or(Value::Null),
                dir_bits(t["transport_links"].as_str().unwrap_or("")),
                dir_bits(t["pending_rail_links"].as_str().unwrap_or("")),
                fort,
                stage,
                linked,
                r1.map(|_| vis).unwrap_or(false),
                r2.map(|_| vis).unwrap_or(false),
            ])
        })
        .collect();

    json!({
        "w": WIDTH,
        "h": HEIGHT,
        "topology": topology,
        "nations": nations_count,
        "human": human,
        "active": active,
        "tiles": rows,
    })
}
