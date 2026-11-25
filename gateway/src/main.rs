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
mod mapview;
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
use observation::phase_name;
use session::GameSession;

/// Pinned upstream commit the path deps must resolve to (docs/UPSTREAM_FINDINGS.md).
pub const UPSTREAM_COMMIT: &str = "a46830297f984167c4e0bfb9633030b284476e19";

fn env_str(key: &str, default: &str) -> String {
    std::env::var(key).unwrap_or_else(|_| default.to_owned())
}

fn boot() -> GameSession {
    let retail_dir = env_str("IMPERIALISM_RETAIL_DIR", "/srv/imperialism/retail");
    let assets = imperialism_formats::RetailAssets::open(&retail_dir)
        .unwrap_or_else(|e| panic!("RetailAssets::open({retail_dir}) failed: {e:?}"));
    let mode = env_str("IMPERIALISM_MODE", "scenario");
    let mut seed: u32 = env_str("IMPERIALISM_SEED", "42").parse().unwrap_or(42);

    use serde_json::Value;

    let ckpt_path = env_str("IMPERIALISM_CHECKPOINT", "").trim().to_owned();
    let (state, human) = if !ckpt_path.is_empty()
    {
        let path = ckpt_path.clone();
        // Restore from a checkpoint file (a state serialized at the
        // PlayerOrders boundary by POST /v1/games/local/checkpoint).
        let raw = std::fs::read_to_string(&path)
            .unwrap_or_else(|e| panic!("checkpoint {path}: {e}"));
        let doc: Value =
            serde_json::from_str(&raw).unwrap_or_else(|e| panic!("checkpoint {path}: bad json: {e}"));
        let version = doc.get("version").and_then(Value::as_u64).unwrap_or(1);
        if !matches!(version, 1 | 2) {
            panic!("checkpoint {path}: unsupported version {version}");
        }
        if doc.get("phase").and_then(Value::as_i64) != Some(5) {
            panic!("checkpoint {path}: not saved at a PlayerOrders boundary");
        }
        let mut state: imperialism_core::GameState =
            serde_json::from_value(doc.get("state").cloned().unwrap_or(Value::Null))
                .unwrap_or_else(|e| panic!("checkpoint {path}: bad state: {e}"));
        // v2 checkpoints carry the live region-marker counter (v1 did not;
        // those restore with the retail-faithful reset to 1).
        if let Some(id) = doc.get("region_marker_id").and_then(Value::as_i64) {
            state.set_region_marker_id(id as i32);
        }
        let nation_u = doc
            .get("human_nation")
            .and_then(Value::as_u64)
            .expect("checkpoint human_nation");
        let human = imperialism_core::MajorNationId::try_new(nation_u as u8)
            .unwrap_or_else(|| panic!("checkpoint {path}: bad nation {nation_u}"));
        seed = doc.get("seed").and_then(Value::as_u64).unwrap_or(42) as u32;
        let econ = doc
            .pointer("/turn/economic_turn")
            .and_then(Value::as_u64)
            .unwrap_or(0);
        eprintln!(
            "imperialism-lab gateway: RESTORED from {path} (human {}, turn {econ}, seed {seed})",
            human.get()
        );
        (state, human)
    } else if mode == "random" {
        // The reproducible random-game fixture: retail's random start
        // (wrapping topology; the sea-zone marker CRT is derived from a
        // fixed clock exactly as the retail setup screen does, so runs are
        // fully reproducible from (seed text, clock, nation, difficulty,
        // runtime seed)).
        use imperialism_core::{
            Difficulty, MajorNationId, MapTopology, RetailCrtRng, create_random_game,
            generate_random_setup_preview,
        };
        let seed_text = env_str("IMPERIALISM_RANDOM_SEED", "42");
        let clock: u32 = env_str("IMPERIALISM_RANDOM_CLOCK", "0").parse().unwrap_or(0);
        let nation_u: u8 = env_str("IMPERIALISM_NATION", "2").parse().unwrap_or(2);
        let difficulty = match env_str("IMPERIALISM_DIFFICULTY", "normal").as_str() {
            "introductory" => Difficulty::Introductory,
            "easy" => Difficulty::Easy,
            "normal" => Difficulty::Normal,
            "hard" => Difficulty::Hard,
            "nigh_on_impossible" => Difficulty::NighOnImpossible,
            other => panic!("unknown IMPERIALISM_DIFFICULTY `{other}`"),
        };
        let human = MajorNationId::try_new(nation_u)
            .unwrap_or_else(|| panic!("IMPERIALISM_NATION {nation_u} out of range (0..6)"));
        let mut sea_crt = RetailCrtRng::from_state(clock);
        let _ = sea_crt.next_rand();
        let preview =
            generate_random_setup_preview(seed_text.as_bytes(), MapTopology::Wrapping, sea_crt)
                .unwrap_or_else(|e| panic!("random setup preview: {e:?}"));
        let names = assets
            .random_game_names()
            .unwrap_or_else(|e| panic!("random game names: {e:?}"));
        const NATION_NAMES: [&str; 7] = [
            "France", "Britain", "Prussia", "Russia", "Austria", "Ottoman Empire", "Sicily",
        ];
        let state = create_random_game(
            &preview,
            human,
            difficulty,
            NATION_NAMES[human.get() as usize],
            false,
            seed,
            &names,
        );
        eprintln!(
            "imperialism-lab gateway: booted RANDOM game, human {} ({}), difficulty {:?}, seed text `{}`, clock {}, runtime seed {}, phase {}",
            human.get(),
            NATION_NAMES[human.get() as usize],
            difficulty,
            seed_text,
            clock,
            seed,
            phase_name(observation::phase_of(&state)),
        );
        (state, human)
    } else if let Some(raw_id) =
        env_str("IMPERIALISM_SCENARIO_ID", "").parse::<u8>().ok()
    {
        // Direct raw scenario id (e.g. 0/1/3 — the content scenarios that
        // single_player_scenarios() does not enumerate).
        let smid = imperialism_core::ScenarioMapId::new(raw_id as u16);
        let map = assets
            .scenario_map(smid)
            .unwrap_or_else(|e| panic!("scenario map s{raw_id}: {e:?}"));
        let instructions = assets
            .scenario_script(smid)
            .unwrap_or_else(|e| panic!("scenario script s{raw_id}: {e:?}"));
        let difficulty =
            imperialism_core::Difficulty::try_from(2).expect("constant difficulty");
        let human_nation = 2u8;
        let state = imperialism_core::create_scenario_game(
            map,
            smid,
            &instructions,
            imperialism_core::MajorNationId::from_nation(
                imperialism_core::NationId::try_new(human_nation).expect("valid nation"),
            )
            .expect("major"),
            difficulty,
            seed,
        );
        (state, imperialism_core::MajorNationId::from_nation(
            imperialism_core::NationId::try_new(human_nation).expect("valid nation"),
        ).expect("major"))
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
        let map = assets
            .scenario_map(info.scenario)
            .unwrap_or_else(|e| panic!("scenario map s{}: {e:?}", index));
        let instructions = assets
            .scenario_script(info.scenario)
            .unwrap_or_else(|e| panic!("scenario script s{}: {e:?}", index));
        let difficulty = info.difficulty_by_nation[info.preview_nation].unwrap_or_else(|| {
            imperialism_core::Difficulty::try_from(2).expect("constant difficulty")
        });
        let state = imperialism_core::create_scenario_game(
            map,
            info.scenario,
            &instructions,
            info.preview_nation,
            difficulty,
            seed,
        );
        eprintln!(
            "imperialism-lab gateway: booted scenario s{} ({}), human nation {}, seed {}, phase {}",
            index,
            info.title,
            info.preview_nation.get(),
            seed,
            phase_name(observation::phase_of(&state)),
        );
        (state, info.preview_nation)
    };

    let phase = observation::phase_of(&state);
    eprintln!("imperialism-lab gateway: initial phase {}", phase_name(phase));
    GameSession::booted(state, human, seed, std::sync::Arc::new(assets))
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

async fn health(State(session): State<GameSession>) -> impl IntoResponse {
    let turn = session.turn_json();
    let phase = turn["phase"].as_i64().unwrap_or(-1);
    (
        StatusCode::OK,
        Json(serde_json::json!({
            "ok": true,
            "upstream_commit": UPSTREAM_COMMIT,
            "scenario_map": turn["scenario_map"],
            "economic_turn": turn["economic_turn"],
            "phase": phase_name(phase),
            "revision": session.revision(),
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

/// `GET /v1/games/local/roster` — unit counts by type and owner.
async fn roster(
    State(session): State<GameSession>,
    headers: axum::http::HeaderMap,
) -> Result<Json<serde_json::Value>, Response> {
    authorize(&headers, &session)?;
    Ok(Json(session.roster()))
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
        .map_err(|e| (StatusCode::CONFLICT, Json(serde_json::json!({"error": e}))).into_response())?;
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
    let ts = std::time::SystemTime::now()
        .duration_since(std::time::UNIX_EPOCH)
        .map(|d| d.as_secs())
        .unwrap_or(0);
    let path = format!("{dir}/ckpt-turn{turn}-{ts}.json");
    let raw = serde_json::to_vec_pretty(&doc).expect("checkpoint serialize");
    let tmp = format!("{path}.tmp");
    std::fs::write(&tmp, &raw)
        .and_then(|_| std::fs::rename(&tmp, &path))
        .map_err(|e| {
            (
                StatusCode::INTERNAL_SERVER_ERROR,
                Json(serde_json::json!({"error": format!("write {path}: {e}")})),
            )
                .into_response()
        })?;
    Ok((
        StatusCode::CREATED,
        Json(serde_json::json!({"path": path, "turn": turn, "size": raw.len()})),
    ))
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
    let token = std::env::var("IMPERIALISM_LAB_TOKEN")
        .expect("IMPERIALISM_LAB_TOKEN is required");
    let bind = env_str("IMPERIALISM_BIND", "127.0.0.1:8587");

    let mut session = boot();
    session.set_token(token);

    let app = Router::new()
        .route("/", get(|| async { Html(include_str!("../static/index.html")) }))
        .route(
            "/app.js",
            get(|| async {
                (
                    [(
                        header::CONTENT_TYPE,
                        HeaderValue::from_static("text/javascript; charset=utf-8"),
                    )],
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
                    )],
                    include_str!("../static/style.css"),
                )
            }),
        )
        .route("/v1/health", get(health))
        .route("/v1/games/local/observation", get(observation))
        .route("/v1/observation/deal-book", get(deal_book))
        .route("/v1/games/local/engineers", get(engineers))
        .route("/v1/games/local/civilians", get(civilians))
        .route("/v1/games/local/provinces", get(provinces))
        .route("/v1/games/local/city-orders", get(city_orders))
        .route("/v1/games/local/roster", get(roster))
        .route("/v1/games/local/towns", get(towns))
        .route("/v1/games/local/port-zones", get(port_zones))
        .route("/v1/games/local/civilians/{unit}/action/{tile}", get(civilian_action))
        .route("/v1/games/local/map", get(map_view))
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
