# Gameplay coverage matrix (2026-11-24)

Honest breadth tracking, per ChatGPT's amendment (deliverable D). Each game
system is rated on six independent axes — a system may be engine-complete
while the lab exposes only a sliver of it. A completed `name_pending_town`
command is *not* meaningful coverage of city management.

Axes:

- **Engine** — the pinned Rust core implements it (source-verified).
- **Observable** — the gateway exposes it to readers (observation/DTOs).
- **Controllable** — the gateway exposes a typed command to change it.
- **Browser** — a human can do it in the web UI.
- **Agent** — the Python agents can do it today (labcli / simple_econ).
- **Retail-verified** — the behavior was checked against the original
  (C++ decomp, retail assets, manual, or owner experience). "Inferred"
  means reconstructed only; "unverified" means an open question.

## The matrix

| System | Engine | Observable | Controllable | Browser | Agent | Retail-verified |
|--------|--------|------------|--------------|---------|-------|-----------------|
| Turn machine (phases, stops, continuations) | yes | yes (`turn`, `last_stop`, `pending_decision`) | yes (`advance` + all stop answers) | yes | yes | mostly; **phase-code lag** measured repeatedly; deal-book/newspaper semantics still being pinned down |
| Setup: scenario boot | yes | yes (health) | yes (env scenario/seed) | — | yes | yes (GOG tree: s0/s1/s3 content, s9–s15 tutorials; loader enumerates only 9..15) |
| Setup: random game | yes (`generate_random_setup_preview`, `create_random_game`) | yes (health) | yes (`IMPERIALISM_MODE=random` env: seed text / clock / nation / difficulty / runtime seed) | — | yes (nz_boot, test_transport) | yes (Normal boots, capital placement, determinism digest 2026-11-24) |
| Capital site selection | yes | yes | yes (confirm/skip) | yes (map click) | yes | yes (TPlaceCityDialog = info only, no naming) |
| Town naming (depot/port) | yes (mechanism retained; no path sets the flag) | n/a (no stop in normal play) | n/a (name/suggestion commands remain, dormant) | — | — | **strongly supported**: UI-free builders in both load and completion paths (TCivMgr::CompletedOrders), manual pp. 94–97, owner's retail experience; patch 0001; measured: scenario-init A/B (3 stops before / 0 after), engineer completion runs with 0 naming |
| Depots & ports (construction) | yes | yes (`/v1/games/local/engineers`: options+costs; map flags) | yes (`engineer_construct`; the choice to work order mapping is the original's own, decomp verified: fort button means depot, rail button means fort, port means port) | yes (movement + options panel) | yes (test_transport: move, port, complete verified 2026-11-24) | yes (dialog mapping decomp verified; **gap**: a freshly placed capital offers no depot option because place_city never binds the province city_tile) |
| Home-city production (item orders) | yes (`set_city_order_quantity` for all `CityOrderId`s) | yes (`city_orders`: quantity/limit/constraint for 13 v0 orders) | yes (13-order subset: 9 items + food processing + power plant + transport capacity + population growth) | yes (select+apply) | yes (simple_econ sets 3) | limit math source-verified; the *player dialog* phase placement measured (StrategicMap); per-item retail semantics inferred |
| Civilian movement (strategic map) | yes (`civilian_tile_action` 12 classes; `issue_civilian_tile_order`; movement is immediate) | yes (`/v1/games/local/civilians` roster; per unit-tile action preview) | yes (`move_civilian`, restricted to the core's own MoveUnit classification; every other class is reported, never executed) | yes (unit select + map click) | yes (labcli civilians / civilian-action / move-civilian; test_transport) | yes (decomp HandleCivilianTileOrderAction; immediate move; redeploy order clears at turn completion, measured 2026-11-24) |
| Civilian recruitment (city orders) | yes | **no** | **no** (v0 subset excludes recruit/ship/training/expansion) | — | — | inferred |
| Military recruitment (city orders) | yes | **no** | **no** | — | — | inferred |
| Ship construction orders | yes | **no** | **no** | — | — | inferred |
| Training / facility expansion orders | yes | **no** | **no** | — | — | inferred |
| Transport capacity & logistics | yes (order + capacities) | partial (transport_capacity order; `economy.capacities` in serialized state) | yes (transport_capacity order) | yes | yes | partial |
| Trade: market & prices | yes | partial (serialized `market`) | **no** | — | — | inferred |
| Trade: offers (Offer Sheet) | yes | yes (`pending_decision` in diplomacy phases; trade stop detected) | partial (answer works when a live session exists; **sessionless offers → clean 409**, measured on the tutorial) | yes (decline) | yes (decline) | **fidelity gap found**: sessionless offers are not answerable via the reconstructed API — open question on the retail path |
| Deal book (report) | yes | yes (`/v1/observation/deal-book`: totals + group counts) | **no (by design — it is a report, not a negotiation interface)** | yes (totals) | yes (read) | yes (reconstructed TDealBook is a report) |
| Diplomacy: offers & war-joins | yes | yes | yes (accept/reject both) | yes | yes (accept offers / refuse war-joins) | mostly; retail policy behavior (who offers what) inferred |
| Diplomacy: enemy selection (classic AI) | yes | **no** | **no** | — | — | **uninstrumented** (M5: trace `do_select_enemy` before any replacement) |
| Military: deployment & orders | yes | partial (unit counts in serialized state) | **no** | — | — | inferred |
| Battles: land | yes (full tactical sim incl. auto-resolve) | yes (stop) | yes (`auto_resolve_land_battle`, retail Auto) | yes (button) | yes | auto path source-verified; manual tactical control absent |
| Battles: naval | yes (auto-resolve) | yes (stop) | yes (`auto_resolve_naval_battle`) | yes (button) | yes | auto path source-verified |
| Technology | yes | partial (serialized) | yes (acknowledge the report only; **no research choices**) | yes | yes | report display inferred |
| Newspaper | yes | yes (turn field) | yes (close; `music=false` avoids the retail music RNG draw) | yes | yes | yes (close consumes an RNG draw when music is on — measured in source) |
| Victory / government / score | yes | partial (stops exist) | partial (stops pass through) | partial | partial | unverified |
| Persistence (checkpoint/restore) | partial (serde incl. RNG; several fields `#[serde(skip)]`) | — | **no (M2 work in progress)** | — | — | n/a (lab facility, not a retail feature) |
| Multi-agent control (other nations) | — (one human per game in core) | — | **no (M7, deferred)** | — | — | n/a |

## Read of the matrix (updated 2026-11-24, transport cycle)

- The lab now covers the **turn-flow spine well**, **home-city
  production partially** (13 of the full `CityOrderId` vocabulary), and
  as of the transport milestone **civilian movement and port
  construction end to end** (move, order, complete, map and economy
  verified, deterministic, zero naming).
- The largest controllable gaps: **depot construction from a fresh
  capital (blocked by the place_city/city_tile gap), civilian/military
  recruit and ship orders, research choices, and all military
  commands** — these are where "meaningful strategy" currently thins
  out.
- The largest verification debt: the **trade-offer session gap** and
  **in-game town naming** (both measured anomalies, both with a clean
  gateway behavior; the retail truth is open).
- The coverage claims in `docs/VERIFICATION.md` should be read through
  this table: "10 turns completed" means 10 turns with production orders
  set and offers answered — not 10 turns of broad strategy.

## How to update this file

When a system moves an axis, edit the row in the same commit that lands
the feature, and note the date in the row's cell ("yes (2026-11-25)").
Do not promote "Retail-verified" without an evidence pointer (decomp
source, asset measurement, manual, or owner report) in
`docs/UPSTREAM_FINDINGS.md` or the session record.
