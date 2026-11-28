# P3 — International gameplay: implementation brief

Self-contained brief for the P3 execution lane. The parent (lead session)
owns integration, verification, and the owner relationship.

## Mission

Make international play actually playable in the Imperialism 1997 gateway:
country intelligence, diplomatic missions (consulate → embassy), aid and
grants, trade policy (subsidies, boycotts), treaties (non-aggression,
alliance, war declaration, peace), incoming diplomatic decisions
(alliance / peace / intervention / war-join), war-state integration, and
Council-of-Governors observation. Every workflow complete end to end
(browser and agent API, phone and desktop first-class).

This is a source-grounded specification, not a recollection of playing
the retail game. Evidence hierarchy (strongest first):
1. Original executable (GOG copy on the estate; see runtime notes)
2. Reconstructed C++ (upstream repo, pinned)
3. Retail manual: /srv/imperialism-lab/references/ (OUTSIDE git; trade
   pp. 61-70, diplomacy pp. 71-81, cost tables pp. 63-64)
4. Pinned Rust core (upstream a46830297f984167c4e0bfb9633030b284476e19)
   + differential tests
5. Headless gateway observations
6. Naming-convention hypotheses (labeled as such)

## Verified source surface (present in the PINNED checkout)

- `imperialism-core/src/diplomacy.rs`:
  DiplomaticRelationship, DiplomaticMissionLevel, DiplomacyState,
  DiplomacyGrant (grants: $1,000 / $3,000 / $5,000 / $10,000),
  DiplomacyOfferPrompt, DiplomacyWarJoinPrompt,
  toggle_player_diplomacy_grant, toggle_player_trade_policy,
  toggle_player_diplomacy_policy, toggle_player_colony_boycott,
  player_diplomacy_map_action_is_valid
- `imperialism-core/src/turn_flow.rs`:
  TurnContinuation::DiplomacyOffer / DiplomacyWarJoin,
  current_diplomacy_offer(), current_diplomacy_war_join()
- `imperialism-core/src/trade.rs`:
  PlayerTradeOrder, step_player_trade_offer, remember_trade_bids,
  recall_trade_bids

Use these APIs and their actual rules. Do not recreate the rules in the
gateway. Where the reconstruction disagrees with the manual, the
README.TXT corrections and the reconstructed source win.

## Scope (mandatory for P3)

1. **Country intelligence.** Selecting a country on the diplomacy map
   exposes: identity and status (Great Power / independent minor /
   colony / supported), military-industrial strength and territory
   basics, formal treaties/alliances/wars, relative diplomatic
   friendliness, trade policies and major exports, favourite trading
   partner and strongest diplomatic relationship (minors), Council
   voting history where the core knows it. Pure observation: prove
   zero state mutation and zero RNG advance (digest + revision +
   region-marker invariants, the P1 precedent).
2. **Diplomatic missions.** Consulate: $500, active from the next
   turn. Embassy: $5,000, requires consulate. Cost charges, mission
   level transitions, eligibility gates, player-readable refusals.
3. **Aid and grants.** Embassy-gated; one-time vs recurring; the four
   grant amounts; cancellation and refund per retail rules;
   relationship effects verified against the core.
4. **Trade policy.** Subsidy levels, direct boycotts, restoration;
   policy inspection; bilateral nature (never a global rating).
   README.TXT correction: subsidies between Great Powers affect the
   grantor's own sale prices differently from subsidies to minors -
   verify in the core and phrase the UI accordingly.
5. **Treaties.** Non-aggression pacts (minors, after embassy),
   alliances (Great Powers), declarations of war, peace overtures.
   Validity via player_diplomacy_map_action_is_valid. Consequences:
   relationship, treaty status, alliance obligations, world opinion.
   Existing orders cancellable before turn end (with retail refunds).
6. **Incoming decisions (interruptions).** DiplomacyOffer and
   DiplomacyWarJoin prompts become decision cards: who is involved,
   what is proposed, the relevant alliances/wars, known consequences
   of accept and refuse. The entanglement-confirmation result for
   certain treaties is preserved as its own decision (never silently
   accepted).
7. **War-state integration.** A real declaration of war changes the
   states that order validators and later combat paths consult: war
   status, embassy/trade effects (blockade), military eligibility,
   ally-support obligations. PROOF REQUIRED before P3 ends: a genuine
   declaration changes those states, demonstrated by observation,
   not by API acceptance.
8. **Council observation.** Expose only votes and results the core
   actually records. No invented votes. Full victory handling is a
   later campaign milestone.

## Out of scope (do not implement without retail evidence)

War goals. Custom peace terms. UN-style sanctions or mediation.
"Invite another Great Power to join the Empire" (the 1997 README.TXT
explicitly corrects the printed manual: it cannot be done). Fictional
negotiation parameters (territorial concessions, gold demands,
multi-party treaty editing). Do not label an unavailable feature
"ambient AI-only" when retail lets the human issue the decision.

## Trade re-investigation (corrects the earlier zero-offer conclusion)

The 56-combination scan (7 nations x 8 seeds, 14-24 turns = roughly
3.5-6 game YEARS; turns are seasons/quarters, not months; the earlier
"64" and "month" phrasings were wrong) never set up the offer
prerequisites. Trade is bid-driven: the player places buy/sell orders,
sellers offer, the engine ranks eligible buyers, and only a qualified
match yields an Offer Sheet. Work:

1. Read trade.rs + the turn driver: determine the FULL prerequisite
   set for an offer sheet reaching the human (bids posted and
   remaining active; sellers with supply; eligibility; cargo
   capacity; ranking against other buyers).
2. Build a deterministic fixture with a verified eligible bid +
   supply configuration and prove a REAL offer sheet reaches the
   player organically (not by injection).
3. If offers still do not arrive with a verified eligible setup:
   that is a reconstruction finding - report it with evidence (what
   the core computes at each stage), do NOT conclude "the game never
   offers trades".
4. For each scanned turn going forward, the evidence record must
   state: human bids and their status, available sellers and
   quantities, human cargo capacity, missions/subsidies/boycotts in
   force, the human's ranking, whether offers existed but were taken
   by more favoured buyers, whether a trade continuation was entered,
   and the exact reason no sheet reached the player.

## Fixtures and verification

- Deterministic fixtures; Prussia/42 baseline; add nations/seeds/
  scenario boots where coverage requires (scenario boots are the only
  way to reach some states - e.g. the war fixture needs belligerent
  nations, which may be scenario-dependent).
- Per-feature evidence (player-facing decision, authoritative state,
  downstream outcome): country inspection (correct data, no leaks,
  no mutation/RNG); consulate (charge, pending, activation,
  eligibility); embassy (consulate precondition, cost, unlock); aid
  (funds, recurrence, cancellation, relationship); subsidy (policy,
  price treatment, preferred-partner effect when a deal forms);
  boycott (stops trade, reported); NPA (overture, status transition,
  breaking consequences); alliance (offer/response, obligations,
  breaking); war declaration (turn-boundary timing, diplomatic
  changes, military eligibility, blockade); incoming intervention
  (correct parties, accept/refuse consequences); peace (status
  change, alliance consequences); colony incorporation (status,
  control, votes, trade); council (real recorded data only).
- Oracle: original executable where reachable; otherwise cite
  reconstructed C++ or Rust evidence and state the residual
  uncertainty explicitly.
- The test boundary is the complete player workflow, including the
  rendered browser at phone and desktop widths.
- Before asking anyone to look at this: full hermetic battery green
  (the 10 committed suites plus the new P3 suites), one battery at a
  time on the CT, reserved ports (8597-8600, 8621-8623 plus
  whatever new range you reserve - declare it in the suite), env
  sanitization in every boot.
- Do NOT touch the production instance (8587) or the owner's
  checkpoint. Do NOT restart production (the H2 decision waits until
  a clean deterministic candidate instance is proven complete).

## Ground rules (owner-enforced; violation is an incident)

- Tracked subsession; no new orchestration machinery of any kind
  (no watchers, no cron, no time-based wakes).
- Owner communication through the parent: gate invitations,
  incidents, 1-2 sentence milestones. Never internal detail
  (digests, ports, process narration).
- If a gate is unreachable (a state the core will not enter in the
  window), do not fake it: injection-verified evidence + a clear
  "not reachable organically in fixture X" note is the correct
  output.
- Patches to the pinned core (only if truly required): numbered,
  upstream SHA, apply/verify scripts, regression tests.
- The browser never shows a broken/incomplete state on any device
  width: reload recovers (boot fixture), auth is never a dead wall.
- Commits: gitea/imperialism-lab (private), push as the
  `imperialism` user, no internal identifiers anywhere.

## Environment (the CT)

- The lab machine is a Proxmox LXC in the owner's home lab; the gateway
  runs as an unprivileged user.
- Lab: /srv/imperialism-lab (git main). Upstream pin:
  /srv/imperialism-lab/upstream (a4683029). Patches:
  patches/imperialism-decomp/ (0001-0005).
- Build: su -s /bin/bash imperialism -c "bash
  /srv/imperialism-lab/scripts/build-gateway.sh [debug|release]"
  (debug is fast for iteration; release before the final battery).
- Token: grep IMPERIALISM_LAB_TOKEN /etc/imperialism-lab.env
- Production 8587 (owner's game): DO NOT TOUCH. Test instance 8601
  (imperialism-lab-test.service): candidate/playtest only.
- Suites: tests/ (run_*.sh, smoke.sh). Python agents: agents/python/
  (labcli.py). Suites self-sanitize env and refuse occupied ports.
- Browser: gateway static/ (app.js, index.html, style.css).
  Multi-device: test at phone (390px) and desktop (1440px) widths.
- Sidecar: record findings/progress in the lane's sidecar files.

## Definition of done (P3)

1. All eight mandatory scope items implemented as complete player
   workflows, browser + API, phone + desktop.
2. The war-declaration state-change proof (scope item 7).
3. The trade bid+supply fixture proving an organic offer sheet (or
   the evidenced reconstruction finding).
4. Full hermetic battery green, release build, recorded digests.
5. Milestone receipt: docs/milestone-p3-<date>.md (what is proven,
   what is injection-only, what is open, evidence levels per claim).
6. Parent invited to verify; human review gate after that.
