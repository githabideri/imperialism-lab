//! Headless gateway over the pinned Imperialism 1997 Rust core.
//!
//! Env:
//!   IMPERIALISM_RETAIL_DIR    (default /srv/imperialism/retail)
//!   IMPERIALISM_BIND          (default 127.0.0.1:8587 — loopback only)
//!   IMPERIALISM_SCENARIO_INDEX (default 0)
//!   IMPERIALISM_LAB_TOKEN     (required; bearer secret)
//!   IMPERIALISM_SEED          (default 42)
//!   IMPERIALISM_CHECKPOINT    (restore: path of a checkpoint file; in that
//!                               case the mode/seed env vars are ignored)
//!   IMPERIALISM_CHECKPOINT_DIR (default /var/lib/imperialism-lab/checkpoints)
//!
//! Security model (plan invariants): loopback bind, mandatory bearer token on
//! every mutating or state-reading route, no anonymous mutations, no Funnel.
//! Tailscale Serve fronts this port for tailnet clients; the token stays
//! required behind Serve.

mod commands;
mod economy;
mod gamefactory;
mod map_render;
mod mapview;
mod newspaper;
mod observation;
mod session;

use axum::{
    extract::{Path, State},
    http::{header, header::HeaderValue, StatusCode},
    response::{Html, IntoResponse, Response},
    routing::get,
    Json, Router,
};
use commands::CommandRequest;
use gamefactory::NATION_NAMES;
use observation::phase_name;
use session::GameSession;

/// Pinned upstream commit the path deps must resolve to (docs/UPSTREAM_FINDINGS.md).
pub const UPSTREAM_COMMIT: &str = "a46830297f984167c4e0bfb9633030b284476e19";

/// Compile-time build stamp (R09): the verified source identity this binary
/// was compiled from — the upstream pin, the expected tree hash, the ordered
/// patch hashes and a generic build-host class. scripts/build-gateway.sh writes
/// build_stamp.json next to this file before each build; include_str! bakes it
/// in, so a running binary reports what it was built from, not what the
/// checkout says now. A committed default keeps the crate buildable even
/// outside build-gateway.sh.
const BUILD_STAMP: &str = include_str!("build_stamp.json");

/// The /v1/health `build` object: the source identity embedded in this binary
/// (the expected tree hash, the build-host class, and the ordered patch
/// hashes). Parsed once, lazily, from the compile-time stamp — no per-request
/// file reads.
fn build_identity() -> serde_json::Value {
    static ONCE: std::sync::OnceLock<serde_json::Value> = std::sync::OnceLock::new();
    let stamp = ONCE.get_or_init(|| match serde_json::from_str::<serde_json::Value>(BUILD_STAMP) {
        Ok(v) => v,
        Err(e) => panic!("malformed compile-time build stamp: {e}"),
    });
    let mut obj = serde_json::json!({
        "tree": stamp.get("expected_tree").and_then(|v| v.as_str()).unwrap_or(""),
        "build_host_class": stamp.get("build_host_class").and_then(|v| v.as_str()).unwrap_or(""),
    });
    if let Some(arr) = stamp.get("patches").and_then(|v| v.as_array()) {
        let mut m = serde_json::Map::new();
        for p in arr {
            if let (Some(name), Some(sha)) = (
                p.get("name").and_then(|v| v.as_str()),
                p.get("sha256").and_then(|v| v.as_str()),
            ) {
                m.insert(name.to_owned(), serde_json::Value::String(sha.to_owned()));
            }
        }
        obj["patches"] = serde_json::Value::Object(m);
    }
    obj
}

fn env_str(key: &str, default: &str) -> String {
    std::env::var(key).unwrap_or_else(|_| default.to_owned())
}

fn boot() -> GameSession {
    let retail_dir = env_str("IMPERIALISM_RETAIL_DIR", "/srv/imperialism/retail");
    let assets = imperialism_formats::RetailAssets::open(&retail_dir)
        .unwrap_or_else(|e| panic!("RetailAssets::open({retail_dir}) failed: {e:?}"));
    let runtime_seed: u32 = env_str("IMPERIALISM_SEED", "42").parse().unwrap_or(42);
    let setup: gamefactory::GameSetup = {
        let ckpt_path = env_str("IMPERIALISM_CHECKPOINT", "").trim().to_owned();
        let mode = env_str("IMPERIALISM_MODE", "scenario");
        if !ckpt_path.is_empty() {
            gamefactory::GameSetup::Checkpoint { path: ckpt_path }
        } else if mode == "random" {
            let seed_text = env_str("IMPERIALISM_RANDOM_SEED", "42");
            let clock: u32 = env_str("IMPERIALISM_RANDOM_CLOCK", "0").parse().unwrap_or(0);
            let nation_u: u8 = env_str("IMPERIALISM_NATION", "2").parse().unwrap_or(2);
            let difficulty = match env_str("IMPERIALISM_DIFFICULTY", "normal").as_str() {
                "introductory" => imperialism_core::Difficulty::Introductory,
                "easy" => imperialism_core::Difficulty::Easy,
                "normal" => imperialism_core::Difficulty::Normal,
                "hard" => imperialism_core::Difficulty::Hard,
                "nigh_on_impossible" => imperialism_core::Difficulty::NighOnImpossible,
                other => panic!("unknown IMPERIALISM_DIFFICULTY `{other}`"),
            };
            gamefactory::GameSetup::Random {
                seed_text,
                clock,
                nation: nation_u,
                difficulty,
            }
        } else if let Some(raw_id) = env_str("IMPERIALISM_SCENARIO_ID", "").parse::<u8>().ok() {
            gamefactory::GameSetup::Scenario {
                id: raw_id,
                nation: env_str("IMPERIALISM_NATION", "").parse::<u8>().ok(),
            }
        } else {
            let index: usize = env_str("IMPERIALISM_SCENARIO_INDEX", "0").parse().unwrap_or(0);
            let scenarios = assets
                .single_player_scenarios()
                .unwrap_or_else(|e| panic!("scenario metadata: {e:?}"));
            let info = scenarios.get(index).unwrap_or_else(|| {
                panic!(
                    "scenario index {index} out of range ({} scenarios)",
                    scenarios.len()
                )
            });
            gamefactory::GameSetup::Scenario {
                id: info.scenario.index() as u8,
                nation: None,
            }
        }
    };
    let (state, human, seed) = match &setup {
        gamefactory::GameSetup::Checkpoint { path } => {
            // Restore from a checkpoint file (a state serialized at the
            // PlayerOrders boundary by POST /v1/games/local/checkpoint).
            let raw = std::fs::read_to_string(path)
                .unwrap_or_else(|e| panic!("checkpoint {path}: {e}"));
            let doc: serde_json::Value = serde_json::from_str(&raw)
                .unwrap_or_else(|e| panic!("checkpoint {path}: bad json: {e}"));
            let version = doc.get("version").and_then(serde_json::Value::as_u64).unwrap_or(1);
            if !matches!(version, 1 | 2) {
                panic!("checkpoint {path}: unsupported version {version}");
            }
            if doc.get("phase").and_then(serde_json::Value::as_i64) != Some(5) {
                panic!("checkpoint {path}: not saved at a PlayerOrders boundary");
            }
            let mut state: imperialism_core::GameState = serde_json::from_value(
                doc.get("state").cloned().unwrap_or(serde_json::Value::Null),
            )
            .unwrap_or_else(|e| panic!("checkpoint {path}: bad state: {e}"));
            // F05: v2 is an exact-continuation format — the continuation
            // metadata is required, not optional; a v2 document missing
            // it is refused instead of silently downgraded. v1 documents
            // predate the metadata and take the compatibility path.
            if version == 2 {
                match (
                    doc.get("region_marker_id").and_then(serde_json::Value::as_i64),
                    doc.get("interior_planning").cloned(),
                ) {
                    (Some(id), Some(ip)) if !ip.is_null() => {
                        state.set_region_marker_id(id as i32);
                        let items: Vec<(i32, i16, Option<imperialism_core::ProductionTable<i16>>)> =
                            serde_json::from_value(ip)
                                .unwrap_or_else(|e| panic!("checkpoint {path}: bad interior_planning: {e}"));
                        state.restore_interior_planning(&items);
                    }
                    _ => panic!(
                        "checkpoint {path}: v2 document missing continuation metadata (region_marker_id / interior_planning)"
                    ),
                }
            } else {
                eprintln!("imperialism-lab gateway: {path}: v1 compatibility restore (retail-faithful reset of continuation metadata)");
            }
            if observation::phase_of(&state) != 5 {
                panic!("checkpoint {path}: restored state is not at the PlayerOrders boundary (phase {})",
                    observation::phase_of(&state));
            }
            // The app re-injects the retail story-id catalog on every load
            // The app re-injects the retail story-id catalog on every load
            // (ui/load_save.rs); the serialized state does not carry it.
            state.set_game_data(imperialism_core::GameData::from_news_story_ids(
                assets.news_table().story_ids().to_vec(),
            ));
            let nation_u = doc
                .get("human_nation")
                .and_then(serde_json::Value::as_u64)
                .expect("checkpoint human_nation");
            let human = imperialism_core::MajorNationId::try_new(nation_u as u8)
                .unwrap_or_else(|| panic!("checkpoint {path}: bad nation {nation_u}"));
            let seed = doc.get("seed").and_then(serde_json::Value::as_u64).unwrap_or(42) as u32;
            let econ = doc
                .pointer("/turn/economic_turn")
                .and_then(serde_json::Value::as_u64)
                .unwrap_or(0);
            eprintln!(
                "imperialism-lab gateway: RESTORED from {path} (human {}, turn {econ}, seed {seed})",
                human.get()
            );
            (state, human, seed)
        }
        other => {
            let created = gamefactory::create_game(&assets, runtime_seed, other)
                .unwrap_or_else(|e| panic!("game creation: {e}"));
            let phase = observation::phase_of(&created.state);
            match other {
                gamefactory::GameSetup::Random {
                    seed_text,
                    clock,
                    nation,
                    difficulty,
                } => eprintln!(
                    "imperialism-lab gateway: booted RANDOM game, human {} ({}), difficulty {:?}, seed text `{}`, clock {}, runtime seed {}, phase {}",
                    created.human.get(),
                    NATION_NAMES[created.human.get() as usize],
                    difficulty,
                    seed_text,
                    clock,
                    created.seed,
                    phase_name(phase),
                ),
                gamefactory::GameSetup::Scenario { id, .. } => eprintln!(
                    "imperialism-lab gateway: booted scenario s{id}, human {}, seed {}, phase {}",
                    created.human.get(),
                    created.seed,
                    phase_name(phase),
                ),
                _ => {}
            }
            (created.state, created.human, created.seed)
        }
    };

    let phase = observation::phase_of(&state);
    eprintln!("imperialism-lab gateway: initial phase {}", phase_name(phase));
    let session = GameSession::booted(state, human, seed, std::sync::Arc::new(assets));
    if matches!(&setup, gamefactory::GameSetup::Checkpoint { .. }) {
        // A restored mid-game state has already resolved capital
        // selection; the constructor's difficulty-based default does not
        // apply (the constructor cannot tell a fresh boot from a restore).
        session.set_capital_selection_open(false);
    }
    session
}

/// Bearer-token gate. Health is public (liveness only); everything that reads
/// or mutates game state requires the token.
fn authorize(headers: &axum::http::HeaderMap, session: &GameSession) -> Result<(), Response> {
    let expected = session.token();
    let supplied = headers
        .get(header::AUTHORIZATION)
        .and_then(|v| v.to_str().ok())
        .and_then(|v| v.strip_prefix("Bearer "))
        .unwrap_or("");
    let ok = supplied.len() == expected.len()
        && supplied
            .bytes()
            .zip(expected.bytes())
            .all(|(a, b)| a == b);
    if ok {
        Ok(())
    } else {
        Err((
            StatusCode::UNAUTHORIZED,
            Json(serde_json::json!({"error": "unauthorized"})),
        )
            .into_response())
    }
}

/// Serves the retail art extracted OUTSIDE the git repository
/// (`scripts/export-retail-art.sh` writes to /srv/imperialism-lab-assets).
/// The files are copyrighted game art: they live on disk only and must
/// never be committed. The browser UI uses them for the optional
/// "original art" map rendering.
async fn art_file(Path(file): Path<String>) -> Response {
    let dir = std::env::var("IMPERIALISM_ART_DIR")
        .unwrap_or_else(|_| "/srv/imperialism-lab-assets/art".to_owned());
    let ok_name = !file.is_empty()
        && !file.contains('/')
        && !file.contains("..")
        && !file.contains('\\')
        && (file.ends_with(".bmp") || file.ends_with(".json"));
    if !ok_name {
        return (StatusCode::NOT_FOUND, "not found").into_response();
    }
    match std::fs::read(format!("{dir}/{file}")) {
        Ok(bytes) => {
            let ctype = if file.ends_with(".bmp") {
                "image/bmp"
            } else {
                "application/json"
            };
            (
                [
                    (header::CONTENT_TYPE, HeaderValue::from_static(ctype)),
                    (header::CACHE_CONTROL, HeaderValue::from_static("no-store")),
                ],
                bytes,
            )
                .into_response()
        }
        Err(_) => (StatusCode::NOT_FOUND, "not found").into_response(),
    }
}

async fn health(State(session): State<GameSession>) -> impl IntoResponse {
    // F20: liveness + build/config identity only. Turn, phase, revision,
    // the human nation and the scenario map are LIVE game state; they
    // moved back behind the bearer gate (the observation endpoint
    // carries them). Config flags (sessions_enabled, checkpoint_dir)
    // stay: the browser's TEST/PRODUCTION badge reads them, and they
    // are not per-game state.
    (
        StatusCode::OK,
        Json(serde_json::json!({
            "ok": true,
            "upstream_commit": UPSTREAM_COMMIT,
            "sessions_enabled": session.sessions_enabled(),
            "checkpoint_dir": session.checkpoint_dir(),
            // R09: what this binary was compiled from (tree + ordered patch
            // hashes + build-host class), independent of the live checkout.
            "build": build_identity(),
        })),
    )
}

async fn observation(
    State(session): State<GameSession>,
    headers: axum::http::HeaderMap,
) -> Result<impl IntoResponse, Response> {
    authorize(&headers, &session)?;
    Ok((StatusCode::OK, Json(session.observation())))
}

async fn map_view(
    State(session): State<GameSession>,
    headers: axum::http::HeaderMap,
) -> Result<impl IntoResponse, Response> {
    authorize(&headers, &session)?;
    Ok((StatusCode::OK, Json(session.map_view())))
}

/// `GET /v1/games/local/map/render` — the per-tile picture-assignment
/// state of the retail strategic map (original-art rendering).
/// Read-only: no mutation, no RNG advance; same contract as `/map`.
async fn map_render_view(
    State(session): State<GameSession>,
    headers: axum::http::HeaderMap,
) -> Result<impl IntoResponse, Response> {
    authorize(&headers, &session)?;
    Ok((
        StatusCode::OK,
        [(header::CACHE_CONTROL, HeaderValue::from_static("no-store"))],
        Json(session.map_render()),
    ))
}

/// `GET /v1/games/local/ocean` — the read model for the retail ocean
/// detail view (routes + sea zones). No mutation, no RNG advance.
async fn ocean_view(
    State(session): State<GameSession>,
    headers: axum::http::HeaderMap,
) -> Result<impl IntoResponse, Response> {
    authorize(&headers, &session)?;
    Ok((
        StatusCode::OK,
        [(header::CACHE_CONTROL, HeaderValue::from_static("no-store"))],
        Json(session.ocean()),
    ))
}

/// `GET /v1/games/local/capital-preview?tile=N` — the retail place-city
/// dialog as a pure inspection (validate + site report; no mutation,
/// no RNG). Committing remains the separate `confirm_capital_site`
/// command.
async fn capital_preview(
    State(session): State<GameSession>,
    headers: axum::http::HeaderMap,
    axum::extract::Query(q): axum::extract::Query<TileQuery>,
) -> Result<impl IntoResponse, Response> {
    authorize(&headers, &session)?;
    match session.capital_preview(q.tile) {
        Ok(v) => Ok((StatusCode::OK, Json(v))),
        Err((status, body)) => Ok((status, Json(body))),
    }
}

#[derive(serde::Deserialize)]
struct TileQuery {
    tile: u16,
}

async fn events(
    State(session): State<GameSession>,
    headers: axum::http::HeaderMap,
) -> Result<impl IntoResponse, Response> {
    authorize(&headers, &session)?;
    Ok((StatusCode::OK, Json(session.events_json())))
}

async fn deal_book(
    State(session): State<GameSession>,
    headers: axum::http::HeaderMap,
) -> Result<Json<serde_json::Value>, Response> {
    authorize(&headers, &session)?;
    Ok(Json(session.deal_book()))
}

async fn engineers(
    State(session): State<GameSession>,
    headers: axum::http::HeaderMap,
) -> Result<Json<serde_json::Value>, Response> {
    authorize(&headers, &session)?;
    Ok(Json(session.engineers()))
}

async fn civilians(
    State(session): State<GameSession>,
    headers: axum::http::HeaderMap,
) -> Result<Json<serde_json::Value>, Response> {
    authorize(&headers, &session)?;
    Ok(Json(session.civilians()))
}

/// `GET /v1/games/local/provinces` — read-only province table view.
async fn provinces(
    State(session): State<GameSession>,
    headers: axum::http::HeaderMap,
) -> Result<Json<serde_json::Value>, Response> {
    authorize(&headers, &session)?;
    Ok(Json(session.provinces()))
}

/// `GET /v1/games/local/city-orders` — full order vocabulary with limits.
async fn city_orders(
    State(session): State<GameSession>,
    headers: axum::http::HeaderMap,
) -> Result<Json<serde_json::Value>, Response> {
    authorize(&headers, &session)?;
    Ok(Json(session.city_orders()))
}

/// `GET /v1/games/local/technologies` — the technology screen: every
/// retail slot with the human's status, the price, the missing
/// prerequisites and global availability (F15; the purchase/cancel
/// commands are `purchase_technology` / `cancel_technology`).
async fn technologies(
    State(session): State<GameSession>,
    headers: axum::http::HeaderMap,
) -> Result<Json<serde_json::Value>, Response> {
    authorize(&headers, &session)?;
    Ok(Json(session.technologies()))
}

/// `GET /v1/games/local/board-of-trade` — the human's Bid and Offers
/// screen (pure read; posting orders is the `set_trade_order` command).
async fn board_of_trade(
    State(session): State<GameSession>,
    headers: axum::http::HeaderMap,
) -> Result<Json<serde_json::Value>, Response> {
    authorize(&headers, &session)?;
    Ok(Json(session.board_of_trade()))
}

/// `GET /v1/games/local/diplomacy` — country intelligence for the human
/// nation (pure read; ordering is the `diplomacy_order` command).
async fn diplomacy(
    State(session): State<GameSession>,
    headers: axum::http::HeaderMap,
) -> Result<Json<serde_json::Value>, Response> {
    authorize(&headers, &session)?;
    Ok(Json(session.diplomacy_intel()))
}

/// `GET /v1/games/local/council` — the recorded Council of Governors
/// ballot (pure read).
async fn council(
    State(session): State<GameSession>,
    headers: axum::http::HeaderMap,
) -> Result<Json<serde_json::Value>, Response> {
    authorize(&headers, &session)?;
    Ok(Json(session.council()))
}

/// `GET /v1/games/local/city-economy` — the home city in player
/// language: people, food, warehouse, money, in-progress work and the
/// production plan. Pure read (the food forecast is the core's own pure
/// PretendToEat, ported into economy.rs).
async fn city_economy(
    State(session): State<GameSession>,
    headers: axum::http::HeaderMap,
) -> Result<Json<serde_json::Value>, Response> {
    authorize(&headers, &session)?;
    Ok(Json(crate::economy::city_economy(&session)))
}

/// `GET /v1/games/local/roster` — unit counts by type and owner.
async fn roster(
    State(session): State<GameSession>,
    headers: axum::http::HeaderMap,
) -> Result<Json<serde_json::Value>, Response> {
    authorize(&headers, &session)?;
    Ok(Json(session.roster()))
}

/// `GET /v1/games/local/armies` — the human nation's army roster plus the
/// per-province garrison/composition/fort view (the P4 land surface).
async fn armies(
    State(session): State<GameSession>,
    headers: axum::http::HeaderMap,
) -> Result<Json<serde_json::Value>, Response> {
    authorize(&headers, &session)?;
    Ok(Json(session.armies()))
}

/// `GET /v1/games/local/navy` — the human nation's navy roster and task
/// force inspect reports (the P4 naval surface).
async fn navy(
    State(session): State<GameSession>,
    headers: axum::http::HeaderMap,
) -> Result<Json<serde_json::Value>, Response> {
    authorize(&headers, &session)?;
    Ok(Json(session.navy()))
}

#[derive(serde::Deserialize)]
struct ArmyDestQuery {
    from: Option<u32>,
}

#[derive(serde::Deserialize)]
struct NavyTargetsQuery {
    force: Option<u32>,
}

/// `GET /v1/games/local/army-destinations?from=P` — F14: the core-classified
/// destination offers for a selected province (adjacent / redeploy / attack
/// with a covering war). Read-only; no mutation, no RNG.
async fn army_destinations(
    State(session): State<GameSession>,
    headers: axum::http::HeaderMap,
    axum::extract::Query(q): axum::extract::Query<ArmyDestQuery>,
) -> Result<impl IntoResponse, Response> {
    authorize(&headers, &session)?;
    let Some(from) = q.from else {
        return Ok((
            StatusCode::UNPROCESSABLE_ENTITY,
            Json(serde_json::json!({"error": "validation", "detail": "the from parameter is required (your source province)"})),
        ));
    };
    Ok((StatusCode::OK, Json(session.army_destinations(from))))
}

/// `GET /v1/games/local/navy-targets?force=F` — F14: the named-target
/// offers (reachable sea zones and landing provinces) for a task force.
/// Read-only; no mutation, no RNG.
async fn navy_targets(
    State(session): State<GameSession>,
    headers: axum::http::HeaderMap,
    axum::extract::Query(q): axum::extract::Query<NavyTargetsQuery>,
) -> Result<impl IntoResponse, Response> {
    authorize(&headers, &session)?;
    let Some(force) = q.force else {
        return Ok((
            StatusCode::UNPROCESSABLE_ENTITY,
            Json(serde_json::json!({"error": "validation", "detail": "the force parameter is required (your task force id)"})),
        ));
    };
    Ok((StatusCode::OK, Json(session.navy_targets(force))))
}

/// `GET /v1/games/local/battle` — the pending land/naval battle card with the
/// NAMED combat mode and the explicit resolution choice (P4 P0 rule).
async fn battle(
    State(session): State<GameSession>,
    headers: axum::http::HeaderMap,
) -> Result<Json<serde_json::Value>, Response> {
    authorize(&headers, &session)?;
    Ok(Json(session.battle()))
}

/// `GET /v1/games/local/tactical` — the live tactical battlefield (P5):
/// both sides, the units, the grid, the selected unit and its reachable
/// hexes, and the core's own hover classification per hex (the pips).
async fn tactical(
    State(session): State<GameSession>,
    headers: axum::http::HeaderMap,
) -> Result<Json<serde_json::Value>, Response> {
    authorize(&headers, &session)?;
    Ok(Json(session.tactical()))
}

/// `GET /v1/games/local/end-report` — the readable end-of-campaign report
/// (P5): which ending and why, the final state of every living great
/// power, the council ballot, the game score. The `synthetic` flag marks
/// injected end-state fixtures (clearly separate from legitimate play).
async fn end_report(
    State(session): State<GameSession>,
    headers: axum::http::HeaderMap,
) -> Result<Json<serde_json::Value>, Response> {
    authorize(&headers, &session)?;
    let synthetic = std::env::var("IMPERIALISM_SYNTHETIC_END").is_ok_and(|v| v == "1");
    Ok(Json(session.end_report(synthetic)))
}

/// `GET /v1/games/local/towns` — all town markers.
async fn towns(
    State(session): State<GameSession>,
    headers: axum::http::HeaderMap,
) -> Result<Json<serde_json::Value>, Response> {
    authorize(&headers, &session)?;
    Ok(Json(session.towns()))
}

/// `GET /v1/games/local/port-zones` — ocean port zones.
async fn port_zones(
    State(session): State<GameSession>,
    headers: axum::http::HeaderMap,
) -> Result<Json<serde_json::Value>, Response> {
    authorize(&headers, &session)?;
    Ok(Json(session.port_zones()))
}

/// `GET /v1/games/local/civilians/{unit}/targets` — the unit's actionable
/// tiles by classification (F13 read model; the map-click target preview).
async fn civilian_targets(
    State(session): State<GameSession>,
    headers: axum::http::HeaderMap,
    Path(unit): Path<i32>,
) -> Result<Json<serde_json::Value>, Response> {
    authorize(&headers, &session)?;
    match session.civilian_targets(unit) {
        Ok((_rev, body)) => Ok(Json(body)),
        Err((code, err)) => Err((code, Json(err)).into_response()),
    }
}

/// `GET /v1/games/local/civilians/{unit}/action/{tile}` — the core's own
/// classification of a (unit, destination) pair. `is_move` is the only case
/// the `move_civilian` command will execute.
async fn civilian_action(
    State(session): State<GameSession>,
    headers: axum::http::HeaderMap,
    Path((unit, tile)): Path<(i32, u32)>,
) -> Result<Json<serde_json::Value>, Response> {
    authorize(&headers, &session)?;
    match session.civilian_action(unit, tile) {
        Ok((_rev, body)) => Ok(Json(body)),
        Err((_rev, err)) => Err((StatusCode::UNPROCESSABLE_ENTITY, Json(err)).into_response()),
    }
}

/// Take a checkpoint of the current game at a stable boundary. Writes the
/// serialized state (plus session identity) atomically into
/// $IMPERIALISM_CHECKPOINT_DIR and reports the path; booting with
/// IMPERIALISM_CHECKPOINT=<path> restores exactly this point.
/// Read-only: SHA-256 over the full serialized game state (stable field
/// order from serde). Determinism/restore evidence compares digests; the
/// bearer gate applies.
/// Read-only debug/determinism endpoint: the full serialized game state
/// (bearer-gated like every state read). Tests hash the value (canonical
/// re-serialization) to compare runs and restores.
async fn state_digest(
    State(session): State<GameSession>,
    headers: axum::http::HeaderMap,
) -> Result<impl IntoResponse, Response> {
    authorize(&headers, &session)?;
    let value = session
        .state_value()
        .map_err(|e| (StatusCode::INTERNAL_SERVER_ERROR, Json(serde_json::json!({"error": format!("state serialize: {e}")}))).into_response())?;
    Ok((StatusCode::OK, Json(value)))
}

async fn checkpoint(
    State(session): State<GameSession>,
    headers: axum::http::HeaderMap,
) -> Result<impl IntoResponse, Response> {
    authorize(&headers, &session)?;
    let doc = session
        .checkpoint_document()
        .map_err(|e| {
            // Player-facing explanation: saves are only possible at the
            // PlayerOrders boundary with no pending decision. A pending
            // decision is never answered here to make saving possible.
            (StatusCode::CONFLICT, Json(serde_json::json!({"error": "save_unavailable", "detail": e, "player": "Saving is available at the end of your orders phase, with no decision pending. If a choice is waiting (a trade offer, a report, a battle), resolve it first."}))).into_response()
        })?;
    // F03: the same default as list/load/autosave, so a default-config
    // save is visible to the default-config load list.
    let dir = env_str("IMPERIALISM_CHECKPOINT_DIR", "/var/lib/imperialism-lab/checkpoints");
    std::fs::create_dir_all(&dir).map_err(|e| {
        (
            StatusCode::INTERNAL_SERVER_ERROR,
            Json(serde_json::json!({"error": format!("checkpoint dir {dir}: {e}")})),
        )
            .into_response()
    })?;
    let turn = doc
        .get("turn")
        .and_then(|t| t.get("economic_turn"))
        .and_then(serde_json::Value::as_u64)
        .unwrap_or(0);
    // F03: the shared exclusive writer (unique name, O_EXCL claim,
    // unique tmp + rename). The dir was validated above.
    let name = match session.write_checkpoint_exclusive(&doc, turn) {
        Ok(n) => n,
        Err(r) => return Err((r.0, axum::Json(serde_json::json!(r.1))).into_response()),
    };
    let size = std::fs::metadata(std::path::Path::new(&dir).join(&name))
        .map(|m| m.len())
        .unwrap_or(0);
    Ok((
        StatusCode::CREATED,
        Json(serde_json::json!({"path": format!("{dir}/{name}"), "turn": turn, "size": size})),
    ))
}

/// `GET /v1/games/local/newspaper` — the pending newspaper page for the
/// human nation, rendered from the retail news table. Pure read: the stop
/// stays pending until the player closes it.
async fn newspaper(
    State(session): State<GameSession>,
    headers: axum::http::HeaderMap,
) -> Result<Json<serde_json::Value>, Response> {
    authorize(&headers, &session)?;
    Ok(Json(session.newspaper()))
}

/// `POST /v1/games/local/new-game` — replace the in-memory game. Any
/// instance; the current game is auto-snapshotted first (409 if it is
/// mid-turn and unsavable and not an opening game).
async fn new_game(
    State(session): State<GameSession>,
    headers: axum::http::HeaderMap,
    Json(body): Json<serde_json::Value>,
) -> Result<impl IntoResponse, Response> {
    authorize(&headers, &session)?;
    // F12: a client may prove it is replacing the game it last
    // observed; a different generation is a conflict, not a silent
    // replacement of a game the client has not seen.
    if let Some(expected) = body["expected_session_id"].as_u64() {
        if expected != session.session_id() {
            return Ok((StatusCode::CONFLICT,
                Json(serde_json::json!({"error": "stale_session",
                                        "expected": expected,
                                        "actual": session.session_id()}))));
        }
    }
    let (status, resp) = session.new_game(&body).await;
    Ok((status, Json(resp)))
}

/// `GET /v1/setup/options` — what the new-game form may offer: the
/// retail scenarios that actually exist in the asset tree (with the
/// nations each one lets you play) and the random-mode vocabulary.
async fn setup_options(
    State(session): State<GameSession>,
    headers: axum::http::HeaderMap,
) -> Result<impl IntoResponse, Response> {
    authorize(&headers, &session)?;
    Ok((StatusCode::OK, Json(session.setup_options())))
}

/// `GET /v1/games/local/checkpoints` — list the saved checkpoints.
async fn checkpoints_list(
    State(session): State<GameSession>,
    headers: axum::http::HeaderMap,
) -> Result<impl IntoResponse, Response> {
    authorize(&headers, &session)?;
    Ok((StatusCode::OK, Json(session.list_checkpoints())))
}

/// `POST /v1/games/local/checkpoints/load` — restore a saved checkpoint
/// into this instance. Any instance; the current game is auto-snapshotted
/// first (409 if it is mid-turn and unsavable and not an opening game).
async fn checkpoints_load(
    State(session): State<GameSession>,
    headers: axum::http::HeaderMap,
    Json(body): Json<serde_json::Value>,
) -> Result<impl IntoResponse, Response> {
    authorize(&headers, &session)?;
    // F12: same replacement-proof as new-game.
    if let Some(expected) = body["expected_session_id"].as_u64() {
        if expected != session.session_id() {
            return Ok((StatusCode::CONFLICT,
                Json(serde_json::json!({"error": "stale_session",
                                        "expected": expected,
                                        "actual": session.session_id()}))));
        }
    }
    let name = body["name"].as_str().unwrap_or("");
    let (status, resp) = session.load_checkpoint(name);
    Ok((status, Json(resp)))
}

async fn command(
    State(session): State<GameSession>,
    headers: axum::http::HeaderMap,
    Json(body): Json<CommandRequest>,
) -> Result<impl IntoResponse, Response> {
    authorize(&headers, &session)?;
    let (status, resp) = session.apply(body).await;
    Ok((status, Json(resp)))
}

#[tokio::main]
async fn main() {
    // F20: a missing token already panicked; an EMPTY one did not, and
    // `authorize` compares supplied to expected — so an empty token
    // authorized the (absent) header against itself. Non-empty, or the
    // gateway refuses to start.
    let token = std::env::var("IMPERIALISM_LAB_TOKEN")
        .ok()
        .map(|t| t.trim().to_owned())
        .filter(|t| !t.is_empty())
        .unwrap_or_else(|| {
            panic!("IMPERIALISM_LAB_TOKEN must be set to a non-empty secret (an empty token would self-authorize)")
        });
    let bind = env_str("IMPERIALISM_BIND", "127.0.0.1:8587");
    // F20: the security model is loopback + Tailscale Serve as the only
    // front. A non-loopback bind would put the game state on the wire
    // with a single shared bearer token; refuse it at startup.
    let host = if let Some(br) = bind.strip_prefix('[') {
        br.split(']').next().unwrap_or("").to_owned()
    } else {
        bind.split(':').next().unwrap_or("").to_owned()
    };
    if host != "127.0.0.1" && host != "::1" {
        panic!(
            "IMPERIALISM_BIND must be loopback (127.0.0.1 or ::1); front it with `tailscale serve` instead of exposing it directly (got {bind})"
        );
    }

    let mut session = boot();
    session.set_token(token);

    let app = Router::new()
        .route("/", get(|| async { Html(include_str!("../static/index.html")) }))
        .route(
            "/app.js",
            get(|| async {
                (
                    [
                        (
                            header::CONTENT_TYPE,
                            HeaderValue::from_static("text/javascript; charset=utf-8"),
                        ),
                        (
                            header::CACHE_CONTROL,
                            HeaderValue::from_static("no-store"),
                        ),
                    ],
                    // the browser must never serve a stale copy of the UI:
                    // without a cache header the browser heuristically cached
                    // a previous app.js and served it after this update
                    include_str!("../static/app.js"),
                )
            }),
        )
        .route(
            "/style.css",
            get(|| async {
                (
                    [(
                        header::CONTENT_TYPE,
                        HeaderValue::from_static("text/css; charset=utf-8"),
                    ),
                    (header::CACHE_CONTROL, HeaderValue::from_static("no-store"))],
                    include_str!("../static/style.css"),
                )
            }),
        )
        .route("/art/{file}", get(art_file))
        .route("/v1/health", get(health))
        .route("/v1/setup/options", get(setup_options))
        .route("/v1/games/local/observation", get(observation))
        .route("/v1/games/local/newspaper", get(newspaper))
        .route("/v1/games/local/new-game", axum::routing::post(new_game))
        .route("/v1/games/local/checkpoints", get(checkpoints_list))
        .route("/v1/games/local/checkpoints/load", axum::routing::post(checkpoints_load))
        .route("/v1/observation/deal-book", get(deal_book))
        .route("/v1/games/local/engineers", get(engineers))
        .route("/v1/games/local/civilians", get(civilians))
        .route("/v1/games/local/provinces", get(provinces))
        .route("/v1/games/local/city-orders", get(city_orders))
        .route("/v1/games/local/technologies", get(technologies))
        .route("/v1/games/local/board-of-trade", get(board_of_trade))
        .route("/v1/games/local/diplomacy", get(diplomacy))
        .route("/v1/games/local/council", get(council))
        .route("/v1/games/local/city-economy", get(city_economy))
        .route("/v1/games/local/roster", get(roster))
        .route("/v1/games/local/armies", get(armies))
        .route("/v1/games/local/army-destinations", get(army_destinations))
        .route("/v1/games/local/navy", get(navy))
        .route("/v1/games/local/navy-targets", get(navy_targets))
        .route("/v1/games/local/battle", get(battle))
        .route("/v1/games/local/tactical", get(tactical))
        .route("/v1/games/local/end-report", get(end_report))
        .route("/v1/games/local/towns", get(towns))
        .route("/v1/games/local/port-zones", get(port_zones))
        .route("/v1/games/local/civilians/{unit}/action/{tile}", get(civilian_action))
        .route("/v1/games/local/civilians/{unit}/targets", get(civilian_targets))
        .route("/v1/games/local/map", get(map_view))
        .route("/v1/games/local/map/render", get(map_render_view))
        .route("/v1/games/local/ocean", get(ocean_view))
        .route("/v1/games/local/capital-preview", get(capital_preview))
        .route("/v1/games/local/events", get(events))
        .route("/v1/games/local/commands", axum::routing::post(command))
        .route("/v1/games/local/checkpoint", axum::routing::post(checkpoint))
        .route("/v1/games/local/state", get(state_digest))
        .with_state(session);

    let listener = tokio::net::TcpListener::bind(&bind)
        .await
        .unwrap_or_else(|e| panic!("bind {bind}: {e}"));
    eprintln!("imperialism-lab gateway listening on {bind} (loopback; front with `tailscale serve --bg 8587`)");
    axum::serve(listener, app).await.expect("serve");
}
