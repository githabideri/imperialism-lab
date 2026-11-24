# Implementation status (updated at the end of each working session)

## Done (verified on the lab LXC unless noted)

- A (first evidence): multi-turn headless play on tutorial s9 — three
  economic turns completed (44 → 47), full phase cycle per season, park
  at a real diplomacy-offer decision (see docs/VERIFICATION.md).
- M0 (upstream side): pinned upstream builds and passes check/test/fmt/clippy
  on Rust 1.97.1 (see docs/UPSTREAM_FINDINGS.md).
- M0 (assets): owned GOG retail tree loads via `RetailAssets::open`;
  7 scenarios; s0 boots to CapitalSelection.
- Gateway v0: health/observation/map/events/commands, bearer auth, loopback
  bind, phase gates, revision tracking, request-id replay, bounded events.
- Browser v0: map canvas (108x60), turn panel, typed action buttons
  (incl. town naming with suggested/custom name), event feed;
  desktop + mobile layout; browser-verified with agent-browser.
- Agent v0: `agents/python/labcli.py` (observe/map/events/command/play-turns).
- Deployment: systemd unit (Restart=no), Tailscale Serve on the tailnet.

## In progress / next

1. M1 completion: per-stop detailed DTOs (diplomacy offer details —
   `pending_decision` currently carries the offer prompt only), land/naval
   battle handling or an explicit "parked" readout, crash boundary tests.
2. New: `docs/GAME_MECHANICS.md` — the game-knowledge base (world model,
   town naming incl. the missing English name pool, turn machine,
   scenario/tutorial numbering, determinism rules), source- and
   retail-cited; the estate `imperialism-lab` skill wraps operating it.
2. Deal-book inspection (list pending deals; accept/reject per deal) instead
   of walking through with `advance`.
3. M2: checkpoint/restore/replay (RNG + transient state), then flip
   `Restart=` on the unit.
4. M3: hex-correct map rendering, city inspector, production orders UI.
5. M4: agent SDK polish (compact observations, attribution, notifications).

## Blockers

- (none current)'

## 2026-11-24 (ChatGPT amendment round)

- **Fidelity**: TownNaming investigation complete (three distinct C++
  components traced; construction paths are UI-free in the original).
  Local patch P-1 removes initialization-time naming stops (documented
  divergence from the pinned checkout). In-game naming stop kept but
  flagged unverified.
- **Fixtures**: random-game boot implemented (`IMPERIALISM_MODE=random`;
  Normal difficulty as reference; deterministic from seed text + clock +
  nation + difficulty + runtime seed). Tutorial stays the regression
  fixture.
- **Inventory**: GOG scenario assets verified on disk (s0/s1/s3 content +
  s9-s15 tutorials; helper enumerates only 9..15).
- **Coverage**: `docs/GAMEPLAY_COVERAGE.md` matrix in place (engine /
  observable / controllable / browser / agent / retail-verified).
- **Agent**: simple_econ completes 10 economic turns with production
  orders set (see docs/VERIFICATION.md); the sessionless trade-offer gap
  is a clean 409, documented as an open retail question.
- **Open**: locating the 0x1C52 name pool in the retail assets;
  checkpoint/restore (M2); military + recruit order commands; do_select
  enemy tracing (M5).

## 2026-11-24 (evening) — construction fidelity follow-up

The owner confirmed retail never names engineer-built depots/ports, and
the reconstruction + manual (pp. 94–97) independently agree. The
divergence is now a single hunk in `push_new_town` (the shared
depot/port marker constructor for scenario init AND engineer
completion), packaged reproducibly under `patches/imperialism-decomp/`
(pin-checked `apply.sh`, byte-identical `verify.sh`, README with the
evidence class). The earlier P-1 call-site patch was superseded and
reverted; `scenario.rs` is pristine.

Measured: tutorial boot 10 turns with zero naming stops; engineer
rail/fort construction runs to completion with zero naming (19 events);
random Normal and Introductory boots run 3 turns with zero naming
stops (the Introductory advice path is not confused with naming). New
gateway surface: `GET /v1/games/local/engineers` (the construction
dialog's option list, read-only) and the `engineer_construct` command
(choice names follow the retail dialog; `fort` builds a depot). New
boot path: `IMPERIALISM_SCENARIO_ID=<raw id>` for the content
scenarios the helper does not enumerate.

Open: (1) engineer-built **depot/port** completion as a runtime test
(the fixture's engineers need a position offering that option; the
civilian-movement command is the prerequisite — the shared constructor
covers the path structurally); (2) **content scenarios (s0/s1/s3)
panic at boot** in the pinned core (`sea_zones.rs:444`
TryFromIntError NegOverflow on a fresh-map sea zone) — an upstream
bug independent of the naming patch; the raw-id boot path is in place
for when it is fixed.
