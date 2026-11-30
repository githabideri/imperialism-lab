//! Game session: the single authoritative core state, serialized mutation
//! (revision + replay cache), phase gating, and a bounded event log.

use std::collections::{HashMap, VecDeque};
use std::sync::{Arc, Mutex};

use axum::http::StatusCode;
use imperialism_formats::RetailAssets;
use imperialism_core::{
    MajorNationId, MinorNationId, NationId, PhaseCode, TradeCommodity, TurnStop,
    capital_site_report, confirm_capital_site, enter_strategic_map_without_capital_selection,
    validate_capital_site_selection, ArmyIdleOrderMode, ArmyOrderIssue, CitySiteError,
    CivilianOrderRejection, CivilianTileAction, CivilianUnitId, DiplomacyGrant, DiplomacyPolicy,
    GameState, MilitaryUnitId, NavalAggression, NavyOrder, OceanZoneId, PlayerTradeOrder, TileId,
    TradePolicyScore, ProvinceId, TaskForceId, TaskForceTarget, Technology, TechnologyResearchStatus,
    ArmyActionRejection, ArmyMapClickOutcome, ArmyMapCursorState, BattleSide, HoverAction,
    TacticalHex,
};
use serde_json::{Value, json};

/// The per-major interior-minister planning records a lab checkpoint
/// carries (one entry per major the state carries).
type InteriorPlanningItems =
    Vec<(i32, i16, Option<imperialism_core::ProductionTable<i16>>)>;

use crate::commands::{ActionKind, CommandRequest, DiplomacyOrderKind, TradeOrderKind};
use crate::observation::{self, phase_of};

const EVENT_CAP: usize = 1024;
const REPLAY_CAP: usize = 4096;

fn env_str_or(key: &str, default: &str) -> String {
    std::env::var(key).unwrap_or_else(|_| default.to_owned())
}

fn env_flag(key: &str) -> bool {
    matches!(std::env::var(key).as_deref(), Ok("1") | Ok("true") | Ok("yes"))
}

/// The opaque ID wrappers (ShipId, TaskForceId, AdmiralId) carry `pub(crate)`
/// internals, so the gateway reads their numeric value through their own
/// transparent serde form (a plain integer), never a field.
fn id_u64<T: serde::Serialize>(id: T) -> u64 {
    serde_json::to_value(id).ok().and_then(|v| v.as_u64()).unwrap_or(0)
}

#[derive(Clone)]
pub struct GameSession {
    token: Arc<Mutex<String>>,
    /// Retail string tables (name pools, headlines, news templates).
    /// Shared, read-only.
    assets: Arc<RetailAssets>,
    core: Arc<Mutex<Core>>,
}

struct Core {
    state: GameState,
    /// The player's nation in the current game. Lives inside the locked
    /// core so a `new_game`/checkpoint-load can replace the whole session
    /// identity atomically.
    human: MajorNationId,
    seed: u32,
    /// The last stop the turn driver returned (or `None` right after boot).
    /// The phase code lags the stop, so this is the fine-grained decision
    /// signal for observations.
    last_stop: Option<String>,
    /// True while the human capital is still to be chosen: set at new-game
    /// time when the difficulty requires a capital site (retail's dialog
    /// cannot be closed there), cleared by confirm/skip, and never set for
    /// restored mid-game states. While open, `advance` is refused: the
    /// core's advance_turn() is not a no-op in this state - it advances
    /// the turn and leaves the home marker on the generated candidate
    /// tile, so the first finish_player_orders panics in the
    /// resource-yield rebuild and poisons the session (measured 2026-11-25
    /// on the standard fixture: water candidate, session dead).
    /// The observation shows "CapitalSelection" while the driver's phase
    /// code has already moved on, so no phase-code test can catch this;
    /// the flag is the gateway's own knowledge of the pending decision.
    capital_selection_open: bool,
    /// Set after a core panic inside a battle resolver: the state is unknown
    /// from here on; further mutations are refused instead of risking another
    /// panic on corrupted state.
    poisoned: bool,
    revision: u64,
    /// F12: the session (generation) id. Rotated on every replacement
    /// (new game / checkpoint load), which resets the revision to 0;
    /// the pair (session_id, revision) is therefore a unique position
    /// in the game's history and lets a client detect that the game it
    /// last observed has been replaced, not merely advanced.
    session_id: u64,
    events: VecDeque<Value>,
    seq: u64,
    replay_order: Vec<String>,
    // request_id -> (fingerprint, revision, exact response body).
    // F16: an idempotent replay returns the original outcome — the
    // exact body and revision the first run produced — not a
    // reconstruction.
    replay: HashMap<String, (u64, u64, Value)>,
    /// The campaign's terminal outcome, set the first time the turn driver
    /// reaches a terminal stop (victory / player_eliminated /
    /// great_power_loss) and kept until the next new_game or checkpoint
    /// load. (kind, reason, phase_code_at_occurrence, state_snapshot,
    /// game_score_snapshot): the phase at the stop is what disambiguates
    /// the council paths from the elimination paths (measured in the core's
    /// turn machine: elimination win/loss stop at ELIMINATION, the council
    /// win/lose stops at TOP_TEN_SCORES / OPENING_CINEMATIC, the pressure
    /// loss at DEAL_BOOK). The snapshots are taken at the moment of the
    /// first terminal stop: the terminal chain reinitializes the state
    /// (the original's end-of-game path resets to the main menu), so the
    /// readable end report must read the final state — and the final game
    /// score, computed from the final state — from here, not from the live
    /// state after the fact.
    end: Option<(String, String, i64, Value, Value)>,
}

/// The accepted-command envelope: one shape for a fresh application and
/// for an idempotent replay (the replay adds the `replayed` marker).
fn accepted_envelope(revision: u64, request_id: &str, body: Value, replayed: bool) -> Value {
    let mut env = json!({
        "status": "accepted",
        "revision": revision,
        "previous_revision": revision.saturating_sub(1),
        "request_id": request_id,
        "body": body,
    });
    if replayed {
        env["replayed"] = json!(true);
    }
    env
}

/// F12/R04: the session identity of a FRESH boot — process-unique, not
/// 0. Derived from the boot-time clock and the process id, so the small
/// counter values of any previous process can never match this one:
/// a stale browser tab still holding the pre-restart (session_id,
/// revision) pair gets `409 stale_session` on its next command after a
/// restart, and re-observes instead of mutating the new game. The first
/// game replacement increments it further.
///
/// The value is kept below 2^53 (JS Number.MAX_SAFE_INTEGER). The id is
/// only ever *compared* and *echoed* by the browser (never arithmetised),
/// so exact integer round-trip through JSON is all it needs; but a value
/// past 2^53 is rounded by the page\u{2019}s number field, so every command
/// carrying the rounded id 409\u2019d and the R04 (session, revision) key
/// could never be held client-side. The millisecond clock plus the pid
/// keeps it process-unique (a later process has a later clock, and same-
/// millisecond boots differ by pid) while staying well inside the safe
/// range; in-process replacement only ever adds a small counter.
fn boot_session_id() -> u64 {
    let now_ms = std::time::SystemTime::now()
        .duration_since(std::time::UNIX_EPOCH)
        .map(|d| d.as_millis() as u64)
        .unwrap_or(0);
    let pid = std::process::id() as u64;
    let raw = now_ms ^ pid.wrapping_mul(0x9E37_79B9);
    // Mask to 2^53-1: exact in a JS number, and the mask is a no-op for
    // realistic clock_ms (< 2^41) and pid products (< 2^49).
    raw & 0x0001_FFFF_FFFF_FFFF
}

/// A single command application under the session lock.
enum ApplyOutcome {
    /// The command was applied; the value is the response body and the
    /// revision is the session's new one.
    Applied(Value),
    /// An idempotent replay: the value is the exact body and the exact
    /// revision the original run produced.
    Replayed { revision: u64, body: Value },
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
            // Only the player's own workers: the move flow picks them up,
            // and foreign units were leaking into the panel (2026-11-25).
            if u["owner_nation"].as_u64() != Some(c.human.get() as u64) {
                continue;
            }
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
                // The order passes through verbatim: idle serializes as
                // the string "idle", an active work order as its own
                // object ({"lay_rail": {"segment": ..., "turns": n}}) so
                // the UI can show the kind, the remaining turns and its
                // cancel. as_str() collapsed both to "?" and the work
                // panel could not tell an active worker from an idle one.
                "order": u["order"].clone(),
            }));
        }
    }
    out.sort_by_key(|v| v["unit"].as_str().unwrap_or("").to_owned());
    json!({"civilians": out, "count": out.len()})
}

/// GET /v1/games/local/provinces — read-only view of the province table:
/// the city-tile binding, fort level, owner and development stage. This is
/// the verification surface for capital placement and the city economy.
/// Read-only: no RNG, no mutation.
pub fn provinces(&self) -> Value {
    let c = self.core.lock().unwrap_or_else(|e| e.into_inner());
    let snap = serde_json::to_value(&c.state).unwrap_or_else(|_| json!({}));
    let mut out: Vec<Value> = Vec::new();
    if let Some(arr) = snap["map"]["provinces"].as_array() {
        for (i, p) in arr.iter().enumerate() {
            out.push(json!({
                "province": i,
                "name": p["name"].as_str().unwrap_or(""),
                "owner": p["owner"].as_u64(),
                "city_tile": p["city_tile"].as_u64(),
                // FortLevel serializes as a snake_case string ("none"/"one"/...);
                // pass it through verbatim.
                "fort_level": p.get("fort_level").cloned().unwrap_or(serde_json::Value::Null),
                "development": p["development_stage"].as_u64(),
                "linked_tile_count": p["linked_tiles"].as_array().map(|a| a.len()).unwrap_or(0),
            }));
        }
    }
    json!({"provinces": out, "count": out.len()})
}

/// GET /v1/games/local/city-orders — the full retail order vocabulary with
/// each row's current quantity and the core's own legal limit (maximum
/// producible count and which resource binds it). Read-only: the limit and
/// quantity queries are pure computations over state, no RNG, no mutation.
pub fn city_orders(&self) -> Value {
    let c = self.core.lock().unwrap_or_else(|e| e.into_inner());
    let nation = c.human;
    // One shared snapshot for the ship-slot and university gates: both
    // read capability tables that only exist in the serialized state.
    let snap = serde_json::to_value(&c.state).unwrap_or_else(|_| json!({}));
    let mut rows: Vec<Value> = Vec::new();
    for name in crate::commands::ALL_ORDER_NAMES {
        let Some(id) = crate::commands::city_order_ref(name) else {
            continue;
        };
        let limit = c.state.city_order_limit(nation, id);
        // The advanced ship slots read limit 10000 in the core until a
        // ship type is unlocked into them; present those as locked so the
        // UI/agents do not treat a no-op order slot as available.
        let (limit, constraint) = if name.starts_with("ship:") {
            if ship_slot_locked(&snap, nation.get(), name) {
                (0i16, "Locked".to_owned())
            } else {
                (limit.maximum, format!("{:?}", limit.constraint))
            }
        } else if let Some(kind) = name.strip_prefix("civilian_recruit:") {
            // The retail university dialog binds exactly seven specialist
            // kinds; other recruit kinds are not ordinary player action
            // (the developer is a diplomatic reward; manual pp.23/28).
            if !university_recruitable(kind) {
                (0i16, "NotUniversity".to_owned())
            } else if !university_kind_open(&snap, nation.get(), kind) {
                (0i16, "CapabilityLocked".to_owned())
            } else {
                (limit.maximum, format!("{:?}", limit.constraint))
            }
        } else {
            (limit.maximum, format!("{:?}", limit.constraint))
        };
        let (label, description) = crate::economy::order_card(name);
        rows.push(json!({
            "order": name,
            "label": label,
            "description": description,
            "quantity": c.state.city_order_quantity(nation, id),
            "limit": limit,
            "constraint": constraint,
            "constraint_phrase": crate::economy::constraint_phrase(&constraint),
        }));
    }
    json!({"orders": rows, "count": rows.len()})
}

    /// GET /v1/games/local/capital-preview?tile=N — the retail
    /// `TPlaceCityDialog` flow as a pure inspection: validate the
    /// candidate, then compute the site report. No mutation, no RNG
    /// draw: any number of previews leaves the game bit-for-bit
    /// unchanged; committing is the separate `confirm_capital_site`
    /// command, which re-validates against the live state.
    pub fn capital_preview(&self, tile: u16) -> Result<Value, (StatusCode, Value)> {
        let c = self.core.lock().unwrap_or_else(|e| e.into_inner());
        let tile = match TileId::try_new(tile) {
            Some(t) => t,
            None => {
                return Err((
                    StatusCode::UNPROCESSABLE_ENTITY,
                    json!({"error": "validation", "detail": format!("tile {tile} out of range (0..6480)")}),
                ))
            }
        };
        let phase = phase_of(&c.state);
        let base = |legal: bool| json!({
            "tile": tile.get(),
            "legal": legal,
            "phase_code": phase,
            "phase": crate::observation::phase_name(phase),
            "revision": c.revision,
        });
        match validate_capital_site_selection(&c.state, c.human, tile) {
            Err(e) => {
                let mut doc = base(false);
                // Player-facing sentence, not the engine's variant name
                // (M07: no raw language in the player view); the raw code
                // stays available in the diagnostics view.
                doc["reason"] = json!(match &e {
                    CitySiteError::NotOwned => "this tile is not under your nation's control",
                    CitySiteError::UnsupportedTerrain => "this terrain cannot host a city",
                    CitySiteError::InvalidHomeSite => "this tile is not a valid capital site",
                });
                doc["reason_code"] = json!(format!("{e:?}"));
                Ok(doc)
            }
            Ok(site) => {
                let report = capital_site_report(&c.state, site);
                let t = tile.get();
                let mut doc = base(true);
                doc["footprint"] = json!([t].into_iter().chain(hex_neighbors(t)).collect::<Vec<_>>());
                doc["yields"] = serde_json::to_value(report.yields).unwrap_or(json!({}));
                doc["total_food"] = json!(report.total_food);
                doc["sustainable_population"] = json!(report.sustainable_population);
                doc["visible_resource_count"] = json!(report.visible_resource_count());
                doc["assumptions"] = json!("Local site estimate: the yields of this tile and its six neighbors under the current development and visibility. It is not a promise about later transport allocations, consumption, growth or events.");
                Ok(doc)
            }
        }
    }



/// GET /v1/games/local/roster — unit counts by (type, owner nation) for the
/// three unit families. Read-only view over the authoritative unit tables;
/// the outcome-verification surface for recruitment and shipbuilding.
pub fn roster(&self) -> Value {
    let c = self.core.lock().unwrap_or_else(|e| e.into_inner());
    let snap = serde_json::to_value(&c.state).unwrap_or_else(|_| json!({}));
    // F07: viewer-relative: the roster is the player's own force count,
    // not the world's (the original's army/roster screens show only
    // the player's units and fleet).
    let human = c.human.get();
    let mut civilian: serde_json::Map<String, Value> = serde_json::Map::new();
    if let Some(units) = snap["civilian_units"].as_object() {
        for u in units.values() {
            if u["owner_nation"].as_u64() != Some(human as u64) {
                continue;
            }
            let kind = u["unit_type"].as_str().unwrap_or("?").to_owned();
            let owner = u["owner_nation"].as_u64().unwrap_or(0);
            let cell = civilian
                .entry(kind)
                .or_insert_with(|| json!({}));
            if let Some(obj) = cell.as_object_mut() {
                let key = owner.to_string();
                match obj.get_mut(&key) {
                    Some(v) => {
                        let n = v.as_u64().unwrap_or(0) + 1;
                        *v = Value::from(n);
                    }
                    None => {
                        obj.insert(key, Value::from(1));
                    }
                }
            }
        }
    }
    let mut military: serde_json::Map<String, Value> = serde_json::Map::new();
    if let Some(units) = snap["military_units"].as_object() {
        for u in units.values() {
            if u["owner_nation"].as_u64() != Some(human as u64) {
                continue;
            }
            let kind = u["unit_type"].as_str().unwrap_or("?").to_owned();
            let owner = u["owner_nation"].as_u64().unwrap_or(0);
            let cell = military
                .entry(kind)
                .or_insert_with(|| json!({}));
            if let Some(obj) = cell.as_object_mut() {
                let key = owner.to_string();
                match obj.get_mut(&key) {
                    Some(v) => {
                        let n = v.as_u64().unwrap_or(0) + 1;
                        *v = Value::from(n);
                    }
                    None => {
                        obj.insert(key, Value::from(1));
                    }
                }
            }
        }
    }
    let mut ships: serde_json::Map<String, Value> = serde_json::Map::new();
    if let Some(list) = snap["ships"].as_object() {
        for s in list.values() {
            if s["nation"].as_u64() != Some(human as u64) {
                continue;
            }
            let kind = s["ship_type"].as_str().unwrap_or("?").to_owned();
            let owner = s["nation"].as_u64().unwrap_or(0);
            let cell = ships.entry(kind).or_insert_with(|| json!({}));
            if let Some(obj) = cell.as_object_mut() {
                let key = owner.to_string();
                match obj.get_mut(&key) {
                    Some(v) => {
                        let n = v.as_u64().unwrap_or(0) + 1;
                        *v = Value::from(n);
                    }
                    None => {
                        obj.insert(key, Value::from(1));
                    }
                }
            }
        }
    }
    // Merchant/other non-navy ships are not units in the fleet table: the
    // original keeps them as per-type counts on the city (they power trade
    // income, and commerce raids decrement the counts). Expose them so a
    // completed ship order is observable. Serializes as an object keyed by
    // snake_case ship-type name.
    let mut ship_fleet: serde_json::Map<String, Value> = serde_json::Map::new();
    if let Some(majors) = snap["nations"]["majors"].as_object() {
        for (nation, m) in majors {
            if nation != &human.to_string() {
                continue;
            }
            let mut per_type: serde_json::Map<String, Value> = serde_json::Map::new();
            if let Some(obj) = m["city"]["ship_order_count_by_type"].as_object() {
                for (name, count) in obj {
                    let n = count.as_i64().unwrap_or(0);
                    if n != 0 {
                        per_type.insert(name.to_owned(), Value::from(n));
                    }
                }
            } else if let Some(counts) = m["city"]["ship_order_count_by_type"].as_array() {
                const SHIP_TYPES: [&str; 14] = [
                    "no_ship", "trader", "indiaman", "frigate", "ship_of_the_line",
                    "paddlewheeler", "clipper", "raider", "ironclad",
                    "advanced_ironclad", "freighter", "armored_cruiser", "dreadnought",
                    "battlecruiser",
                ];
                for (i, count) in counts.iter().enumerate() {
                    let n = count.as_i64().unwrap_or(0);
                    if n != 0 && i < SHIP_TYPES.len() {
                        per_type.insert(SHIP_TYPES[i].to_owned(), Value::from(n));
                    }
                }
            }
            if !per_type.is_empty() {
                ship_fleet.insert(nation.to_owned(), Value::Object(per_type));
            }
        }
    }
    json!({
        "civilian": Value::Object(civilian),
        "military": Value::Object(military),
        "ships": Value::Object(ships),
        "ship_fleet": Value::Object(ship_fleet),
    })
}

/// GET /v1/games/local/armies — the land-force view. The human nation's
/// whole army roster (each unit: name, kind, province, city, and whether it
/// can legally upgrade) plus, for every province the human owns, the
/// garrison listing (the original's TGarrisonView: order, idle, militia,
/// can_upgrade), the category composition (TArmyInfoView) and the fort
/// level. Read-only; the outcome-verification surface for recruitment,
/// movement, garrison and upgrades. Distinct from the civilian tile roster
/// (a different player contract).
pub fn armies(&self) -> Value {
    let c = self.core.lock().unwrap_or_else(|e| e.into_inner());
    let snap = serde_json::to_value(&c.state).unwrap_or_else(|_| json!({}));
    let human = c.human.nation();
    let kind_name = |k: imperialism_core::MilitaryUnitKind| {
        serde_json::to_value(k)
            .ok()
            .and_then(|v| v.as_str().map(str::to_owned))
            .unwrap_or_else(|| "?".into())
    };
    // Whole-army roster (the core's own TSuperArmyRoster walk).
    let roster = c.state.army_roster_model();
    let roster_units: Vec<Value> = roster
        .units
        .iter()
        .map(|row| {
            let kind = c
                .state
                .military_unit(row.unit)
                .map(|u| kind_name(u.unit_type()))
                .unwrap_or_else(|| "?".into());
            json!({
                "unit": row.unit.get(),
                "name": row.name,
                "kind": kind,
                "province": row.province.get(),
                "city": row.city_name,
                "can_upgrade": row.can_upgrade,
            })
        })
        .collect();
    // Per-province garrison + composition + fort for owned provinces only.
    let provinces = snap["map"]["provinces"].as_array().cloned().unwrap_or_default();
    let mut per_province: Vec<Value> = Vec::new();
    for (i, p) in provinces.iter().enumerate() {
        let owner = p["owner"].as_u64();
        let prov = match imperialism_core::ProvinceId::try_new(i as u16) {
            Some(prov) => prov,
            None => continue,
        };
        // Only the human's own provinces carry an actionable garrison view.
        if owner != Some(human.get() as u64) {
            continue;
        }
        let garrison = c.state.garrison_model(prov);
        let report = c.state.army_report_model(prov);
        let units: Vec<Value> = garrison
            .units
            .iter()
            .map(|u| {
                json!({
                    "unit": u.unit.get(),
                    "name": u.name,
                    "kind": kind_name(u.kind),
                    "order": u.order,
                    "idle": u.idle,
                    "militia": u.militia,
                    "can_upgrade": u.can_upgrade,
                })
            })
            .collect();
        let composition: Vec<Value> = report
            .composition
            .iter()
            .map(|(cat, n)| {
                let cat_name = serde_json::to_value(*cat)
                    .ok()
                    .and_then(|v| v.as_str().map(str::to_owned))
                    .unwrap_or_else(|| "?".into());
                json!({"category": cat_name, "count": n})
            })
            .collect();
        per_province.push(json!({
            "province": i,
            "city": p["name"].as_str().unwrap_or(""),
            "fort_level": p.get("fort_level").cloned().unwrap_or(Value::Null),
            "garrison": units,
            "composition": composition,
        }));
    }
    json!({
        "human": human.get(),
        "roster": roster_units,
        "provinces": per_province,
        "count": roster_units.len(),
    })
}

/// GET /v1/games/local/navy — the naval view. The human nation's whole navy
/// roster (each ship: name, type, zone, its task force, whether an admiral is
/// aboard) plus, for each task force the human owns, the inspect report
/// (zone, admiral/flagship authority, composition, order, target, aggression).
/// Warships are navy units; merchant ships stay in the `ship_fleet` counts
/// (the `roster` endpoint) — they are not fleet units here. Read-only.
pub fn navy(&self) -> Value {
    let c = self.core.lock().unwrap_or_else(|e| e.into_inner());
    let human = c.human.nation();
    let kind_name = |k: imperialism_core::ShipType| {
        serde_json::to_value(k)
            .ok()
            .and_then(|v| v.as_str().map(str::to_owned))
            .unwrap_or_else(|| "?".into())
    };
    // Nation-wide ship roster (the core's own TSuperNavyRoster walk).
    let roster = c.state.navy_roster_model(imperialism_core::NavyRosterKind::Nation);
    let ships: Vec<Value> = roster
        .ships
        .iter()
        .map(|s| {
            json!({
                "ship": id_u64(s.ship),
                "name": s.name,
                "type": kind_name(s.ship_type),
                "zone": s.location.get() as u64,
                "zone_name": s.zone_name,
                "force": s.force.map(id_u64),
                "selected": s.selected,
                "has_admiral": s.has_admiral,
            })
        })
        .collect();
    // Task forces owned by the human, with their inspect reports.
    let mut forces: Vec<Value> = Vec::new();
    for (id, force) in c.state.task_forces() {
        if force.nation != human {
            continue;
        }
        let report = c
            .state
            .fleet_report_model(imperialism_core::FleetReportKind::Friendly(id))
            .and_then(|r| match r {
                imperialism_core::FleetReportModel::Friendly(f) => Some(f),
                _ => None,
            });
        let rep = match report {
            Some(f) => {
                let comp: Vec<Value> = f
                    .composition
                    .iter()
                    .map(|(t, n)| json!({"type": kind_name(*t), "count": n}))
                    .collect();
                let aggression = serde_json::to_value(f.aggression)
                    .ok()
                    .and_then(|v| v.as_str().map(str::to_owned))
                    .unwrap_or_else(|| "balanced".into());
                let order = serde_json::to_value(f.order)
                    .ok()
                    .and_then(|v| v.as_u64())
                    .map(|o| o as u64)
                    .unwrap_or(0);
                json!({
                    "force": id_u64(id),
                    "zone": f.zone.get() as u64,
                    "zone_name": f.zone_name,
                    "admiral": f.authority.admiral.map(id_u64),
                    "flagship": f.authority.ship.map(id_u64),
                    "composition": comp,
                    "order": order,
                    "order_name": Self::task_force_order_name(order as i64),
                    "target_name": f.target_name,
                    "aggression": aggression,
                })
            }
            None => json!({
                "force": id_u64(id),
                "zone": force.location.get() as u64,
                "order": force.order.get() as u64,
                "order_name": Self::task_force_order_name(force.order.get() as i64),
                "aggression": serde_json::to_value(force.aggression).ok().and_then(|v| v.as_str().map(str::to_owned)).unwrap_or_else(|| "balanced".to_owned()),
            }),
        };
        forces.push(rep);
    }
    json!({
        "human": human.get(),
        "ships": ships,
        "forces": forces,
        "ship_count": ships.len(),
        "force_count": forces.len(),
    })
}

/// A nation's display name from the serialized state (same lookup the
/// diplomacy view uses: the entry's own name, else the catalogue name).
fn display_nation_name(snap: &Value, id: u64) -> String {
    if id >= NationId::COUNT as u64 { return format!("state {id}"); }
    let table = if id < 7 { &snap["nations"]["majors"] } else { &snap["nations"]["minors"] };
    table.get(id.to_string())
        .and_then(|e| e["common"]["display_name"].as_str())
        .filter(|s| !s.is_empty())
        .map(str::to_owned)
        .or_else(|| Some(observation::nation_name(i64::from(id as i64)).to_owned()))
        .unwrap_or_else(|| format!("state {id}"))
}

/// F14: the task-force order's retail code, as the name the navy command
/// side (and the browser's dropdown) speak. `TaskForceOrder` serializes to
/// its retail code; the 2026-11-28 read model emitted only the number and
/// the browser's string-valued dropdown never matched it, so every force
/// read back as "sail" no matter its actual standing order.
fn task_force_order_name(code: i64) -> &'static str {
    match code {
        0 => "none",
        1 => "sail",
        3 => "patrol",
        4 => "transit",
        5 => "marines",
        6 => "blockade",
        7 => "escort",
        8 => "repair",
        9 => "evade",
        _ => "?",
    }
}

/// GET /v1/games/local/army-destinations?from=P — F14: the destination
/// preview for the strategic army map. Every addressable target province
/// is classified with the core's own map-cursor classifier — the exact
/// pre-check `move_army` applies — so what the browser offers is what the
/// core will take: your own provinces come back as adjacent (free) or
/// non-adjacent redeploy destinations, and provinces of a nation you are
/// at WAR with come back as hostile attack destinations. Foreign
/// provinces of non-war nations are not listed at all: they would be an
/// information leak and the core refuses them anyway (no covering war).
pub fn army_destinations(&self, from: u32) -> Value {
    let c = self.core.lock().unwrap_or_else(|e| e.into_inner());
    let human = c.human;
    let snap = serde_json::to_value(&c.state).unwrap_or_else(|_| json!({}));
    // R10: checked narrowing at the boundary (a u32 above 65535
    // would wrap silently with a bare cast).
    let from_p = match u16::try_from(from).ok().and_then(ProvinceId::try_new) {
        Some(p) => p,
        None => return json!({
            "human": human.get(), "from": from, "movable": false, "destinations": []
        }),
    };
    // The same source rule move_army enforces: yours (or a colony of
    // yours), with at least one idle non-militia unit in it.
    let movable = match province_owner_entry(&snap, from as usize) {
        Some(Some(o)) if owned_by_human(&snap, o, c.human.get()) => c
            .state
            .garrison_model(from_p)
            .units
            .iter()
            .any(|u| u.idle && !u.militia),
        _ => false,
    };
    // The human's diplomacy relationship table (the same one the
    // diplomacy view reads): the covering war a hostile order needs.
    let my_row = snap["diplomacy"]["relationships"]
        .get(usize::from(human.get()))
        .and_then(Value::as_array);
    let at_war = |o: u64| {
        my_row.and_then(|r| r.get(o as usize)).and_then(Value::as_str) == Some("war")
    };
    let provinces = snap["map"]["provinces"].as_array().cloned().unwrap_or_default();
    let tiles = snap["map"]["tiles"].as_array().cloned().unwrap_or_default();
    // The same addressable-target tile move_army demands of a destination
    // province: land, not a city marker, no march overlay.
    let target_tile = |q: u64| -> Option<TileId> {
        for (i, t) in tiles.iter().enumerate() {
            if t["province"].as_u64() == Some(q)
                && t["terrain"].as_str() != Some("water")
                && !t["flags"].as_str().unwrap_or("").contains("CITY_MARKER")
                && t["per_tile_visited"].as_i64().unwrap_or(0) == 0
            {
                return TileId::try_new(i as u16);
            }
        }
        None
    };
    let mut out: Vec<Value> = Vec::new();
    for (q, p) in provinces.iter().enumerate() {
        if q as u64 == from as u64 { continue; }
        let Some(tile) = target_tile(q as u64) else { continue };
        let owner = p.get("owner").and_then(Value::as_u64);
        let cursor = c.state.army_map_cursor_state(human.nation(), Some(from_p), tile, 0, false);
        let (relation, hostile) = match cursor {
            ArmyMapCursorState::FriendlyAdjacent => ("adjacent", false),
            ArmyMapCursorState::FriendlyNonAdjacent => ("redeploy", false),
            ArmyMapCursorState::Hostile => match owner {
                Some(o) if at_war(o) => ("attack", true),
                _ => continue, // no covering war: not an offer, and not a leak
            },
            _ => continue,
        };
        out.push(json!({
            "province": q,
            "city": p["name"].as_str().unwrap_or(""),
            "owner": owner,
            "owner_name": owner.map(|o| Self::display_nation_name(&snap, o)).unwrap_or_default(),
            "relation": relation,
            "hostile": hostile,
        }));
    }
    json!({
        "human": human.get(),
        "from": from,
        "movable": movable,
        "destinations": out,
    })
}

/// GET /v1/games/local/navy-targets?force=F — F14: the named-target
/// preview for a task force: the sea zones and landing provinces the
/// core's own reachability rules accept for that force (the same checks
/// `navy_order` pre-validates), so the browser never offers a target the
/// core would refuse and never lists one beyond the force's reach.
/// P3 (R03): the response additionally carries `legal` — per order, the
/// exact targets the player path offers for THAT order (the same cursor
/// codes the navy_order command validates: 0x0c patrol, 0x0d/0x0f sail,
/// 0x0e blockade, 0x10 marines; repair/evade are toolbar orders with no
/// target). The browser's draft chooser lists only these, so a draft can
/// never be committed into a 422.
pub fn navy_targets(&self, force: u32) -> Value {
    let c = self.core.lock().unwrap_or_else(|e| e.into_inner());
    let human = c.human;
    let force_id = TaskForceId::new(force as usize);
    if c.state.task_force(force_id).map(|f| f.nation) != Some(human.nation()) {
        return json!({
            "force": force, "error": "not_your_force",
            "zones": [], "provinces": [],
            "legal": {"patrol": false, "sail": [], "blockade": [],
                     "marines": [], "repair": true, "evade": true}
        });
    }
    let ocean = c.state.ocean();
    let mut zones: Vec<Value> = Vec::new();
    let mut sail_zones: Vec<Value> = Vec::new();
    let mut blockade_zones: Vec<Value> = Vec::new();
    for (i, z) in ocean.zones.iter().enumerate() {
        let zone = OceanZoneId::new(i as u16);
        if !c.state.navy_zone_is_valid_target(force_id, zone) {
            continue;
        }
        let name = match z {
            imperialism_core::ZoneKind::Zone(zz) => zz.display_name.clone(),
            imperialism_core::ZoneKind::PortZone(pz) => pz.zone.display_name.clone(),
        };
        zones.push(json!({"zone": i, "name": name}));
        // the player-path cursor code for this zone decides which of
        // sail/blockade it offers (0x0d own-port sail, 0x0e hostile-port
        // blockade with an established war, 0x0f plain sail)
        match c.state.navy_zone_map_order(force_id, zone) {
            0x0d | 0x0f => sail_zones.push(json!({"zone": i, "name": name})),
            0x0e => blockade_zones.push(json!({"zone": i, "name": name})),
            _ => {}
        }
    }
    // patrol: offered at the force's own zone while that zone is a port
    let location = c.state.task_force(force_id).unwrap().location;
    let patrol_offered = c.state.navy_zone_map_order(force_id, location) == 0x0c;
    let snap = serde_json::to_value(&c.state).unwrap_or_else(|_| json!({}));
    let provinces = snap["map"]["provinces"].as_array().cloned().unwrap_or_default();
    let mut provs: Vec<Value> = Vec::new();
    let mut marines_provs: Vec<Value> = Vec::new();
    for (q, p) in provinces.iter().enumerate() {
        let Some(prov) = ProvinceId::try_new(q as u16) else { continue };
        if !c.state.navy_province_is_valid_target(force_id, prov) { continue; }
        let owner = p.get("owner").and_then(Value::as_u64);
        let row = json!({
            "province": q,
            "city": p["name"].as_str().unwrap_or(""),
            "owner": owner,
            "owner_name": owner.map(|o| Self::display_nation_name(&snap, o)).unwrap_or_default(),
        });
        provs.push(row.clone());
        // marines: the landing-reach set with the established-war cursor
        // code (patch 0009), the same check navy_order validates
        if c.state.province_navy_order_reachable(force_id, prov)
            && c.state.navy_province_map_order(force_id, prov) == 0x10
        {
            marines_provs.push(row);
        }
    }
    json!({
        "force": force,
        "zones": zones,
        "provinces": provs,
        "legal": {
            "patrol": patrol_offered,
            "sail": sail_zones,
            "blockade": blockade_zones,
            "marines": marines_provs,
            "repair": true,
            "evade": true,
        }
    })
}

/// GET /v1/games/local/battle — the pending battle, presented. When a land
/// battle is parked, the card names the NAMED mode (tactical combat
/// delegated to the Defence Minister), lists both sides' units (name, kind,
/// strength, experience), the province and its fort, and the stake; the
/// player resolves it with the explicit `resolve_land_battle` choice (never
/// a hidden auto-advance). When a naval battle is parked (only from the
/// interactive path in the live build), the card names the strategic mode
/// and lists both task forces. When nothing is parked, `pending` is false.
pub fn battle(&self) -> Value {
    let c = self.core.lock().unwrap_or_else(|e| e.into_inner());
    let snap = serde_json::to_value(&c.state).unwrap_or_else(|_| json!({}));
    let kind_name = |k: imperialism_core::MilitaryUnitKind| {
        serde_json::to_value(k)
            .ok()
            .and_then(|v| v.as_str().map(str::to_owned))
            .unwrap_or_else(|| "?".into())
    };
    let nation_name = |id: NationId| -> String {
        let raw = u64::from(id.get());
        if raw < 7 {
            observation::nation_name(i64::try_from(raw).unwrap_or(i64::MAX)).to_owned()
        } else {
            snap["nations"]["minors"]
                .get(raw.to_string())
                .and_then(|m| m["common"]["display_name"].as_str())
                .filter(|s| !s.is_empty())
                .map(str::to_owned)
                .unwrap_or_else(|| format!("state {raw}"))
        }
    };
    if let Some(b) = c.state.pending_land_battle() {
        let prov = b.province.get() as usize;
        let prov_row = snap["map"]["provinces"].as_array().and_then(|a| a.get(prov)).cloned();
        let units = |ids: &[imperialism_core::MilitaryUnitId]| -> Vec<Value> {
            ids.iter()
                .filter_map(|id| c.state.military_unit(*id).map(|u| (id, u)))
                .map(|(id, u)| {
                    json!({
                        "unit": u.roster_id(),
                        "id": id.get(),
                        "name": u.name(),
                        "kind": kind_name(u.unit_type()),
                        "strength": u.strength(),
                        "experience": u.experience(),
                    })
                })
                .collect()
        };
        let fort = prov_row
            .as_ref()
            .and_then(|p| p.get("fort_level").cloned())
            .unwrap_or(Value::Null);
        let city = prov_row
            .as_ref()
            .and_then(|p| p["name"].as_str())
            .unwrap_or("")
            .to_owned();
        let attacker = nation_name(b.attacker_nation);
        let defender = nation_name(b.defender_nation);
        let a_units = units(&b.attacker_units);
        let d_units = units(&b.defender_units);
        let a_power: i64 = a_units.iter().map(|u| u["strength"].as_i64().unwrap_or(0)).sum();
        let d_power: i64 = d_units.iter().map(|u| u["strength"].as_i64().unwrap_or(0)).sum();
        let interactive_open = c.state.army_battle().is_some();
        return json!({
            "pending": true,
            "kind": "land",
            "mode": "tactical_delegated",
            "mode_label": "Tactical combat — delegated to the Defence Minister",
            "mode_note": "The original's tactical-battle preference in headless form: the game hands the field to its own Defence Minister, who plays both sides (the original's Auto / Otto-Play). Strategic resolution (the medal preference) is a distinct mode; this build resolves the parked battle the way the original's Auto does.",
            "interactive": interactive_open,
            "play_action": "play_tactical_battle",
            "play_label": "Play the tactical battle yourself",
            "play_note": if interactive_open {
                "the tactical battlefield is open at /v1/games/local/tactical; every click acts with your selected unit, End Move passes to the next, the minister can take your side any time, Retreat withdraws all your forces."
            } else {
                "The manual battlefield: deployment, initiative, opportunity fire, rally, engineer tunneling and dynamite, retreat. Choose this and the battle opens for your hands; the Defence Minister can take over your side at any point (Otto-Play)."
            },
            "province": prov,
            "city": city,
            "fort_level": fort,
            "attacker": {"nation": b.attacker_nation.get(), "name": attacker, "units": a_units, "power": a_power},
            "defender": {"nation": b.defender_nation.get(), "name": defender, "units": d_units, "power": d_power},
            "stake": format!("{attacker} attacks {city} (held by {defender}); the winner's units take the province and the loser's are routed or lost. The fort ({fort}) modifies the tactical balance."),
            "resolve_action": "resolve_land_battle",
        });
    }
    if let Some(b) = c.state.pending_naval_battle() {
        let force_card = |id: imperialism_core::TaskForceId| -> Value {
            match c
                .state
                .fleet_report_model(imperialism_core::FleetReportKind::Friendly(id))
                .and_then(|r| match r {
                    imperialism_core::FleetReportModel::Friendly(f) => Some(f),
                    _ => None,
                }) {
                Some(f) => {
                    let comp: Vec<Value> = f
                        .composition
                        .iter()
                        .map(|(t, n)| {
                            let tn = serde_json::to_value(*t)
                                .ok()
                                .and_then(|v| v.as_str().map(str::to_owned))
                                .unwrap_or_else(|| "?".into());
                            json!({"type": tn, "count": n})
                        })
                        .collect();
                    let force_nation = c.state.task_force(id).map(|f| f.nation);
                    json!({
                        "force": id_u64(id),
                        "nation": force_nation.map(|n| n.get()),
                        "nation_name": force_nation.map(nation_name),
                        "zone": f.zone.get() as u64,
                        "zone_name": f.zone_name,
                        "admiral": f.authority.admiral.map(id_u64),
                        "flagship": f.authority.ship.map(id_u64),
                        "composition": comp,
                    })
                }
                None => json!({"force": id_u64(id)}),
            }
        };
        return json!({
            "pending": true,
            "kind": "naval",
            "mode": "strategic",
            "mode_label": "Strategic naval resolution",
            "mode_note": "The original's strategic resolution (tier attrition); the live turn path resolves navy encounters this way, no tactical view.",
            "attacker": force_card(b.attacker),
            "defender": force_card(b.defender),
            "resolve_action": "resolve_naval_battle",
        });
    }
    json!({"pending": false})
}


/// GET /v1/games/local/towns — every town marker (capitals, depots, ports)
/// with its tile, name, owner and marker state. Read-only; the marker-level
/// verification surface for construction (the port/depot towns created by
/// completed work appear here with an empty name).
pub fn towns(&self) -> Value {
    let c = self.core.lock().unwrap_or_else(|e| e.into_inner());
    let snap = serde_json::to_value(&c.state).unwrap_or_else(|_| json!({}));
    let mut out: Vec<Value> = Vec::new();
    if let Some(majors) = snap["nations"]["majors"].as_object() {
        for (nation, m) in majors {
            if let Some(towns) = m["towns"].as_object() {
                for (tile, t) in towns {
                    out.push(json!({
                        "nation": nation,
                        "tile": tile.parse::<u64>().unwrap_or(0),
                        "name": t["name"].as_str().unwrap_or(""),
                        "enabled": t.get("enabled").and_then(|v| v.as_u64()).unwrap_or(0),
                        "active": t["active"].as_bool().unwrap_or(false),
                    }));
                }
            }
        }
    }
    out.sort_by_key(|v| v["tile"].as_u64().unwrap_or(0));
    json!({"towns": out, "count": out.len()})
}

/// GET /v1/games/local/port-zones — the ocean's port zones (one per built
/// port). Read-only; the downstream-effect verification surface for port
/// construction (a completed port must register a port zone at its tile).
pub fn port_zones(&self) -> Value {
    let c = self.core.lock().unwrap_or_else(|e| e.into_inner());
    let snap = serde_json::to_value(&c.state).unwrap_or_else(|_| json!({}));
    let mut out: Vec<Value> = Vec::new();
    if let Some(zones) = snap["ocean"]["zones"].as_array() {
        for z in zones {
            if let Some(pz) = z.get("PortZone") {
                if let Some(tile) = pz["port_tile"].as_u64() {
                    out.push(json!({"port_tile": tile}));
                }
            }
        }
    }
    out.sort_by_key(|v| v["port_tile"].as_u64().unwrap_or(0));
    json!({"port_zones": out, "count": out.len()})
}

/// GET /v1/games/local/civilians/{unit}/action/{tile} — the core's own
/// classification of a (unit, destination) pair (`civilian_tile_action`),
/// with the player-facing preview the original's map click shows before
/// committing: the work kind, its cost, its duration, and which command
/// would execute it. Read-only: no order is issued, no RNG draw.
pub fn civilian_action(&self, unit: i32, tile: u32) -> Result<(u64, Value), (u64, Value)> {
    let tile16 = u16::try_from(tile)
        .map_err(|e| (0, json!({"error": "validation", "detail": format!("tile out of range: {e:?}")})))?;
    let tid = TileId::try_new(tile16)
        .ok_or_else(|| (0, json!({"error": "validation", "detail": "tile out of range (0..6480)"})))?;
    let c = self.core.lock().unwrap_or_else(|e| e.into_inner());
    let uid = CivilianUnitId::from_serialized(unit);
    let action = c.state.civilian_tile_action(uid, tid);
    // The preview numbers: the same tables the work commands use (the
    // develop/rail costs come from the serialized tile; the purchase
    // cost is the core's own pure function).
    let snap = serde_json::to_value(&c.state).unwrap_or_else(|_| json!({}));
    let tile_v = snap["map"]["tiles"].get(tile16 as usize).cloned().unwrap_or(Value::Null);
    let unit_v = snap["civilian_units"].get(&unit.to_string()).cloned().unwrap_or(Value::Null);
    let (cost, turns, command) = match action {
        CivilianTileAction::MoveUnit => (0, 0, Some("move_civilian")),
        CivilianTileAction::Prospect => (0, 1, Some("prospect")),
        CivilianTileAction::DevelopResource => {
            let extractive = matches!(
                unit_v.get("unit_type").and_then(|v| v.as_str()),
                Some("miner") | Some("driller"));
            let key = if extractive { "extractive" } else { "surface" };
            let class = tile_v.get("development").and_then(|d| d.get(key))
                .and_then(|v| v.as_i64()).unwrap_or(0);
            (crate::session::develop_cost_by_class(class), 3, Some("develop_resource"))
        }
        CivilianTileAction::EngineerDirection14
        | CivilianTileAction::EngineerDirection03
        | CivilianTileAction::EngineerDirection25 => (
            crate::session::rail_cost_by_terrain(
                tile_v.get("terrain").and_then(|t| t.as_str()).unwrap_or(""),
            ),
            1,
            Some("build_rail"),
        ),
        CivilianTileAction::PurchaseLand => (
            c.state.developer_tile_purchase_cost(tid),
            1,
            Some("purchase_land"),
        ),
        _ => (0, 0, None),
    };
    Ok((
        c.revision,
        json!({
            "unit": unit,
            "tile": tile,
            "action": Self::tile_action_name(action),
            "is_move": action == CivilianTileAction::MoveUnit,
            "command": command,
            "cost": cost,
            "turns": turns,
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
    let human = serde_json::to_value(c.human.nation())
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
    /// GET /v1/games/local/technologies — the human nation's technology
    /// screen (the original's technology minister): every retail slot
    /// with your status, its price, its missing prerequisites and whether
    /// it is globally available yet. Read-only: no purchase, no RNG, no
    /// mutation.
    pub fn technologies(&self) -> Value {
        let c = self.core.lock().unwrap_or_else(|e| e.into_inner());
        let t = c.state.technology();
        let mut out = Vec::new();
        for tech in Technology::all() {
            let missing: Vec<u8> = c
                .state
                .missing_technology_prerequisites(c.human, tech)
                .into_iter()
                .flatten()
                .map(|p| p.retail())
                .collect();
            let status = match t.research_status_by_nation[c.human][tech] {
                TechnologyResearchStatus::NotStarted => "not_started",
                TechnologyResearchStatus::Pending => "pending",
                TechnologyResearchStatus::Researched => "researched",
            };
            out.push(json!({
                "index": tech.retail(),
                "name": technology_name(tech.retail()),
                "status": status,
                "cost": GameState::technology_purchase_cost(tech),
                "missing_prerequisites": missing,
                "globally_available": t.global_unlocks_by_technology[tech],
                "completion_year": t.completion_year_by_nation[c.human][tech],
            }));
        }
        json!({"technologies": out, "count": out.len(), "revision": c.revision})
    }

    /// GET /v1/games/local/civilians/{unit}/targets — where this unit can
    /// do what, in one server-side pass over the map (the original shows
    /// the same by dimming the tiles it will not accept): a count per
    /// classification plus bounded lists of the actionable tiles. The
    /// classification is the player's own visible information (the map
    /// shows unexplored tiles as unexplored; the resource KIND behind a
    /// prospect tile is never part of this answer, F07). Read-only.
    /// P3 (R12/U4): `full=true` returns the COMPLETE actionable list per
    /// classification (no 96-cap); the browser's work chooser needs the
    /// whole set to offer every possible site, not an 8-item slice.
    pub fn civilian_targets(&self, unit: i32, full: bool) -> Result<(u64, Value), (StatusCode, Value)> {
        let c = self.core.lock().unwrap_or_else(|e| e.into_inner());
        let uid = CivilianUnitId::from_serialized(unit);
        let snap = serde_json::to_value(&c.state).unwrap_or_else(|_| json!({}));
        // Only the player's own workers (the original's selection list).
        if let Some(uv) = snap["civilian_units"].get(&unit.to_string()) {
            if uv["owner_nation"].as_u64() != Some(c.human.get() as u64) {
                return Err((
                    StatusCode::FORBIDDEN,
                    json!({"error": "not_your_unit", "detail": "only your own workers have a target preview"}),
                ));
            }
        } else {
            return Err((
                StatusCode::CONFLICT,
                json!({"error": "no_such_unit", "detail": format!("unit {unit} is not in the state")}),
            ));
        }
        let mut counts: std::collections::HashMap<&'static str, u32> = std::collections::HashMap::new();
        let mut lists: serde_json::Map<String, Value> = serde_json::Map::new();
        // (as_array() yields Option<&Vec>; .flatten() walks the elements
        // — .into_iter() alone would yield the Vec itself once.)
        for (i, _t) in snap["map"]["tiles"].as_array().into_iter().flatten().enumerate() {
            let action = c.state.civilian_tile_action(uid, TileId::try_new(i as u16).unwrap());
            let name = Self::tile_action_name(action);
            *counts.entry(name).or_insert(0) += 1;
            match action {
                CivilianTileAction::Prospect => push_targets(&mut lists, "prospect", i, full),
                CivilianTileAction::DevelopResource => push_targets(&mut lists, "develop_resource", i, full),
                CivilianTileAction::EngineerDirection14
                | CivilianTileAction::EngineerDirection03
                | CivilianTileAction::EngineerDirection25 => {
                    push_targets(&mut lists, "build_rail", i, full)
                }
                CivilianTileAction::PurchaseLand => push_targets(&mut lists, "purchase_land", i, full),
                _ => {}
            }
        }
        let counts = counts
            .into_iter()
            .map(|(k, v)| (k.to_owned(), json!(v)))
            .collect::<serde_json::Map<String, Value>>();
        Ok((
            c.revision,
            json!({"unit": unit, "counts": counts, "targets": lists, "full": full, "revision": c.revision}),
        ))
    }

    pub fn booted(
        state: GameState,
        human_nation: MajorNationId,
        seed: u32,
        assets: Arc<RetailAssets>,
    ) -> Self {
        let capital_selection_open = state_difficulty(&state)
            .map(|d| imperialism_core::requires_capital_site_selection(d))
            .unwrap_or(false);
        Self {
            token: Arc::new(Mutex::new(String::new())),
            assets,
            core: Arc::new(Mutex::new(Core {
                state,
                human: human_nation,
                seed,
                last_stop: None,
                capital_selection_open,
                poisoned: false,
            end: None,
                revision: 0,
                session_id: boot_session_id(),
                events: VecDeque::new(),
                seq: 0,
                replay_order: Vec::new(),
                replay: HashMap::new(),
            })),
        }
    }

    /// Sets the pending-capital-selection flag. Restores (checkpoint
    /// loads, restored boots) close it: a mid-game state has already
    /// resolved the selection, whatever the difficulty says.
    pub fn set_capital_selection_open(&self, open: bool) {
        self.core.lock().unwrap().capital_selection_open = open;
    }

    pub fn set_token(&mut self, token: String) {
        *self.token.lock().unwrap() = token;
    }

    pub fn token(&self) -> String {
        self.token.lock().unwrap().clone()
    }

    /// The full serialized game state (debug/determinism evidence; the
    /// bearer gate is the caller's responsibility).
    pub fn state_value(&self) -> Result<serde_json::Value, String> {
        let core = self.core.lock().unwrap_or_else(|e| e.into_inner());
        let mut v = serde_json::to_value(&core.state).map_err(|e| e.to_string())?;
        // F05: the continuation metadata the checkpoint codec carries
        // outside the retail-serializable state is part of the full
        // state projection; digests over /state must see it.
        if let Some(obj) = v.as_object_mut() {
            obj.insert(
                "region_marker_id".to_owned(),
                serde_json::json!(core.state.region_marker_id()),
            );
            obj.insert(
                "interior_planning".to_owned(),
                serde_json::json!(core.state.interior_planning()),
            );
        }
        Ok(v)
    }
        /// Serialize the current game at a stable boundary for restore after a
    /// restart: the driver must be idle at PlayerOrders with no pending
    /// interactive stop (the point the retail turn machine rests between
    /// turns). The RNG state is part of the serialized state, so a restored
    /// game reproduces the uninterrupted continuation exactly.
    pub fn checkpoint_document(&self) -> Result<serde_json::Value, String> {
        let core = self.core.lock().unwrap_or_else(|e| e.into_inner());
        Self::checkpoint_document_locked(&core)
    }

    /// Locked variant of [`checkpoint_document`]: the caller already
    /// holds the mutation lock. The replacement commit path uses it to
    /// snapshot the EXACT state it is about to displace under the same
    /// lock (R04: a pre-lock snapshot could silently overwrite a
    /// command that committed in between).
    fn checkpoint_document_locked(core: &Core) -> Result<serde_json::Value, String> {
        if core.poisoned {
            return Err("session poisoned (core panic): no checkpoint possible".into());
        }
        let phase = observation::phase_of(&core.state);
        if phase != 5 {
            return Err(format!(
                "checkpoint requires the PlayerOrders boundary (current phase {}); walk the turn to completion first",
                observation::phase_name(phase)
            ));
        }
        match core.last_stop.as_deref() {
            None | Some("player_orders") => {}
            Some(stop) => {
                return Err(format!(
                    "checkpoint requires no pending interactive stop (pending: {stop})"
                ))
            }
        }
        let state_value = serde_json::to_value(&core.state)
            .map_err(|e| format!("serialize state: {e}"))?;
        let turn = state_value.get("turn").cloned().unwrap_or(serde_json::Value::Null);
        Ok(serde_json::json!({
            "version": 2,
            "phase": phase,
            "human_nation": core.human.get(),
            "seed": core.seed,
            // R11: the verified build identity of the WRITER — the same
            // object /v1/health reports (upstream pin, expected tree
            // hash, ordered patch hashes). Informational on read: a
            // cross-build mismatch usually fails serde first, but when
            // it does not, the mismatch is visible instead of a mystery.
            "provenance": crate::build::build_identity(),
            // Lab-checkpoint-only metadata (not part of the retail .imp
            // format): the live region-marker counter. The core's
            // next_region_marker_id is skip_serializing (retail saves
            // restart it at 1), but the marker is a region identity key,
            // so the lab carries it to keep restores exact.
            "region_marker_id": core.state.region_marker_id(),
            // Lab-checkpoint-only metadata (not part of the retail .imp
            // format): the per-major interior-minister planning fields,
            // which retail saves do not carry and a load resets. Without
            // them the restored minister re-requests work already in
            // flight (patch 0005; audit in docs/UPSTREAM_FINDINGS.md).
            // The writer stores one entry per major the state carries.
            "interior_planning": core.state.interior_planning(),
            "turn": turn,
            "state": state_value,
        }))
    }

    pub fn human_nation(&self) -> MajorNationId {
        self.core.lock().unwrap_or_else(|e| e.into_inner()).human
    }

    /// R04: the state snapshot and the human nation from ONE locked
    /// read. The presentation modules used to take them under two
    /// separate locks, which could yield a snapshot and a human nation
    /// from different generations across a racing replacement.
    pub fn state_and_human(&self) -> (Value, MajorNationId) {
        let c = self.core.lock().unwrap_or_else(|e| e.into_inner());
        (
            serde_json::to_value(&c.state).unwrap_or_else(|_| json!({})),
            c.human,
        )
    }

    /// The state as a JSON value (the single representation the whole
    /// gateway reads from). Shared by the presentation modules so they
    /// never touch the lock directly.
    pub(crate) fn state_snapshot(&self) -> Value {
        let c = self.core.lock().unwrap_or_else(|e| e.into_inner());
        serde_json::to_value(&c.state).unwrap_or_else(|_| json!({}))
    }

    pub fn seed(&self) -> u32 {
        self.core.lock().unwrap_or_else(|e| e.into_inner()).seed
    }

    /// GET /v1/games/local/newspaper — the rendered newspaper page for the
    /// human nation (pure read; the stop stays pending until closed).
    pub fn newspaper(&self) -> Value {
        let c = self.core.lock().unwrap_or_else(|e| e.into_inner());
        crate::newspaper::build_newspaper(&c.state, c.human, &self.assets)
    }

    /// GET /v1/setup/options — the new-game form's vocabulary (retail
    /// scenario inventory + random-mode choices). Static per asset tree.
    pub fn setup_options(&self) -> Value {
        crate::gamefactory::setup_options(&self.assets)
    }

    /// Informational flag reported by the instance endpoint. Since
    /// 2026-11-28 new games and checkpoint loads are possible on every
    /// instance; they are protected by the auto-checkpoint safety net in
    /// [`GameSession::auto_checkpoint_before_replace`] instead of by a
    /// hard 403. A production restart always restores its boot checkpoint
    /// regardless of what the browser did in the meantime.
    pub fn sessions_enabled(&self) -> bool {
        env_flag("IMPERIALISM_SESSIONS")
    }

    pub fn checkpoint_dir(&self) -> String {
        env_str_or("IMPERIALISM_CHECKPOINT_DIR", "/var/lib/imperialism-lab/checkpoints")
    }

    /// Safety net for new-game / checkpoint-load on ANY instance (the
    /// 2026-11-28 change: these are no longer test-instance-only). If
    /// the current game is at a savable boundary it is snapshotted into
    /// the checkpoint directory first, so a replacement is never a loss.
    /// If it cannot be saved and the game is still on its opening turn
    /// (capital selection; nothing of value) the replacement proceeds
    /// without a snapshot; otherwise the replacement is refused (409)
    /// until the game reaches a savable point.
    /// F03: unique, immutable checkpoint name: the turn (sort order),
    /// a millisecond timestamp, and a process-local sequence. Two saves
    /// in the same second (or the same millisecond) can never collide,
    /// and names are never reused.
    fn unique_checkpoint_name(turn: u64) -> String {
        use std::sync::atomic::{AtomicU32, Ordering};
        static SEQ: AtomicU32 = AtomicU32::new(0);
        let millis = std::time::SystemTime::now()
            .duration_since(std::time::UNIX_EPOCH)
            .map(|d| d.as_millis() as u64)
            .unwrap_or(0);
        format!("ckpt-turn{turn}-{millis}-{:04x}.json", SEQ.fetch_add(1, Ordering::Relaxed))
    }

    /// F03: write a checkpoint document to a NEW file, exclusively. The
    /// target name is claimed with O_EXCL (a retry loop with fresh names
    /// on collision), so no save can ever overwrite an existing one; the
    /// bytes land through a unique temporary and an atomic rename.
    /// Returns the file name.
    pub fn write_checkpoint_exclusive(&self, doc: &Value, turn: u64) -> Result<String, (StatusCode, Value)> {
        let dir = self.checkpoint_dir();
        std::fs::create_dir_all(&dir).map_err(|e| {
            (
                StatusCode::INTERNAL_SERVER_ERROR,
                json!({"error": "checkpoint_dir", "detail": format!("{dir}: {e}")}),
            )
        })?;
        let raw = serde_json::to_vec_pretty(doc).expect("checkpoint serialize");
        for _ in 0..8 {
            let name = Self::unique_checkpoint_name(turn);
            let path = std::path::Path::new(&dir).join(&name);
            match std::fs::File::create_new(&path) {
                Ok(_) => {
                    let tmp = std::path::Path::new(&dir).join(format!(".{name}.tmp-{}", std::process::id()));
                    match std::fs::write(&tmp, &raw).and_then(|_| std::fs::rename(&tmp, &path)) {
                        Ok(()) => return Ok(name),
                        Err(e) => {
                            let _ = std::fs::remove_file(&tmp);
                            let _ = std::fs::remove_file(&path);
                            return Err((
                                StatusCode::INTERNAL_SERVER_ERROR,
                                json!({"error": "checkpoint_write", "detail": format!("{dir}/{name}: {e}")}),
                            ));
                        }
                    }
                }
                Err(e) if e.kind() == std::io::ErrorKind::AlreadyExists => continue,
                Err(e) => {
                    return Err((
                        StatusCode::INTERNAL_SERVER_ERROR,
                        json!({"error": "checkpoint_create", "detail": format!("{dir}/{}: {e}", name)}),
                    ))
                }
            }
        }
        Err((
            StatusCode::INTERNAL_SERVER_ERROR,
            json!({"error": "checkpoint_collision", "detail": format!("{dir}: eight name attempts collided; retry")}),
        ))
    }

}

/// R04: the identity captured by the shared replacement path (new
/// game AND checkpoint load): the (session_id, revision) pair of
/// the game about to be displaced, taken under the mutation lock.
struct ReplacementCapture {
    session_id: u64,
    revision: u64,
}

/// R04: the prepared new game the shared replacement path will
/// commit.
enum PreparedGame {
    NewGame {
        state: GameState,
        human: MajorNationId,
        seed: u32,
        setup_desc: String,
    },
    Checkpoint {
        name: String,
        state: GameState,
        human: MajorNationId,
        seed: u32,
        econ_turn: u64,
    },
}

impl GameSession {
    /// Step 2 of the shared replacement path: capture (session_id,
    /// revision) under the mutation lock. The optional
    /// expected_session_id check happens in the SAME critical section,
    /// so there is no window between the check and the replace.
    fn capture_replacement(
        &self,
        expected: Option<u64>,
    ) -> Result<ReplacementCapture, (StatusCode, Value)> {
        let c = self.core.lock().unwrap_or_else(|e| e.into_inner());
        if let Some(e) = expected {
            if e != c.session_id {
                return Err((
                    StatusCode::CONFLICT,
                    json!({
                        "error": "stale_session",
                        "detail": "expected_session_id does not match the session; re-observe before replacing",
                        "session_id": c.session_id,
                    }),
                ));
            }
        }
        Ok(ReplacementCapture {
            session_id: c.session_id,
            revision: c.revision,
        })
    }

    /// Step 4 of the shared replacement path: the SINGLE locked commit
    /// boundary for every game replacement (new game and checkpoint
    /// load).
    ///   1. re-check (session_id, revision) against the captured pair:
    ///      a command or another replacement that landed in between
    ///      aborts the swap with 409 replacement_conflict and leaves
    ///      the captured game untouched — a command that committed in
    ///      between is never rolled back;
    ///   2. take the auto-checkpoint of the EXACT state being
    ///      displaced, under the lock: the captured identity proves
    ///      this is the captured state, and holding the lock means no
    ///      command can land between the snapshot and the swap (a
    ///      pre-lock snapshot could silently overwrite an intervening
    ///      command);
    ///   3. swap in the new game and rotate the session identity.
    /// Returns the auto-checkpoint name (or None: opening game,
    /// finished campaign, or poisoned session — the replacement then
    /// proceeds as recovery, there is no intact state to preserve).
    fn commit_replacement(
        &self,
        cap: &ReplacementCapture,
        prepared: PreparedGame,
    ) -> Result<Option<String>, (StatusCode, Value)> {
        let mut c = self.core.lock().unwrap_or_else(|e| e.into_inner());
        if (c.session_id, c.revision) != (cap.session_id, cap.revision) {
            return Err((
                StatusCode::CONFLICT,
                json!({
                    "error": "replacement_conflict",
                    "detail": "the session changed between capture and commit (a command or another replacement landed); the displaced game is untouched, re-observe and retry",
                    "session_id": c.session_id,
                    "revision": c.revision,
                }),
            ));
        }
        let auto = match Self::checkpoint_document_locked(&c) {
            Ok(doc) => {
                let turn = doc
                    .get("turn")
                    .and_then(|t| t.get("economic_turn"))
                    .and_then(Value::as_u64)
                    .unwrap_or(0);
                match self.write_checkpoint_exclusive(&doc, turn) {
                    Ok(name) => Some(name),
                    Err(r) => return Err(r),
                }
            }
            Err(e) => {
                let turn = c.state.turn().economic_turn;
                if turn == 0 {
                    // Opening game (capital selection in progress):
                    // the marker game carries nothing worth a snapshot.
                    None
                } else if c.poisoned
                    || matches!(observation::phase_of(&c.state), 22 | 25)
                {
                    // F12: a finished campaign (TopTenScores/Elimination)
                    // or a poisoned session cannot complete a turn, so
                    // it cannot be saved; the replacement proceeds
                    // without a snapshot (there is no intact state to
                    // preserve).
                    eprintln!(
                        "imperialism-lab gateway: terminal/poisoned session (turn {turn}): no snapshot; replacement proceeds as recovery"
                    );
                    None
                } else {
                    return Err((
                        StatusCode::CONFLICT,
                        json!({"error": "auto_checkpoint_unavailable",
                               "detail": format!("{e} (turn {turn})"),
                               "player": "This game cannot be snapshotted right now (mid-turn or a decision is pending). Complete the current turn first, then start a new game or load a checkpoint."}),
                    ));
                }
            }
        };
        let (state, human, seed, action, event_body) = match prepared {
            PreparedGame::NewGame {
                state,
                human,
                seed,
                setup_desc,
            } => (state, human, seed, "new_game", json!({"setup": setup_desc})),
            PreparedGame::Checkpoint {
                ref name,
                state,
                human,
                seed,
                econ_turn,
            } => {
                eprintln!(
                    "imperialism-lab gateway: LOADED checkpoint {name} (human {}, turn {econ_turn}, seed {seed})",
                    human.get()
                );
                (state, human, seed, "load_checkpoint", json!({"name": name.clone()}))
            }
        };
        c.state = state;
        c.capital_selection_open = match action {
            // A restored mid-game state has already resolved the
            // capital selection, whatever the difficulty says.
            "load_checkpoint" => false,
            _ => state_difficulty(&c.state)
                .map(|d| imperialism_core::requires_capital_site_selection(d))
                .unwrap_or(false),
        };
        c.human = human;
        c.seed = seed;
        c.last_stop = None;
        c.poisoned = false;
        c.end = None;
        c.revision = 0;
        // F12: a replacement is a new session generation.
        c.session_id += 1;
        c.events.clear();
        c.seq = 0;
        c.replay.clear();
        c.replay_order.clear();
        c.seq += 1;
        let seq = c.seq;
        c.events.push_back(json!({
            "seq": seq,
            "request_id": "",
            "action": action,
            "body": event_body,
            "stop_after": null,
            "revision": 0,
        }));
        Ok(auto)
    }

    /// POST /v1/games/local/new-game — replace the in-memory game with a
    /// freshly created one (retail random start or a named scenario).
    /// R04: the shared replacement path (see commit_replacement):
    ///   1. the request is validated (422) before the session is
    ///      touched;
    ///   2. (session_id, revision) is captured under the mutation lock,
    ///      with the optional expected_session_id check in the same
    ///      critical section;
    ///   3. the game is prepared OFF the lock (the long work) — a
    ///      failed creation never destroys the current game;
    ///   4. under the lock: re-check the captured pair (409 if
    ///      anything landed in between), auto-checkpoint the exact
    ///      displaced state, swap, rotate the session identity.
    pub async fn new_game(
        &self,
        setup_json: &Value,
        expected_session_id: Option<u64>,
    ) -> (StatusCode, Value) {
        // 1. Validation first (post-battery fix, F03): an invalid body
        //    (bad nation, bad difficulty, ...) is a 422 and never
        //    reaches the session; a valid body in an unsavable phase is
        //    the only request that gets the 409 auto-checkpoint answer.
        let setup = match crate::gamefactory::GameSetup::from_json(setup_json) {
            Ok(s) => s,
            Err(e) => {
                return (
                    StatusCode::UNPROCESSABLE_ENTITY,
                    json!({"error": "invalid_setup", "detail": e}),
                )
            }
        };
        if let Err(e) = crate::gamefactory::validate_new_game(&self.assets, &setup) {
            return (
                StatusCode::UNPROCESSABLE_ENTITY,
                json!({"error": "invalid_setup", "detail": e}),
            );
        }
        // 2. Capture under the lock (expected_session_id checked there).
        let cap = match self.capture_replacement(expected_session_id) {
            Ok(c) => c,
            Err(r) => return r,
        };
        // 3. Prepare off the lock.
        let runtime_seed: u32 = match setup_json["runtime_seed"].as_u64() {
            None => 42,
            // R10: checked narrowing (the old `v as u32` wrapped
            // silently for values above u32::MAX).
            Some(v) => match u32::try_from(v) {
                Ok(v) => v,
                Err(_) => {
                    return (
                        StatusCode::UNPROCESSABLE_ENTITY,
                        json!({"error": "invalid_setup",
                               "detail": format!("runtime_seed {v} does not fit u32")}),
                    )
                }
            },
        };
        let setup_desc = format!("{setup:?}");
        let assets = self.assets.clone();
        let created = tokio::task::spawn_blocking(move || {
            crate::gamefactory::create_game(&assets, runtime_seed, &setup)
        })
        .await
        .map_err(|e| (StatusCode::INTERNAL_SERVER_ERROR, json!({"error": "internal", "detail": e.to_string()})))
        .and_then(|r| match r {
            Ok(c) => Ok(c),
            Err(e) => Err((
                StatusCode::UNPROCESSABLE_ENTITY,
                json!({"error": "game_creation_failed", "detail": e}),
            )),
        });
        let created = match created {
            Ok(v) => v,
            Err(e) => return e,
        };
        let human_u8 = created.human.get();
        let seed = created.seed;
        // 4. The locked compare-and-swap.
        let auto = match self.commit_replacement(
            &cap,
            PreparedGame::NewGame {
                state: created.state,
                human: created.human,
                seed,
                setup_desc,
            },
        ) {
            Ok(a) => a,
            Err(r) => return r,
        };
        let phase = self
            .state_value()
            .ok()
            .and_then(|v| v["turn"]["phase"].as_i64())
            .unwrap_or(-1);
        (
            StatusCode::CREATED,
            json!({
                "created": true,
                "revision": 0,
                "session_id": self.session_id(),
                "human_nation": human_u8,
                "seed": seed,
                "auto_checkpoint": auto,
                "phase": observation::phase_name(phase),
            }),
        )
    }

    /// GET /v1/games/local/checkpoints — the saved checkpoints in this
    /// instance's checkpoint directory (newest first). Read-only listing.
    pub fn list_checkpoints(&self) -> Value {
        let dir = self.checkpoint_dir();
        let mut out = Vec::new();
        if let Ok(entries) = std::fs::read_dir(&dir) {
            for entry in entries.flatten() {
                let path = entry.path();
                let Some(name) = path.file_name().and_then(|n| n.to_str()) else {
                    continue;
                };
                if !name.ends_with(".json") || name.ends_with(".tmp") {
                    continue;
                }
                let raw = match std::fs::read_to_string(&path) {
                    Ok(r) => r,
                    Err(_) => continue,
                };
                let Ok(doc) = serde_json::from_str::<Value>(&raw) else {
                    continue;
                };
                let turn = doc
                    .pointer("/turn/economic_turn")
                    .and_then(Value::as_u64)
                    .unwrap_or(0);
                out.push(json!({
                    "name": name,
                    "turn": turn,
                    "phase": doc.get("phase"),
                    "version": doc.get("version"),
                    "human_nation": doc.get("human_nation"),
                    "seed": doc.get("seed"),
                    "size": raw.len(),
                    "modified": entry.metadata().and_then(|m| m.modified()).ok().and_then(|t| t.duration_since(std::time::UNIX_EPOCH).ok()).map(|d| d.as_secs()),
                }));
            }
        }
        out.sort_by(|a, b| b["modified"].as_u64().unwrap_or(0).cmp(&a["modified"].as_u64().unwrap_or(0)));
        json!({"checkpoints": out, "count": out.len()})
    }

    /// POST /v1/games/local/checkpoints/load — restore a saved
    /// checkpoint into this instance (the browser's load button).
    /// R04: the shared replacement path: the document is read and
    /// FULLY validated before the session is touched (a bad file never
    /// destroys the current game); then (session_id, revision) is
    /// captured under the lock with the expected_session_id check;
    /// then the locked commit re-checks the pair, auto-checkpoints the
    /// exact displaced state, swaps and rotates the identity.
    pub fn load_checkpoint(
        &self,
        name: &str,
        expected_session_id: Option<u64>,
    ) -> (StatusCode, Value) {
        if name.is_empty()
            || name.contains('/')
            || name.contains("..")
            || name.contains('\0')
            || !name.ends_with(".json")
        {
            return (
                StatusCode::UNPROCESSABLE_ENTITY,
                json!({"error": "validation", "detail": "checkpoint name must be a plain .json file name"}),
            );
        }
        let path = std::path::Path::new(&self.checkpoint_dir()).join(name);
        let raw = match std::fs::read_to_string(&path) {
            Ok(r) => r,
            Err(e) => {
                return (
                    StatusCode::NOT_FOUND,
                    json!({"error": "not_found", "detail": format!("checkpoint {name}: {e}")}),
                )
            }
        };
        let doc: Value = match serde_json::from_str(&raw) {
            Ok(d) => d,
            Err(e) => {
                return (
                    StatusCode::UNPROCESSABLE_ENTITY,
                    json!({"error": "bad_checkpoint", "detail": format!("{name}: {e}")}),
                )
            }
        };
        // R11: the single validating decoder (v2 exact vs v1 labelled
        // lossy; metadata coverage; checked numeric conversions).
        let decoded = match decode_checkpoint_doc(name, &doc, &self.assets) {
            Ok(d) => d,
            Err(r) => return r,
        };
        let human_u8 = decoded.human.get();
        let seed = decoded.seed;
        let econ = decoded.econ_turn;
        let cap = match self.capture_replacement(expected_session_id) {
            Ok(c) => c,
            Err(r) => return r,
        };
        let auto = match self.commit_replacement(
            &cap,
            PreparedGame::Checkpoint {
                name: name.to_owned(),
                state: decoded.state,
                human: decoded.human,
                seed,
                econ_turn: econ,
            },
        ) {
            Ok(a) => a,
            Err(r) => return r,
        };
        let phase = self
            .state_value()
            .ok()
            .and_then(|v| v["turn"]["phase"].as_i64())
            .unwrap_or(-1);
        (
            StatusCode::OK,
            json!({
                "loaded": name,
                "revision": 0,
                "session_id": self.session_id(),
                "human_nation": human_u8,
                "turn": econ,
                "seed": seed,
                "auto_checkpoint": auto,
                "phase": observation::phase_name(phase),
            }),
        )
    }

    pub fn revision(&self) -> u64 {
        // Post-panic (poisoned) mutexes still yield the state for reads;
        // a bare unwrap here used to kill the whole gateway when a core
        // panic escaped (measured: the elim-defeat tail, 2026-11-26).
        self.core.lock().unwrap_or_else(|e| e.into_inner()).revision
    }

    /// Single-lock read: the whole observation document built in one pass so
    /// the JSON can never show a half-applied state.
    /// F12: the session (generation) id of the current game. Single-lock
    /// read; every replacement (new game / checkpoint load) rotates it.
    pub fn session_id(&self) -> u64 {
        self.core.lock().unwrap_or_else(|e| e.into_inner()).session_id
    }

    pub fn observation(&self) -> Value {
        // A poisoned mutex (post-panic) still yields the state: reads are
        // safe, only further mutations are refused.
        let c = self.core.lock().unwrap_or_else(|e| e.into_inner());
        let mut o = observation::build_observation(&c.state, c.revision, c.human, c.last_stop.as_deref(), &self.assets);
        // F12: the observation carries the session identity, so a client
        // can later prove (or disprove) that it is still talking to the
        // game it observed.
        o["session_id"] = serde_json::json!(c.session_id);
        o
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
        let h = c.state.deal_book_history(c.human);
        let t = &h.totals;
        let snap = serde_json::to_value(&c.state).unwrap_or_else(|_| json!({}));
        let majors = snap
            .get("nations")
            .and_then(|n| n.get("majors"))
            .and_then(|m| m.as_object())
            .cloned()
            .unwrap_or_default();
        let view = crate::economy::deal_book_view(&h, &majors);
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
            // Player-language view (P2): executed and missed trades with
            // names, amounts and prices.
            "deals": view,
        })
    }

    /// GET /v1/games/local/board-of-trade — the human's Bid and Offers
    /// screen: one row per retail commodity (the market-table order), the
    /// posted order, sellable stock against the merchant marine, and the
    /// top visible offers. Pure read: the rows recompute exactly what
    /// `set_player_trade_order` would do, without touching the state.
    pub fn board_of_trade(&self) -> Value {
        let c = self.core.lock().unwrap_or_else(|e| e.into_inner());
        let snap = serde_json::to_value(&c.state).unwrap_or_else(|_| json!({}));
        let major = snap["nations"]["majors"]
            .get(c.human.get().to_string())
            .cloned()
            .unwrap_or(Value::Null);
        let economics = &major["economy"];
        let city = &major["city"];
        // The stockpile, item potentials and market rows are EnumMap
        // tables: JSON objects keyed by the snake-case enum names.
        let stockpile = city.get("stockpile").cloned().unwrap_or(Value::Null);
        let potentials = economics.get("item_potentials").cloned().unwrap_or(Value::Null);
        // The durable buy ledger: item_potentials is re-recalled from
        // this snapshot at every trade phase, so it (not the volatile
        // potential slot) is what a posted buy order really is.
        let remembered = economics
            .get("remembered_trade_offers_by_resource")
            .cloned()
            .unwrap_or(Value::Null);
        let cap = economics["capacities"]
            .get("trade_offer")
            .and_then(|v| v.as_i64())
            .unwrap_or(0);
        let available = economics["capacities"]
            .get("available_merchant")
            .and_then(|v| v.as_i64())
            .unwrap_or(0);
        let oil_unlocked = snap["technology"]["global_unlocks_by_technology"]
            .get("oil_drilling")
            .and_then(|v| v.as_bool())
            .unwrap_or(false);
        let rows = snap["market"]
            .get("rows")
            .cloned()
            .unwrap_or_default();
        let mut out = Vec::new();
        for name in crate::commands::ALL_COMMODITY_NAMES.iter() {
            let row = rows
                .get(name)
                .cloned()
                .unwrap_or(Value::Null);
            let stock = stockpile
                .get(name)
                .and_then(|v| v.as_i64())
                .unwrap_or(0);
            let potential = potentials
                .get(name)
                .and_then(|v| v.as_i64())
                .unwrap_or(0);
            let remembered_bid = remembered
                .get(name)
                .and_then(|v| v.as_i64())
                .unwrap_or(0);
            let order = if potential < 0 || remembered_bid == -1 {
                "buy".to_owned()
            } else if potential > 0 {
                format!("sell {potential}")
            } else {
                "none".to_owned()
            };
            // The trade book's "countries offering this commodity" column.
            let mut offers: Vec<Value> = row
                .get("current_offer_by_nation")
                .and_then(|v| v.as_array())
                .map(|arr| {
                    arr.iter()
                        .enumerate()
                        .filter_map(|(nation, amount)| {
                            let amount = amount.as_i64()?;
                            (amount > 0).then(|| json!({
                                "nation": nation,
                                "name": crate::observation::nation_display(&snap, i64::try_from(nation).unwrap_or(i64::MAX)),
                                "amount": amount,
                            }))
                        })
                        .collect::<Vec<_>>()
                })
                .unwrap_or_default();
            offers.sort_by(|a, b| b["amount"].as_i64().unwrap_or(0).cmp(&a["amount"].as_i64().unwrap_or(0)));
            offers.truncate(5);
            let locked = matches!(*name, "oil" | "fuel") && !oil_unlocked;
            out.push(json!({
                "commodity": name,
                "name": crate::economy::commodity_name(name),
                "price": row.get("price"),
                "base_price": row.get("base_price"),
                "offer_count": row.get("offer_count"),
                "request_count": row.get("request_count"),
                "amount_offered": row.get("amount_offered"),
                "stock": stock,
                "sell_limit": (stock.min(cap)).max(0),
                "order": order,
                "locked": locked,
                "top_offers": offers,
            }));
        }
        json!({
            "merchant_marine": cap,
            "available_cargo": available,
            "buy_bid_limit": "up to 4 commodities may carry a standing buy bid",
            "note": "prices shown are the last completed market; ending your turn opens the new market. A buy bid is filled only when a matched seller has stock and you still have cargo holds; a sale is capped by stock and the merchant marine.",
            "rows": out,
        })
    }

    /// GET /v1/games/local/diplomacy — country intelligence for the
    /// human nation: for every present nation, identity and status,
    /// the human's mission and relationship with it, the human's trade
    /// policy and grant, the posted (pending) policy, and the core's own
    /// read models: military/industry power bands for great powers,
    /// favorite trading partner and strongest relationship for minors.
    /// Pure read: no mutation, no RNG — the suite proves the digest,
    /// revision and region marker are unchanged by reading it.
    pub fn diplomacy_intel(&self) -> Value {
        let c = self.core.lock().unwrap_or_else(|e| e.into_inner());
        let snap = serde_json::to_value(&c.state).unwrap_or_else(|_| json!({}));
        let dip = &snap["diplomacy"];
        let standings = dip.get("standings").and_then(|v| v.as_array());
        let relationships = dip.get("relationships").and_then(|v| v.as_array());
        let missions = dip.get("mission_levels").and_then(|v| v.as_array());
        let human = c.human;
        let human_common = &snap["nations"]["majors"][human.get().to_string()]["common"];
        let human_policy = human_common
            .get("trade_policy_by_nation")
            .and_then(|v| v.as_array());
        let human_grants = &snap["nations"]["majors"][human.get().to_string()]["economy"]["diplomacy_grants_by_nation"];
        let human_posted = &snap["nations"]["majors"][human.get().to_string()]["economy"]["diplomacy_policy_by_nation"];
        let special_targets = dip
            .get("special_relation_targets")
            .and_then(|v| v.as_array());
        let mut nations = Vec::new();
        // The per-nation trade-policy tables (each major's own matrix over
        // all targets). Needed to prove bilateral effects (a declared war
        // boycotts both sides) - the per-row intel only carries our side.
        let mut policy_matrix: Vec<Option<Vec<i64>>> =
            vec![None; usize::from(NationId::COUNT)];
        for id in 0..NationId::COUNT {
            let (table, is_major) = if id < 7 {
                (&snap["nations"]["majors"], true)
            } else {
                (&snap["nations"]["minors"], false)
            };
            let Some(entry) = table.get(id.to_string()) else { continue };
            let common = &entry["common"];
            let status = match common.get("status").and_then(|s| s.get("kind")).and_then(|k| k.as_str()) {
                Some("colony_of") => json!({"kind": "colony_of", "master": common["status"]["nation"].as_i64() }),
                Some("protectorate_of") => json!({"kind": "supported", "master": common["status"]["nation"].as_i64() }),
                _ => json!({"kind": "independent"}),
            };
            let name = common
                .get("display_name")
                .and_then(|v| v.as_str())
                .filter(|s| !s.is_empty())
                .map(str::to_owned)
                .or_else(|| {
                    if is_major {
                        Some(crate::observation::nation_name(i64::from(id)).to_owned())
                    } else {
                        Some(format!("state {id}"))
                    }
                });
            let name = name.unwrap_or_else(|| format!("nation {id}"));
            let standing = standings
                .and_then(|s| s.get(usize::from(human.get())))
                .and_then(|row| row.get(usize::from(id)))
                .and_then(|v| v.as_i64())
                .unwrap_or(0);
            let relationship = relationships
                .and_then(|s| s.get(usize::from(human.get())))
                .and_then(|row| row.get(usize::from(id)))
                .and_then(|v| v.as_str())
                .unwrap_or("peace")
                .to_owned();
            let mission = missions
                .and_then(|m| m.get(usize::from(human.get())))
                .and_then(|row| row.get(usize::from(id)))
                .and_then(|v| v.as_str())
                .unwrap_or("none")
                .to_owned();
            let trade_policy = human_policy
                .and_then(|p| p.get(usize::from(id)))
                .and_then(|v| v.as_i64())
                .unwrap_or(100);
            let grant = human_grants
                .get(usize::from(id))
                .cloned()
                .filter(|v| !v.is_null());
            let posted = human_posted
                .get(usize::from(id))
                .cloned()
                .and_then(|v| v.as_str().map(str::to_owned));
            // F07: the exact treasury is the player's own books only;
            // foreign nations carry the standing and the bands instead
            // (the original's diplomacy screen shows no foreign
            // treasury figures).
            let mut row = json!({
                "nation": id,
                "name": name,
                "us": id == human.get(),
                "kind": if is_major { "great_power" } else { "minor" },
                "status": status,
                "mission": mission,
                "relationship": relationship,
                "standing": standing,
                "trade_policy": trade_policy,
                "grant": grant,
                "posted_policy": posted,
                "territory": common.get("owned_regions").and_then(|r| r.as_array()).map(|r| r.len()),
            });
            if id == human.get() {
                row["treasury"] = common.get("treasury").cloned().unwrap_or(Value::Null);
            }
            if is_major {
                if let Some(arr) = common
                    .get("trade_policy_by_nation")
                    .and_then(|v| v.as_array())
                {
                    policy_matrix[usize::from(id)] = Some(
                        arr.iter()
                            .map(|v| v.as_i64().unwrap_or(100))
                            .collect(),
                    );
                }
                let major_id = MajorNationId::new(id);
                let military = c.state.diplomacy_military_power_band(major_id);
                let industry = c.state.diplomacy_industry_band(major_id);
                row["military_band"] = json!(military);
                row["industry_band"] = json!(industry);
                // F07: the exact population is own books only.
                if id == human.get() {
                    let population = entry["city"]["population"]
                        .get("count")
                        .and_then(|v| v.as_i64())
                        .unwrap_or(0);
                    row["population"] = json!(population);
                }
            } else {
                let minor_id = MinorNationId::new(id);
                let favorite = c.state.favorite_trade_partner(minor_id);
                row["favorite_trading_partner"] = json!(
                    favorite
                        .map(|m| crate::observation::nation_name(i64::from(m.get())))
                        .map(str::to_owned)
                );
                let table_index = usize::from(id - 7);
                let strongest = special_targets
                    .and_then(|t| t.get(table_index))
                    .and_then(|v| v.as_i64());
                row["strongest_relationship"] = json!(
                    strongest
                        .map(|m| crate::observation::nation_name(m))
                        .map(str::to_owned)
                );
                // Recorded exports: the minor's owned resource yields and
                // the current turn's tradeable supply (the core's own
                // tables, not a guess).
                let exports = entry["trade"]
                    .get("current_supply")
                    .and_then(|v| v.as_array())
                    .map(|arr| {
                        arr.iter()
                            .enumerate()
                            .filter_map(|(i, v)| {
                                let v = v.as_i64()?;
                                (v > 0)
                                    .then(|| {
                                        let name = crate::economy::RESOURCE_KIND_NAMES
                                            .get(i)
                                            .copied()
                                            .unwrap_or("?");
                                        json!({"resource": crate::economy::resource_name(name), "amount": v})
                                    })
                            })
                            .collect::<Vec<_>>()
                    })
                    .unwrap_or_default();
                row["exports"] = json!(exports);
            }
            nations.push(row);
        }
        let mut out = json!({
            "human": human.get(),
            "nations": nations,
            "council": crate::observation::council_view(&snap),
        });
        // The full 23x23 matrices as the core records them: the
        // relationship matrix (symmetric) is needed to see alliances
        // between other nations (per-row intel is our perspective only);
        // the standing matrix carries the pair scores the war/peace
        // penalties act on; the policy matrix carries each major's own
        // per-target policy (needed for bilateral proofs).
        out["relation_matrix"] = relationships.cloned().map(Value::Array).unwrap_or(Value::Null);
        out["standing_matrix"] = dip
            .get("standings")
            .and_then(|v| v.as_array())
            .cloned()
            .map(Value::Array)
            .unwrap_or(Value::Null);
        out["trade_policy_matrix"] =
            serde_json::to_value(policy_matrix).unwrap_or(Value::Null);
        out
    }

    /// GET /v1/games/local/council — the Council of Governors as the core
    /// actually records it: the decade ballot's chairman and counterpart,
    /// their support counts, and the per-province influence sides. Only
    /// recorded values are exposed; the ballot rebuild itself happens at
    /// the decade boundary inside the core.
    pub fn council(&self) -> Value {
        let c = self.core.lock().unwrap_or_else(|e| e.into_inner());
        let snap = serde_json::to_value(&c.state).unwrap_or_else(|_| json!({}));
        crate::observation::council_view(&snap)
    }


    /// Single-lock read of the compact map projection.
    pub fn map_view(&self) -> Value {
        // A poisoned mutex (post-panic) still yields the state: reads are
        // safe, only further mutations are refused.
        let c = self.core.lock().unwrap_or_else(|e| e.into_inner());
        let snapshot = serde_json::to_value(&c.state).expect("GameState serializes");
        crate::mapview::build_map_view(&snapshot, c.human.get())
    }
    /// Original-art render payload: the per-tile picture-assignment state
    /// (terrain frame, variant/mask, border masks, owner tags, flags,
    /// development, resource visibility, settlement stages, transport
    /// links) that the browser composes into the retail 1997 strategic
    /// map. Same read-only contract as [`map_view`].
    pub fn map_render(&self) -> Value {
        let c = self.core.lock().unwrap_or_else(|e| e.into_inner());
        let snapshot = serde_json::to_value(&c.state).expect("GameState serializes");
        crate::map_render::build_map_render(&snapshot, c.human.get())
    }

    /// Read-only observation for the retail ocean detail view: ocean
    /// routes and sea zones. Same contract as [`map_render`].
    pub fn ocean(&self) -> Value {
        let c = self.core.lock().unwrap_or_else(|e| e.into_inner());
        let snapshot = serde_json::to_value(&c.state).expect("GameState serializes");
        crate::map_render::build_ocean_view(&snapshot)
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
        let core = self.core.clone();
        let assets = self.assets.clone();
        let out = tokio::task::spawn_blocking(move || {
            // A mutex already poisoned by an escaped panic: take the
            // state, and mark the session poisoned so mutations are
            // refused while reads keep working (the old bare unwrap
            // here killed the process).
            let mut c = match core.lock() {
                Ok(g) => g,
                Err(p) => {
                    let mut g = p.into_inner();
                    g.poisoned = true;
                    g
                }
            };
            // R04: the human nation is read from the SAME locked core
            // generation as the state and the identity checks. It used
            // to be captured under a separate lock before this one, so
            // a racing replacement could swap the state out from under
            // the captured nation (state and actor from two games).
            let result = apply_locked(&mut c, &req, &assets);
            (c.revision, result)
        })
        .await;
        match out {
            Ok((revision, Ok(ApplyOutcome::Applied(body)))) => (
                StatusCode::OK,
                accepted_envelope(revision, &req_id, body, false),
            ),
            // F16: an idempotent replay returns the ORIGINAL outcome —
            // the body and the revision the first run produced (the
            // session's current revision may be far ahead by now), plus
            // a replayed marker.
            Ok((_, Ok(ApplyOutcome::Replayed { revision: rev0, body }))) => (
                StatusCode::OK,
                accepted_envelope(rev0, &req_id, body, true),
            ),
            Ok((_, Err((status, body)))) => (status, body),
            Err(_) => (
                StatusCode::INTERNAL_SERVER_ERROR,
                json!({"error": "internal", "detail": "worker thread failed"}),
            ),
        }
    }

    pub fn tactical(&self) -> Value {
        let c = self.core.lock().unwrap_or_else(|e| e.into_inner());
        tactical_view(&c, c.human)
    }

/// end-state fixtures (never legitimate play). While the campaign has not
/// ended, the report reads the live state and `ended` is false. After the
/// first terminal stop it reads the snapshot taken at that moment (the
/// terminal chain reinitializes the live state), so the report keeps
/// describing the campaign's final state — the nations, the council vote,
/// and the game score computed from that final state — even after the
/// GameScore/HighScores chain has reset the game.
pub fn end_report(&self, synthetic: bool) -> Value {
    let c = self.core.lock().unwrap_or_else(|e| e.into_inner());
    let (outcome, reason, econ, nations, congress_block, votes, last_processed, score_block) =
        match &c.end {
            Some((kind, r, _phase, snap, score)) if !snap.is_null() => {
                let econ = snap["turn"]["economic_turn"].as_u64().unwrap_or(0) as i64;
                let mut nations: Vec<Value> = Vec::new();
                if let Some(majors) = snap["nations"]["majors"].as_object() {
                    for (k, mj) in majors {
                        let common = &mj["common"];
                        nations.push(json!({
                            "nation": k.parse::<u64>().unwrap_or(0),
                            "name": common["display_name"].as_str().map(str::to_owned)
                                .unwrap_or_else(|| crate::observation::nation_name(k.parse::<i64>().unwrap_or(-1)).to_owned()),
                            "regions": common["owned_regions"].as_array().map(|a| a.len() as u64).unwrap_or(0),
                            "treasury": common["treasury"].clone(),
                            "status": common["status"].clone(),
                            "is_human": k.parse::<u64>().ok() == Some(c.human.nation().get() as u64),
                        }));
                    }
                }
                nations.sort_by_key(|n| n["nation"].as_u64().unwrap_or(0));
                let congress = snap["diplomacy"]["congress"].clone();
                let last_processed = snap["diplomacy"]["last_processed_nation"].clone();
                let mut votes: std::collections::BTreeMap<u64, u64> = std::collections::BTreeMap::new();
                if let Some(arr) = snap["diplomacy"]["influence_sides"].as_array() {
                    for v in arr {
                        if let Some(n) = v.as_u64() {
                            *votes.entry(n).or_insert(0) += 1;
                        }
                    }
                }
                (
                    Some(kind.as_str()),
                    Some(r.as_str()),
                    econ,
                    nations,
                    json!({
                        "chairman": congress["chairman"],
                        "counterpart": congress["counterpart"],
                        "chairman_support": congress["chairman_support"],
                        "counterpart_support": congress["counterpart_support"],
                        "neutral_support": congress["neutral_support"],
                    }),
                    votes,
                    last_processed,
                    score.clone(),
                )
            }
            _ => {
                let live = serde_json::to_value(&c.state).unwrap_or_else(|_| json!({}));
                let econ = c.state.turn().economic_turn as i64;
                let mut nations: Vec<Value> = Vec::new();
                for m in MajorNationId::all() {
                    if !c.state.nations().major_is_present(m) {
                        continue;
                    }
                    let common = &c.state.nations().major(m).common;
                    nations.push(json!({
                        "nation": m.nation().get(),
                        "name": c
                            .state
                            .nations()
                            .display_name(m.nation())
                            .map(str::to_owned)
                            .unwrap_or_else(|| {
                                crate::observation::nation_name(m.nation().get() as i64).to_owned()
                            }),
                        "regions": common.owned_regions().len() as u64,
                        "treasury": common.treasury,
                        "status": c
                            .state
                            .nations()
                            .country_status(m.nation())
                            .unwrap_or_default(),
                        "is_human": m == c.human,
                    }));
                }
                let congress = live["diplomacy"]["congress"].clone();
                let votes: std::collections::BTreeMap<u64, u64> =
                    std::collections::BTreeMap::new();
                (
                    None,
                    None,
                    econ,
                    nations,
                    json!({
                        "chairman": congress["chairman"],
                        "counterpart": congress["counterpart"],
                        "chairman_support": congress["chairman_support"],
                        "counterpart_support": congress["counterpart_support"],
                        "neutral_support": congress["neutral_support"],
                    }),
                    votes,
                    live["diplomacy"]["last_processed_nation"].clone(),
                    json!({}),
                )
            }
        };
    let year = 1815 + econ / 4;
    let season = match econ % 4 {
        0 => "winter",
        1 => "spring",
        2 => "summer",
        _ => "autumn",
    };
    let ended = outcome.is_some();
    let summary = match (outcome, reason) {
        (Some("victory"), Some("elimination")) => format!(
            "Victory: your nation is the last great power with territory. The campaign is over at {season} {year} (turn {econ})."
        ),
        (Some("victory"), Some("council")) => format!(
            "Victory: you won the Council of Governors with a two-thirds vote; the council's verdict ends the campaign at {season} {year} (turn {econ})."
        ),
        (Some("defeat"), Some("elimination")) => format!(
            "Defeat: your nation lost its last territory and fell under a foreign protectorate. The campaign is over at {season} {year} (turn {econ})."
        ),
        (Some("defeat"), Some("council")) => format!(
            "Defeat: a third power won the Council of Governors. The council's verdict ends the campaign against you at {season} {year} (turn {econ})."
        ),
        (Some("defeat"), Some("pressure")) => format!(
            "Defeat: your treasury collapsed under sustained deficit (great-power pressure). The campaign ends at {season} {year} (turn {econ})."
        ),
        _ => format!(
            "The campaign has not reached a terminal ending yet (season {year}, turn {econ})."
        ),
    };
    json!({
        "ended": ended,
        "outcome": outcome,
        "reason": reason,
        "synthetic": synthetic,
        "summary": summary,
        "turn": {"economic_turn": econ, "year": year, "season": season},
        "nations": nations,
        "council": {
            "chairman": congress_block["chairman"],
            "counterpart": congress_block["counterpart"],
            "chairman_support": congress_block["chairman_support"],
            "counterpart_support": congress_block["counterpart_support"],
            "neutral_support": congress_block["neutral_support"],
            "votes_by_nation": votes,
            "last_processed_nation": last_processed,
        },
        "game_score": score_block,
    })
    }
}


/// True for ship order slots that cannot build anything yet: the
/// advanced slots hold `ship_type: "no_ship"` until technology unlocks a
/// type into them. Reading the slot from the serialized state (the
/// `nations.majors.<id>.city.orders.ships.<slot>` block).
/// The six hex neighbors of a grid index (odd-row layout, 108x60,
/// horizontal wrap) — a display-port of the core's `MapGeometry::
/// neighbor` rules (map_geometry.rs). Used only to *show* the tiles
/// behind a site report; the numbers themselves come from the core.
fn hex_neighbors(i: u16) -> Vec<u16> {
    const W: i32 = 108;
    const H: i32 = 60;
    let row = i as i32 / W;
    let col = i as i32 % W;
    let odd = row & 1 == 1;
    let deltas: [(i32, i32); 6] = [
        (-1, i32::from(odd)),
        (0, 1),
        (1, i32::from(odd)),
        (1, if odd { 0 } else { -1 }),
        (0, -1),
        (-1, if odd { 0 } else { -1 }),
    ];
    deltas
        .into_iter()
        .map(|(dr, dc)| (row + dr, (col + dc).rem_euclid(W)))
        .filter(|(r, _)| (0..H).contains(r))
        .map(|(r, c)| (r * W + c) as u16)
        .collect()
}

fn ship_slot_locked(snap: &Value, nation: u8, order: &str) -> bool {
    let Some(slot) = order.strip_prefix("ship:") else {
        return false;
    };
    let majors = match snap.pointer("/nations/majors") {
        Some(m) => m,
        None => return false,
    };
    let ships = match majors
        .get(&nation.to_string())
        .and_then(|n| n.pointer("/city/orders/ships"))
    {
        Some(s) => s,
        None => return false,
    };
    matches!(ships.get(slot).and_then(|s| s.get("ship_type")).and_then(Value::as_str), Some("no_ship"))
}

/// The seven specialist kinds the retail university dialog binds
/// (`imperialism-app/ui/city/dialogs/university.rs` `UNIVERSITY_ROWS`,
/// pin a46830297). Other `CivilianUnitKind` variants are not ordinary
/// player recruitment: the manual (pp.23/28) excludes them from the
/// university and the developer is a diplomatic reward.
const UNIVERSITY_RECRUITABLE: [&str; 7] =
    ["miner", "prospector", "farmer", "forester", "engineer", "rancher", "driller"];

pub(crate) fn university_recruitable(kind: &str) -> bool {
    UNIVERSITY_RECRUITABLE.contains(&kind)
}

/// Per-kind capability flag from the technology table
/// (`technology.city_capabilities_by_nation.<major>.university.available.<kind>`
/// in the serialized state). An explicit `false` locks the row; a missing
/// path is treated as open (the table is a normal serialized field, so a
/// missing path means a schema drift we must not silently lock against).
fn university_kind_open(snap: &Value, major_index: u8, kind: &str) -> bool {
    let path = format!(
        "/technology/city_capabilities_by_nation/{major_index}/university/available/{kind}"
    );
    match snap.pointer(&path) {
        Some(Value::Bool(b)) => *b,
        _ => true,
    }
}



/// The core's `ArmyActionRejection` as a player-readable 422: every
/// rejection the core can make while your hand is on the battlefield,
/// said in the terms the manual uses (the core is the authority; this
/// only translates).
fn tactical_rejection(rejection: ArmyActionRejection) -> Value {
    let detail = match rejection {
        ArmyActionRejection::NoLiveBattle => {
            "no live tactical battle (open it with play_tactical_battle first)"
        }
        ArmyActionRejection::NoSelectedUnit => {
            "no unit is selected for action on the active side"
        }
        ArmyActionRejection::NotControlled => {
            "that side is not yours — it plays on its own (or take it over with tactical_delegate)"
        }
        ArmyActionRejection::Unplaced => {
            "your selected unit is not deployed on the battlefield yet"
        }
        ArmyActionRejection::InvalidTarget => {
            "that hex is not a legal target for your selected unit"
        }
    };
    json!({"error": "tactical_rejected", "detail": detail})
}

/// One ordered combat effect the core reported after a tactical action.
fn battle_event_value(e: &imperialism_core::ArmyBattleEvent) -> Value {
    match e {
        imperialism_core::ArmyBattleEvent::Move { unit, from, to } => json!({
            "kind": "move", "unit": id_u64(unit.source()),
            "from": from.index(), "to": to.index(),
        }),
        imperialism_core::ArmyBattleEvent::Attack { attacker, target, fort_target } => json!({
            "kind": "attack", "unit": id_u64(attacker.source()),
            "hex": target.index(), "fort_target": fort_target,
        }),
        imperialism_core::ArmyBattleEvent::Mine { target } => {
            json!({"kind": "mine", "hex": target.index()})
        }
        imperialism_core::ArmyBattleEvent::Rally => json!({"kind": "rally"}),
    }
}

fn hover_name(h: HoverAction) -> &'static str {
    match h {
        HoverAction::None => "none",
        HoverAction::Wait => "wait",
        HoverAction::Invalid => "invalid",
        HoverAction::Deploy => "deploy",
        HoverAction::Move => "move",
        HoverAction::Attack => "attack",
        HoverAction::Done => "done",
        HoverAction::Dig => "dig",
        HoverAction::Rally => "rally",
        HoverAction::Mine => "mine",
        HoverAction::Melee => "melee",
        HoverAction::Undeploy => "undeploy",
        HoverAction::CanAttack => "can_attack",
        HoverAction::Unreachable => "unreachable",
    }
}

fn side_name(s: BattleSide) -> &'static str {
    match s {
        BattleSide::Attacker => "attacker",
        BattleSide::Defender => "defender",
    }
}

/// A military unit kind as its serialized name string.
fn military_kind_name(k: imperialism_core::MilitaryUnitKind) -> String {
    serde_json::to_value(k)
        .ok()
        .and_then(|v| v.as_str().map(str::to_owned))
        .unwrap_or_else(|| "?".into())
}

/// The live tactical battlefield as a single document: both nations,
/// every unit (side, kind, hex, strength, morale, action points,
/// selected), every grid tile with the core's own hover classification
/// (the pips the UI draws), the selected unit and its reachable hexes,
/// the fort, and the stage. The UI is a mirror of this; the core does
/// all the rules work.
fn tactical_view(c: &Core, human: MajorNationId) -> Value {
    let battle = match c.state.army_battle() {
        Some(b) => b,
        None if c.state.pending_land_battle().is_some() => {
            return json!({
                "pending": true, "live": false,
                "note": "a land battle is parked but not opened for interactive play; choose play_tactical_battle"
            })
        }
        None => return json!({"pending": false}),
    };
    let snap = serde_json::to_value(&c.state).unwrap_or_else(|_| json!({}));
    let unit_names = snap["military_units"].as_object().cloned().unwrap_or_default();
    let active_nation = c.state.turn().active_nation;
    let human_nation = human.nation();
    let human_side = if battle.nation(BattleSide::Attacker) == human_nation {
        "attacker"
    } else if battle.nation(BattleSide::Defender) == human_nation {
        "defender"
    } else {
        "none"
    };
    let units: Vec<Value> = battle
        .units()
        .map(|u| {
            let id = id_u64(u.id.source());
            let name = unit_names
                .get(&id.to_string())
                .and_then(|v| v["name"].as_str())
                .map(str::to_owned)
                .unwrap_or_else(|| format!("{} #{}", military_kind_name(u.unit_type), id));
            json!({
                "unit": id,
                "name": name,
                "side": side_name(u.side),
                "kind": military_kind_name(u.unit_type),
                "hex": u.hex.map(|h| h.index()),
                "strength": u.strength,
                "morale": u.morale,
                "action_points": u.action_points,
                "quality": u.quality,
                "selected": u.selected,
            })
        })
        .collect();
    let tiles: Vec<Value> = battle
        .tiles()
        .map(|t| {
            json!({
                "hex": t.hex.index(),
                "trench_mask": t.trench_mask,
                "fort_wall": t.fort_wall,
                "fort_wall_intact": t.fort_wall_intact,
                "occupied": t.occupied,
                "unit_cover": t.unit_cover,
                "threatened": t.threatened,
                "hover": hover_name(battle.hover_action(t.hex, active_nation)),
            })
        })
        .collect();
    let selected = c.state.selected_army_unit().map(|u| {
        let id = id_u64(u.id.source());
        json!({
            "unit": id,
            "name": unit_names
                .get(&id.to_string())
                .and_then(|v| v["name"].as_str())
                .map(str::to_owned)
                .unwrap_or_else(|| format!("{} #{}", military_kind_name(u.unit_type), id)),
            "side": side_name(u.side),
            "kind": military_kind_name(u.unit_type),
            "hex": u.hex.map(|h| h.index()),
            "strength": u.strength,
            "morale": u.morale,
            "action_points": u.action_points,
        })
    });
    let reachable: Vec<i32> = c
        .state
        .selected_army_unit_reachable_hexes()
        .iter()
        .map(|h| h.index())
        .collect();
    json!({
        "pending": true,
        "live": true,
        "stage": format!("{:?}", battle.stage()).to_lowercase(),
        "active_side": side_name(battle.active_side()),
        "nation": {
            "attacker": crate::observation::nation_name(i64::from(battle.nation(BattleSide::Attacker).get())),
            "defender": crate::observation::nation_name(i64::from(battle.nation(BattleSide::Defender).get())),
        },
        "human_side": human_side,
        "fort_level": serde_json::to_value(battle.fort_level()).unwrap_or(Value::Null),
        "composition_class": battle.composition_class(),
        "column_count": battle.column_count(),
        "units": units,
        "tiles": tiles,
        "selected": selected,
        "reachable": reachable,
    })
}

// ---- F13: civilian work orders (the original's map-click vocabulary) ----

/// F13: the ownership pre-check shared by every civilian command: only
/// major-nation workers of the human. The core's civilian dialog has no
/// foreign-unit path, and minor-owned units take the diplomatic-mission
/// code paths that can panic in the reconstruction (the same gate
/// move_civilian has applied since 2026-11-25). The unit is read from the
/// serialized snapshot: the live struct's fields are crate-private.
fn civilian_owned_by_human(c: &Core, unit: i32) -> Result<Value, (StatusCode, Value)> {
    let snap = serde_json::to_value(&c.state).unwrap_or_else(|_| json!({}));
    match snap["civilian_units"].get(&unit.to_string()) {
        None => Err((
            StatusCode::CONFLICT,
            json!({"error": "no_such_unit", "detail": format!("unit {unit} is not in the state")}),
        )),
        Some(uv) => match uv.get("owner_nation").and_then(|v| v.as_u64()) {
            Some(o) if o == c.human.get() as u64 => Ok(uv.clone()),
            Some(o) if o < 8 => Err((
                StatusCode::FORBIDDEN,
                json!({"error": "not_your_unit",
                       "detail": format!("unit {unit} belongs to nation {o}, not yours ({}); the original's civilian commands operate on your own workers only", c.human.get())}),
            )),
            Some(_) => Err((
                StatusCode::CONFLICT,
                json!({"error": "unsupported_unit",
                       "detail": "worker orders support major-nation units (0-6) only"}),
            )),
            None => Err((
                StatusCode::CONFLICT,
                json!({"error": "no_such_unit", "detail": format!("unit {unit} has no owner in the state")}),
            )),
        },
    }
}

/// The core's rail-cost table (upstream civilian_work.rs `rail_cost`):
/// laying a link into a destination tile costs by its terrain.
pub(crate) fn rail_cost_by_terrain(terrain: &str) -> i32 {
    match terrain {
        "plains" | "farmland" => 100,
        "forest" | "desert" => 150,
        "hills" => 200,
        "swamp" => 300,
        "mountain" => 400,
        _ => 0,
    }
}

/// The core's development-cost table (civilian_work.rs, the
/// DevelopResource branch): the cost of advancing a resource from the
/// given development class.
pub(crate) fn develop_cost_by_class(class: i64) -> i32 {
    match class {
        0 => 100,
        1 => 1_000,
        _ => 5_000,
    }
}

/// The core's fort-cost table (civilian_work.rs `fort_cost`): the refund
/// a cancelled fort build pays back, by the tile's province fort level.
fn fort_cost_by_level(level: &str) -> i32 {
    match level {
        "none" => 5_000,
        "one" => 7_500,
        "two" => 10_000,
        _ => 0,
    }
}

/// F13: the branch of the core's classifier this command asks for.
/// The rail order is one order in the player's vocabulary but three
/// classification variants in the core (the hex direction of the
/// destination); the branch abstracts that.
enum CivilianWorkBranch {
    Prospect,
    Develop,
    Rail,
}

impl CivilianWorkBranch {
    fn matches(&self, a: CivilianTileAction) -> bool {
        match self {
            Self::Prospect => a == CivilianTileAction::Prospect,
            Self::Develop => a == CivilianTileAction::DevelopResource,
            Self::Rail => matches!(
                a,
                CivilianTileAction::EngineerDirection14
                    | CivilianTileAction::EngineerDirection03
                    | CivilianTileAction::EngineerDirection25
            ),
        }
    }
    fn representative(&self) -> CivilianTileAction {
        match self {
            Self::Prospect => CivilianTileAction::Prospect,
            Self::Develop => CivilianTileAction::DevelopResource,
            Self::Rail => CivilianTileAction::EngineerDirection14,
        }
    }
    fn phrase(&self) -> &'static str {
        match self {
            Self::Prospect => "prospecting",
            Self::Develop => "resource development",
            Self::Rail => "rail construction (an adjacent destination)",
        }
    }
}

/// F13: one civilian work order issued from the map (prospect / develop /
/// rail). All three run through the core's own classifier and work-order
/// path (`issue_civilian_tile_order`): the destination must classify as
/// the command's branch for this unit, or the order is a clean refusal
/// carrying the classification and no state is touched. On success the
/// work order is queued exactly as the retail map click queues it and the
/// turn does not advance (the retail map keeps the player in the orders
/// window; the core's civilian phase completes the work over the
/// following turns).
fn apply_civilian_tile_work(
    c: &mut Core,
    req: &CommandRequest,
    action: &ActionKind,
    unit: i32,
    tile: u32,
    branch: CivilianWorkBranch,
) -> Result<TurnStop, (StatusCode, Value)> {
    let word = action.name();
    let want = branch.representative();
    let tile16 = u16::try_from(tile).map_err(|_| (
        StatusCode::UNPROCESSABLE_ENTITY,
        json!({"error": "validation", "detail": "tile out of range (0..6480)"}),
    ))?;
    let tid = TileId::try_new(tile16).ok_or_else(|| (
        StatusCode::UNPROCESSABLE_ENTITY,
        json!({"error": "validation", "detail": "tile out of range (0..6480)"}),
    ))?;
    let uid = CivilianUnitId::from_serialized(unit);
    civilian_owned_by_human(c, unit)?;
    let snap = serde_json::to_value(&c.state).unwrap_or_else(|_| json!({}));
    let tile_v = snap["map"]["tiles"].get(tile16 as usize).cloned().unwrap_or(Value::Null);
    // The player-facing numbers: the cost and duration the original's
    // preview shows before the click commits.
    let (cost, turns) = match want {
        CivilianTileAction::Prospect => (0, 1),
        CivilianTileAction::DevelopResource => {
            let unit_type = snap["civilian_units"].get(&unit.to_string())
                .and_then(|u| u.get("unit_type")).and_then(|v| v.as_str()).unwrap_or("");
            let extractive = matches!(unit_type, "miner" | "driller");
            let key = if extractive { "extractive" } else { "surface" };
            let class = tile_v.get("development").and_then(|d| d.get(key))
                .and_then(|v| v.as_i64()).unwrap_or(0);
            (develop_cost_by_class(class), 3)
        }
        CivilianTileAction::EngineerDirection14
        | CivilianTileAction::EngineerDirection03
        | CivilianTileAction::EngineerDirection25 => {
            let terrain = tile_v.get("terrain").and_then(|t| t.as_str()).unwrap_or("");
            (rail_cost_by_terrain(terrain), 1)
        }
        _ => (0, 0),
    };
    // The core's own classification of (unit, destination).
    let pre = c.state.civilian_tile_action(uid, tid);
    if !branch.matches(pre) {
        return Err((
            StatusCode::UNPROCESSABLE_ENTITY,
            json!({"error": format!("not_a_{word}"),
                   "tile_action": GameSession::tile_action_name(pre),
                   "detail": format!("the core classifies that destination as {} for this unit; {word} is issued only where it classifies as {}", GameSession::tile_action_name(pre), branch.phrase())}),
        ));
    }
    match c.state.issue_civilian_tile_order(uid, tid) {
        Ok(_) => {
            let body = json!({
                "unit": unit,
                "tile": tile16,
                "result": "ordered",
                "work": word,
                "cost": cost,
                "turns": turns,
                "note": format!("the work order is queued; it completes over the coming turns and the turn does not advance. Cancellation refunds the original cost (cancel_civilian_work).")
            });
            record_no_advance(c, req, action, &body);
            Ok(stop_from_name(c.last_stop.as_deref()))
        }
        Err(CivilianOrderRejection::InsufficientFunds) => Err((
            StatusCode::UNPROCESSABLE_ENTITY,
            json!({"error": "insufficient_funds",
                   "cost": cost,
                   "detail": format!("the order costs {cost}; your available cash does not cover it (the construction cash is the treasury plus the diplomacy-budget share; see the engineers view)"),
            }),
        )),
        Err(CivilianOrderRejection::Blocked) => Err((
            StatusCode::CONFLICT,
            json!({"error": "work_blocked", "detail": "the core refuses that destination for this unit"}),
        )),
        Err(other) => Err((
            StatusCode::CONFLICT,
            json!({"error": "rejected", "detail": format!("{other:?}")}),
        )),
    }
}

/// F13: the event bookkeeping for a work order that (like a retail map
/// click) does NOT advance the turn driver: the event keeps the driver's
/// current stop so the stop-driven gates are not clobbered, and the
/// revision still moves (the state did change).
fn record_no_advance(c: &mut Core, req: &CommandRequest, action: &ActionKind, body: &Value) {
    c.seq += 1;
    c.events.push_back(json!({
        "seq": c.seq,
        "request_id": req.request_id,
        "action": action.name(),
        "body": body,
        "stop_after": c.last_stop.clone().unwrap_or_else(|| stop_name(&TurnStop::PlayerOrders).to_string()),
        "revision": c.revision + 1,
    }));
    while c.events.len() > EVENT_CAP {
        c.events.pop_front();
    }
}

/// Append one tile to a per-kind target list. The default preview caps
/// each list at 96 entries (the counts carry the whole); the browser's
/// full work chooser passes `full` to lift the cap (P3 R12/U4), so every
/// actionable tile is offered rather than an 8-item slice.
fn push_targets(lists: &mut serde_json::Map<String, Value>, key: &str, i: usize, full: bool) {
    let arr = lists
        .entry(key.to_owned())
        .or_insert_with(|| json!(Vec::<u32>::new()))
        .as_array_mut()
        .expect("inserted an array");
    if full || arr.len() < 96 {
        arr.push(json!(i as u32));
    }
}

/// The player-facing name of a retail technology slot: the core's serde
/// spelling title-cased, matching the manual's vocabulary
/// ("oil_drilling" -> "Oil drilling").
fn technology_name(idx: u8) -> String {
    let t = Technology::from_index(idx).expect("validated index");
    let s = serde_json::to_value(t)
        .unwrap_or_else(|_| json!("?"))
        .as_str()
        .unwrap_or("?")
        .to_owned();
    s.split('_')
        .map(|w| {
            let mut c = w.chars();
            c.next()
                .map(|f| f.to_ascii_uppercase().to_string())
                .unwrap_or_default()
                + c.as_str()
        })
        .collect::<Vec<_>>()
        .join(" ")
}

/// R11: the ONE validating decoder for lab checkpoint documents. Both
/// the in-session restore (`load_checkpoint`) and the boot path
/// (`main.rs`) call this — no second, looser path.
///
/// v2 is an exact-continuation document: the continuation metadata is
/// required, and its `interior_planning` entries must cover EXACTLY the
/// majors the restored state carries — one entry each, no duplicates,
/// no out-of-domain nation ids — which is the writer's own rule (one
/// entry per major in the state, patch 0005). Any violation is a 422
/// that names it, and the session state is untouched. v1 documents
/// predate the metadata: they take the explicitly labelled lossy path
/// (the retail-faithful reset of the continuation fields), and a
/// present-but-broken metadata field there is skipped, not fatal.
///
/// The optional `provenance` header (R11) is informational only: a
/// build mismatch usually fails the serde state restore first, and an
/// older v2 writer simply does not carry the header at all.
pub(crate) struct DecodedCheckpoint {
    pub state: GameState,
    pub human: MajorNationId,
    pub seed: u32,
    pub econ_turn: u64,
}

pub(crate) fn decode_checkpoint_doc(
    name: &str,
    doc: &Value,
    assets: &RetailAssets,
) -> Result<DecodedCheckpoint, (StatusCode, Value)> {
    let version = doc.get("version").and_then(Value::as_u64).unwrap_or(1);
    if !matches!(version, 1 | 2) {
        return Err((
            StatusCode::UNPROCESSABLE_ENTITY,
            json!({"error": "unsupported_version",
                   "detail": format!("{name}: version {version} (this build restores v2 exact-continuation checkpoints)")}),
        ));
    }
    if doc.get("phase").and_then(Value::as_i64) != Some(5) {
        return Err((
            StatusCode::CONFLICT,
            json!({"error": "wrong_boundary",
                   "detail": format!("{name}: not saved at the PlayerOrders boundary")}),
        ));
    }
    let mut state: GameState =
        match serde_json::from_value(doc.get("state").cloned().unwrap_or(Value::Null)) {
            Ok(s) => s,
            Err(e) => {
                return Err((
                    StatusCode::UNPROCESSABLE_ENTITY,
                    json!({"error": "bad_state",
                           "detail": format!("{name}: {e} (the checkpoint was likely written by a different build)")}),
                ))
            }
        };
    let exact = version == 2;
    if exact
        && (doc.get("region_marker_id").and_then(Value::as_i64).is_none()
            || doc.get("interior_planning").map_or(true, |v| v.is_null()))
    {
        return Err((
            StatusCode::UNPROCESSABLE_ENTITY,
            json!({"error": "incomplete_v2",
                   "detail": format!("{name}: v2 checkpoint missing continuation metadata (region_marker_id / interior_planning); it was written by a build that does not carry it, so it cannot be an exact restore")}),
        ));
    }
    if !exact {
        eprintln!("imperialism-lab gateway: {name}: v1 compatibility restore (retail-faithful reset of continuation metadata)");
    }
    // R10: checked narrowing (the old `id as i32` wrapped silently).
    if let Some(id) = doc.get("region_marker_id").and_then(Value::as_i64) {
        let id32 = i32::try_from(id).map_err(|_| {
            (
                StatusCode::UNPROCESSABLE_ENTITY,
                json!({"error": "bad_region_marker_id",
                       "detail": format!("{name}: region_marker_id {id} does not fit i32")}),
            )
        })?;
        state.set_region_marker_id(id32);
    }
    // The per-major interior-minister planning fields (not in the
    // retail format; a reset would make the restored minister
    // re-request work already in flight). The writer stores one entry
    // per major the state carries, so v2 exactness means the decoded
    // entries cover exactly that set.
    if let Some(v) = doc.get("interior_planning") {
        if !v.is_null() {
            // The per-major planning record shape matches
            // `GameState::interior_planning()` (nation id, planning
            // field, optional production table).
            let items =
                serde_json::from_value::<InteriorPlanningItems>(v.clone());
            let items: Option<InteriorPlanningItems> = match items {
                Ok(items) => Some(items),
                Err(e) if exact => {
                    return Err((
                        StatusCode::UNPROCESSABLE_ENTITY,
                        json!({"error": "bad_interior_planning",
                               "detail": format!("{name}: {e}")}),
                    ))
                }
                Err(e) => {
                    eprintln!(
                        "imperialism-lab gateway: {name}: v1 restore skipping unparseable interior_planning ({e})"
                    );
                    None
                }
            };
            if let Some(items) = items {
                if exact {
                    let expected: Vec<i32> = state
                        .interior_planning()
                        .into_iter()
                        .map(|(id, _, _)| id)
                        .collect();
                    let mut seen: std::collections::BTreeSet<i32> =
                        std::collections::BTreeSet::new();
                    for (id, _, _) in &items {
                        if !seen.insert(*id) {
                            return Err((
                                StatusCode::UNPROCESSABLE_ENTITY,
                                json!({"error": "bad_interior_planning",
                                       "detail": format!("{name}: duplicate interior_planning entry for major {id}")}),
                            ));
                        }
                        // R10: checked narrowing (the old `id as u8`).
                        let u8id = u8::try_from(*id).map_err(|_| {
                            (
                                StatusCode::UNPROCESSABLE_ENTITY,
                                json!({"error": "bad_interior_planning",
                                       "detail": format!("{name}: interior_planning nation id {id} outside the u8 nation domain")}),
                            )
                        })?;
                        if MajorNationId::try_new(u8id).is_none() {
                            return Err((
                                StatusCode::UNPROCESSABLE_ENTITY,
                                json!({"error": "bad_interior_planning",
                                       "detail": format!("{name}: interior_planning nation id {id} is not a major nation")}),
                            ));
                        }
                    }
                    let missing: Vec<i32> = expected
                        .iter()
                        .copied()
                        .filter(|id| !seen.contains(id))
                        .collect();
                    let extra: Vec<i32> = seen
                        .iter()
                        .copied()
                        .filter(|id| !expected.contains(id))
                        .collect();
                    if !missing.is_empty() || !extra.is_empty() {
                        return Err((
                            StatusCode::UNPROCESSABLE_ENTITY,
                            json!({"error": "bad_interior_planning",
                                   "detail": format!("{name}: interior_planning carries {} majors but the state carries {} (missing: {missing:?}, extra: {extra:?})",
                                       items.len(), expected.len())}),
                        ));
                    }
                }
                state.restore_interior_planning(&items);
            }
        }
    }
    // F05: verify the DESERIALIZED phase against the document tag —
    // the tag alone does not prove the state sits at the boundary the
    // document claims.
    if observation::phase_of(&state) != 5 {
        return Err((
            StatusCode::CONFLICT,
            json!({"error": "phase_mismatch",
                   "detail": format!("{name}: the document claims the PlayerOrders boundary but the restored state is at phase {} ({})",
                       observation::phase_of(&state),
                       observation::phase_name(observation::phase_of(&state)))}),
        ));
    }
    // The app re-injects the retail story-id catalog on every load
    // (ui/load_save.rs); the serialized state does not carry it.
    state.set_game_data(imperialism_core::GameData::from_news_story_ids(
        assets.news_table().story_ids().to_vec(),
    ));
    // R10: checked narrowing (the old `n as u8` wrapped).
    let nation_u = match doc.get("human_nation").and_then(Value::as_u64) {
        None => {
            return Err((
                StatusCode::UNPROCESSABLE_ENTITY,
                json!({"error": "bad_checkpoint", "detail": format!("{name}: missing human_nation")}),
            ))
        }
        Some(n) => u8::try_from(n).map_err(|_| {
            (
                StatusCode::UNPROCESSABLE_ENTITY,
                json!({"error": "bad_checkpoint",
                       "detail": format!("{name}: human_nation {n} outside the u8 nation domain")}),
            )
        })?,
    };
    let human = match MajorNationId::try_new(nation_u) {
        Some(h) => h,
        None => {
            return Err((
                StatusCode::UNPROCESSABLE_ENTITY,
                json!({"error": "bad_checkpoint", "detail": format!("{name}: nation {nation_u} out of range")}),
            ))
        }
    };
    // R10: checked narrowing (the old `as u32` wrapped).
    let seed = match doc.get("seed").and_then(Value::as_u64) {
        None => 42,
        Some(s) => u32::try_from(s).map_err(|_| {
            (
                StatusCode::UNPROCESSABLE_ENTITY,
                json!({"error": "bad_checkpoint",
                       "detail": format!("{name}: seed {s} does not fit u32")}),
            )
        })?,
    };
    let econ_turn = doc
        .pointer("/turn/economic_turn")
        .and_then(Value::as_u64)
        .unwrap_or(0);
    Ok(DecodedCheckpoint {
        state,
        human,
        seed,
        econ_turn,
    })
}

fn apply_locked(
    c: &mut Core,
    req: &CommandRequest,
    assets: &RetailAssets,
) -> Result<ApplyOutcome, (StatusCode, Value)> {
    // R04: same locked generation as the state (see GameSession::apply).
    let human = c.human;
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
        if let Some(&(prev_fp, prev_rev, _)) = c.replay.get(req.request_id.as_str()) {
            if prev_fp == fp {
                let (_, _, body) = c.replay.get(req.request_id.as_str()).unwrap().clone();
                return Ok(ApplyOutcome::Replayed { revision: prev_rev, body });
            }
            return Err((
                StatusCode::CONFLICT,
                json!({"error": "request_id_reused_with_different_payload"}),
            ));
        }
    }

    // F12: session (generation) identity first. A revision is only
    // meaningful inside one session — after a replacement it restarts
    // at 0 — so a client that observed session 3 must not be able to
    // issue commands against a fresh session 4 that happens to sit at
    // the same revision.
    if let Some(expected) = req.expected_session_id {
        if expected != c.session_id {
            return Err((
                StatusCode::CONFLICT,
                json!({"error": "stale_session",
                       "expected": expected, "actual": c.session_id,
                       "detail": "the game you last observed has been replaced (new game or checkpoint load); re-observe before issuing commands"}),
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
        && !gate_allows(&action, last_stop, phase)
    {
        return Err((
            StatusCode::CONFLICT,
            json!({
                "error": "wrong_phase",
                "action": action.name(),
                "phase": observation::phase_name(phase),
                "stop": last_stop.unwrap_or(""),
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
    record_terminal_end(c, &stop);
    c.revision += 1;
    let body = json!({"stop_after": stop_name(&stop)});
    if !req.request_id.is_empty() {
        let id = req.request_id.clone();
        // F16: cache the exact response body and revision the original
        // run produced, so a replay returns the original outcome.
        c.replay.insert(id.clone(), (fp, c.revision, body.clone()));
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

    Ok(ApplyOutcome::Applied(body))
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
            c.capital_selection_open = false;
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
            let difficulty = state_difficulty(&c.state);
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
            c.capital_selection_open = false;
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
        ActionKind::ClosePostCombatReports => {
            let body = json!({});
            let stop = c.state.close_post_combat_reports();
            record(c, req, action, &body, &stop);
            Ok(stop)
        }
        ActionKind::CloseCouncilOfGovernors => {
            let body = json!({});
            let stop = c.state.close_council_of_governors();
            record(c, req, action, &body, &stop);
            Ok(stop)
        }
        ActionKind::CloseGameScore => {
            let body = json!({});
            let stop = c.state.close_game_score();
            record(c, req, action, &body, &stop);
            Ok(stop)
        }
        ActionKind::CloseHighScores => {
            let body = json!({});
            let stop = c.state.close_high_scores();
            record(c, req, action, &body, &stop);
            Ok(stop)
        }
        ActionKind::AcknowledgeGreatPowerLoss => {
            // The core clears the continuation only; the retail dialog's
            // close button then advances the driver, so we do the same
            // (mirrors close_post_combat_reports' clear-then-advance).
            c.state.acknowledge_great_power_loss();
            let body = json!({});
            let stop = c.state.advance_turn();
            record(c, req, action, &body, &stop);
            Ok(stop)
        }
            ActionKind::PlayTacticalBattle => {
                // Open the parked battle for interactive play. Idempotent:
                // if the battle is already live this is a no-op that just
                // confirms the view is available.
                let _progress = c.state.synchronize_army_battle();
                let note = match c.state.army_battle() {
                    Some(_) => "the battlefield is open; the /v1/games/local/tactical view is live",
                    None => "no battle to open (it was already resolved)",
                };
                let body = json!({"result": "opened", "note": note});
                record(c, req, action, &body, &stop_from_name(c.last_stop.as_deref()));
                Ok(stop_from_name(c.last_stop.as_deref()))
            }
            ActionKind::TacticalAction { hex } => {
                let h = TacticalHex::from_index(i32::try_from(*hex).unwrap_or(-1)).ok_or_else(|| (
                    StatusCode::UNPROCESSABLE_ENTITY,
                    json!({"error": "validation", "detail": format!("hex {hex} out of range (0..435)")}),
                ))?;
                tactical_side_guard(c, c.human)?;
                match c.state.army_action_at(h) {
                    Ok((act, progress)) => {
                        let action_name = format!("{:?}", act).to_lowercase();
                        let ended = progress.stop.is_some();
                        let stop = match progress.stop {
                            Some(s) => s,
                            None => stop_from_name(c.last_stop.as_deref()),
                        };
                        let note = if ended {
                            "this action ended the battle; the turn continues"
                        } else {
                            "the battle continues"
                        };
                        let body = json!({
                            "action": action_name,
                            "note": note,
                            "events": progress.events.iter().map(battle_event_value).collect::<Vec<_>>(),
                        });
                        record(c, req, action, &body, &stop);
                        Ok(stop)
                    }
                    Err(rejection) => Err((
                        StatusCode::UNPROCESSABLE_ENTITY,
                        tactical_rejection(rejection),
                    )),
                }
            }
            ActionKind::TacticalEndMove => {
                tactical_side_guard(c, c.human)?;
                match c.state.finish_selected_army_unit_action() {
                    Ok(progress) => {
                        let ended = progress.stop.is_some();
                        let stop = match progress.stop {
                            Some(s) => s,
                            None => stop_from_name(c.last_stop.as_deref()),
                        };
                        let note = if ended {
                            "this ended the battle; the turn continues"
                        } else {
                            "the action is done; the next unit in the initiative order is selected"
                        };
                        let body = json!({
                            "note": note,
                            "events": progress.events.iter().map(battle_event_value).collect::<Vec<_>>(),
                        });
                        record(c, req, action, &body, &stop);
                        Ok(stop)
                    }
                    Err(rejection) => Err((
                        StatusCode::UNPROCESSABLE_ENTITY,
                        tactical_rejection(rejection),
                    )),
                }
            }
            ActionKind::TacticalCycleTarget => {
                tactical_side_guard(c, c.human)?;
                match c.state.cycle_selected_army_target() {
                    Ok(cycle) => {
                        let stop = stop_from_name(c.last_stop.as_deref());
                        let body = json!({
                            "center": cycle.center.map(|h| h.index()),
                            "has_target": cycle.has_target,
                            "note": "the selected unit aims at the next enemy in its targeting order",
                        });
                        record(c, req, action, &body, &stop);
                        Ok(stop)
                    }
                    Err(rejection) => Err((
                        StatusCode::UNPROCESSABLE_ENTITY,
                        tactical_rejection(rejection),
                    )),
                }
            }
            ActionKind::TacticalDelegate => {
                tactical_side_guard(c, c.human)?;
                // Otto-Play: the Defence Minister takes the active side
                // (which is yours, per the guard above).
                match c.state.auto_play_army_battle_side() {
                    Ok(progress) => {
                        let ended = progress.stop.is_some();
                        let stop = match progress.stop {
                            Some(s) => s,
                            None => stop_from_name(c.last_stop.as_deref()),
                        };
                        let note = if ended {
                            "the minister finished the battle"
                        } else {
                            "the minister is playing your side; the battle continues"
                        };
                        let body = json!({
                            "note": note,
                            "events": progress.events.iter().map(battle_event_value).collect::<Vec<_>>(),
                        });
                        record(c, req, action, &body, &stop);
                        Ok(stop)
                    }
                    Err(rejection) => Err((
                        StatusCode::UNPROCESSABLE_ENTITY,
                        tactical_rejection(rejection),
                    )),
                }
            }
            ActionKind::TacticalRetreat => {
                tactical_side_guard(c, c.human)?;
                match c.state.retreat_from_army_battle() {
                    Ok(progress) => {
                        let stop = match progress.stop {
                            Some(s) => s,
                            None => stop_from_name(c.last_stop.as_deref()),
                        };
                        let body = json!({
                            "note": "all your forces withdraw from the field",
                            "events": progress.events.iter().map(battle_event_value).collect::<Vec<_>>(),
                        });
                        record(c, req, action, &body, &stop);
                        Ok(stop)
                    }
                    Err(rejection) => Err((
                        StatusCode::UNPROCESSABLE_ENTITY,
                        tactical_rejection(rejection),
                    )),
                }
            }
        ActionKind::AutoResolveLandBattle => {
            let stop = c.state.auto_resolve_land_battle();
            let body = json!({"mode": "defence_minister"});
            record(c, req, action, &body, &stop);
            Ok(stop)
        }
        ActionKind::AutoResolveNavalBattle => {
            let stop = c.state.auto_resolve_navy_battle();
            let body = json!({"mode": "strategic"});
            record(c, req, action, &body, &stop);
            Ok(stop)
        }
        ActionKind::ResolveLandBattle => {
            // P4 NAMED mode (tactical combat delegated to the Defence
            // Minister). It is only legal at a parked land-battle stop; the
            // phase/stop gate above already ensures that, and the core
            // asserts on the continuation as a second guard.
            let stop = c.state.auto_resolve_land_battle();
            let body = json!({"mode": "defence_minister",
                "note": "the original's tactical-battle preference with the Defence Minister playing both sides (the reconstruction's headless Auto). The full manual tactical battlefield is not part of this build."});
            record(c, req, action, &body, &stop);
            Ok(stop)
        }
        ActionKind::ResolveNavalBattle => {
            let stop = c.state.auto_resolve_navy_battle();
            let body = json!({"mode": "strategic",
                "note": "the original's strategic naval resolution (tier attrition); the live turn path resolves navy encounters this way."});
            record(c, req, action, &body, &stop);
            Ok(stop)
        }
        ActionKind::MoveArmy { from, to, hostile } => {
            // R10: checked narrowing at the boundary (the old
            // `*from as u16` wrapped silently for ids above 65535).
            let from16 = match u16::try_from(*from) {
                Ok(v) => v,
                Err(_) => {
                    return Err((
                        StatusCode::UNPROCESSABLE_ENTITY,
                        json!({"error": "validation", "detail": format!("from province {from} does not fit the u16 province index space")}),
                    ))
                }
            };
            let to16 = match u16::try_from(*to) {
                Ok(v) => v,
                Err(_) => {
                    return Err((
                        StatusCode::UNPROCESSABLE_ENTITY,
                        json!({"error": "validation", "detail": format!("to province {to} does not fit the u16 province index space")}),
                    ))
                }
            };
            let from_p = ProvinceId::try_new(from16).ok_or_else(|| (
                StatusCode::UNPROCESSABLE_ENTITY,
                json!({"error": "validation", "detail": format!("from province {from} out of range (0..383)")}),
            ))?;
            // Range-checked (the classifier then takes a tile of it).
            let _to_p = ProvinceId::try_new(to16).ok_or_else(|| (
                StatusCode::UNPROCESSABLE_ENTITY,
                json!({"error": "validation", "detail": format!("to province {to} out of range (0..383)")}),
            ))?;
            // F06: the source province must be yours (or a colony of
            // yours) — the original's army map can only select such a
            // province (`province_permits_army_selection`), and the core
            // paths below would happily order whatever was handed to
            // them. The owner is read from the serialized snapshot (the
            // live struct's fields are crate-private), mirroring the
            // original's rule exactly: owner == you, or owner is a minor
            // whose status is colony_of you.
            let snap = serde_json::to_value(&c.state).unwrap_or_else(|_| json!({}));
            let from_owner = match province_owner_entry(&snap, *from as usize) {
                None => {
                    return Err((
                        StatusCode::UNPROCESSABLE_ENTITY,
                        json!({"error": "validation",
                               "detail": format!("province {from} is not in this game's map")}),
                    ))
                }
                Some(None) => {
                    return Err((
                        StatusCode::UNPROCESSABLE_ENTITY,
                        json!({"error": "not_your_province",
                               "detail": format!("province {from} is unclaimed; only your own provinces (or colonies of yours) can be a move source")}),
                    ))
                }
                Some(Some(o)) => o,
            };
            if !owned_by_human(&snap, from_owner, c.human.get()) {
                return Err((
                    StatusCode::FORBIDDEN,
                    json!({"error": "not_your_province",
                           "detail": format!("province {from} belongs to nation {from_owner} (you are {}); the original's army map only selects your own provinces as a move source", c.human.get())}),
                ));
            }
            // F06: the destination tile is picked exactly as the
            // original's classifier accepts order targets (land, not a
            // city marker, not a march overlay), and the move runs
            // through the original's own click path
            // (`handle_army_selected_map_click`):
            //   friendly adjacent     : free redeploy
            //   friendly non-adjacent : redeploy, movement budget
            //                           validated AND deducted by the core
            //   hostile               : war state + sealift validation
            // so every original precondition is enforced by the core
            // itself, not by a copy of it.
            let mut target: Option<u16> = None;
            if let Some(tiles) = snap["map"]["tiles"].as_array() {
                for (i, t) in tiles.iter().enumerate() {
                    if t["province"].as_u64() == Some(*to as u64)
                        && t["terrain"].as_str() != Some("water")
                        && !t["flags"].as_str().unwrap_or("").contains("CITY_MARKER")
                        && t["per_tile_visited"].as_i64().unwrap_or(0) == 0
                    {
                        target = Some(i as u16);
                        break;
                    }
                }
            }
            let target = target.ok_or_else(|| (
                StatusCode::UNPROCESSABLE_ENTITY,
                json!({"error": "validation",
                       "detail": format!("province {to} has no addressable land tile (city markers and march overlays are not order targets)")}),
            ))?;
            let tile = TileId::try_new(target).ok_or_else(|| (
                StatusCode::UNPROCESSABLE_ENTITY,
                json!({"error": "validation", "detail": "tile out of range (0..6480)"}),
            ))?;
            let nation = c.human.nation();
            // Pre-computed for the rejection text; the handler recomputes
            // it internally (same input, same answer).
            let cursor = c.state.army_map_cursor_state(nation, Some(from_p), tile, 0, false);
            // The lab's hostile flag is an addendum the original doesn't
            // have: the original's click on a foreign province IS the
            // hostile action. Refuse to cross the caller's stated intent
            // in either direction.
            if *hostile
                && matches!(
                    cursor,
                    ArmyMapCursorState::FriendlyAdjacent
                        | ArmyMapCursorState::FriendlyNonAdjacent
                        | ArmyMapCursorState::SameProvinceCity
                ) {
                return Err((
                    StatusCode::UNPROCESSABLE_ENTITY,
                    json!({"error": "validation",
                           "detail": format!("province {to} is yours; hostile orders target foreign provinces (hostile: false redeployes inside your own provinces)")}),
                ));
            }
            if !*hostile && cursor == ArmyMapCursorState::Hostile {
                return Err((
                    StatusCode::UNPROCESSABLE_ENTITY,
                    json!({"error": "validation",
                           "detail": format!("province {to} is foreign; order against it with hostile: true (a covering war is required)")}),
                ));
            }
            // F06: the source must carry at least one movable unit
            // (idle, non-militia) — the original's army map cannot even
            // select a province without one, and the click path below
            // would silently ignore such a source (the player would
            // never learn why nothing happened).
            let movable = c
                .state
                .garrison_model(from_p)
                .units
                .iter()
                .any(|u| u.idle && !u.militia);
            if !movable {
                return Err((
                    StatusCode::UNPROCESSABLE_ENTITY,
                    json!({"error": "no_movable_units",
                           "detail": format!("no idle non-militia units in province {from} (militia cannot be ordered)")}),
                ));
            }
            match c.state.handle_army_selected_map_click(nation, from_p, tile) {
                ArmyMapClickOutcome::IssuedOrders => {
                    let route = if *hostile {
                        "hostile"
                    } else if cursor == ArmyMapCursorState::FriendlyNonAdjacent {
                        "friendly_non_adjacent"
                    } else {
                        "friendly_adjacent"
                    };
                    let note = match route {
                        "hostile" => "idle non-militia units now carry an attack order; the clash (and any capture) resolves in this turn's combat phase. Hostile orders spend no movement budget (sealift capacity was validated at placement).",
                        "friendly_non_adjacent" => "idle non-militia units now carry a redeploy order; the distance cost this turn's movement budget (the core deducted it), and the move resolves in this turn's combat phase.",
                        _ => "idle non-militia units now carry a redeploy order (adjacent provinces move free); the move resolves in this turn's combat phase.",
                    };
                    let body = json!({
                        "from": from, "to": to, "hostile": hostile, "result": "issued",
                        "route": route, "target_tile": target, "note": note,
                    });
                    c.seq += 1;
                    c.events.push_back(json!({
                        "seq": c.seq,
                        "request_id": req.request_id,
                        "action": action.name(),
                        "body": body,
                        "stop_after": c.last_stop.clone().unwrap_or_else(|| stop_name(&TurnStop::PlayerOrders).to_string()),
                        "revision": c.revision + 1,
                    }));
                    while c.events.len() > EVENT_CAP {
                        c.events.pop_front();
                    }
                    Ok(stop_from_name(c.last_stop.as_deref()))
                }
                ArmyMapClickOutcome::OrderRejected(issue) => Err((
                    StatusCode::UNPROCESSABLE_ENTITY,
                    army_order_rejection(issue, *from, *to, *hostile),
                )),
                other => {
                    let detail = match (&other, cursor) {
                        (&ArmyMapClickOutcome::Ignored, ArmyMapCursorState::EmptyOrBlocked) => {
                            if *hostile {
                                "no covering war for the destination, or the destination tile is blocked (the classifier refuses the hostile placement)".to_string()
                            } else {
                                "the destination is not reachable for a redeploy from your province".to_string()
                            }
                        }
                        (&ArmyMapClickOutcome::Ignored, ArmyMapCursorState::Hostile) =>
                            "the classifier does not take that as an order target from your province".to_string(),
                        (&ArmyMapClickOutcome::Marched, _) =>
                            "the destination tile carries a march overlay; the original marches armies there, which is not an order".to_string(),
                        (&ArmyMapClickOutcome::SelectedProvince(_), _) =>
                            "the destination is a city marker; the original re-selects provinces there (no order issued)".to_string(),
                        (&ArmyMapClickOutcome::Garrison(_), _) =>
                            "source and destination resolve to the same province".to_string(),
                        (&ArmyMapClickOutcome::SpyReport(_), _) =>
                            "the destination is foreign and the original would show a spy report there, not an order".to_string(),
                        _ => "the destination is not addressable from your selected province".to_string(),
                    };
                    Err((
                        StatusCode::UNPROCESSABLE_ENTITY,
                        json!({"error": "not_addressable", "detail": detail,
                               "cursor": format!("{cursor:?}")}),
                    ))
                }
            }
        }
        ActionKind::SetArmyOrders { province, mode } => {
            // R10: checked narrowing at the boundary (the old
            // `*province as u16` wrapped silently for ids above 65535).
            let prov16 = match u16::try_from(*province) {
                Ok(v) => v,
                Err(_) => {
                    return Err((
                        StatusCode::UNPROCESSABLE_ENTITY,
                        json!({"error": "validation", "detail": format!("province {province} does not fit the u16 province index space")}),
                    ))
                }
            };
            let prov = ProvinceId::try_new(prov16).ok_or_else(|| (
                StatusCode::UNPROCESSABLE_ENTITY,
                json!({"error": "validation", "detail": format!("province {province} out of range (0..383)")}),
            ))?;
            // F06: idle orders only apply to your own garrisons (the
            // original's army toolbar only opens on a selected own
            // province). Same snapshot rule as move_army.
            let snap = serde_json::to_value(&c.state).unwrap_or_else(|_| json!({}));
            let owner = match province_owner_entry(&snap, *province as usize) {
                None => {
                    return Err((
                        StatusCode::UNPROCESSABLE_ENTITY,
                        json!({"error": "validation", "detail": format!("province {province} is not in this game's map")}),
                    ))
                }
                Some(None) => {
                    return Err((
                        StatusCode::UNPROCESSABLE_ENTITY,
                        json!({"error": "not_your_province",
                               "detail": format!("province {province} is unclaimed; idle orders apply to your own garrisons only")}),
                    ))
                }
                Some(Some(o)) => o,
            };
            if !owned_by_human(&snap, owner, c.human.get()) {
                return Err((
                    StatusCode::FORBIDDEN,
                    json!({"error": "not_your_province",
                           "detail": format!("province {province} belongs to nation {owner} (you are {}); idle orders apply to your own garrisons only", c.human.get())}),
                ));
            }
            let mode_enum = match mode.as_str() {
                "sleep" => ArmyIdleOrderMode::Sleep,
                "latr" => ArmyIdleOrderMode::Latr,
                "done" => ArmyIdleOrderMode::Done,
                other => {
                    return Err((
                        StatusCode::UNPROCESSABLE_ENTITY,
                        json!({"error": "validation", "detail": format!("mode must be sleep|latr|done (got `{other}`)")}),
                    ))
                }
            };
            c.state.set_idle_unit_orders_on_province(prov, mode_enum);
            let body = json!({"province": province, "mode": mode, "result": "applied",
                "note": "applied to the idle units stationed there; militia and already-ordered units are untouched"});
            c.seq += 1;
            c.events.push_back(json!({
                "seq": c.seq,
                "request_id": req.request_id,
                "action": action.name(),
                "body": body,
                "stop_after": c.last_stop.clone().unwrap_or_else(|| stop_name(&TurnStop::PlayerOrders).to_string()),
                "revision": c.revision + 1,
            }));
            while c.events.len() > EVENT_CAP {
                c.events.pop_front();
            }
            Ok(stop_from_name(c.last_stop.as_deref()))
        }
        ActionKind::ReadyArmyUnit { unit } => {
            let uid = MilitaryUnitId::from_serialized(*unit);
            let exists = c.state.military_unit(uid).is_some();
            if !exists {
                return Err((
                    StatusCode::UNPROCESSABLE_ENTITY,
                    json!({"error": "no_such_unit", "detail": format!("military unit {unit} is not in the state")}),
                ));
            }
            // F06: ready/deselect only your own units (the original's
            // selection toolbar only lists your garrisons).
            let snap = serde_json::to_value(&c.state).unwrap_or_else(|_| json!({}));
            if let Some(uv) = snap["military_units"].get(&unit.to_string()) {
                if let Some(owner) = uv["owner_nation"].as_u64() {
                    if owner != c.human.get() as u64 {
                        return Err((
                            StatusCode::FORBIDDEN,
                            json!({"error": "not_your_unit",
                                   "detail": format!("military unit {unit} belongs to nation {owner} (you are {}); you can only ready your own units", c.human.get())}),
                        ));
                    }
                }
            }
            let before = c.state.military_unit(uid).map(|u| u.order().code());
            c.state.toggle_garrison_unit_ready(uid);
            let after = c.state.military_unit(uid).map(|u| u.order().code());
            let body = json!({"unit": unit,
                "order_before": before.map(|o| o.get()),
                "order_after": after.map(|o| o.get()),
                "result": if before == after { "unchanged" } else { "toggled" },
                "note": "ready (idle) selects the unit for movement; again deselects. militia is not selectable."});
            c.seq += 1;
            c.events.push_back(json!({
                "seq": c.seq,
                "request_id": req.request_id,
                "action": action.name(),
                "body": body,
                "stop_after": c.last_stop.clone().unwrap_or_else(|| stop_name(&TurnStop::PlayerOrders).to_string()),
                "revision": c.revision + 1,
            }));
            while c.events.len() > EVENT_CAP {
                c.events.pop_front();
            }
            Ok(stop_from_name(c.last_stop.as_deref()))
        }
        ActionKind::NavyOrder { force, order, target, target_id } => {
            let force_id = TaskForceId::new(*force as usize);
            let force_owner = c.state.task_force(force_id).map(|f| f.nation);
            if force_owner.is_none() {
                return Err((
                    StatusCode::UNPROCESSABLE_ENTITY,
                    json!({"error": "no_such_force", "detail": format!("task force {force} is not in the state (re-read the navy view; the engine frees a force when it has no ships left)")}),
                ));
            }
            // F06: navy orders only for your own forces (the original's
            // navy dialog only opens on your task forces).
            if force_owner != Some(c.human.nation()) {
                return Err((
                    StatusCode::FORBIDDEN,
                    json!({"error": "not_your_force",
                           "detail": format!("task force {force} belongs to nation {} (you are {}); you can only order your own forces", force_owner.unwrap().get(), c.human.get())}),
                ));
            }
            let order_raw = match order.as_str() {
                "sail" => 1,
                "patrol" => 3,
                "marines" => 5,
                "blockade" => 6,
                "repair" => 8,
                "evade" => 9,
                other => {
                    return Err((
                        StatusCode::UNPROCESSABLE_ENTITY,
                        json!({"error": "validation", "detail": format!("order must be sail|patrol|marines|blockade|repair|evade (got `{other}`)")}),
                    ))
                }
            };
            let order_enum = NavyOrder::from_retail(order_raw)
                .ok_or_else(|| (
                    StatusCode::UNPROCESSABLE_ENTITY,
                    json!({"error": "validation", "detail": "unrecognized navy order"}),
                ))?;
            // R06: the original player path — TNavyMgr::DoTileClick +
            // TTaskForce::IsValidTarget + mouse code (pinned
            // player.rs:555-620) — validates the ORDER/TARGET PAIR,
            // not just the low-level setter. The decomp cursor codes:
            // 0x0c patrol at own port, 0x0d sail to own port, 0x0e
            // blockade of a hostile port adjacent to the force's
            // current zone, 0x0f sail (any sea zone), 0x10 marines
            // landing on a province owned by an established-war
            // nation, 1 = not offered.
            //
            // The marines reach check is the map picture's
            // `TZone::LightUp` preparation (0x00560ba0): the pinned
            // Rust has no map picture, so the runtime reach flag is
            // never prepared — the gateway reproduces the preparation
            // read-only (patch 0009): the secondary neighbours of the
            // force's own zone, with at least one selected ship that
            // can move.
            //
            // Repair/evade are toolbar orders in retail (no
            // map-click target), so they keep the low-level setter's
            // own semantics and take no target.
            let location = c.state.task_force(force_id).unwrap().location;
            let offered_code = match (order_enum, target.as_str()) {
                (NavyOrder::Patrol, "none") => {
                    // The original offers patrol at the force's own
                    // zone, and only when that zone is a port (0x0c).
                    Some(c.state.navy_zone_map_order(force_id, location))
                }
                (NavyOrder::Sail, "zone") | (NavyOrder::Blockade, "zone") => {
                    // R10: checked narrowing at the boundary (the old
                    // `*target_id as u16` wrapped silently for ids
                    // above 65535).
                    let zone16 = match u16::try_from(*target_id) {
                        Ok(v) => v,
                        Err(_) => {
                            return Err((
                                StatusCode::UNPROCESSABLE_ENTITY,
                                json!({"error": "navy_target_out_of_range",
                                       "detail": format!("zone {target_id} does not fit the u16 zone index space")}),
                            ))
                        }
                    };
                    let zone_count = c.state.ocean().zones.len();
                    if zone16 >= zone_count as u16 {
                        return Err((
                            StatusCode::UNPROCESSABLE_ENTITY,
                            json!({"error": "navy_target_out_of_range",
                                   "detail": format!("sea zone {target_id} does not exist (the ocean has {zone_count} zones)")}),
                        ));
                    }
                    let zone = OceanZoneId::new(zone16);
                    if !c.state.navy_zone_is_valid_target(force_id, zone) {
                        return Err((
                            StatusCode::UNPROCESSABLE_ENTITY,
                            json!({"error": "navy_target_unreachable",
                                   "detail": "that sea zone is not reachable from the force's current zone (the hop-limited reach rule); nothing was committed"}),
                        ));
                    }
                    Some(c.state.navy_zone_map_order(force_id, zone))
                }
                (NavyOrder::Marines, "province") => {
                    // R10: checked narrowing (the old `as u16`).
                    let p16 = match u16::try_from(*target_id) {
                        Ok(v) => v,
                        Err(_) => {
                            return Err((
                                StatusCode::UNPROCESSABLE_ENTITY,
                                json!({"error": "navy_target_out_of_range",
                                       "detail": format!("province {target_id} does not fit the u16 province index space")}),
                            ))
                        }
                    };
                    let prov = match ProvinceId::try_new(p16) {
                        Some(p) => p,
                        None => {
                            return Err((
                                StatusCode::UNPROCESSABLE_ENTITY,
                                json!({"error": "navy_target_out_of_range",
                                       "detail": format!("province {target_id} out of range (0..383)")}),
                            ))
                        }
                    };
                    if !c.state.province_navy_order_reachable(force_id, prov) {
                        return Err((
                            StatusCode::UNPROCESSABLE_ENTITY,
                            json!({"error": "navy_target_unreachable",
                                   "detail": "that province is not in the force's landing reach set (the original's LightUp preparation: the secondary neighbours of the force's current zone, with a selected ship that can move); nothing was committed"}),
                        ));
                    }
                    Some(c.state.navy_province_map_order(force_id, prov))
                }
                // Repair/evade: toolbar orders, no map target.
                (NavyOrder::Repair, "none") | (NavyOrder::Evade, "none") => None,
                (o, t) => {
                    return Err((
                        StatusCode::UNPROCESSABLE_ENTITY,
                        json!({"error": "navy_order_target_mismatch",
                               "detail": format!("the original pairs {o:?} with a different target than `{t}` (patrol takes no target and is offered at a port; sail and blockade take a sea zone; marines take a province; repair and evade take no target)")}),
                    ))
                }
            };
            if let Some(code) = offered_code {
                let (offered, detail) = match (order_enum, code) {
                    (NavyOrder::Patrol, 0x0c)
                    | (NavyOrder::Sail, 0x0d)
                    | (NavyOrder::Sail, 0x0f)
                    | (NavyOrder::Blockade, 0x0e)
                    | (NavyOrder::Marines, 0x10) => (true, String::new()),
                    (NavyOrder::Patrol, 1) => (
                        false,
                        "patrol is offered only at the force's own zone while that zone is a port".to_owned(),
                    ),
                    (NavyOrder::Sail, 1) => (
                        false,
                        "sail is offered on any sea zone and on your own port zones; this candidate offers no sail order (a foreign port is not a sail target — a blockade is the offered order on a hostile port adjacent to the force's zone)".to_owned(),
                    ),
                    (NavyOrder::Blockade, 1) => (
                        false,
                        "blockade is offered only on a hostile port whose first primary neighbour is the force's current zone, with an established war (a war declared in the current economic turn is not yet established for the original's war check)".to_owned(),
                    ),
                    (NavyOrder::Marines, 1) => (
                        false,
                        "marines landing is offered only on a province owned by a nation at an established war with you (a war declared in the current economic turn is not yet established for the original's war check)".to_owned(),
                    ),
                    _ => (
                        false,
                        format!("the original does not offer that order/target pair (cursor code {code:#x})"),
                    ),
                };
                if !offered {
                    return Err((
                        StatusCode::UNPROCESSABLE_ENTITY,
                        json!({"error": "navy_order_not_offered",
                               "detail": detail,
                               "cursor_code": format!("{code:#x}")}),
                    ));
                }
            }
            let target_enum = match (order_enum, target.as_str()) {
                (NavyOrder::Patrol, "none")
                | (NavyOrder::Repair, "none")
                | (NavyOrder::Evade, "none") => TaskForceTarget::None,
                (NavyOrder::Sail, "zone") | (NavyOrder::Blockade, "zone") => {
                    let zone16 = u16::try_from(*target_id).unwrap();
                    TaskForceTarget::Zone(OceanZoneId::new(zone16))
                }
                (NavyOrder::Marines, "province") => {
                    let p16 = u16::try_from(*target_id).unwrap();
                    TaskForceTarget::Province(ProvinceId::try_new(p16).unwrap())
                }
                _ => unreachable!(),
            };
            let ok = c.state.submit_navy_order(force_id, order_enum, target_enum);
            if !ok {
                return Err((
                    StatusCode::UNPROCESSABLE_ENTITY,
                    json!({"error": "order_rejected", "detail": "the core refuses that order (no selected ships remain in the force after the submission's own reselection); nothing was committed"}),
                ));
            }
            let body = json!({"force": force, "order": order, "target": target, "target_id": target_id, "result": "submitted",
                "note": "the order is queued; it executes in this turn's navy-order phase (sail moves, patrol/blockade hold, marines land, repair restores strength at a port)."});
            c.seq += 1;
            c.events.push_back(json!({
                "seq": c.seq,
                "request_id": req.request_id,
                "action": action.name(),
                "body": body,
                "stop_after": c.last_stop.clone().unwrap_or_else(|| stop_name(&TurnStop::PlayerOrders).to_string()),
                "revision": c.revision + 1,
            }));
            while c.events.len() > EVENT_CAP {
                c.events.pop_front();
            }
            Ok(stop_from_name(c.last_stop.as_deref()))
        }
        ActionKind::NavyAggression { force, aggression } => {
            let force_id = TaskForceId::new(*force as usize);
            let force_owner = c.state.task_force(force_id).map(|f| f.nation);
            if force_owner.is_none() {
                return Err((
                    StatusCode::UNPROCESSABLE_ENTITY,
                    json!({"error": "no_such_force", "detail": format!("task force {force} is not in the state")}),
                ));
            }
            // F06: aggression settings only for your own forces.
            if force_owner != Some(c.human.nation()) {
                return Err((
                    StatusCode::FORBIDDEN,
                    json!({"error": "not_your_force",
                           "detail": format!("task force {force} belongs to nation {} (you are {}); you can only set aggression on your own forces", force_owner.unwrap().get(), c.human.get())}),
                ));
            }
            let agg = match aggression.as_str() {
                "cautious" => NavalAggression::Cautious,
                "balanced" => NavalAggression::Balanced,
                "aggressive" => NavalAggression::Aggressive,
                other => {
                    return Err((
                        StatusCode::UNPROCESSABLE_ENTITY,
                        json!({"error": "validation", "detail": format!("aggression must be cautious|balanced|aggressive (got `{other}`)")}),
                    ))
                }
            };
            c.state.set_task_force_aggression(force_id, agg);
            let body = json!({"force": force, "aggression": aggression, "result": "applied",
                "note": "the engagement level the force uses when resolving encounters (cautious retreats more readily, aggressive presses)"});
            c.seq += 1;
            c.events.push_back(json!({
                "seq": c.seq,
                "request_id": req.request_id,
                "action": action.name(),
                "body": body,
                "stop_after": c.last_stop.clone().unwrap_or_else(|| stop_name(&TurnStop::PlayerOrders).to_string()),
                "revision": c.revision + 1,
            }));
            while c.events.len() > EVENT_CAP {
                c.events.pop_front();
            }
            Ok(stop_from_name(c.last_stop.as_deref()))
        }
        ActionKind::FormNavyForce { zone } => {
            // R10: checked narrowing at the boundary (the old
            // `*zone as u16` wrapped silently for ids above 65535).
            let zone16 = match u16::try_from(*zone) {
                Ok(v) => v,
                Err(_) => {
                    return Err((
                        StatusCode::UNPROCESSABLE_ENTITY,
                        json!({"error": "validation",
                               "detail": format!("zone {zone} does not fit the u16 zone index space")}),
                    ))
                }
            };
            let zone_id = OceanZoneId::new(zone16);
            let zone_count = c.state.ocean().zones.len();
            if zone16 >= zone_count as u16 {
                return Err((
                    StatusCode::UNPROCESSABLE_ENTITY,
                    json!({"error": "validation", "detail": format!("ocean zone {zone} does not exist (the ocean has {zone_count} zones)")}),
                ));
            }
            match c.state.demand_task_force_for_zone(zone_id, human.nation()) {
                Some(f) => {
                    let body = json!({
                        "zone": zone,
                        "force": id_u64(f),
                        "result": "formed",
                        "note": "the unorganized warships of yours in that zone are now a task force (all selected); navy orders can target it",
                    });
                    c.seq += 1;
                    c.events.push_back(json!({
                        "seq": c.seq,
                        "request_id": req.request_id,
                        "action": action.name(),
                        "body": body,
                        "stop_after": c.last_stop.clone().unwrap_or_else(|| stop_name(&TurnStop::PlayerOrders).to_string()),
                        "revision": c.revision + 1,
                    }));
                    while c.events.len() > EVENT_CAP {
                        c.events.pop_front();
                    }
                    Ok(stop_from_name(c.last_stop.as_deref()))
                }
                None => Err((
                    StatusCode::UNPROCESSABLE_ENTITY,
                    json!({"error": "no_loose_ships", "detail": format!("no unorganized warship of yours sits in ocean zone {zone}; there is nothing to form a force from")}),
                )),
            }
        }
        ActionKind::SetCityOrder { order, quantity } => {
            let cid = crate::commands::city_order_ref(order).ok_or_else(|| {
                (
                    StatusCode::UNPROCESSABLE_ENTITY,
                    json!({"error": "validation", "detail": format!("unknown order `{order}`; the full vocabulary is the `city-orders` endpoint")}),
                )
            })?;
            // Advanced ship slots are no_ship until technology unlocks a
            // type into them; an order there is a silent no-op in the core
            // (quantity recorded, nothing built), so refuse it explicitly.
            if ship_slot_locked(&serde_json::to_value(&c.state).unwrap_or_else(|_| json!({})), human.get(), &order) {
                return Err((
                    StatusCode::UNPROCESSABLE_ENTITY,
                    json!({"error": "locked", "detail": format!("order `{order}`: ship slot has no ship type yet (unlocks with technology); nothing would be built")}),
                ));
            }
            // The university recruits exactly seven specialist kinds. A
            // recruit kind outside that set (e.g. the developer, a
            // diplomatic reward in retail) is not an ordinary player
            // order; a capability-locked kind is not yet unlocked.
            if let Some(kind) = order.strip_prefix("civilian_recruit:") {
                let snap = serde_json::to_value(&c.state).unwrap_or_else(|_| json!({}));
                if !university_recruitable(kind) {
                    return Err((
                        StatusCode::UNPROCESSABLE_ENTITY,
                        json!({"error": "not_university_row", "detail": format!("order `{order}`: the university recruits seven specialist kinds (miner, prospector, farmer, forester, engineer, rancher, driller); `{kind}` is not an ordinary player recruit (the developer is a diplomatic reward)")}),
                    ));
                }
                if !university_kind_open(&snap, human.get(), kind) {
                    return Err((
                        StatusCode::UNPROCESSABLE_ENTITY,
                        json!({"error": "capability_locked", "detail": format!("order `{order}`: the `{kind}` capability is not unlocked for this nation yet")}),
                    ));
                }
            }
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
            // F16: the core's verdict belongs in the response envelope, not
            // only in the event stream. A rejected order is a 422 refusal.
            // The session still advanced (the retail dialog close advances
            // the phase machine whatever the row's outcome), so the event
            // and the phase advance are recorded before this answer; a
            // replay of the request returns the same original outcome.
            match update {
                imperialism_core::CityOrderUpdate::Applied => Ok(stop),
                imperialism_core::CityOrderUpdate::Rejected(limit) => Err((
                    StatusCode::UNPROCESSABLE_ENTITY,
                    json!({"error": "rejected",
                        "detail": format!("order `{order}` quantity {quantity}: the core refused it (limit {} / {:?})",
                            limit.maximum, limit.constraint)}),
                )),
            }
        }
        ActionKind::EngineerConstruct { unit, choice } => {
            let choice_name = choice.clone();
            let choice = crate::commands::engineer_choice_ref(choice).ok_or_else(|| (
                StatusCode::UNPROCESSABLE_ENTITY,
                json!({"error": "validation", "detail": format!("unknown construction choice `{choice_name}`")}),
            ))?;
            let uid = imperialism_core::CivilianUnitId::from_serialized(*unit);
            // F06: construction only with your own engineers (the
            // original's construction dialog only opens on your units).
            let snap = serde_json::to_value(&c.state).unwrap_or_else(|_| json!({}));
            match snap["civilian_units"].get(&unit.to_string()) {
                None => {
                    return Err((
                        StatusCode::CONFLICT,
                        json!({"error": "no_such_unit", "detail": format!("engineer {unit} is not in the state")}),
                    ));
                }
                Some(uv) => {
                    let owner = uv["owner_nation"].as_u64().unwrap_or(u64::MAX);
                    if owner != c.human.get() as u64 {
                        return Err((
                            StatusCode::FORBIDDEN,
                            json!({"error": "not_your_unit",
                                   "detail": format!("engineer {unit} belongs to nation {owner} (you are {}); you can only build with your own engineers", c.human.get())}),
                        ));
                    }
                }
            }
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
                        Some(o) if o == c.human.get() as u64 => {}
                        Some(o) if o < 8 => {
                            return Err((
                                StatusCode::FORBIDDEN,
                                json!({"error": "not_your_unit",
                                       "detail": format!("unit {unit} belongs to nation {o}, not yours ({}); the game only lets you move your own workers", c.human.get())}),
                            ))
                        }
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
        // F13: the original's civilian work vocabulary. The classifier is
        // the core's own; these commands execute exactly the branches
        // move_civilian used to report.
        ActionKind::Prospect { unit, tile } =>
            apply_civilian_tile_work(c, req, action, *unit, *tile, CivilianWorkBranch::Prospect),
        ActionKind::DevelopResource { unit, tile } =>
            apply_civilian_tile_work(c, req, action, *unit, *tile, CivilianWorkBranch::Develop),
        ActionKind::BuildRail { unit, tile } =>
            apply_civilian_tile_work(c, req, action, *unit, *tile, CivilianWorkBranch::Rail),
        ActionKind::PurchaseLand { unit, tile } => {
            let tile16 = u16::try_from(*tile).map_err(|_| (
                StatusCode::UNPROCESSABLE_ENTITY,
                json!({"error": "validation", "detail": "tile out of range (0..6480)"}),
            ))?;
            let tid = TileId::try_new(tile16).ok_or_else(|| (
                StatusCode::UNPROCESSABLE_ENTITY,
                json!({"error": "validation", "detail": "tile out of range (0..6480)"}),
            ))?;
            let uid = CivilianUnitId::from_serialized(*unit);
            civilian_owned_by_human(c, *unit)?;
            let pre = c.state.civilian_tile_action(uid, tid);
            if pre != CivilianTileAction::PurchaseLand {
                return Err((
                    StatusCode::UNPROCESSABLE_ENTITY,
                    json!({"error": "not_a_purchase",
                           "tile_action": GameSession::tile_action_name(pre),
                           "detail": "the core classifies that destination differently; a land purchase exists only where a developer stands on eligible foreign land carrying sellable resources"}),
                ));
            }
            // The core's own two-stage confirmation (preview above, confirm
            // here): eligibility and the treasury are re-checked at issue.
            let cost = c.state.developer_tile_purchase_cost(tid);
            match c.state.confirm_developer_tile_purchase(uid, tid) {
                Ok(()) => {
                    let body = json!({
                        "unit": unit,
                        "tile": tile16,
                        "result": "ordered",
                        "work": "purchase_land",
                        "cost": cost,
                        "turns": 1,
                        "note": "the land purchase completes over the coming turns (the tile becomes yours and its visible resources develop); the turn does not advance"
                    });
                    record_no_advance(c, req, action, &body);
                    Ok(stop_from_name(c.last_stop.as_deref()))
                }
                Err(CivilianOrderRejection::InsufficientFunds) => Err((
                    StatusCode::UNPROCESSABLE_ENTITY,
                    json!({"error": "insufficient_funds",
                           "cost": cost,
                           "detail": format!("the land costs {cost}; your available cash does not cover it")}),
                )),
                Err(other) => Err((
                    StatusCode::CONFLICT,
                    json!({"error": "rejected", "detail": format!("{other:?}")}),
                )),
            }
        }
        ActionKind::CancelCivilianWork { unit } => {
            let uid = CivilianUnitId::from_serialized(*unit);
            let unit_v = civilian_owned_by_human(c, *unit)?;
            let snap = serde_json::to_value(&c.state).unwrap_or_else(|_| json!({}));
            // Which order the unit carries (serialized: a string for the
            // idle modes, {"kind": {...}} for a work order).
            let order = unit_v.get("order").cloned().unwrap_or(Value::Null);
            let kind = order.as_object().and_then(|o| o.keys().next()).cloned();
            if matches!(
                kind.as_deref(),
                None | Some("idle") | Some("sleep") | Some("later") | Some("done")
            ) {
                return Err((
                    StatusCode::CONFLICT,
                    json!({"error": "nothing_to_cancel",
                           "detail": "the unit has no active work order to cancel"}),
                ));
            }
            // The refund, at the original rate, read from the core's own
            // tables (the unit's current tile after the order moved it).
            let cur_tile = unit_v.get("location")
                .and_then(|l| l.get("OnMap")).or_else(|| unit_v.get("location")
                    .and_then(|l| l.get("onMap"))).and_then(|v| v.as_u64()).unwrap_or(0);
            let cur_tile_v = snap["map"]["tiles"].get(cur_tile as usize).cloned().unwrap_or(Value::Null);
            let terrain = cur_tile_v.get("terrain").and_then(|t| t.as_str()).unwrap_or("");
            let refund = match kind.as_deref() {
                Some("redeploy") => 0,
                Some("lay_rail") => rail_cost_by_terrain(terrain),
                Some("build_depot") => 2_000,
                Some("build_port") => 3_000,
                Some("prospect") => 0,
                Some("develop_resource") => {
                    let extractive = matches!(
                        unit_v.get("unit_type").and_then(|v| v.as_str()),
                        Some("miner") | Some("driller"));
                    let key = if extractive { "extractive" } else { "surface" };
                    let class = cur_tile_v.get("development").and_then(|d| d.get(key))
                        .and_then(|v| v.as_i64()).unwrap_or(0);
                    develop_cost_by_class(class)
                }
                Some("build_fort") => {
                    let level = cur_tile_v.get("province").and_then(|p| p.as_u64())
                        .and_then(|p| snap["map"]["provinces"].get(p as usize))
                        .and_then(|p| p.get("fort_level")).and_then(|v| v.as_str())
                        .unwrap_or("none");
                    fort_cost_by_level(level)
                }
                Some("purchase_land") => {
                    // The unit's current tile is always a valid map tile in
                    // this game; the fallback is only the degenerate case
                    // of a corrupted snapshot (tile 0 is valid in every
                    // map) and the refund then reads that tile.
                    let tid = TileId::try_new(u16::try_from(cur_tile).unwrap_or(0))
                        .unwrap_or_else(|| TileId::try_new(0).expect("tile 0 is always valid"));
                    c.state.developer_tile_purchase_cost(tid)
                }
                _ => 0,
            };
            match c.state.cancel_civilian_work_order(uid) {
                Ok(()) => {
                    let body = json!({
                        "unit": unit,
                        "result": "cancelled",
                        "refund": refund,
                        "note": "the unit returns to its source tile, its order is idle, and the work cost is refunded at the original rate"
                    });
                    record_no_advance(c, req, action, &body);
                    Ok(stop_from_name(c.last_stop.as_deref()))
                }
                Err(other) => Err((
                    StatusCode::CONFLICT,
                    json!({"error": "rejected", "detail": format!("the core refuses the cancellation: {other:?}")}),
                )),
            }
        }
        ActionKind::SetTradeOrder {
            commodity,
            order,
            quantity,
        } => {
            // The oil/fuel rows are gated by the advanced-production
            // capability; the core would silently ignore the order there,
            // so the gateway refuses it with a readable reason instead.
            // (GameState fields are crate-private, so the capability is
            // read from the serialized snapshot: the OilDrilling slot of
            // the global unlocks table.)
            let snap = serde_json::to_value(&c.state).unwrap_or_else(|_| json!({}));
            let oil_unlocked = snap["technology"]["global_unlocks_by_technology"]
                .get("oil_drilling")
                .and_then(|v| v.as_bool())
                .unwrap_or(false);
            if matches!(commodity, TradeCommodity::Oil | TradeCommodity::Fuel) && !oil_unlocked {
                return Err((
                    StatusCode::UNPROCESSABLE_ENTITY,
                    json!({"error": "capability_locked", "detail": format!("{commodity:?} trading unlocks with the advanced production capability (oil drilling)")}),
                ));
            }
            let requested = match order {
                TradeOrderKind::Clear => PlayerTradeOrder::None,
                TradeOrderKind::Buy => PlayerTradeOrder::Buy,
                TradeOrderKind::Sell => PlayerTradeOrder::Sell((*quantity).max(1)),
            };
            // The core enforces its own limits (4 simultaneous buy bids,
            // sales clamped to stock and the merchant marine) and returns
            // the effective order; we report it verbatim.
            let effective = c.state.set_player_trade_order(human, *commodity, requested);
            // Core gap, patched at the gateway: set_player_trade_order
            // writes the potential but does NOT refresh
            // remembered_trade_offers_by_resource (only the step_*
            // controller path does). The per-turn recall
            // (recall_trade_bids) restores item_potentials from that
            // snapshot, so an unremembered order is silently wiped at
            // the next trade phase — which is exactly why the P2-era
            // 56-combination scan never saw an organic Offer Sheet.
            // The public GameState::remember_trade_bids(nation) is the
            // core's own snapshot (a clone_from of the potentials).
            c.state.remember_trade_bids(human);
            let effective_name = match effective {
                PlayerTradeOrder::None => "none".to_owned(),
                PlayerTradeOrder::Buy => "buy".to_owned(),
                PlayerTradeOrder::Sell(n) => format!("sell {n}"),
            };
            let commodity_name = serde_json::to_value(commodity)
                .ok()
                .and_then(|v| v.as_str().map(str::to_owned))
                .unwrap_or_else(|| "?".to_owned());
            let body = json!({
                "commodity": commodity_name,
                "requested": match requested {
                    PlayerTradeOrder::None => "none",
                    PlayerTradeOrder::Buy => "buy",
                    PlayerTradeOrder::Sell(_) => "sell",
                },
                "effective": effective_name,
            });
            // The retail bid screen closes on the current stop; the turn
            // only advances when the player ends their orders.
            c.seq += 1;
            c.events.push_back(json!({
                "seq": c.seq,
                "request_id": req.request_id,
                "action": action.name(),
                "body": body,
                "stop_after": c.last_stop.clone().unwrap_or_else(|| stop_name(&TurnStop::PlayerOrders).to_string()),
                "revision": c.revision + 1,
            }));
            while c.events.len() > EVENT_CAP {
                c.events.pop_front();
            }
            Ok(stop_from_name(c.last_stop.as_deref()))
        }
        ActionKind::DiplomacyOrder {
            target,
            kind,
            grant_amount,
            recurring,
            policy_score,
            confirm,
        } => {
            let target_name = nation_id_name(*target);
            // The core's toggle functions carry the retail validation (the
            // `proposalArrayMode` rejection codes) and the treasury rules;
            // the gateway only pre-validates the argument domains the core
            // asserts on, so a bad argument is a 422 instead of a panic.
            let result = match kind {
                DiplomacyOrderKind::Consulate => c
                    .state
                    .toggle_player_diplomacy_policy(
                        human,
                        *target,
                        DiplomacyPolicy::BuildConsulate,
                        *confirm,
                    ),
                DiplomacyOrderKind::Embassy => c
                    .state
                    .toggle_player_diplomacy_policy(
                        human,
                        *target,
                        DiplomacyPolicy::BuildEmbassy,
                        *confirm,
                    ),
                DiplomacyOrderKind::NonAggressionPact => c
                    .state
                    .toggle_player_diplomacy_policy(
                        human,
                        *target,
                        DiplomacyPolicy::NonAggressionPact,
                        *confirm,
                    ),
                DiplomacyOrderKind::Alliance => c
                    .state
                    .toggle_player_diplomacy_policy(
                        human,
                        *target,
                        DiplomacyPolicy::Alliance,
                        *confirm,
                    ),
                DiplomacyOrderKind::Peace => c
                    .state
                    .toggle_player_diplomacy_policy(
                        human,
                        *target,
                        DiplomacyPolicy::PeaceTreaty,
                        *confirm,
                    ),
                DiplomacyOrderKind::DeclareWar => c
                    .state
                    .toggle_player_diplomacy_policy(
                        human,
                        *target,
                        DiplomacyPolicy::DeclareWar,
                        *confirm,
                    ),
                DiplomacyOrderKind::Incorporate => c
                    .state
                    .toggle_player_diplomacy_policy(
                        human,
                        *target,
                        DiplomacyPolicy::JoinEmpire,
                        *confirm,
                    ),
                DiplomacyOrderKind::ColonyBoycott => c
                    .state
                    .toggle_player_colony_boycott(human, *target),
                DiplomacyOrderKind::Grant => {
                    if !matches!(grant_amount, 1_000 | 3_000 | 5_000 | 10_000) {
                        return Err((
                            StatusCode::UNPROCESSABLE_ENTITY,
                            json!({"error": "validation", "detail": "grant_amount must be one of 1000, 3000, 5000, 10000"}),
                        ));
                    }
                    c.state.toggle_player_diplomacy_grant(
                        human,
                        *target,
                        DiplomacyGrant {
                            amount: *grant_amount,
                            recurring: *recurring,
                        },
                    )
                }
                DiplomacyOrderKind::Subsidy => {
                    if !matches!(policy_score, 95 | 90 | 75 | 50 | 25 | 0) {
                        return Err((
                            StatusCode::UNPROCESSABLE_ENTITY,
                            json!({"error": "validation", "detail": "policy_score must be one of 95, 90, 75, 50, 25, 0 (the subsidy ladder; the boycott is its own kind)"}),
                        ));
                    }
                    c.state
                        .toggle_player_trade_policy(human, *target, TradePolicyScore::new(*policy_score))
                }
                DiplomacyOrderKind::Boycott => c
                    .state
                    .toggle_player_trade_policy(
                        human,
                        *target,
                        TradePolicyScore::BOYCOTT,
                    ),
            };
            // Player-language outcome. Rejections are the core's own retail
            // codes; the entanglement confirmation is preserved as its own
            // decision (never silently accepted, never silently retried).
            let (status, body) = match result {
                imperialism_core::PlayerDiplomacyOrderResult::Applied => (
                    StatusCode::OK,
                    json!({
                        "result": "applied",
                        "target": *target,
                        "target_name": target_name,
                        "note": diplomacy_order_note(kind, *target),
                    }),
                ),
                imperialism_core::PlayerDiplomacyOrderResult::NotApplied => (
                    StatusCode::CONFLICT,
                    json!({"result": "not_applied", "detail": "the cost does not fit your current diplomacy budget; nothing was charged"}),
                ),
                imperialism_core::PlayerDiplomacyOrderResult::SelectedNation => (
                    StatusCode::UNPROCESSABLE_ENTITY,
                    json!({"result": "selected_nation", "detail": "that is your own nation"}),
                ),
                imperialism_core::PlayerDiplomacyOrderResult::NeedsEntanglementConfirmation => (
                    StatusCode::CONFLICT,
                    json!({
                        "result": "entanglement_confirmation_required",
                        "target": *target,
                        "target_name": target_name,
                        "detail": format!("{target_name} is entangled in other wars. Accepting this treaty inherits those wars — an explicit confirmation is required."),
                        "confirm": "re-issue the same order with confirm=true to accept the entanglements",
                    }),
                ),
                imperialism_core::PlayerDiplomacyOrderResult::Rejected(rejection) => (
                    StatusCode::UNPROCESSABLE_ENTITY,
                    json!({
                        "result": "rejected",
                        "rejection": serde_json::to_value(rejection).ok().and_then(|v| v.as_str().map(str::to_owned)),
                        "detail": diplomacy_rejection_phrase(rejection),
                    }),
                ),
            };
            // Like move_civilian: no turn advance; the posted order is
            // processed by the core's diplomacy phase when the turn runs.
            let body_ref = &body;
            c.seq += 1;
            c.events.push_back(json!({
                "seq": c.seq,
                "request_id": req.request_id,
                "action": action.name(),
                "body": body_ref,
                "stop_after": c.last_stop.clone().unwrap_or_else(|| stop_name(&TurnStop::PlayerOrders).to_string()),
                "revision": c.revision + 1,
            }));
            while c.events.len() > EVENT_CAP {
                c.events.pop_front();
            }
            match status {
                StatusCode::OK => Ok(stop_from_name(c.last_stop.as_deref())),
                other => Err((other, body)),
            }
        }
        // F15: the original's technology store. Purchase and cancel are
        // the two explicit branches of the core's single toggle; the
        // capability itself lands when the core's technology phase
        // processes the pending purchase, so no turn advance here either.
        ActionKind::PurchaseTechnology { technology }
        | ActionKind::CancelTechnology { technology } => {
            let is_purchase = matches!(action, ActionKind::PurchaseTechnology { .. });
            let tech = imperialism_core::Technology::from_index(*technology).ok_or_else(|| (
                StatusCode::UNPROCESSABLE_ENTITY,
                json!({"error": "validation", "detail": "technology slot out of range (0..28)"}),
            ))?;
            let name = technology_name(*technology);
            let cost = GameState::technology_purchase_cost(tech);
            // The player-facing status pre-check (the retail dialog shows
            // it before the click commits): the snapshot carries the
            // per-nation status table keyed by the slot's serde name.
            let tech_key = serde_json::to_value(tech)
                .unwrap_or_else(|_| json!("?"))
                .as_str()
                .unwrap_or("?")
                .to_owned();
            let snap = serde_json::to_value(&c.state).unwrap_or_else(|_| json!({}));
            // The per-nation status row: the serde document carries it as
            // a list indexed by major index (an object in older builds);
            // handle both so the pre-check can never silently fall back
            // to the default (that made a pending purchase look
            // not-started and double-toggled it).
            let rows = &snap["technology"]["research_status_by_nation"];
            let nation_key = human.get().to_string();
            let row = if rows.is_array() {
                rows.get(human.get() as usize).cloned()
            } else {
                rows.get(&nation_key).cloned()
            };
            let status = row
                .and_then(|r| r.get(&tech_key).cloned())
                .and_then(|v| v.as_str().map(str::to_owned))
                .unwrap_or_else(|| "not_started".to_owned());
            let want = if is_purchase { "not_started" } else { "pending" };
            if status != want {                return Err((
                    StatusCode::CONFLICT,
                    json!({"error": if is_purchase { "not_purchasable" } else { "not_purchased" },
                           "status": status,
                           "detail": if is_purchase {
                               if status == "pending" {
                                   format!("{name} is already purchased and pending; its capability applies in the technology phase (cancel_technology refunds it while it is unapplied)")
                               } else {
                                   format!("{name} is already researched; its capability is active")
                               }
                           } else {
                               format!("{name} has no purchase to cancel (its status is {status}; the refund branch exists only while a purchase is pending and unapplied)")
                           },
                    }),
                ));
            }
            match c.state.toggle_technology_research(c.human, tech) {
                Ok(imperialism_core::TechnologyResearchToggle::Purchased) => {
                    let body = json!({
                        "technology": *technology,
                        "name": name,
                        "result": "purchased",
                        "cost": cost,
                        "completion_year": c.state.technology().completion_year_by_nation[c.human][tech],
                        "note": "the price is charged now and the status is pending; the capability is applied by the core's technology phase when it processes the purchase (cancellation refunds it until then)"
                    });
                    record_no_advance(c, req, action, &body);
                    Ok(stop_from_name(c.last_stop.as_deref()))
                }
                Ok(imperialism_core::TechnologyResearchToggle::Refunded) => {
                    let body = json!({
                        "technology": *technology,
                        "name": name,
                        "result": "refunded",
                        "cost": cost,
                        "note": "the purchase price is returned to the treasury and the status is back to not-started; the capability was never applied"
                    });
                    record_no_advance(c, req, action, &body);
                    Ok(stop_from_name(c.last_stop.as_deref()))
                }
                Err(rejection) => {
                    let (code, detail) = match rejection {
                        imperialism_core::TechnologyResearchRejection::Locked => (
                            StatusCode::UNPROCESSABLE_ENTITY,
                            format!("{name} is not yet available to any nation (its global unlock lands in a coming technology phase)"),
                        ),
                        imperialism_core::TechnologyResearchRejection::MissingPrerequisite => {
                            let missing: Vec<String> = c.state
                                .missing_technology_prerequisites(c.human, tech)
                                .into_iter()
                                .flatten()
                                .map(|p| technology_name(p.retail()))
                                .collect();
                            (
                                StatusCode::UNPROCESSABLE_ENTITY,
                                format!("the prerequisites are not researched yet: {}", missing.join(", ")),
                            )
                        }
                        imperialism_core::TechnologyResearchRejection::InsufficientFunds => (
                            StatusCode::UNPROCESSABLE_ENTITY,
                            format!("the purchase costs {cost}; your available diplomacy cash does not cover it"),
                        ),
                        imperialism_core::TechnologyResearchRejection::AlreadyResearched => (
                            StatusCode::CONFLICT,
                            format!("{name} is already researched"),
                        ),
                    };
                    Err((
                        code,
                        json!({"error": "rejected", "rejection": format!("{rejection:?}"), "detail": detail}),
                    ))
                }
            }
        }
        ActionKind::Advance => {
            if c.capital_selection_open {
                // (see the field's doc: the retail dialog cannot be
                // closed at site-required difficulties; advancing with
                // the selection pending poisons the game)
                return Err((
                    StatusCode::CONFLICT,
                    json!({"error": "capital_selection_pending",
                           "detail": "choose a capital site first (confirm_capital_site); this difficulty requires one before the turn can proceed"}),
                ));
            }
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
fn record_terminal_end(c: &mut Core, stop: &TurnStop) {
    if c.end.is_some() {
        return;
    }
    let phase = c.state.turn().phase().retail() as i64;
    let (outcome, reason) = match stop {
        TurnStop::Victory => {
            if phase == PhaseCode::TOP_TEN_SCORES.retail() as i64 {
                ("victory", "council")
            } else {
                ("victory", "elimination")
            }
        }
        TurnStop::PlayerEliminated => {
            if phase == PhaseCode::OPENING_CINEMATIC.retail() as i64 {
                ("defeat", "council")
            } else {
                ("defeat", "elimination")
            }
        }
        TurnStop::GreatPowerLoss => ("defeat", "pressure"),
        _ => return,
    };
    let snap = serde_json::to_value(&c.state).unwrap_or(Value::Null);
    // The game score, computed from the final state NOW: the original's
    // score table is generated from the state at game end, and after the
    // terminal chain's reinitialize the state is gone. The core's
    // `generate_game_score` indexes the major map unguarded and panics
    // when the eliminated nation is the player's (the elim-defeat path);
    // in that case the report carries the final-state snapshot without a
    // score table (the per-nation figures are in the snapshot).
    let score = if observation::all_majors_present(&c.state) {
        let gs = c.state.generate_game_score(c.human);
        json!({
            "labor": gs.labor, "transport": gs.transport, "industry": gs.industry,
            "provinces": gs.provinces, "military": gs.military, "navy": gs.navy,
            "diplomacy": gs.diplomacy, "merchant_marine": gs.merchant_marine,
            "year": gs.year, "subtotal": gs.subtotal,
            "difficulty_percent": gs.difficulty_percent, "total": gs.total,
        })
    } else {
        json!({
            "unavailable": "the core's score table panics when the eliminated nation is the player (unguarded major indexing; recorded core finding); the final-state snapshot carries the per-nation figures"
        })
    };
    c.end = Some((outcome.to_owned(), reason.to_owned(), phase, snap, score));
}


/// The serialized turn's difficulty. The core serializes it as a
/// snake_case STRING (#[serde(rename_all = "snake_case")] on
/// Difficulty) - an as_i64() read silently fails, which is how the old
/// skip-capital difficulty gate died (measured 2026-11-25: skip was
/// accepted at Normal, where the core's skip then panics).
fn state_difficulty(state: &GameState) -> Option<imperialism_core::Difficulty> {
    use imperialism_core::Difficulty as D;
    serde_json::to_value(state)
        .ok()
        .and_then(|v| v["turn"]["difficulty"].as_str().map(str::to_owned))
        .and_then(|s| match s.as_str() {
            "introductory" => Some(D::Introductory),
            "easy" => Some(D::Easy),
            "normal" => Some(D::Normal),
            "hard" => Some(D::Hard),
            "nigh_on_impossible" => Some(D::NighOnImpossible),
            _ => None,
        })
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
/// A pending interactive stop overrides the driver phase: retail shows
/// these as modal dialogs at whatever point the driver happens to be, and
/// the player's close/answer action is legal then. The phase gate below
/// still applies when no matching stop is pending.
/// F08: while a DECISION is pending, the stop is the only authority.
///
/// The old gate was an OR over two sources: `stop_allows(action,
/// last_stop) || permitted_phases(action).contains(phase)`. That is
/// wrong whenever the turn driver has parked on a pending decision —
/// the phase code lags the stop. A turn stopped at the deal book still
/// reads QuarterGate, and QuarterGate is one of the phases the
/// session-end actions "permit", so close_game_score sailed through
/// the gate at the deal-book stop and hit the core's own assert
/// (poisoned session). While a decision is pending only the stop
/// decides which command is legal; the phase fallback applies only
/// when no decision is pending (None right after boot, or the
/// turn-in-progress stops player_orders / turn_alerts, where the
/// player's ordinary orders are exactly what the phase lists
/// describe).
fn decision_pending(last_stop: Option<&str>) -> bool {
    !matches!(last_stop, None | Some("player_orders") | Some("turn_alerts"))
}

fn gate_allows(action: &ActionKind, last_stop: Option<&str>, phase: i64) -> bool {
    if decision_pending(last_stop) {
        stop_allows(action, last_stop)
    } else {
        stop_allows(action, last_stop) || permitted_phases(action).contains(&phase)
    }
}

fn stop_allows(action: &ActionKind, last_stop: Option<&str>) -> bool {
    match action {
        ActionKind::AnswerDiplomacyOffer { .. } | ActionKind::AnswerDiplomacyWarJoin { .. } => {
            matches!(last_stop, Some("diplomacy_offer") | Some("diplomacy_war_join"))
        }
        ActionKind::AnswerTradeOffer { .. } => last_stop == Some("trade_offer"),
        ActionKind::CloseNewspaper { .. } => last_stop == Some("newspaper"),
        ActionKind::CloseTurnDealBook => last_stop == Some("deal_book"),
        ActionKind::AcknowledgeTechnologyReport => last_stop == Some("technology_advance"),
        ActionKind::CloseOpeningCinematic => {
            // The core's close handles the opening and decade cinematics
            // (the decade one resumes into the council) AND the terminal
            // campaign endings: the victory movie (council win at
            // TOP_TEN_SCORES, elimination win), the defeat movie (council
            // loss, elimination), and the pressure loss (GreatPowerLoss ->
            // SessionEnded). P5: before this, the terminal stops had no
            // legal close action and a finished campaign was uncloseable.
            matches!(
                last_stop,
                Some("opening_cinematic") | Some("decade_cinematic") | Some("victory")
                    | Some("player_eliminated") | Some("great_power_loss")
            )
        }
        ActionKind::CloseCouncilOfGovernors => last_stop == Some("council_of_governors"),
        ActionKind::CloseGameScore => last_stop == Some("game_score"),
        ActionKind::CloseHighScores => last_stop == Some("high_scores"),
        ActionKind::ClosePostCombatReports => last_stop == Some("post_combat_reports"),
        ActionKind::AcknowledgeGreatPowerLoss => last_stop == Some("great_power_loss"),
        ActionKind::AutoResolveLandBattle | ActionKind::ResolveLandBattle => {
            last_stop == Some("land_battle")
        }
        ActionKind::PlayTacticalBattle
        | ActionKind::TacticalAction { .. }
        | ActionKind::TacticalEndMove
        | ActionKind::TacticalCycleTarget
        | ActionKind::TacticalDelegate
        | ActionKind::TacticalRetreat => last_stop == Some("land_battle"),
        ActionKind::AutoResolveNavalBattle | ActionKind::ResolveNavalBattle => {
            last_stop == Some("naval_battle")
        }
        // F08: naming was previously gated by phase only; with the stop
        // authoritative while a decision is pending it needs its own arm.
        ActionKind::NamePendingTown { .. } => last_stop == Some("town_naming"),
        _ => false,
    }
}


fn permitted_phases(action: &ActionKind) -> &'static [i64] {
    const CAPITAL_SELECTION: &[i64] = &[PhaseCode::CAPITAL_SELECTION.retail() as i64];
    const TOWN_NAMING: &[i64] = &[
        PhaseCode::CAPITAL_SELECTION.retail() as i64,
        PhaseCode::CIVILIANS.retail() as i64,
    ];
    const OPENING_CINEMATIC: &[i64] = &[
        PhaseCode::OPENING_CINEMATIC.retail() as i64,
        // P5: the terminal endings park at these phases when they stop the
        // turn (measured in the core's turn machine): elimination win/loss
        // stop at ELIMINATION (0x19), the council win/lose stops at
        // TOP_TEN_SCORES (0x16) / OPENING_CINEMATIC (0x17), the pressure
        // loss at DEAL_BOOK (0x0c, set by case 0x0b). close_opening_cinematic
        // asserts on the continuation, not the phase, so these are safe.
        PhaseCode::ELIMINATION.retail() as i64,
        PhaseCode::TOP_TEN_SCORES.retail() as i64,
        PhaseCode::DEAL_BOOK.retail() as i64,
    ];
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
    const POST_COMBAT: &[i64] = &[
        PhaseCode::MILITARY_CLEANUP.retail() as i64,
        PhaseCode::MILITARY.retail() as i64,
    ];
    const GREAT_POWER: &[i64] = &[PhaseCode::GREAT_POWER_PRESSURE.retail() as i64];
    // End-of-session screens (council / score / high scores): the core
    // stop-gates these; the phase list is a fallback for when the driver
    // parks on one between phases.
    const SESSION_END: &[i64] = &[
        PhaseCode::SEASON_ADVANCE.retail() as i64,
        PhaseCode::QUARTER_GATE.retail() as i64,
        PhaseCode::ELIMINATION.retail() as i64,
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
    // The diplomacy map and the Bid and Offers screen are both reached
    // from the strategic map during the player's orders window; the core
    // processes the posted orders in the same turn's diplomacy phase.
    const DIPLOMACY_MAP: &[i64] = &[PhaseCode::STRATEGIC_MAP.retail() as i64];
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
        ActionKind::AutoResolveLandBattle
        | ActionKind::AutoResolveNavalBattle
        | ActionKind::ResolveLandBattle
        | ActionKind::ResolveNavalBattle
        | ActionKind::PlayTacticalBattle
        | ActionKind::TacticalAction { .. }
        | ActionKind::TacticalEndMove
        | ActionKind::TacticalCycleTarget
        | ActionKind::TacticalDelegate
        | ActionKind::TacticalRetreat => BATTLE,
        ActionKind::ClosePostCombatReports => POST_COMBAT,
        ActionKind::AcknowledgeGreatPowerLoss => GREAT_POWER,
        ActionKind::CloseCouncilOfGovernors
        | ActionKind::CloseGameScore
        | ActionKind::CloseHighScores => SESSION_END,
        ActionKind::SetCityOrder { .. } => CITY_ORDERS,
        // The retail construction dialog is reached from the strategic
        // map during the player's orders (the internal driver phases are
        // tolerated too, mirroring city orders).
        ActionKind::EngineerConstruct { .. } => ENGINEER_CONSTRUCTION,
        ActionKind::MoveCivilian { .. }
        | ActionKind::Prospect { .. }
        | ActionKind::DevelopResource { .. }
        | ActionKind::BuildRail { .. }
        | ActionKind::PurchaseLand { .. }
        | ActionKind::CancelCivilianWork { .. } => ENGINEER_CONSTRUCTION,
        // The army and navy maps are both reached from the strategic map
        // during the player's orders window (the internal driver phases are
        // tolerated too, mirroring the civilian move); the orders execute in
        // the turn's military phase.
        ActionKind::MoveArmy { .. }
        | ActionKind::SetArmyOrders { .. }
        | ActionKind::ReadyArmyUnit { .. }
        | ActionKind::NavyOrder { .. }
        | ActionKind::NavyAggression { .. }
        | ActionKind::FormNavyForce { .. } => ENGINEER_CONSTRUCTION,
        ActionKind::SetTradeOrder { .. } => DIPLOMACY_MAP,
        ActionKind::DiplomacyOrder { .. } => DIPLOMACY_MAP,
        // F15: the technology store is reached from the strategic map
        // during the player's orders window; the purchase/cancel are
        // processed by the core's technology phase when the turn runs.
        ActionKind::PurchaseTechnology { .. }
        | ActionKind::CancelTechnology { .. } => DIPLOMACY_MAP,
        ActionKind::Advance => ADVANCEABLE,
    }
}


/// A nation id in player words (great powers by their classic names, minor
/// states by their display name when the core has one).
fn nation_id_name(id: NationId) -> String {
    let raw = serde_json::to_value(id)
        .ok()
        .and_then(|v| v.as_u64())
        .unwrap_or(u64::from(id.get()));
    if raw < 7 {
        observation::nation_name(i64::try_from(raw).unwrap_or(i64::MAX)).to_owned()
    } else {
        format!("state {raw}")
    }
}

/// The core's land-order rejection codes in player words (manual's army
/// toolbar: movement budget, port/sea access, sealift). These are the
/// refused-without-mutation outcomes the P4 land suite asserts on.
fn army_order_rejection(
    issue: ArmyOrderIssue,
    from: u32,
    _to: u32,
    hostile: bool,
) -> Value {
    use ArmyOrderIssue::*;
    let hostile_word = if hostile { "attack" } else { "move" };
    let (code, detail) = match issue {
        Issued => ("issued".to_owned(), "the order was issued".to_owned()),
        NoMovableUnits => (
            "no_movable_units".to_owned(),
            format!(
                "province {from} has no idle non-militia unit to move: militia (the garrison) cannot be ordered, and every movable unit there already has a standing order. Deselect a unit first, or recruit/move more."
            ),
        ),
        InsufficientMovementBudget { budget, cost } => (
            "insufficient_movement_budget".to_owned(),
            format!(
                "that move costs {cost} of movement budget but this turn's budget is only {budget} (it is set from your transport capacity, /5). Move fewer units or raise transport capacity."
            ),
        ),
        NoPort => (
            "no_port".to_owned(),
            format!(
                "a non-adjacent {hostile_word} from province {from} needs a port on that province; it has none."
            ),
        ),
        NoSeaAccess => (
            "no_sea_access".to_owned(),
            format!(
                "the port on province {from} has no linked sea access, so a non-adjacent {hostile_word} cannot sail from there."
            ),
        ),
        InsufficientSealift { capacity, cost, reinforcement } => (
            "insufficient_sealift".to_owned(),
            format!(
                "the invasion needs {cost} + {reinforcement} = {} sealift but only {capacity} is available from the marines forces targeting that province. Build or sail more warships on a marines order first.",
                cost + reinforcement
            ),
        ),
    };
    if matches!(issue, Issued) {
        json!({"result": code, "detail": detail})
    } else {
        json!({
            "error": code,
            "detail": detail,
            "note": "nothing was moved; the units and their orders are unchanged",
        })
    }
}

/// Player-language explanation of an applied diplomacy order (what the core
/// will do, and when, in the retail turn order).
fn diplomacy_order_note(kind: &DiplomacyOrderKind, target: NationId) -> String {
    match kind {
        DiplomacyOrderKind::Consulate => {
            "The consulate is charged now; the mission activates at this turn's diplomacy resolution, before the market opens.".to_owned()
        }
        DiplomacyOrderKind::Embassy => {
            "The embassy is charged now; it activates at this turn's diplomacy resolution.".to_owned()
        }
        DiplomacyOrderKind::Grant => {
            "The grant is paid out at this turn's diplomacy resolution. Posting the same amount again withdraws it (recurring grants are re-posted each turn automatically).".to_owned()
        }
        DiplomacyOrderKind::Subsidy => {
            "The subsidy applies from the next market price calculation; setting the same level again restores the neutral policy.".to_owned()
        }
        DiplomacyOrderKind::Boycott => {
            "The boycott blocks trade with that nation from the next market; any grant to it is withdrawn. Setting it again restores the neutral policy.".to_owned()
        }
        DiplomacyOrderKind::NonAggressionPact => format!(
            "Independent minor states accept a non-aggression pact at this turn's diplomacy resolution (their relationship with you improves)."
        ),
        DiplomacyOrderKind::Alliance => {
            "The target answers at this turn's diplomacy resolution. If it answers with a counter-offer to you, that arrives as a decision of its own.".to_owned()
        }
        DiplomacyOrderKind::Peace => {
            "The target answers at this turn's diplomacy resolution. A peace between great powers restores embassies and the neutral trade policy on both sides.".to_owned()
        }
        DiplomacyOrderKind::DeclareWar => {
            format!(
                "The war declaration executes at this turn's diplomacy resolution: the relationship becomes war, trade is boycotted on both sides, missions close, and your grants to {} are withdrawn.",
                nation_id_name(target)
            )
        }
        DiplomacyOrderKind::Incorporate => {
            "Requires an embassy with the minor state. The minor answers at this turn's diplomacy resolution, and accepts only while its standing toward you is 250 or more AND differs from its standing toward every other present great power by at least 10. If it accepts, it becomes your COLONY (the original's empire-incorporation order): its own economy and provinces stay its own, but its regiments come under your command, its trade policies follow yours, and further development of it needs Developer purchases. It is a voluntary colony, not an annexation: the only thing that changes hands is command of its regiments. If it declines, it stays independent and nothing is charged.".to_owned()
        }
        DiplomacyOrderKind::ColonyBoycott => {
            "Toggles the colony-boycott flag from the next market: that nation's colonies can no longer trade with you. Toggling it again restores the trade.".to_owned()
        }
    }
}

/// The core's rejection codes in player words (manual pp. 71-81).
fn diplomacy_rejection_phrase(
    rejection: imperialism_core::PlayerDiplomacyRejection,
) -> String {
    use imperialism_core::PlayerDiplomacyRejection as R;
    match rejection {
        R::EmbassyRequired => "an embassy must exist before this order".into(),
        R::AlreadyAtWar => "you are at war with that nation".into(),
        R::AllianceRequiresGreatPower => "alliances are between great powers only".into(),
        R::PeaceRequiresOngoingWar => "peace requires a war that is actually ongoing".into(),
        R::AlreadyDeclaringWar => "you are already at war with that nation".into(),
        R::TradeConsulateRequired => "you need at least a trade consulate with that nation first".into(),
        R::AlliedNationCannotBeBoycotted => "an ally cannot be boycotted".into(),
        R::ConsulateAlreadyPresent => "a mission already exists there (a consulate or embassy)".into(),
        R::EmbassyRequiresConsulate => "an embassy requires a consulate first".into(),
        R::EmbassyAlreadyPresent => "you already have an embassy there".into(),
        R::TargetIsColony => "you cannot negotiate with a colony directly — address its master".into(),
        R::TargetIsNotIndependent => "that state is protected by another master".into(),
        R::NonAggressionPactRequiresMinor => "non-aggression pacts are with minor states".into(),
        R::AlreadyHaveNonAggressionPact => "you already have a non-aggression pact with that state".into(),
        R::AlreadyAllied => "you are already allied with that nation".into(),
        R::JoinEmpireRequiresMinor => "only a minor state can be invited into the empire".into(),
        R::InsufficientEmbassyFunds => "the embassy costs 5000 — your diplomacy budget cannot cover it".into(),
        R::InsufficientConsulateFunds => "the consulate costs 500 — your diplomacy budget cannot cover it".into(),
        R::InsufficientGrantFunds => "your diplomacy budget cannot cover that grant".into(),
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
    let s = format!("{}|{}|{:?}|{:?}", req.action, req.args, req.expected_revision, req.expected_session_id);
    let mut h: u64 = 0xcbf29ce484222325;
    for b in s.as_bytes() {
        h ^= *b as u64;
        h = h.wrapping_mul(0x100000001b3);
    }
    h
}

// ---------------------------------------------------------------------------
// F06 — ownership preconditions for the mutator surface
// ---------------------------------------------------------------------------
// The original's UI can only ever SELECT the player's own provinces,
// units, engineers and task forces; the core's command paths are
// unconditional executors (they take an id and act). The gateway is
// therefore the one that enforces the player's identity. The live
// struct's fields are crate-private to the core, so the ownership facts
// come from the serialized snapshot (the same pattern move_civilian's
// owner check uses) and mirror the original's own selection rule
// (`province_permits_army_selection`: owner == you, or owner is a minor
// whose status is colony_of you).

/// The province's owner as recorded in the map: `None` if the province
/// slot does not exist at all, `Some(None)` if it exists but is unclaimed
/// (no owner nation), `Some(Some(n))` for a claimed province.
fn province_owner_entry(snap: &Value, province: usize) -> Option<Option<u64>> {
    let p = snap["map"]["provinces"].as_array()?.get(province)?;
    Some(p.get("owner").and_then(|v| v.as_u64()))
}

fn province_owner(snap: &Value, province: usize) -> Option<u64> {
    match province_owner_entry(snap, province) {
        Some(Some(o)) => Some(o),
        _ => None,
    }
}

fn nation_is_colony_of(snap: &Value, nation: u64, master: u64) -> bool {
    match snap["nations"]["minors"].get(nation.to_string()) {
        Some(e) => e["common"]["status"]["kind"] == json!("colony_of")
            && e["common"]["status"]["nation"].as_i64() == Some(master as i64),
        None => false,
    }
}

/// You own `owner` either directly (it is your major id) or as a
/// colonial power (it is a minor in colony-of-you status).
fn owned_by_human(snap: &Value, owner: u64, human: u8) -> bool {
    owner == human as u64 || nation_is_colony_of(snap, owner, human as u64)
}

/// F06: the tactical arms (act on hex, end move, cycle target, delegate,
/// retreat) operate the side that is ACTIVE on the battlefield. A post
/// that lands while the other side is active would, in the original,
/// drive the other side's selected unit — so the gateway refuses it
/// instead. `play_tactical_battle` is exempt (opening the field acts on
/// neither side).
fn tactical_side_guard(c: &Core, human: MajorNationId) -> Result<(), (StatusCode, Value)> {
    let Some(battle) = c.state.army_battle() else {
        return Err((
            StatusCode::CONFLICT,
            json!({"error": "no_open_battle",
                   "detail": "no tactical battle is open right now (open it with play_tactical_battle at a land-battle stop)"}),
        ));
    };
    if battle.nation(battle.active_side()).get() != human.get() {
        return Err((
            StatusCode::CONFLICT,
            json!({"error": "not_your_side",
                   "detail": "the battlefield is on the other side's initiative right now; nothing of yours can be ordered until the turn passes back (end their unit, or let the minister take over)"}),
        ));
    }
    Ok(())
}
