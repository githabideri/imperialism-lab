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

- (none current)
