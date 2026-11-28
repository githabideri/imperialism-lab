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


// --- unit layer (decompiled ui/strategic_map/units.rs, verbatim rules) ---

const CIVILIAN_SPRITE_CLASS: [u8; 9] = [2, 3, 1, 6, 0, 7, 5, 4, 8];

fn civilian_kind_retail(s: &str) -> Option<u8> {
    let v = match s {
        "miner" => 0,
        "prospector" => 1,
        "farmer" => 2,
        "forester" => 3,
        "engineer" => 4,
        "rancher" => 5,
        "fisherman" => 6,
        "developer" => 7,
        "driller" => 8,
        _ => return None,
    };
    Some(v)
}

fn is_garrison_filler(s: &str) -> bool {
    matches!(s, "minutemen" | "militia" | "conscripts")
}

fn army_count_bucket(displayed: u64) -> u8 {
    match displayed {
        0 => 0,
        1..=5 => 1,
        6..=10 => 2,
        _ => 3,
    }
}

fn fleet_atlas_variant(state: &Value, nation: u8) -> u8 {
    let row = state["technology"]["research_status_by_nation"]
        .as_array()
        .and_then(|a| a.get(nation as usize));
    let not_started = |tech: &str| {
        row.and_then(|r| r[tech].as_str()).unwrap_or("not_started") == "not_started"
    };
    if !not_started("marine_engineering") {
        2
    } else if !not_started("advanced_iron_working") {
        1
    } else {
        0
    }
}

fn owner_flag_slot(owner: Option<u64>) -> u8 {
    match owner {
        Some(o) if o < 7 => o as u8,
        _ => 7,
    }
}

/// Civilian pose: 0 = idle, 1 = animated (work order, own nation),
/// 2 = working (decompiled civilian_pose without selection).
fn civilian_pose(order: &Value, foreign: bool) -> u8 {
    let is_work = order.as_object().is_some();
    let is_nonwork = matches!(order.as_str(), Some("done") | Some("redeploy"));
    if is_nonwork {
        2
    } else if is_work && !foreign {
        1
    } else if is_work {
        2
    } else {
        0
    }
}


/// Read model for the retail ocean detail view (decompiled
/// ocean_raster.rs / ocean_view.rs): the ocean routes (already in
/// doubled-column / row space) and the sea zones with their display
/// names and anchor tiles. Pure observation, like `build_map_render`.
pub fn build_ocean_view(state: &Value) -> Value {
    let ocean = &state["ocean"];
    let mut routes: Vec<Value> = Vec::new();
    if let Some(rs) = ocean["routes"].as_array() {
        for r in rs {
            routes.push(json!([
                r["start_column"].as_i64().unwrap_or(0),
                r["start_row"].as_i64().unwrap_or(0),
                r["end_column"].as_i64().unwrap_or(0),
                r["end_row"].as_i64().unwrap_or(0),
            ]));
        }
    }
    let mut zones: Vec<Value> = Vec::new();
    if let Some(zs) = ocean["zones"].as_array() {
        for (i, z) in zs.iter().enumerate() {
            for v in z.as_object().unwrap().values() {
                zones.push(json!({
                    "i": i,
                    "display_name": v.get("display_name").and_then(Value::as_str).unwrap_or(""),
                    "port_tile": v.get("port_tile").and_then(Value::as_i64),
                    "active_tile": v.get("active_tile").and_then(Value::as_i64),
                }));
                break;
            }
        }
    }
    let mut prov_city: Vec<Value> = Vec::new();
    if let Some(ps) = state["map"]["provinces"].as_array() {
        for (i, p) in ps.iter().enumerate() {
            if let Some(ct) = p.get("city_tile").and_then(Value::as_u64) {
                prov_city.push(json!([i, ct]));
            }
        }
    }
    json!({
        "routes": routes,
        "zones": zones,
        "prov_city": prov_city,
    })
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

            // F07: viewer-relative. The development level and the
            // resource ids ride the payload only when the resource is
            // visible to this player; an undiscovered deposit must not
            // be inferable from the tile row (the retail map draws
            // nothing at a hidden deposit).
            let (s_val, e_val) = if vis {
                (Value::from(dev["surface"].as_u64().unwrap_or(0) as u8),
                 Value::from(dev["extractive"].as_u64().unwrap_or(0) as u8))
            } else {
                (Value::Null, Value::Null)
            };
            let (r1_val, r2_val) = if vis {
                (r1.map(Value::from).unwrap_or(Value::Null),
                 r2.map(Value::from).unwrap_or(Value::Null))
            } else {
                (Value::Null, Value::Null)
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
                s_val,
                e_val,
                r1_val,
                r2_val,
                dir_bits(t["transport_links"].as_str().unwrap_or("")),
                dir_bits(t["pending_rail_links"].as_str().unwrap_or("")),
                fort,
                stage,
                linked,
                r1.map(|_| vis).unwrap_or(false),
                r2.map(|_| vis).unwrap_or(false),
                t["province"].as_u64(),
                (t["action"].as_i64() == Some(-1)).then_some(Value::Null)
                    .unwrap_or_else(|| t["action"].clone()),
                t["per_tile_visited"].as_i64().unwrap_or(0).clamp(0, 15) as u8,
            ])
        })
        .collect();

    // --- armies (province-garrison badges; units.rs army_badge_on_tile) ---
    let mut armies: Vec<Value> = Vec::new();
    {
        let mut by_province: std::collections::HashMap<u64, (u64, u64)> =
            std::collections::HashMap::new();
        if let Some(mu) = state["military_units"].as_object() {
            for (_, u) in mu {
                if let Some(p) = u["stationed_province"].as_u64() {
                    let e = by_province.entry(p).or_insert((0, 0));
                    e.0 += 1;
                    let kind = u["unit_type"].as_str().unwrap_or("");
                    if !is_garrison_filler(kind) {
                        e.1 += 1;
                    }
                }
            }
        }
        for (i, t) in tiles.iter().enumerate() {
            let flags = flag_bits(t["flags"].as_str().unwrap_or(""));
            if flags & 3 == 0 || t["gate"].as_i64().unwrap_or(0) == 0 {
                continue;
            }
            let Some(p) = t["province"].as_u64() else {
                continue;
            };
            let Some((present, displayed)) = by_province.get(&p) else {
                continue;
            };
            if *present == 0 {
                continue;
            }
            let prov = provinces.get(p as usize);
            let fort = prov.map(|p| fort_level(&p["fort_level"])).unwrap_or(0);
            let owner = t["owner_nation"].as_u64().filter(|o| *o < nations_count as u64);
            armies.push(json!([
                i,
                army_count_bucket(*displayed),
                owner_flag_slot(owner),
                fort,
                t["per_tile_visited"].as_i64().unwrap_or(0).clamp(0, 15) as u8,
            ]));
        }
    }

    // --- naval markers (water tiles with a 0..18 action frame) ---
    let mut navals: Vec<Value> = Vec::new();
    for (i, t) in tiles.iter().enumerate() {
        if terrain_repr(t["terrain"].as_str().unwrap_or("water")) != 5 {
            continue;
        }
        if let Some(a) = t["action"].as_i64() {
            if (0..18).contains(&a) {
                navals.push(json!([i, a as u16]));
            }
        }
    }

    // --- civilians (chain-head per tile; units.rs civilian_on_tile) ---
    let mut civilians: Vec<Value> = Vec::new();
    {
        let civs = state["civilian_units"].as_object();
        let mut head: std::collections::HashMap<u64, u64> = std::collections::HashMap::new();
        if let Some(stack) = state["civilian_stack_order"].as_array() {
            for idv in stack {
                let Some(id) = idv.as_u64() else {
                    continue;
                };
                let Some(u) = civs.and_then(|c| c.get(&id.to_string())) else {
                    continue;
                };
                let Some(tile) = u["location"]["OnMap"].as_u64() else {
                    continue;
                };
                head.entry(tile).or_insert(id);
            }
        }
        for (i, t) in tiles.iter().enumerate() {
            if terrain_repr(t["terrain"].as_str().unwrap_or("water")) == 5 {
                continue;
            }
            let owner_raw = t["owner_nation"].as_u64().unwrap_or(u64::MAX);
            let owner = (owner_raw < nations_count as u64).then_some(owner_raw);
            // decomp civilian_tile_is_visible
            let visible = match owner {
                None => false,
                Some(o) if o < 7 => o == active as u64,
                Some(_) => true,
            };
            if !visible {
                continue;
            }
            let Some(id) = head.get(&(i as u64)) else {
                continue;
            };
            let Some(u) = civs.and_then(|c| c.get(&id.to_string())) else {
                continue;
            };
            if u["registered"].as_bool().unwrap_or(false) {
                continue;
            }
            let Some(kind) = civilian_kind_retail(u["unit_type"].as_str().unwrap_or("")) else {
                continue;
            };
            let unit_owner = u["owner_nation"].as_u64().unwrap_or(u64::MAX);
            let foreign = unit_owner != active as u64;
            let pose = civilian_pose(&u["order"], foreign);
            let badge = foreign
                .then(|| owner_flag_slot((unit_owner < nations_count as u64).then_some(unit_owner)));
            civilians.push(json!([
                i,
                kind,
                CIVILIAN_SPRITE_CLASS[kind as usize],
                pose,
                badge.map(Value::from).unwrap_or(Value::Null),
                foreign as u8,
            ]));
        }
    }

    // viewer = the active major nation (retail shows the active nation's
    // map); fall back to the human major when the phase nation is a minor.
    let viewer = (active < 7).then_some(active).unwrap_or(human);
    let variant = fleet_atlas_variant(state, viewer);

    json!({
        "w": WIDTH,
        "h": HEIGHT,
        "topology": topology,
        "nations": nations_count,
        "human": human,
        "active": active,
        "viewer": viewer,
        "fleet_atlas": 1380 + viewer as u16 + variant as u16 * 7,
        "ocean_fleet_atlas": 1401 + viewer as u16 + variant as u16 * 7,
        "tiles": rows,
        "units": {
            "army": armies,
            "naval": navals,
            "civilian": civilians,
        },
    })
}
