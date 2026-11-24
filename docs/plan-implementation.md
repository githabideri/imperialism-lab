# Implementation plan and milestone gates

Date: 2026-11-24. Status: architecture selected; scaffold & first gateway draft written; runtime compile not verified.

## Decisions accepted by operator

- Repository name: `imperialism-lab`; will become Git submodule in existing private homelab repo.
- Until upstream licensing is clarified: **private local Gitea remote only**, never GitHub/public release; do not vendor proprietary game content.
- Deployment: dedicated Proxmox LXC, game dev + gateway on same Linux container.
- Connectivity: Tailscale already in homelab; new gateway exposed privately with `tailscale serve`, not Funnel.
- Browser as primary client (desktop and phone), local agent API equally first-class.
- Rust game core remains authoritative; gateway is the adapter and control-plane boundary.
- Universal protocol envelope **at the gateway**; no universal internal game engine command bus.
- No LLM-dependent gameplay in core; later AI opponents use the same rule engine.

## Scope and acceptance criteria

### M0 — Toolchain, license guard, real headless scenario (BLOCKING)

- [x] Create private, remote-neutral repo scaffold and documentation.
- [x] Pin two upstream Rust crates to examined SHA in `gateway/Cargo.toml`.
- [x] Write real source integration for a retail scenario, no mock simulation.
- [x] Supply offline Python and JavaScript checks.
- [ ] **On LXC:** install Rust 1.97.1+; `cargo fetch`, `cargo fmt`, `cargo test`, `cargo clippy` pass. Resolve any source API mismatches.
- [ ] **On LXC:** verify original English GOG game assets load using `RetailAssets::open`.
- [ ] **On LXC:** confirm game starts at a valid `TurnStop` and can be inspected without Bevy or GStreamer.
- [ ] Record verified status and actual commands in `docs/VERIFICATION.md`.
- **Exit criterion:** authenticated `/observation` returns authoritative current phase/turn and nation for one real scenario.

### M1 — Safe gateway (IN PROGRESS)

- [x] Add `/v1/health`, `/v1/games/local/observation`, `/map`, `/events`, `/commands`.
- [x] Add a typed `Action` enum, expected-revision checks, request-id replay cache, bounded event list, mandatory bearer token and loopback bind.
- [x] Connect city orders and selected turn-stop replies to original `GameState` methods.
- [ ] Validate that accepted/rejected commands change state correctly in live tests; add no-mutation-on-rejection assertions.
- [ ] Add a full request-id retention strategy (do not clear all IDs silently after 2,000); include idempotency conflict tests.
- [ ] Add per-stop detailed response DTOs and validation, especially diplomacy/trade. Current UI cannot answer those yet.
- [ ] Handle/explicitly report land/naval battle interruptions without crashing or corrupting state.
- [ ] Support dedicated local errors for unexpected upstream panics and establish crash recovery boundaries.
- **Exit criterion:** run a full representative economic turn from player orders back to player orders, including all actual stops seen, in a repeatable integration test.

### M2 — Durable sessions and replay (BLOCKING for meaningful long campaigns)

- [ ] Define `SessionSnapshot` with full transient state, relevant runtime catalogs, RNG, stop, metadata, upstream version and actor configuration.
- [ ] Prove snapshot -> restore -> action replay yields identical full semantic state and RNG for at least 3 representative scenarios.
- [ ] Keep retail `.imp` import/export separate from lab checkpoints.
- [ ] Add atomic write + fsync, clean failure handling, checkpoint rotation, optional autosave on every completed turn, and stop-safe restart.
- [ ] Add rate-limited command journal with actor and indexed revision.
- **Exit criterion:** kill/restart the service at defined interruption boundaries and resume without losing verified progress.

### M3 — Playable browser UI (AFTER M1)

- [x] Minimal responsive map/state inspector prototype provided (not playable).
- [ ] Draw correct hex topology and original geometry; semantic selection in browser, never screen-coordinate commands.
- [ ] Implement complete economy/transport/diplomacy/military panels via typed actions and legal order/limit read models.
- [ ] Add explicit pending-choice dialogs, battle UI or verified deterministic auto-resolve policy where allowed.
- [ ] Phone UX: map first, bottom-sheet inspector, status/turn controls within one thumb reach.
- [ ] Add WebSocket events with sequence IDs + HTTP snapshot on reconnect, then remove unnecessary polls.
- [ ] Test touch, keyboard, session restoration, network drops and 108x60 map rendering.
- **Exit criterion:** complete a medium-length campaign using browser only, with no native Bevy UI required.

### M4 — Agent-capable game with calibrated observations

- [x] Zero-dependency Python CLI to inspect, change one order or advance safe UI-free stop.
- [ ] List legal actions including argument domains and constraints, not just action names.
- [ ] Per-nation filtered observations, fog-of-war and hidden-info tests; privileged diagnostics separate.
- [ ] Controller identity and nation ownership, lease/turn token to avoid simultaneous browser vs bot races.
- [ ] Python SDK and scripted baseline policy, tool schemas suitable for local LLMs.
- [ ] Budget and safe-step limits, pause/override from phone, repeatable benchmark runner.
- **Exit criterion:** a scripted agent completes a meaningful campaign without privileged debug state.

### M5 — Original AI diagnostics and strategy experiments

- [ ] Instrument original `do_select_enemy()` / `deserves_to_be_enemy()` inputs and decisions without changing behavior.
- [ ] Compare enemy choices on fixed snapshots; first test the 'weakest nation' observation empirically.
- [ ] Design one replaceable diplomacy policy hook (not universal global override) and differential-test retail mode.
- [ ] Simulate tournaments and quantify survival, aggression, economy, fairness, strategic success.
- **Exit criterion:** opt-in AI alternative improves documented benchmark metrics while classic mode remains unchanged.

### M6 — Multiple external controller nations (requires upstream/core discussion)

- [ ] Map AI minister phases and their dependencies to explicit planning boundaries.
- [ ] Build owner-selection / pause / resume semantics for multiple simultaneous external nations.
- [ ] Ensure one external controller's orders cannot be overwritten by internal auto routines.
- [ ] Add multiplayer visibility boundaries, fail-closed AI timeouts, turn handoff and security tests.
- **Exit criterion:** human, classic AI and external agent each control separate nations in one repeatable game.

## Stop-the-line risks

1. **Licensing:** no public publication or copying of upstream source until permission confirmed.
2. **Compile drift:** pin remains unchanged until verified; any pin bump is a separate PR/commit with tests.
3. **Incomplete stops:** first version does not handle tactical battle/interactive trade & diplomacy UIs end-to-end; cannot claim full turn support.
4. **Durability:** restart currently discards game and recovers only a fresh scenario; do not operate this as a persistent production campaign.
5. **Server policy:** no `0.0.0.0`, no Funnel, no anonymous mutating API.

## First next action for local agent

Run M0 on the LXC; fix real compiler errors against pinned upstream and add `docs/VERIFICATION.md`. Do **not** start UI redesign or change AI logic until a live scenario and real city order have been proven.
