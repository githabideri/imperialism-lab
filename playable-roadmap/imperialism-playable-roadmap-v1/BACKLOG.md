# Implementation backlog

Canonical structured file: IMPLEMENTATION_BACKLOG.json. All entries are planned requirements, not claims of unimplemented private code or completed tests. B01 reconciles existing work. Dependencies permit independent parallel work. Phase exits require complete workflows and readiness receipts.

## P0

### B01 - Record the actual build and asset baseline

Dependencies: none.

Acceptance: Record lab revision, upstream pin, patch hashes, asset manifest, build profile, game mode, nation, difficulty, turn and checkpoint version. Distinguish UI state revision from software revision.

Agent verification: Reproduce candidate build from recorded inputs and name exact fixture; existing reported tests rerun only as required by changed paths.

Evidence: Local reports; U01; U02; U15.

### B02 - Isolate development and preserve the player game

Dependencies: B01.

Acceptance: Candidate/test instance and reviewed release state remain separate. Snapshot current game before necessary changes; refresh does not reset it. Recovery behavior is visible.

Agent verification: Restore test fixture twice; verify production state is unchanged by test setup. Do not introduce automatic recovery without a defined policy.

Evidence: Local checkpoint v2 report; Manual pp2,17.

### B03 - Audit player action catalogs and legality

Dependencies: B01.

Acceptance: Apply original-facing phase, authority, availability and capability rules before generic affordability. Reject Developer recruitment and locked hull no-ops. Reclassify former Developer test.

Agent verification: Allowed specialist order succeeds when unlocked; Developer and unavailable specialists reject without mutation; review all enum-generated rows for analogous missing gates.

Evidence: Manual pp23,28,55-57; U06; U07.

### B04 - Correct nation, calendar and revision presentation

Dependencies: B01.

Acceptance: Trace year1914 and snull to actual fields. Use intended display calendar if mapping defect confirmed. Show nation and build identity without raw internal placeholders.

Agent verification: Compare response and browser against pinned frontend calendar on random and scenario fixtures; no simulation date change for presentation-only fixes.

Evidence: Screenshot; U08; U09; Manual p11.

### B05 - Resolve construction labels and effects

Dependencies: B01.

Acceptance: Trace retail labels/resource IDs and command dispatch. Record evidence for depot, fort and port costs/effects; remove unsupported claim that swapped names are proven retail quirks.

Agent verification: Test each available choice by actual work/result. If unresolved, block affected player action with a precise known issue; do not silently remap or charge a guessed price.

Evidence: Manual pp24-26,45,94-96; Local construction report.

### B06 - Audit gameplay assets and GameData initialization

Dependencies: B01.

Acceptance: Inventory names, help, newspaper IDs/text, scenarios and images. Initialize the player session with required catalogs; distinguish absent data from a cosmetic missing asset.

Agent verification: Observe at least one real news item and capability announcement using actual assets; checkpoint continuation uses the same content identity.

Evidence: U15; Local GameData report; Manual pp7-10,88.

### B07 - Maintain evidence and status by player workflow

Dependencies: B01.

Acceptance: Store requirements, source confidence, current failures, target version, next task and owner in repo. Report core/API/browser/agent/human status separately.

Agent verification: Fresh agent can locate next task, exact fixture and failure without chat history; all reported completed workflows have evidence links.

Evidence: This roadmap.

## P1

### M01 - Expose a coherent player observation snapshot

Dependencies: B03, B04.

Acceptance: Provide player identity, calendar, visible map/tile data, selection context and legal actions at one state revision. Keep hidden information out of player API.

Agent verification: Repeated reads and alternate polling rates leave state and RNG unchanged; snapshot fields are internally consistent.

Evidence: U03; U08; U14; U18.

### M02 - Render a readable local terrain map

Dependencies: M01.

Acceptance: Implement core six-neighbor topology, rivers/coasts, terrain, borders and distinct visible markers. Projection and picking agree across rows and edges.

Agent verification: Check alternating rows, seams, bounded scenarios, scaled canvas and selected tile IDs against core geometry. Inspect at1366x768 and1920x1080.

Evidence: U12; U13; Manual pp18-21.

### M03 - Add game setup, navigation and nation orientation

Dependencies: M02.

Acceptance: Provide browser new-game setup for supported random/scenario mode, named scenario or map seed, nation and difficulty; display the chosen configuration. Center on selected nation before action; show labels and legend, pan/zoom, minimap viewport and go-to-capital. Ownership tint must preserve inspectable terrain.

Agent verification: Chosen mode/scenario/nation/difficulty are the actual created session inputs; existing player game preserved. Browser finds own territory without trial clicks; pan/zoom retains correct hit-testing and selected tile; capital can be found again.

Evidence: Manual pp3,18-21; U13.

### M04 - Add tile inspection and visible-resource provenance

Dependencies: M02, M03.

Acceptance: Inspect terrain, owner/province, visible resources, development and known structures. Indicate unknown minerals honestly; show candidate collection footprint and underlying capital terrain.

Agent verification: Hidden-mineral and under-capital fixtures; API and tooltip match player visibility; inspect/cancel never issues an order.

Evidence: U14; Manual pp19,24-28,45; EXT-04.

### M05 - Expose capital validation and site report

Dependencies: M01, M04.

Acceptance: Reuse capital validator/report and show per-resource yields, total food, healthy support, validity and reasons. Mark forecast assumptions and compare sites without committing.

Agent verification: Two different legal candidates, illegal ownership/terrain/water examples; previews do not mutate. Compare predicted footprint/yields against patched placement. Compare identical local quantities; later warehouse delivery and consumption are separate checks.

Evidence: U03; U04; U05; Manual p18.

### M06 - Confirm placement and display the result

Dependencies: M05.

Acceptance: Explicit confirm/cancel, revision-safe command, selected site identity and post-placement capital marker/sidebar. Capital starts with actual core infrastructure.

Agent verification: Cancel leaves state/RNG unchanged; repeated confirmation cannot create a second capital; actual result and selected tile agree.

Evidence: Manual pp18,45; U04; Local patch0002 report.

### M07 - Replace machine controls with player navigation

Dependencies: M01, M03, B06.

Acceptance: Player task labels, appropriate map/city views and readable reports. Raw phase IDs and primitive command names live in optional diagnostics.

Agent verification: No required raw advance or undocumented stop command in the opening; meaningful choices retain context.

Evidence: U16; Manual pp7-12.

### M08 - Provide browser save, load and test-start recovery

Dependencies: B02, M07.

Acceptance: Save/load exact v2 at allowed boundary through browser; explain unavailable saves and preserve pending choices. Offer prepared test start without SSH/env editing. Pre-capital reset uses deterministic session setup; preserve the existing no-pending PlayerOrders checkpoint restriction.

Agent verification: Browser save/load matches state and later continuation; wrong version/build errors are explicit; restoring a test instance does not reset production.

Evidence: Local checkpoint v2 report; Manual pp2,17.

### M09 - Rehearse and document the complete opening

Dependencies: M06, M07, M08.

Acceptance: Agent completes the exact candidate browser workflow and records a readiness receipt. Only then offer H1.

Agent verification: Initial/candidate/placed views, two-site comparison, invalid choice, cancel, confirmation, re-location and recovery using visible controls.

Evidence: H1 test card; Screenshot.

## P2

### E01 - Expose warehouse, reservations and resource sources

Dependencies: M01.

Acceptance: Show stock, allocated/reserved, pending and actual deltas with explicit units/horizons. Identify source tiles/provinces for collected resources.

Agent verification: Reconcile before/after stocks on a controlled turn, including a resource hidden beneath the capital marker.

Evidence: Manual pp44-52; U17.

### E02 - Implement industrial construction and expansion

Dependencies: E01, B03.

Acceptance: Normal player can see unbuilt sites, recipes, construction/expansion costs and resulting capacity; build/cancel through proper core rules.

Agent verification: Construct an initially missing mill and observe capacity; affordability and cancellation match resource changes.

Evidence: Manual pp57-59.

### E03 - Implement comprehensible production orders

Dependencies: E01, E02.

Acceptance: Show inputs/output, labor, capacity and binding constraint; adjust/revise orders with correct reservation and timing semantics.

Agent verification: Produce an actual item; resolve distinct capacity/input/labor shortages; rejected orders do not silently persist.

Evidence: Manual pp51-52,59-60; U07.

### E04 - Expose workforce bands and labor accounting

Dependencies: E01.

Acceptance: Show population by skill, healthy/available labor, committed labor and queued changes. Do not reduce distinct quantities to a single workforce total.

Agent verification: Compare typed population observations to training/production screens before and after a completed turn.

Evidence: U10; U11; Manual pp52-55.

### E05 - Present food supply, reserves and health forecast

Dependencies: E01, E04.

Acceptance: Use core forecast with documented inputs; distinguish preferred food, canned reserves, substitution, starvation, transport and uncertain imports.

Agent verification: Controlled adequate/diet-shortage/no-food cases reconcile forecast and actual; no false guaranteed delivery from an unaccepted trade.

Evidence: U10; Manual pp53-54.

### E06 - Implement training and migration with outcomes

Dependencies: E03, E04, E05.

Acceptance: Display costs, temporary labor loss, skill changes, migration inputs/limits and food consequences. Show resulting population changes.

Agent verification: Legal training increases the expected skill band after real turns; migration changes population and food needs; insufficient labor explained.

Evidence: Manual pp53-55,103-105; U11.

### E07 - Implement legal specialist recruitment and disbanding

Dependencies: B03, E04, E06.

Acceptance: Show only legal available University types, costs, expert-worker opportunity cost, appearance location and lawful disband result.

Agent verification: Recruit Miner/Engineer or another unlocked type from a normal game; Developer and technology-locked types rejected; locate new unit.

Evidence: Manual pp23,28,55; U06.

### E08 - Complete civilian work and cancellation controls

Dependencies: M04, E07.

Acceptance: Movement, prospecting, resource improvement and eligible idle/cancel modes are explicit; preview effects and explain illegal actions.

Agent verification: Discovery does not leak earlier; improvement changes yield; move mode cannot execute another class; cancellation follows verified core refunds.

Evidence: Manual pp21-31,93-97.

### E09 - Complete browser engineer construction

Dependencies: B05, E08.

Acceptance: Choose an engineer and legal depot/rail/port/fort action by actual effect; show cost, duration, progress and completion on map.

Agent verification: Normal-game expansion creates useful infrastructure; confirm costs and completion; retain no-naming regression; no CLI dependency.

Evidence: Manual pp24-26,45; Local port-cycle report.

### E10 - Implement transport allocation and capacity

Dependencies: E01, M04.

Acceptance: Show connected availability, capacity, per-commodity allocation and demand. Explain disconnected sources and distinguish merchant cargo.

Agent verification: Changing capacity/allocation changes deliveries; disconnected source yields no falsely promised arrival; constraints visible.

Evidence: Manual pp44-49,60,101-102; U17.

### E11 - Explain the entire collection-to-use chain

Dependencies: E03, E05, E09, E10.

Acceptance: Link a developed/connected site to transport, stock, workforce food or industrial output; show capital/port/depot/provincial roles.

Agent verification: A completed improvement changes actual collection/delivery/use on a named normal fixture, not only map flags.

Evidence: Manual pp44-50; EXT-04; EXT-09.

### E17 - Expose early trading diplomacy

Dependencies: M04, E01, B03.

Acceptance: Inspect minor exports and known relationships/trading position; establish eligible trade consulate and set eligible subsidy with visible costs and constraints. Keep deeper commitments for P3.

Agent verification: Rehearse a real trading relationship action and its effect on the subsequent trade opportunity; preserve pending decisions and player-visible information.

Evidence: Manual pp62-66,72,75,112; EXT-03; EXT-10.

### E12 - Implement trade plans and merchant capacity

Dependencies: E01, E03, B03, E17.

Acceptance: Bid and offer goods with quantity, pricing rules, stocks, cargo and access context. Include legal merchant ship production.

Agent verification: Trader construction changes cargo capacity; bids/offers persist correctly; no invented deal from merely submitting a bid.

Evidence: Manual pp57,61-66,105-107.

### E13 - Implement live trade offer decisions

Dependencies: E12, M07.

Acceptance: Show counterpart, item, price, quantity, cash, cargo and warehouse/industry context; accept/decline/partial/no-more where legal.

Agent verification: Accept and reject real offers; partial acceptance and cargo/cash bounds verified; viewing context preserves pending offer.

Evidence: Manual pp67-69; EXT-10.

### E14 - Implement the Deal Book and turn accounting

Dependencies: E13.

Acceptance: Summarize completed and missed trades with reason; distinguish that report from live offer controls and from domestic transport.

Agent verification: Transactions, treasury, cargo and warehouse deltas reconcile; report can be reopened without replaying trades.

Evidence: Manual pp69-70.

### E15 - Complete early turn events and technology decisions

Dependencies: B06, M07, E13.

Acceptance: End Turn runs full order completion; display news and encountered choices; early technology purchase/unlock has context, no silent defaults.

Agent verification: Known work progresses, report content exists, pending decisions stop correctly, duplicate End Turn is harmless.

Evidence: U08; U16; Manual pp7-12,88-90.

### E16 - Prove a sustained normal economic opening

Dependencies: E06, E07, E08, E11, E14, E15, M09.

Acceptance: Agent demonstrates a viable 10-20-turn opening and browser rehearsal with real choices; prepare H2 fixture and evidence.

Agent verification: No debug resource injection; produce/train/recruit/build/transport/trade outcomes; food and accounting explained; checkpoint continuation.

Evidence: H2 test card; Manual pp93-110.

## P3

### D01 - Expose world relations and diplomatic context

Dependencies: M04, E15, E17.

Acceptance: Identify major/minor nations, province control, relations, agreements and visible economic information; retain inspection during offers.

Agent verification: World-state view agrees with player-visible facts and does not leak hidden stocks/intentions.

Evidence: Manual pp13-15,71-73; EXT-10.

### D02 - Implement diplomatic policies and proposals

Dependencies: D01, E14.

Acceptance: Show available consulates/embassies, subsidies/aid, treaties/war/peace with current costs and consequences; enforce target-version eligibility.

Agent verification: At least one legal policy produces a measured relation/access result; invalid Great-Power empire invitation rejected if target errata applies.

Evidence: Manual pp73-79; EXT-10.

### D03 - Implement incoming diplomacy choices

Dependencies: D01, D02, M07.

Acceptance: Display offer terms and commitments; accept or refuse while relevant relations/map remain inspectable. Preserve existing pending offer.

Agent verification: Acceptance/refusal cause correct observable status; no stop walker decides for human.

Evidence: Manual pp80-81; EXT-10.

### D04 - Complete technology investment and history

Dependencies: E15, E03.

Acceptance: Show offered/owned/queued technologies, cost, effect, timing and cancellation rules; capabilities and labels update coherently.

Agent verification: Investment changes actual capability at intended boundary; cancellation before commitment restores correct state.

Evidence: Manual pp88-90.

### D05 - Explain provincial town development

Dependencies: E11, D04.

Acceptance: Show town production/capacity, connection, contributing province resources and observed development; label unverified future timing.

Agent verification: Measure town output changes on a longer legitimate replay; distinguish provincial from direct capital collection.

Evidence: Manual pp16,44-49; EXT-09.

### D06 - Implement Developer reward and overseas work

Dependencies: D02, D05, E08.

Acceptance: Developer arrives through verified diplomatic mechanism, observes uniqueness and permission rules, and purchases/develops eligible land.

Agent verification: Observe lawful reward and a completed overseas resource benefit; forbidden University recruit remains rejected.

Evidence: Manual pp28-31,73-79.

### D07 - Prove an international development sequence

Dependencies: D03, D04, D05, D06, E16.

Acceptance: Prepare H3 with meaningful diplomatic alternatives and known world threats; include normal random and historical integration evidence. If a real event requires unsupported military control, defer H3 until the necessary P4 work is complete.

Agent verification: Policy/offer/investment/overseas outcomes measured; no implied guaranteed treaty acceptance.

Evidence: H3 test card; EXT-03; EXT-06.

### D08 - Resolve capability timing and observation determinism

Dependencies: D04, M01.

Acceptance: Trace first divergence for advanced hull types using identical initial runtime state and command/event sequence. Classify cause before closing.

Agent verification: Repeated polls/preview frequency do not affect unlock timing or simulation; record hashes at comparable boundaries.

Evidence: Local advanced-slot report; U08.

## P4

### W01 - Make military recruitment legally reachable

Dependencies: E16, D04.

Acceptance: Display and resolve true economy prerequisites, recruit actual regiments and expose workforce/material effects. Militia refresh is separate.

Agent verification: Normal campaign produces a commanded unit through accepted recruitment, not seasonal auto-spawn.

Evidence: Manual pp32-37,55-56.

### W02 - Implement land-force organization and orders

Dependencies: W01, M04, D01.

Acceptance: Select province forces, inspect garrison/mobile types, readiness, upgrades and legal move/attack routes; revise allowed orders.

Agent verification: Move/attack/upgrade actual units; immobile militia and invalid targets handled; resulting locations and costs visible.

Evidence: Manual pp32-37,97-99.

### W03 - Implement warship building and fleet organization

Dependencies: E12, D04, W01.

Acceptance: Expose actual unlocked hulls, build costs, ships/admirals/fleets and ports; NoShip remains unorderable.

Agent verification: Build actual warship, locate and assign it; merchant cargo remains correctly separate from map warships.

Evidence: Manual pp38-43,57.

### W04 - Implement naval missions and economic effects

Dependencies: W03, D01.

Acceptance: Sea-zone navigation, legal missions/aggression, escort/blockade/interception/repair context where supported by target rules.

Agent verification: A real mission changes appropriate report, port connection, shipping or battle state; illegal orders reject.

Evidence: Manual pp38-43,45,66-67,99-100.

### W05 - Expose battle choices and strategic results

Dependencies: W02, W04, M07.

Acceptance: Name and expose a verified strategic resolution mode as explicit player choice; distinguish this from tactical delegation to the Defence Minister. Tactical limitation disclosed until C01.

Agent verification: No hidden auto-resolve; meaningful losses/control effects reported; return to playable orders.

Evidence: Manual pp82-87; U16.

### W06 - Explain loss of territory and supply

Dependencies: W05, E11.

Acceptance: Show occupation, lost connections, civilian losses/attrition and disruption according to core rules; refresh dependent economy views.

Agent verification: Combat-caused disconnection reconciles delivered resources and subsequent forecast; results do not stay stale.

Evidence: Manual pp14,23,34-37,45.

### W07 - Rehearse a compact strategic conflict

Dependencies: W06, D07, D08.

Acceptance: Prepare H4 and browser evidence for preparation, conflict and consequences with declared battle scope.

Agent verification: Authentic scenario/checkpoint and normal-game recruitment reachability; no CLI gap in required commands.

Evidence: H4 test card.

## P5

### C01 - Implement manual tactical battle control

Dependencies: W05, W07.

Acceptance: Present deployment, initiative, move/fire limits, targeting/range, End Move/opportunity fire, health/morale, General rally, engineer tunnel/breach, retreat, delegated control and surrender outcomes. Do not invent a player surrender command.

Agent verification: Browser finishes manual battle; forbidden moves and end/retreat paths do not corrupt campaign continuation.

Evidence: Manual pp82-87; U16.

### C02 - Implement Council and campaign end states

Dependencies: D07, W07.

Acceptance: Show goals, voting/control information, victory/defeat/time-limit result and a final review path.

Agent verification: Targeted terminal fixtures and at least one legitimate campaign progression toward end conditions; failures labeled accurately.

Evidence: Manual pp13-15; U16.

### C03 - Harden save compatibility and recovery

Dependencies: M08, D08, W06.

Acceptance: Build/asset/schema compatibility explicit; v2 exact continuation; v1 legacy warning; atomic writes and recoverable failure behavior.

Agent verification: Interrupted write/invalid file/version mismatch; restored future regions and other identities match; no silent reset.

Evidence: Local checkpoint v2 report; Manual pp2,17.

### C04 - Run representative campaign integration

Dependencies: C01, C02, C03.

Acceptance: Sustained play covers varied random seeds/nations and historical game, late technologies, longer transport, ownership changes and return from save.

Agent verification: Replayable command/stop logs; normal vs synthetic coverage labeled; actual end states exercised without calling one seed universal proof.

Evidence: Manual pp91-92; U02.

### C05 - Finish coherent visual and interaction quality

Dependencies: C01, M02, E16, D07.

Acceptance: Consistent icons/labels, navigation, readable reports and keyboard use. Original assets where available; no readability blockers deferred to polish.

Agent verification: Review all major views at declared desktop sizes and browser zoom; information reachable without color alone or hidden hover-only controls.

Evidence: Screenshot; Manual pp18-21; U15.

### C06 - Offer the campaign review and release candidate

Dependencies: C04, C05.

Acceptance: H5 candidate is stable, recoverable and documented; user can play without agent translation. Publish scope and known material limits.

Agent verification: Agent browser rehearsal, full receipt, no unsupported mandatory stop; preserve reviewed build and player state.

Evidence: H5 test card.

## P6

### A01 - Document stable player API parity

Dependencies: C06, M01.

Acceptance: Browser and agent see the same legal information and actions; diagnostics separated; schemas include timing, errors and version.

Agent verification: Parity fixtures verify hidden data and action restrictions across clients.

Evidence: U18; This roadmap.

### A02 - Create reproducible agent experiments

Dependencies: A01, C03.

Acceptance: Fixed complete runtime state, assets and command traces; baseline policies, objectives and varied scenario sets; observation frequency invariant.

Agent verification: Repeat runs/restore continuations match, with documented environment and meaningful strategic outcomes.

Evidence: U02; Local checkpoint v2 report.

