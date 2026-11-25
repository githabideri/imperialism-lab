//! Compact map read model for the browser and agents.
//!
//! Built from the serialized upstream `MapMgr` (the one authoritative
//! representation) — a 108x60 grid of per-tile essentials: terrain,
//! owner, province. No rendering data, no rule state.
//!
//! Resource visibility is **viewer-relative**: the retail rules track,
//! per tile, which major nations may see its resource information
//! (`development.resource_visible_to_majors`, set when the resource is
//! discovered/developed). The map view exposes only the resources
//! visible to the requesting nation; a tile with an undiscovered
//! deposit reports exactly that — no hidden values leak through the
//! API (the same rule must hold in the browser and agent views).

use serde_json::{Value, json};

pub const WIDTH: u16 = 108;
pub const HEIGHT: u16 = 60;

pub fn build_map_view(snapshot: &Value, human: u8) -> Value {
    let tiles = snapshot["map"]["tiles"]
        .as_array()
        .cloned()
        .unwrap_or_default();
    let compact: Vec<Value> = tiles
        .iter()
        .enumerate()
        .map(|(i, t)| {
            let dev = t.get("development");
            let visible = dev
                .and_then(|d| d.get("resource_visible_to_majors"))
                .and_then(|a| a.get(usize::try_from(human).unwrap_or(usize::MAX)))
                .and_then(Value::as_bool)
                .unwrap_or(false);
            // Both edge slots share the tile-level visibility flag.
            let resources: Vec<Value> = if visible {
                t.get("edge_resources")
                    .and_then(Value::as_array)
                    .map(|arr| {
                        arr.iter()
                            .filter_map(|v| v.as_str().map(|n| Value::String(n.to_owned())))
                            .collect()
                    })
                    .unwrap_or_default()
            } else {
                Vec::new()
            };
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
                "resources": resources,
                "dev": {
                    "surface": dev.and_then(|d| d.get("surface")).and_then(Value::as_i64),
                    "extractive": dev.and_then(|d| d.get("extractive")).and_then(Value::as_i64),
                },
                "river": t["river"].is_object(),
            })
        })
        .collect();
    json!({
        "width": WIDTH,
        "height": HEIGHT,
        "tiles": compact,
    })
}
