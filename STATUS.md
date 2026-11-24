# Implementation status (updated at the end of each working session)

## Done (verified on the lab LXC unless noted)

- M0 (upstream side): pinned upstream builds and passes check/test/fmt/clippy
  on Rust 1.97.1 (see docs/UPSTREAM_FINDINGS.md).
- M0 (assets): owned GOG retail tree loads via `RetailAssets::open`;
  7 scenarios; s0 boots to CapitalSelection.
- Gateway v0: health/observation/map/events/commands, bearer auth, loopback
  bind, phase gates, revision tracking, request-id replay, bounded events.
- Browser v0: map canvas (108x60), turn panel, typed action buttons,
  event feed; desktop + mobile layout.
- Agent v0: `agents/python/labcli.py` (observe/map/events/command/play-turns).
- Deployment: systemd unit (Restart=no), Tailscale Serve on the tailnet.

## In progress / next

1. First full multi-turn playthrough of s0 (play-turns) — find and document
   where the walk stops (battle stops, town naming, deal book details).
2. M1 completion: per-stop detailed DTOs (diplomacy/trade), land/naval
   battle handling or explicit "parked" state, crash boundary tests.
3. M2: checkpoint/restore/replay (RNG + transient state), then flip
   `Restart=` on the unit.
4. M3: hex-correct map rendering, city inspector, production orders UI.
5. M4: agent SDK polish (compact observations, attribution, notifications).

## Blockers

- (none current)
