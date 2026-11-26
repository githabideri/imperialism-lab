# P6 — Agent experimentation after stable player contracts:
# implementation brief

Self-contained brief for the P6 execution lane — the final build
stage. P0-P5 are complete and frozen: the playable surface (browser,
game rules, save/restore, all suites) must not change in this lane
except by an explicit, receipted decision. The parent (lead
session) owns integration, verification, and all owner communication.
After this lane, the owner does a single batch review of everything.

## Mission (roadmap P6)

Expose the same observable state and legal actions to scripted/AI
players. Keep omniscient diagnostics explicitly separate. Document
action schemas, costs, timing, errors and stop handling; record
complete initial state, build/assets and the command sequence for
replay. Read-only observation frequency must not change outcomes.
Use baseline policies and meaningful objectives before adding
learning complexity. Compare economic, diplomatic and military
approaches on fixed fixtures and varied seeds. Score goals, losses
and resource use without leaking hidden information. The playable
browser benefits as a debugging/review surface; this lane must not
delay or disturb the basic human game.

## Scope (mandatory)

1. **The agent contract surface** (documentation + code, private
   repo):
   - docs/AGENT_API.md: every action (the full ActionKind set),
     arguments, costs, the phases/stops in which it is legal, the
     error codes and their player-word meanings, and the stop
     catalogue (every stop a scripted player can meet: trade offer,
     diplomacy offer, war join, entanglement confirm, decade gate,
     tactical, end-of-campaign) with the legal replies to each.
   - A REPLAY RECORD: machine-readable capture of (a) the complete
     initial state (the boot fixture's env + the checkpoint document
     or the created-state hash), (b) the exact build identity
     (lab commit + upstream pin + patch set + binary hash) and
     asset identity (retail dir hash), (c) the full command
     sequence (actions, args, request ids, timestamps). A tool that
     replays such a record against the same build and produces an
     identical final-state digest (the hermetic pattern, applied to
     campaigns).
   - READ-ONLY INVARIANCE PROOF: on a live session, N repeated
     observations (state, observation, diplomacy, board-of-trade,
     map) at varied cadences must leave the game digest, revision
     and RNG-derived outputs unchanged (measure; this is a design
     invariant, not an assumption).
2. **Baseline policies** (scripted, Python, agents/python/ — no
   learning complexity): at least three, each with a meaningful
   objective:
   - ECONOMIC: grow treasury (or stock of a chosen commodity) to a
     target within a bounded horizon (economy + trade actions).
   - DIPLOMATIC: establish a target count of missions/alliances
     (or avoid all wars) within the horizon.
   - MILITARY: win a province (or survive a declared war) within
     the horizon, using the strategic orders + the named battle
     modes.
   Each policy sees ONLY what a player can see (the same endpoints
   a human browser uses). Any omniscient helper (core tables the
   player cannot see) is a SEPARATE, explicitly labeled tool and is
   never mixed into the policy's decision input.
3. **The comparison harness**: run the policies on a fixed fixture
   set (Prussia/42/Normal baseline + 2-4 other seeds/nations + one
   historical scenario) with varied seeds; a scoring report:
   objective achieved or not, turns to achieve, losses, resource
   use, refusals hit, per policy x fixture x seed. Deterministic
   where the game is deterministic (record digests).
4. **Report**: docs/milestone-p6-<date>.md — the results table,
   which policy won which objective and where, what the baselines
   reveal (e.g. which objectives are easy/hard for a script, where
   the contract surface is a friction point for agents), the
   read-only proof, the replay record demo, evidence levels, and a
   "ready for the owner's batch review" section that lists, per
   milestone P0-P6, exactly what the owner should look at (which
   instance, which fixture, what to try) — this section is what
   the lead hands the owner.

## Out of scope (hard)

No machine learning or learning loops (baseline policies only). No
changes to game rules, the browser, or the committed suites. No
contact with the owner (the lead owns that). No new core patches
unless a genuine defect blocks the lane (then: the usual patch
hygiene, and it lands as a numbered patch with receipt).

## Verification (definition of done includes)

- The replay record tool round-trips: record a campaign, replay it
  against the same build, final digest identical.
- The read-only invariance proof, with the measurement.
- All three policy classes run on the fixture set; the scoring
  report is in the receipt.
- The full existing battery (26 suites) green on the current build
  (unchanged by this lane - if a suite's digest changes, the lane
  broke the frozen surface: stop and report).
- Browser and production untouched (8587/8601 state unchanged at
  lane end; no service restarts by you).

## Fixtures and ports

- Declare a new port range at/above 8648. Per-run log names;
  runners own per-run checkpoint dirs (the pattern is already in
  all runners - keep it); AD-HOC diagnostic boots too (that is how
  a test file got into the owner's save list on Nov 26: the gateway
  default is now a neutral scratch dir, but set the dir explicitly
  in every boot you start, ad-hoc or not).
- Memory discipline (the LXC has 8GB): never a cargo build while
  suites run; one heavy job at a time.

## Ground rules (owner-enforced; violation is an incident)

- Tracked subsession; no new orchestration machinery.
- Do NOT ask the user/owner anything; unresolved forks go into
  your findings sidecar + end-of-lane summary; the lead decides.
- Production 8587 and the owner's checkpoint: DO NOT TOUCH; never
  restart or stop any systemd unit (the services are frozen at the
  P5 build; your work runs on its own instances).
- Process-kill guard: before killing ANY process, ss -tlnp for its
  ports; 8587 = production, 8601 = test service (systemctl only);
  raw-kill only for your own test-script children whose ports are
  all inside your declared range.
- No daemonized long runs over ssh (foreground, generous timeout).
- Retail assets: runtime use from /srv/imperialism/retail only,
  never committed. No internal identifiers anywhere. Upstream
  pinned at a4683029 + patches 0001-0007.
- Sidecar: use the paths your session header gives you; keep
  current; VERIFY every sidecar write by re-reading the file (the
  silent-no-op pattern); handoff entry before any stop.

## Environment

- Lab: /srv/imperialism-lab (git main, currently 4b56415).
  Upstream pin: /srv/imperialism-lab/upstream (a4683029). Patches
  0001-0007 in patches/imperialism-decomp/.
- Build: su -s /bin/bash imperialism -c "bash
  /srv/imperialism-lab/scripts/build-gateway.sh [debug|release]"
- Token: grep IMPERIALISM_LAB_TOKEN /etc/imperialism-lab.env
- Receipts to read first: docs/milestone-p5-2026-11-26.md,
  docs/milestone-p5-0007-2026-11-26.md (the save/load lane and the
  byte-for-byte pattern you will generalize into the replay
  record). The P3 trade findings model
  (sessions/... sidecars are the estate's, not the lab's — the lab
  docs are your source) and the lab's docs/UPSTREAM_FINDINGS.md.

## Work order (suggested)

(1) Verify environment + read the p5/0007 receipts; (2) read-only
invariance proof (small, foundational); (3) the replay record tool;
(4) AGENT_API.md from the actual code (not from memory); (5) the
three baseline policies; (6) the comparison harness + runs; (7)
receipt with the batch-review section; push.

Begin.
