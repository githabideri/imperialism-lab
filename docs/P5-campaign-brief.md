# P5 — Tactical completeness, campaign outcomes, reliability:
# implementation brief

Self-contained brief for the P5 execution lane — the last build
stage before the owner's batch review and before P6 (agent
experimentation). P3 (international) and P4 (strategic military)
are complete; build on both. The parent (lead session) owns
integration, verification, and all owner communication.

## Mission

Make the tactical decision set real (manual pp83-87), make campaigns
end (victory/defeat/council/time) with the player able to understand
why, prove reliability across a campaign matrix, and (carried over
from P4, MANDATORY) make the interactive military order UI
player-facing. The owner reviews everything in one batch at the end
of the roadmap — this lane is what that review sees.

## The tactical decision set (manual pp83-87; the core has
tactical_battle.rs + tactical_tables.rs in the pinned checkout)

- Deployment, active-unit initiative, movement/firing restrictions,
  range and targeting, End Move and opportunity fire, health versus
  morale, General rally, combat-engineer tunneling/breaching,
  retreat, delegated control and results.
- Preserve tactical phase semantics: do NOT substitute a generic
  movement button for combat-specific actions.
- Show surrender outcomes. Do NOT invent a player surrender command
  without source evidence.
- Naval resolution must follow the target's actual decision model,
  not an invented tactical minigame (P4's strategic naval
  resolution stands for the strategic lane; if the core's naval
  tactical model exists in the window, present what it is).

Evidence hierarchy as always: original executable > reconstructed
C++ > retail manual (/srv/imperialism-lab/references/, OUTSIDE git)
> pinned Rust core (a4683029) + its tests > gateway observations >
naming hypotheses (labeled). Where the core's tactical model and
the manual disagree, the source wins; record the disagreement.

## Campaign outcomes (roadmap P5)

- Council/voting information completed (P3 exposed recorded votes;
  P5 completes the picture).
- Goals, victory, defeat and time-limit outcomes: the player must
  understand WHY the campaign ended and be able to review its final
  state (a readable end-of-campaign report, in the browser).
- Validate later technologies, advanced fleets, obsolete
  capabilities, ownership changes, colonies, and longer economic
  chains (the late-game surface, not just 1815).

## The carried-over MANDATORY item from P4

The interactive military ORDER UI: province selection, issuing
move/attack, naval missions, repair, escort/blockade/interception.
In P4 the Army/Navy panels are read-only and orders are proven via
the API. This lane makes them player actions in the browser at
phone (390px) and desktop (1440px), with the P4 refusal semantics
(player-word 422s, no mutation on refusal).

## Reliability and the campaign matrix (roadmap P5)

- A sustained campaign matrix: representative random seeds/nations
  PLUS at least one real historical scenario, played through
  legitimate orders to a terminal state.
- Continued play from a midgame checkpoint (the v2-exact restore is
  proven; prove it inside a long campaign).
- Post-restore creation of new identities (a new game after a
  restore in the same session).
- Explicit save/load compatibility errors (wrong version, wrong
  phase) and failure recovery — no silent corruption.
- Targeted accelerated or synthetic terminal fixtures may cover
  rare end states; they must be CLEARLY SEPARATE from (and labeled
  as distinct from) campaigns played through legitimate orders.
  The owner's review must not be able to mistake a synthetic end
  for a natural one.

## Presentation (after the information exists)

Visual hierarchy, icon consistency, original retail assets where
available (the retail directory is on the CT; assets may be USED at
runtime from the retail dir — they must NOT be copied into git),
responsive layout, keyboard access, readable reports, optional
audio. Critical readability is already required; cosmetic polish
is not a substitute for missing decisions (roadmap, explicit).

## Agent proof (definition of done includes)

- At least one full tactical battle played through the tactical
  decision set (player decisions, not delegation), to a result,
  deterministic across boots; the delegated mode remains available
  as the explicit alternative (P4's named choice).
- At least one campaign ending reached through LEGITIMATE play
  (victory, defeat, or time limit — whichever the fixture produces;
  the end report renders in the browser), plus the synthetic
  terminal fixtures for the other end states (clearly labeled).
- The campaign matrix green (seeds/nations + one historical
  scenario), including midgame restore continuation and
  post-restore new identity.
- The interactive order UI verified in headless Chromium at 390px
  and 1440px (Chromium 156 is installed on the CT, userland).
- ALL previous suites (17) still green on the release build + the
  new P5 suites; digests recorded in the receipt.
- Milestone receipt: docs/milestone-p5-<date>.md — what is proven
  at which evidence level, what is injection/synthetic-only (each
  labeled), what is open, the tactical mode disclosure, and an
  explicit "ready for the owner's batch review" section listing
  exactly what the owner should look at and where (8601 is the
  candidate instance the lead points at the review fixtures).

## Fixtures and ports

- Deterministic; the 1815/1882 fixture families exist from P3/P4;
  reserve a new port range at/above 8637 (P4 took 8632-8636).
- Per-run log file names (pid-suffixed or mktemp); suites sanitize
  the inherited IMPERIALISM_* family (pattern:
  agents/python/test_diplomacy.py); refuse occupied reserved ports.
- Long campaigns: bound every suite wall time (the timeout wrapper
  pattern of the existing suites); a suite that cannot finish its
  matrix in ~25 minutes must shrink the matrix, not the timeout.

## Ground rules (owner-enforced; violation is an incident)

- Tracked subsession; no new orchestration machinery of any kind.
- Do NOT ask the user/owner anything; unresolved forks go into
  your findings sidecar + end-of-lane summary; the lead decides.
- Production 8587 and the owner's checkpoint: DO NOT TOUCH. Never
  restart or stop any systemd unit.
- Process-kill guard: before killing ANY process, ss -tlnp for its
  ports; 8587 = production, 8601 = test service (systemctl only,
  never raw-kill); raw-kill only for your own test-script children
  whose ports are all inside your declared range.
- No daemonized long runs over ssh on this CT (they die with the
  killed session): foreground, generous timeout.
- Retail game assets: use from /srv/imperialism/retail at runtime
  if at all; NEVER commit asset bytes into the repo.
- Commits: gitea/imperialism-lab (private), push as the
  `imperialism` user, no internal identifiers.
- Upstream stays pinned at a4683029 + patches 0001-0005; new
  patches only if truly required (numbered, apply/verify,
  regression tests) — P4 needed none; assume the same.
- Browser never shows a broken state at any device width.
- Sidecar: use the paths your session header gives you; keep
  current; handoff entry before any stop.

## Environment (the CT you run on)

- Lab: /srv/imperialism-lab (git main, currently 0aab481).
  Upstream pin: /srv/imperialism-lab/upstream (a4683029).
- Build: su -s /bin/bash imperialism -c "bash
  /srv/imperialism-lab/scripts/build-gateway.sh [debug|release]"
- Token: grep IMPERIALISM_LAB_TOKEN /etc/imperialism-lab.env
- P3/P4 suites: tests/run_*.sh (18 files). P3 receipt:
  docs/milestone-p3-2026-11-26.md; P4 receipt:
  docs/milestone-p4-2026-11-26.md (read both before starting).
- Core tactical surface: upstream/rust/crates/imperialism-core/
  src/tactical_battle.rs, tactical_tables.rs, turn_flow.rs (the
  tactical stops), military*.rs, technology.rs, territory.rs,
  game_score.rs (endings/scoring — read what it models).

## Work order (suggested)

(1) Verify environment; (2) read the tactical source surface end
to end and write the model in your findings sidecar (the P3 trade
model is the pattern); (3) the interactive order UI (small,
unblocks browser work everywhere after); (4) the tactical decision
set + one full tactical battle; (5) campaign endings + the end
report; (6) the campaign matrix + reliability items; (7)
presentation pass; (8) release, all suites, receipt, push.

Begin.
