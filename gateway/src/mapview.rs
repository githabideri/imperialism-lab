//! Compact map read model for the browser and agents.
//!
//! Built from the serialized upstream `MapMgr` (the one authoritative
//! representation) — a 108x60 grid of per-tile essentials: terrain, owner,
//! province. No rendering data, no rule state.

use serde_json::{Value, json};

pub const WIDTH: u16 = 108;
pub const HEIGHT: u16 = 60;

pub fn build_map_view(snapshot: &Value) -> Value {
    let tiles = snapshot["map"]["tiles"]
        .as_array()
        .cloned()
        .unwrap_or_default();
    let compact: Vec<Value> = tiles
        .iter()
        .enumerate()
        .map(|(i, t)| {
            json!({
                "i": i,
                "x": (i as u16) % WIDTH,
                "y": (i as u16) / WIDTH,
                "terrain": t["terrain"].as_str().unwrap_or("unknown"),
                "owner": t["owner_nation"].as_i64(),
                "province": t["province"].as_i64(),
                "city": t["flags"].as_str().map(|f| f.contains("CITY_MARKER")).unwrap_or(false),
                "depot": t["flags"].as_str().map(|f| f.contains("DEPOT")).unwrap_or(false),
                "port": t["flags"].as_str().map(|f| f.contains("PORT")).unwrap_or(false),
                "fortified": t["flags"]
                    .as_str()
                    .map(|f| f.contains("PROVINCE_CAPITAL_FORTIFICATION"))
                    .unwrap_or(false),
                "base": t["flags"].as_str().map(|f| f.contains("BASE_TRANSPORT")).unwrap_or(false),
            })
        })
        .collect();
    json!({
        "width": WIDTH,
        "height": HEIGHT,
        "tiles": compact,
    })
}
