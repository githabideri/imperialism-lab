# P4 — Strategic land and naval play: implementation brief

Self-contained brief for the P4 execution lane. The parent (lead
session) owns integration, verification, and all owner communication.
The P3 lane (international) is complete; build on its surface
(diplomacy/war state, the decision-card pattern, the board of trade).

## Mission

Make the strategic military layer playable: recruitment through a
legal economy, land-force rosters and province movement, attacks,
forts/garrisons, upgrades, naval building and missions, and the
battle decision itself — with outcomes (losses, control changes,
supply/commerce effects) visible and a return to playable orders.

Combat scope (roadmap, binding): for this milestone, strategic
resolution is acceptable ONLY as an explicit player choice that the
original supports, disclosed in the release scope. Strategic
resolution and "tactical combat delegated to the Defence Minister"
are distinct modes (manual p38). Name the implemented mode in the UI
and the receipt. A hidden auto-resolve or an unexplained skipped
tactical stop does not pass. The full tactical decision set is P5
(tactical_battle.rs exists in the core; do not build the tactical
minigame now, but do not break or hide the stop it produces — if the
core emits a tactical stop in the window, the player must see a
named, explicit choice).

## Evidence hierarchy (strongest first)

1. Original executable (GOG copy on the estate)
2. Reconstructed C++ (upstream repo, pinned)
3. Retail manual: /srv/imperialism-lab/references/ (OUTSIDE git;
   strategic military ~pp 38-60 area, the manual's military chapters;
   p38 names the two resolution modes)
4. Pinned Rust core (upstream a46830297f984167c4e0bfb9633030b284476e19)
   + its own unit/differential tests
5. Headless gateway observations
6. Naming-convention hypotheses (labeled as such)

## Verified source surface (present in the PINNED checkout,
rust/crates/imperialism-core/src/)

- military.rs: ships (ShipState, ShipSelection), task forces
  (TaskForceState/Order/Target), admirals, ArmyMissionState,
  NavyMissionState/Selection, NavalAggression, pay_for_military
- recruitment.rs (military recruitment; the university/capability
  gates were established in P0 Q02 — read them), units.rs
- army_orders.rs, combat_moves.rs (land movement/attack),
  military_phase.rs (the driver's military phase), military_reports.
  rs, battle_report.rs, military_cleanup.rs
- tactical_battle.rs / tactical_tables.rs (P5's target; for P4 you
  only need to handle the stop it produces)
- technology.rs (unlockable hulls/kinds), territory.rs (provinces,
  control), territory/ownership effects after battles
- The P3 war-state work: declarations flip the matrices the
  validators consult (already proven in the war suite)

Use these APIs and their actual rules. Do not recreate the rules in
the gateway. Where the reconstruction and the manual disagree, the
README.TXT corrections and the reconstructed source win.

## Scope (mandatory for P4)

1. **Recruitment through a legal economy.** A regiment and a warship
   recruited through the real preconditions (P0 Q02 legality:
   university gates, capability gates; the P2 milestone already
   proved military recruit is economy-gated — build on that proof,
   show the actual shortages in player words and resolve them through
   ordinary play; "all limits are zero" is a diagnosis request, not
   completion).
2. **Land forces.** Rosters per province/nation; province selection;
   organization (the core's army/force model); movement and attack
   orders; garrison and fort context; legal upgrades; readiness,
   supply, attrition WHERE the core represents them (check, then say
   in the receipt which of these the core models and which it does
   not); loss and occupation reporting after battles (who lost what,
   what changed hands).
3. **Terrain and routes** at army scale. Civilian tile movement and
   army province movement are different player contracts — the UI
   must not conflate them (the existing civilian move is
   MoveUnit; army movement is its own order shape).
4. **Naval.** Shipbuilding for unlocked hulls (technology gates);
   fleets/task forces and admirals; sea-zone selection; movement and
   missions (NavyMission); repair; escort/blockade/interception
   controls where the core has them. Merchant ships primarily change
   cargo capacity — do NOT surface each trader as a warship marker.
   Show the economic consequences of disrupted shipping/port
   connections where the core models them.
5. **Battle decision and outcomes.** Present the battle (parties,
   positions, what is at stake) and the choice the original offers at
   that stop (name the mode). After resolution: losses, control
   changes, supply/commerce effects, and the game returns to
   playable orders. Deterministic across boots.
6. **Illegal/available-move testing.** Every new order must be
   testable as refused-without-mutation (422 + player-word reason)
   AND accepted-with-effect (state delta observed).

## Out of scope for P4 (P5 owns them)

The tactical decision minigame (deployment, initiative, opportunity
fire, morale vs health, rally, breaching, retreat). Victory/defeat
outcomes and campaign endings. Cosmetic polish. Do not suppress or
auto-advance any stop the core emits: name it, show it, or (only if
the original offers the delegation) present the delegation as the
explicit choice.

## Agent proof (definition of done includes)

- Recruit an actual regiment and an actual warship through legal
  preconditions on a fixture.
- Issue meaningful orders (land movement/attack; a naval mission).
- Complete a conflict sequence to resolution; observe
  losses/control/supply or commerce effects; return to playable
  orders. Use a compact authentic scenario/checkpoint for combat
  coverage (scenario boots exist; the war suite's fixture pattern
  applies) AND retain at least one normal-game reachability proof.
- Test unavailable/illegal moves and refused actions without
  mutation.
- Full previous battery still green (13 suites) + the new P4 suites
  on the release build; deterministic digests recorded.
- Browser: phone (390px) and desktop (1440px), headless Chromium is
  installed on the CT (userland).
- Milestone receipt: docs/milestone-p4-<date>.md (what is proven at
  which evidence level, what is injection-only, what is open, the
  named combat mode and its disclosure).

## Fixtures and ports

- Deterministic; Prussia/42/Normal baseline; scenario boots for
  combat coverage (s10 "Tutorial Two" pattern; check the scenario
  inventory for belligerent setups — the war suite found the AI
  answers; you need a battle to actually happen).
- Reserve a new port range at/above 8632 (P3 took 8624-8631);
  declare it in the suite files. Per-run log files (mktemp or
  pid-suffixed) — the fixed /tmp names already bit the P3 suites
  once under cross-user runs.
- Suites sanitize the inherited IMPERIALISM_* family (copy the
  pattern from agents/python/test_diplomacy.py).

## Ground rules (owner-enforced; violation is an incident)

- Tracked subsession; no new orchestration machinery of any kind.
- Do NOT ask the user/owner anything; unresolved forks go into your
  findings sidecar and the end-of-lane summary for the lead.
- Production 8587 and the owner's checkpoint: DO NOT TOUCH. Never
  restart or stop any systemd unit (the lead manages 8601).
- Process-kill guard: before killing ANY process, ss -tlnp to list
  its ports; 8587 = production, 8601 = test service (systemctl
  only); raw-kill only for processes whose ports are all inside your
  declared test ranges and whose parent is your own test script.
- Do not daemonize long test runs over ssh: nohup/setsid over an
  ssh that gets timeout-killed dies with it on this CT. Run suites
  foreground over the persistent ssh with a generous timeout.
- Commits: gitea/imperialism-lab (private), push as the
  `imperialism` user, no internal identifiers anywhere.
- Patches to the pinned core only if truly required (numbered,
  upstream SHA, apply/verify, regression tests).
- Browser never shows a broken state at any device width.

## Environment (the CT you run on)

- Lab: /srv/imperialism-lab (git main, currently b872cbf). Upstream
  pin: /srv/imperialism-lab/upstream (a4683029). Patches 0001-0005
  in patches/imperialism-decomp/.
- Build: su -s /bin/bash imperialism -c "bash
  /srv/imperialism-lab/scripts/build-gateway.sh [debug|release]"
- Token: grep IMPERIALISM_LAB_TOKEN /etc/imperialism-lab.env
- P3 suites: tests/run_diplomacy.sh (8626), run_war.sh (8627),
  run_trade_offer.sh (8624-8625). P3 receipt:
  docs/milestone-p3-2026-11-26.md. P3 brief (pattern to follow):
  docs/P3-international-brief.md.
- Your sidecar files: use the paths your session header gives you
  (plan/findings/progress); keep them current; write a handoff
  entry before you stop for any reason.

## Work order (suggested)

(1) Verify environment; (2) read the military source surface
end to end (recruitment, army_orders, combat_moves, military_phase,
tactical_battle's stop, military_reports, technology, territory) and
write the model in your findings sidecar (the P3 trade model is the
pattern); (3) recruitment proof; (4) land orders (roster/move/
attack/garrison/fort/upgrades); (5) battle stop presentation +
named resolution + outcome reporting; (6) naval; (7) suites,
release, receipt, push.

Begin.
