# Detailed handoff: local implementation agent

## Mandate

Implement `imperialism-lab` in a **new private Gitea repository**, later registered as a Git submodule in the owner's existing private homelab repository. Work in a dedicated **Proxmox unprivileged LXC** with owned English GOG game files and Tailscale Serve. Preserve upstream game semantics; do not publish or distribute uncertain-licensed source. Start by getting the included source to compile and running a real scenario. Then advance one milestone at a time as defined in `IMPLEMENTATION_PLAN.md`.

## Project facts and hard constraints

- Existing upstream repository: `https://github.com/agluszak/imperialism-decomp`, SHA `a46830297f984167c4e0bfb9633030b284476e19` pinned for first pass.
- Existing domain: `imperialism-core::GameState` and `TurnStop`; game state not mirrored in browser. `imperialism-formats::RetailAssets` provides scenario/asset import.
- Existing client: Bevy, not needed for headless gateway.
- Local-only Gitea remote; NO GitHub remote for this lab, no public pushes or code uploads, no original game artifacts in git.
- Tailscale Serve on gateway localhost; no Funnel. Bearer token and loopback binding already in prototype; keep both.
- No production durability yet. Disable automatic process restart until crash recovery and checkpoints are proven.
- If upstream source license is unresolved, keep any results involving upstream source private.

## Phase A — prepare LXC and checkout

1. Follow `LXC_DEPLOYMENT.md`; create LXC, TUN passthrough, install Rust >= 1.97.1, Git, build tools, Tailscale and network access.
2. Create `imperialism` unprivileged service user and private game asset directory. Store a **legitimately owned English GOG install tree** at `/srv/imperialism/retail` (configurable); no Git storage.
3. Import supplied project into a **private** new Gitea repository named `imperialism-lab`. Check `git remote -v` and confirm Gitea is the only remote.
4. Run `git status --short`, inspect `.gitignore`, and verify no executable, GOG asset, `.imp` save, credentials or private infrastructure values are tracked.
5. Install Tailscale inside LXC (or use existing trusted homelab reverse proxy) with ACL-restricted Serve. Never use public Funnel.

## Phase B — compile and establish upstream compatibility (first task)

1. `cd gateway && cargo fetch` and inspect exactly where Cargo resolved the pinned git workspace packages.
2. `cargo fmt -- --check`, `cargo test`, `cargo clippy --all-targets -- -D warnings`. Fix any compile errors with minimal changes; report precise line/function and upstream source evidence.
3. If Cargo git dependency cannot locate crates inside nested workspace, prefer an explicit pinned local upstream checkout under ignored `upstream/` and path dependencies or a Cargo `[patch]`. Do not copy upstream into a tracked folder; document exact pin and commands.
4. Do not alter upstream's `rust/AGENTS.md`, violate its architecture, or add a universal command bus inside `imperialism-core`.
5. Implement tests for stopped-phase argument validation, denied token, stale revision, duplicate request ID with same/different payload, and city-order rejection without revision mutation.

## Phase C — real headless scenario & HTTP checks

1. Confirm `RetailAssets::open` can read the owned English GOG data. If not, inspect expected folder casing and files; do not generate or upload fake retail assets.
2. Boot the prototype by setting `IMPERIALISM_RETAIL_DIR`, `IMPERIALISM_LAB_TOKEN` and `IMPERIALISM_SCENARIO_INDEX` (default 0). Confirm `GET /v1/health` returns the pinned commit and that unauthenticated `/observation` is rejected.
3. Observe actual `/observation` and `/map` JSON. Check `turn`, `stop`, active nation, 6,480 map tiles and realistic nation count. Confirm no hidden warehouses/diplomatic planning state are exposed.
4. If the initial stop is `newspaper`, issue `close_newspaper` with matching revision and a unique request ID to reach `player_orders`. If other opening phase occurs, implement the correct semantic transition, never mutate `turn.phase` directly.
5. Query actual `city_order_limit` for a safe order, issue an accepted change, re-read state, and verify quantity. Also issue a game-rule rejected change and ensure revision remains unchanged.
6. Run `finish_player_orders` and handle each `TurnStop` through its actual core API. For trade/diplomacy, implement a read model showing the current pending offer and exact legal response constraints **before** sending decisions. Never simply accept every proposal.
7. Record one full `PlayerOrders -> ... -> PlayerOrders` path; if blocked by a land/naval battle or a missing query, mark it blocked with observed stop and implement the smallest legitimate handling. Do not claim completeness until proved.
8. Capture tests with exact revisions and game-state comparisons; do not store proprietary snapshot data in Git.

## Phase D — improve protocol safety before adding scope

1. Implement durable or well-defined LRU/TTL idempotency cache. Current prototype clears after 2,000 IDs; document and replace this behavior before supporting unattended agents.
2. Use an API actor identity derived from authentication, with nation-scoped authorization. Current prototype is single-operator; do not accept user-supplied actor identity as authority.
3. Expose `legal_actions` as typed parameter schemas, current limits and required phase, plus `pending_decision` for each stop. Current `available_actions` is only a list of action names.
4. Distinguish input validation errors vs legal rule rejection vs transition begun vs transition complete. Include applied state revision and authoritative state after action.
5. Implement read-only view projections for own inventory/orders/trade and public diplomacy; explicitly prohibit unrevealed rival state unless debug mode.
6. Instrument latency/per-turn blocking and protect gateway from long core calls. Avoid holding global async locks during expensive work.
7. Add CI tests only to private Gitea if approved; no external CI uploads of assets or secrets.

## Phase E — durable checkpointing and browser game

1. Read `ARCHITECTURE.md` snapshot rules. Full-session saves must include current `TurnStop`, RNG, any skipped temporary fields and runtime catalog reconstruction. Test snapshot/restore equality (and repeated action outcomes) against the same pinned SHA.
2. Implement atomic and verified checkpoint write/read + startup restore, with explicit operator controls. Only then update `systemd` to restart on failure.
3. Build the browser incrementally: correct hex map, province/country inspector, all economic orders, diplomacy, trade and military interfaces. Make mobile map-first with bottom-sheet action controls; do not recreate the old desktop UI mechanically.
4. Use same rule-validated endpoint for both human and Python; no click automation. Add event WS after the server contract is tested.
5. Add repeatable scripted agent turn-runner before any LLM; measure bounded economic and diplomacy performance.

## Phase F — experimental AI, separately gated

1. First instrument classic `do_select_enemy()` and `deserves_to_be_enemy()` on fixed snapshots; produce input/score/choice traces without changing outcomes.
2. Propose one narrow external diplomat policy hook with classic fallback. Secure user approval before forking/patching upstream for AI-control work. Compare fixture states and RNG before/after.
3. Only later handle concurrent external nations; current `MajorNation.auto` is not a generic control switch. Ensure internal city, military and diplomatic auto routines cannot overwrite external orders.
4. Use tournaments with fixed seeds, fair difficulty, resource symmetry and measurable survival/economic outcomes before claiming AI improvement.

## Tests to report after every phase

- Source pin; `git status`; build/test/clippy output with date; health + observation excerpts (secrets redacted); command request/response/status; old/new state assertions; security checks; known blocked stops; files changed. Use `docs/VERIFICATION.md` and milestone checkboxes.

## Safety and non-goals

No remote public access, no Funnel, no upload of game binaries, no arbitrary debug API exposed to user clients, no generic internal command buses, no multiplayer promise before engine hooks, no claim of proven replay before exact diff, no automatic pushes without explicit approval.

## Local commit sequence suggestion

1. `chore: integrate pinned upstream and prove scenario boot`
2. `test: revision and rule-rejection command coverage`
3. `feat: full interrupted-turn observation and response`
4. `feat: verified checkpoints and crash recovery`
5. `feat: browser game panels and semantic map actions`
6. `feat: scripted agent SDK and baseline runs`
7. `research: classic AI enemy-selection trace`

Make commits small, verified and independently reversible. Avoid mixing licensing changes, upstream pin bumps, AI experiments and gateway behavior in one commit.
