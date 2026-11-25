# Start here: local-agent handoff

## Assigned outcome

Continue development toward a recognizably playable Imperialism I browser campaign using this roadmap. The next milestone is P1: **a readable world and an informed capital choice**. Complete P0's necessary baseline checks first. Do not ask the user to playtest the current interface or to select each next engineering task.

The user tried the current opening and could not locate their nation, compare resources, understand the food implications or find the placed capital. That is sufficient evidence that the player workflow is incomplete. The user is available to judge strategic clarity and fidelity once a complete workflow exists. You own implementation, tests, browser rehearsal and diagnosis.

This package is research and a proposed execution plan. It contains no implemented lab patch, deployed update or verified runtime fixture. Reconcile its proposed work with the actual repository before changing code; preserve working implementations.

## Read in this order

1. ROADMAP.md, especially the evidence corrections, P0/P1 and the delivery sequence.
2. ADAPTER_AND_UI_DESIGN.md for shared player observations, legal commands and reusable source paths.
3. EVIDENCE_AND_OPEN_QUESTIONS.md for claims requiring correction or local verification.
4. PLAYER_REQUIREMENTS.md for complete player-decision coverage.
5. IMPLEMENTATION_BACKLOG.json for the work queue; BACKLOG.md is its readable companion.
6. TESTING_AND_OPERATING_MODEL.md and HUMAN_TEST_CARDS.md before inviting any human session.
7. Relevant manual sections and source links while implementing each task.

The original supplied manual is references/Imperialism-Manual.pdf. Printed page n corresponds to PDF page n+4 in the numbered body. Start with printed pp18-21,45,53-59,67-69. The full searchable extraction, detailed manual index, community resources and pinned source inventory are in references/.

## Five immediate corrections

- Capital placement needs the original-style candidate report: local resource yields, healthy population support and maximum support by food quantity, validity, confirm and cancel. Public upstream already exposes capital_site_report and validate_capital_site_selection, and its UI demonstrates the workflow. Use actual pinned/patched semantics.
- On Normal, initial mills/factories need construction. Explain unbuilt capacity and implement construction; a table of zero-limit production orders cannot establish a working economy.
- Developer recruitment is not ordinary University recruitment. Manual pp23/28 exclude it, and public upstream University rows omit it. Filter player actions by original availability, not every enum variant; re-prove recruitment with a legal unlocked specialist.
- The capital already functions as a connected depot and port. Verify placement/city binding, but test transport expansion through additional useful resource access elsewhere.
- Live Offer Sheets contain trade choices; the Deal Book records results. Do not walk through or silently decide offers to make a campaign test finish.

Also audit the screenshot's calendar mapping before assuming a late scenario; the upstream raw diplomacy year term is not the displayed calendar. Treat the fort/rail/depot label issue and advanced-hull timing as open evidence questions until traced. Verify proper news catalog initialization instead of accepting deterministic empty data as complete content.

## P1 acceptance

The browser must let the player identify and locate their nation before a consequential action; navigate a legible local map; inspect actual visible terrain/resources; compare two legal candidates; see an invalid reason; cancel safely; confirm deliberately; and find the capital afterward.

Reuse core geometry, legal action evaluation and report calculations. Do not invent a front-end food formula or expose unprospected minerals. Validate the preview's own local quantities against patched placement; separately account for later delivery and consumption.

Provide browser recovery for an isolated prepared start and safe-boundary save/load. Resetting pre-capital selection is deterministic session setup, not a new unsupported checkpoint boundary. No SSH, token discovery, environment edits, raw API calls or phase-ID interpretation belongs in the human test.

Rehearse that exact workflow yourself in the browser. Use diagnostics to check results, not to supply missing player actions. Record the candidate build, fixture, relevant assertions and screenshots. Invite H1 only after all its prerequisites pass.

## Work ownership and continuation

Use the dependency backlog; resolve routine choices autonomously. A human review is a judgement window, not an approval queue for reversible engineering work. Continue independent work while preserving the reviewed release and player state. Fix a failed player loop before expanding the advertised scope.

Keep one integration owner if work is parallelized. Record evidence classes: manual/errata, source inspection, measured reconstruction, measured original executable, user observation, or proposal. Agreement between Rust and reconstructed C++ must not be reported as direct executable verification.

Use separate test sessions and preserve the user's current game. Keep commits, patches and fixture recipes reproducible. Do not silently deploy/reset a live game as part of a test. Follow existing project/deployment authorization; this handoff does not authorize unrelated infrastructure or outbound messages.

## Deliver the next report as an outcome

State which player goal is now possible, the exact build and fixture, browser evidence, observed consequences, source fidelity and remaining blockers. Include one short human invitation only if ready. Do not close a milestone with endpoint counts, accepted orders or a long list of caveats that prevent its advertised goal.

The following phase is already determined: connected early economy, industrial construction, food/workforce visibility, legal civilian development, transport and complete basic trade with early trading diplomacy. Follow ROADMAP.md rather than asking the user to choose between isolated surfaces.

## Files and verification

- ROADMAP.md / Imperialism-Development-Roadmap.pdf: readable plan.
- BACKLOG.md / IMPLEMENTATION_BACKLOG.json: 56 proposed tasks with dependencies and acceptance evidence.
- PLAYER_REQUIREMENTS.md / PLAYER_REQUIREMENTS.json: player decision coverage and task mapping.
- HUMAN_TEST_CARDS.md: five appropriately scoped human reviews.
- TESTING_AND_OPERATING_MODEL.md: fixtures, gates and execution discipline.
- ADAPTER_AND_UI_DESIGN.md: implementation boundaries and illustrative contracts.
- EVIDENCE_AND_OPEN_QUESTIONS.md: confidence and unresolved discrepancies.
- references/: supplied manual, extraction, research and source register.
- templates/: session handoff, milestone receipt and defect record.
- tools/verify_bundle.py: optional local integrity check against SHA256SUMS.json.

The verifier uses Python's standard library and performs no network calls. Run it from any directory with the path to the unpacked bundle. Exact instructions are in TESTING_AND_OPERATING_MODEL.md.
