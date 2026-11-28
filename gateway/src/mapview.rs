//! Readable map read model for the browser and agents.
//!
//! Built from the serialized upstream `MapMgr` (the one authoritative
//! representation) — a 108x60 grid of per-tile facts: terrain, owner,
//! province, development, resources, transport, towns and units, plus
//! display-derived adjacency masks (coast/border) computed with the core's
//! own odd-row six-neighbor geometry (the same display-port the capital
//! footprint uses). The browser projects the grid (staggered rows) and
//! draws these masks; it never derives adjacency itself.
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

/// Retail direction bits (HexDirection::bit): NE=1, E=2, SE=4, SW=8, W=16,
/// NW=32. The six neighbor deltas per row parity, in that bit order —
/// identical to `MapGeometry::neighbor` (map_geometry.rs, pin a46830297)
/// and to the original detail view's staggered projection (odd rows
/// shifted half a tile to the right).
const NEIGHBOR_DELTAS_EVEN: [(i32, i32); 6] = [
    (-1, 0), // NE
    (0, 1), //  E
    (1, 0), //  SE
    (1, -1), // SW
    (0, -1), // W
    (-1, -1), // NW
];
const NEIGHBOR_DELTAS_ODD: [(i32, i32); 6] = [
    (-1, 1), // NE
    (0, 1), //  E
    (1, 1), //  SE
    (1, 0), //  SW
    (0, -1), // W
    (-1, 0), //  NW
];

/// The neighbors of tile index `i`, as (direction bit, neighbor index).
/// Horizontal wrap matches `MapTopology::Wrapping`; out-of-range (top/bottom
/// edge) neighbors are reported as `u16::MAX`, which callers reject against
/// the tile list. The deltas mirror `MapGeometry::neighbor` (map_geometry.rs,
/// pin a46830297) in the retail direction-bit order, and the same staggered
/// layout the original detail view projects.
pub fn neighbors6(i: u16) -> [(u8, u16); 6] {
    let row = i as i32 / WIDTH as i32;
    let col = i as i32 % WIDTH as i32;
    let deltas = if row & 1 == 1 {
        &NEIGHBOR_DELTAS_ODD
    } else {
        &NEIGHBOR_DELTAS_EVEN
    };
    let mut out = [(0u8, 0u16); 6];
    for (k, &(dr, dc)) in deltas.iter().enumerate() {
        let nr = row + dr;
        let nc = (col + dc).rem_euclid(WIDTH as i32);
        let inside = (0..HEIGHT as i32).contains(&nr);
        out[k] = (1u8 << k, if inside { (nr * WIDTH as i32 + nc) as u16 } else { u16::MAX });
    }
    out
}

fn is_water(t: &Value) -> bool {
    t["terrain"] == json!("water")
}

/// Display-port of the tile-level adjacency facts: for each of the six
/// directions (retail bit order), whether the neighbor is (a) across a
/// land/water boundary and (b) owned by a different claimed nation.
/// Pure: reads only the serialized tile table.
fn adjacency_masks(tiles: &[Value], nations_count: u8) -> (Vec<u8>, Vec<u8>) {
    let mut coast = vec![0u8; tiles.len()];
    let mut border = vec![0u8; tiles.len()];
    for (i, t) in tiles.iter().enumerate() {
        let i_water = is_water(t);
        let i_owner = t["owner_nation"].as_u64().unwrap_or(u64::MAX) as u8;
        let i_claimed = i_owner < nations_count;
        for (bit, n) in neighbors6(i as u16) {
            let n = n as usize;
            if n >= tiles.len() || n == i {
                continue;
            }
            let n_water = is_water(&tiles[n]);
            if i_water != n_water {
                coast[i] |= bit;
            }
            let n_owner = tiles[n]["owner_nation"].as_u64().unwrap_or(u64::MAX) as u8;
            if !i_water
                && !n_water
                && i_claimed
                && n_owner < nations_count
                && i_owner != n_owner
            {
                border[i] |= bit;
            }
        }
    }
    (coast, border)
}

fn flags_of(t: &Value) -> &str {
    t["flags"].as_str().unwrap_or("")
}

pub fn build_map_view(snapshot: &Value, human: u8) -> Value {
    let tiles = snapshot["map"]["tiles"]
        .as_array()
        .cloned()
        .unwrap_or_default();
    let topology = snapshot["map"]["topology"]
        .as_str()
        .unwrap_or("wrapping")
        .to_owned();
    // Claimed owners are 0..nations_count (majors + minors in the state);
    // anything higher is the unclaimed sentinel space.
    let nations_count = snapshot["nations"]["majors"]
        .as_object()
        .map(|m| m.len())
        .unwrap_or(7)
        .saturating_add(snapshot["nations"]["minors"].as_object().map(|m| m.len()).unwrap_or(0))
        .min(u8::MAX as usize) as u8;

    // Town markers by tile (majors and minors), with owner for coloring.
    let mut town_by_tile: std::collections::HashMap<u64, Value> = std::collections::HashMap::new();
    for (table, is_major) in [
        (snapshot.pointer("/nations/majors"), true),
        (snapshot.pointer("/nations/minors"), false),
    ] {
        let Some(majors) = table.and_then(Value::as_object) else {
            continue;
        };
        for (nation, entry) in majors {
            let Some(towns) = entry.get("towns").and_then(Value::as_object) else {
                continue;
            };
            for (tile, t) in towns {
                let tile = tile.parse::<u64>().unwrap_or(0);
                let name = t["name"].as_str().unwrap_or("").to_owned();
                let owner: u8 = nation.parse().unwrap_or(u8::MAX);
                // Majors' towns win over minors' if both ever point at a
                // tile; a named marker wins over a nameless one.
                let cur = town_by_tile.get(&tile).cloned();
                let better = match cur {
                    None => true,
                    Some(c) => {
                        let cur_named = !c["name"].as_str().unwrap_or("").is_empty();
                        let new_named = !name.is_empty();
                        (new_named && !cur_named)
                            || (new_named == cur_named && is_major
                                && !c["major"].as_bool().unwrap_or(false))
                    }
                };
                if better {
                    town_by_tile.insert(tile, json!({
                        "name": name,
                        "owner": owner,
                        "major": is_major,
                    }));
                }
            }
        }
    }

    // Units by tile. Civilians carry a tile location; military units sit
    // in provinces (no tile in this engine), so the map shows civilians.
    // F07: viewer-relative: only the player's own civilian units are
    // listed (the original's strategic map shows no foreign civilians).
    let mut civ_by_tile: std::collections::HashMap<u64, Vec<Value>> = std::collections::HashMap::new();
    if let Some(units) = snapshot["civilian_units"].as_object() {
        for (id, u) in units {
            if u["owner_nation"].as_u64() != Some(human as u64) {
                continue;
            }
            if u["location"]["OnMap"].is_null() {
                continue;
            }
            let tile = u["location"]["OnMap"].as_u64().unwrap_or(0);
            civ_by_tile
                .entry(tile)
                .or_default()
                .push(json!({"unit": id.parse::<u64>().unwrap_or(0),
                             "type": u["unit_type"].as_str().unwrap_or("?"),
                             "owner": u["owner_nation"].as_u64().unwrap_or(u64::MAX)}));
        }
    }

    let (coast, border) = adjacency_masks(&tiles, nations_count);

    let mut compact: Vec<Value> = Vec::with_capacity(tiles.len());
    for (i, t) in tiles.iter().enumerate() {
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
        let owner_raw = t["owner_nation"].as_u64().unwrap_or(u64::MAX) as u8;
        let owner_val: Option<Value> =
            (owner_raw < nations_count).then_some(Value::from(owner_raw));
        let railway = {
            let links = t["transport_links"].as_str().unwrap_or("");
            let pending = t["pending_rail_links"].as_str().unwrap_or("");
            !links.is_empty() || !pending.is_empty()
        };
        let town = town_by_tile.get(&(i as u64)).cloned();
        let units = civ_by_tile.get(&(i as u64)).cloned();
        compact.push(json!({
            "i": i,
            "x": (i as u16) % WIDTH,
            "y": (i as u16) / WIDTH,
            "terrain": t["terrain"].as_str().unwrap_or("unknown"),
            "owner": owner_val,
            "province": t["province"].as_i64(),
            "city": flags_of(t).contains("CITY_MARKER"),
            "depot": flags_of(t).contains("DEPOT"),
            "port": flags_of(t).contains("PORT"),
            "fortified": flags_of(t).contains("PROVINCE_CAPITAL_FORTIFICATION"),
            "base": flags_of(t).contains("BASE_TRANSPORT"),
            "railway": railway,
            "river": !t["rendering"]["river_sprite"].is_null(),
            "coast": coast[i],
            "border": border[i],
            "resources": resources,
            // F07: the development figures are visible only on tiles
            // whose resource this player can see.
            "dev": json!({
                "surface": if visible {
                    dev.and_then(|d| d.get("surface")).and_then(Value::as_i64)
                } else {
                    None
                },
                "extractive": if visible {
                    dev.and_then(|d| d.get("extractive")).and_then(Value::as_i64)
                } else {
                    None
                },
            }),
            "town": town,
            "units": units,
        }));
    }

    // Nation labels: one entry per major, at the centroid of its owned
    // land tiles (staggered coordinates: odd rows sit half a tile right).
    let mut label_sums: [(i64, i64, i64); 7] = [(0, 0, 0); 7];
    for (i, t) in tiles.iter().enumerate() {
        if is_water(t) {
            continue;
        }
        let o = t["owner_nation"].as_u64().unwrap_or(u64::MAX);
        if o < 7 {
            let row = (i / WIDTH as usize) as i64;
            let col = (i % WIDTH as usize) as i64;
            let x = col * 2 + row % 2; // half-tile units
            label_sums[o as usize].0 += x;
            label_sums[o as usize].1 += row * 2; // half-tile units
            label_sums[o as usize].2 += 1;
        }
    }
    let nations = (0..7i64)
        .map(|o| {
            let (sx, sy, n) = label_sums[o as usize];
            let label_val: Option<Value> = (n > 0).then(|| {
                // Returned in tile units (the browser's staggered
                // projection: odd rows shifted half a tile right).
                let mut m = serde_json::Map::new();
                m.insert("x".into(), Value::from((sx / n.max(1) + 1) as f64 / 2.0));
                m.insert("y".into(), Value::from((sy / n.max(1) + 1) as f64 / 2.0));
                Value::Object(m)
            });
            let home_tile_val: Option<u64> =
                snapshot
                    .pointer(&format!("/nations/majors/{o}/common/home_tile"))
                    .and_then(Value::as_u64);
            json!({
                "id": o,
                "name": nation_name_json(o),
                "owned_tiles": n,
                "label": label_val,
                "home_tile": home_tile_val,
            })
        })
        .collect::<Vec<_>>();

    json!({
        "width": WIDTH,
        "height": HEIGHT,
        "topology": topology,
        "human_nation": human,
        "nations": nations,
        "tiles": compact,
    })
}

fn nation_name_json(id: i64) -> String {
    crate::observation::nation_name(id).to_owned()
}
