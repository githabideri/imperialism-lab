# Testing and autonomous operating model

Status: proposed requirements, 25 November 2026. No tests in this document were executed against the private lab during this research.

## 1. Three distinct layers of evidence

**Domain/API checks** establish legal inputs, state transitions, costs, identity consistency, error behavior, information boundaries and deterministic continuation. A test that only checks HTTP success or queued order quantity is incomplete when the player goal concerns an eventual result.

**Agent browser rehearsal** establishes that a person can perform the supported workflow with the visible controls and information. APIs may serve as an oracle after an action; they may not perform a missing browser action. The agent must inspect rendered output, not only DOM element presence. A screenshot with unreadable tiles or unnamed colored regions fails even if the canvas exists.

**Human review** evaluates understanding, strategic choice, recognizability and control. It is not a substitute for either previous layer. The tester need not validate hashes, discover credentials, enter shell commands or provide a formally complete bug report.

Evidence of one layer does not replace another. A browser can beautifully present an illegal Developer recruit. An API can correctly place a capital without giving the human any basis to choose its location.

## 2. Definition of complete for a player workflow

A workflow can be marked ready when its required information, legitimate alternatives, costs/constraints, controls, timing, outcome and recovery have all been checked. A completed structure must be locatable. A completed training order must change visible workforce information. A rejected order must explain why. A market offer requires an explicit player policy or decision.

Record status independently for core behavior, player adapter, browser controls, automated evidence, browser rehearsal, and human judgement. Use values such as absent, partial, verified and blocked with a reason. Do not use a synthetic percentage to average away a missing critical control.

The agent's receipt should identify a concrete result: “A legal Miner was recruited in a Normal game after resolving the expert-worker/material constraints; the roster, map and workforce views agree.” This is stronger than “recruit endpoint passed.”

## 3. Fixture strategy

Create fixture recipes in the repository, using the actual tested inputs. Do not assume a previously reported seed continues to prove the same thing after source/asset changes.

| Fixture | Purpose | Construction and boundary |
| --- | --- | --- |
| F-OPEN-A | Normal random capital comparison | Deterministic session setup before placement; preserve seed/map key, nation, difficulty and complete content/build identity |
| F-OPEN-B | Different geography and a supported scenario | Second legal opening with coast/river/border differences; not assumed identical to random maps |
| F-CIV | Prospecting/construction/cancel behavior | Use the manual civilian tutorial as a narrow regression; document its actual scenario ID locally |
| F-ECON | Reachable early economy | Normal game advanced by legal actions; saved at supported PlayerOrders boundary; no free cash/resources |
| F-TRADE | Live offer context and decisions | Reproducible sequence that generates genuine offers; acceptance/decline branches cloned from a supported setup/replay path |
| F-DIP | Relations, commitments and investment | Reproducible campaign/checkpoint with real alternatives; if military response is needed, that control must exist before human invitation |
| F-WAR | Compact land/naval conflict | Authentic scenario or legally reached checkpoint; exact battle mode declared |
| F-LATE | Later capabilities and Council/outcomes | Legitimate mid/late game where feasible; separate synthetic terminal cases labeled as edge coverage |
| F-SAVE | Exact checkpoint continuation | Same full runtime state and command sequence, including later-created regions, external content identity and pending-state restrictions |

The manual's seven tutorials provide focused intended tasks, not long campaign fixtures. The mirrored release README reinforces their limited purpose. Map scenario IDs from actual shipped files; do not invent IDs from chapter order.

Synthetic states can test isolated rare cases such as zero food, insufficient cargo, invalid ownership, stale revisions or terminal outcomes. Label them synthetic and keep them out of claims that an ordinary player can reach a successful opening. A normal acceptance fixture must reach its prerequisites through lawful gameplay.

Each fixture recipe contains: version/pin/patch hashes, asset hash set, scenario or seed/map key, nation, difficulty, starting phase and turn, full runtime state or lawful creation sequence, command/event history, expected observations, and the supported checkpoint format. Include any initialization catalog that is not serialized in the core save.

## 4. Targeted checks by risk

### Spatial correctness

Check displayed tile versus picked tile at alternating rows, seams, borders and zoom/device scaling. Verify six-neighbor collection/rail geometry from the core. Check wrap behavior for random maps and bounded scenario behavior according to actual data. Capital preview, resource inspector, action preview and resulting placement must refer to the same tile identity.

### Pure observation and hidden information

Compare authoritative state and RNG before and after repeated player observations, hover, panel changes, cancel and different polling schedules. Do not rely solely on serialized equality if the runtime contains skipped mutable fields. Apply player visibility to both API and UI, including undiscovered minerals and market/diplomatic information not public to the player.

### Legality and constraints

Test real player availability in addition to arithmetic affordability. Include Developer, technology-locked civilian/hull types, incorrect phase, wrong nation/owner and unsupported action mode. A rejected command must leave the game unchanged. “Accepted” must not conceal a no-op.

### Economic consequences

Reconcile opening stock, reservations, actual production, consumption, delivery, sale/purchase, losses and closing stock at the appropriate phase boundaries. Distinguish a local-site estimate from received resources. Verify workforce bands and labor after training/migration/recruitment. Verify that construction changes usable supply or capacity as appropriate.

### Turn decisions

One player End Turn must complete orders correctly and stop at genuine choices. Cover real offer acceptance/refusal, partial quantity, inspection while pending and report acknowledgement. No silent default answer should exist merely to simplify testing. Test the first point at which a new decision type is encountered; a supported campaign cannot hang behind an unrendered stop.

### Commands, persistence and replay

Prevent double application on double click/retry; handle stale revision without partial mutation. Keep checkpoint boundary restrictions explicit. Verify take/no mutation, exact restore and continued simulation including future-created identity values. Build/asset/schema mismatches should fail clearly. Label legacy checkpoints honestly. Compare repeated input sequences at equivalent phase boundaries when investigating capability timing.

### Presentation

Review actual screens at the intended desktop dimensions and another zoom level. Verify legibility, map detail, explanatory labels, selected markers, keyboard access, non-color identification and reversible inspection. Every scope-critical action must be available through the browser. A screenshot is evidence to inspect, not proof by its existence.

Run the focused checks for the change and its dependencies. Broaden testing when a concrete remaining risk or milestone requires it. Do not add an ever-growing ritual of unrelated tests or mirror implementation details without behavioral value.

## 5. Readiness receipt before a human invitation

Use templates/MILESTONE_RECEIPT.md. Include the player goal, exact candidate, fixture/recovery entry, completed browser rehearsal, relevant automated assertions, screenshots/short recording if useful, and material known limits.

A known limit may concern a later phase. It cannot remove a prerequisite of the offered goal. For example, “construction is CLI-only” blocks an economic construction playtest; “manual tactics not yet implemented” can be acceptable for a clearly scoped capital comparison.

If the receipt is incomplete, continue development. The human should receive a ready-to-open state and an intention to pursue. They should not be asked to authenticate through secret-discovery instructions, identify the correct phase command, or recover the server.

If a review fails, capture the failure state and identify which decision-contract element was missing. Reproduce it, fix it, and rehearse the entire affected loop before another invitation. The user can supply a short complaint or screenshot; the agent constructs the technical bug record.

## 6. Independent execution and stable releases

Keep a candidate environment separate from the reviewed build. Preserve the user's game and avoid unsolicited resets. If a deployment/restart can change active game state, prepare its recovery path and concrete release evidence under the existing project authorization before acting.

Use one integration owner. Work can be divided into core/player adapter, rendering/interactions and independent verification. Agree on shared observation/action contracts first; do not create separate browser and automation rules.

Continue the highest-priority unblocked backlog task without asking the user to choose each implementation step. While waiting for human feedback, work on independent tasks that preserve the reviewed state and do not preempt a genuine unresolved preference.

Escalate a concrete decision when evidence cannot settle it: incompatible fidelity targets, significant scope changes, unavailable assets that block semantics, or an action outside authorization. State the alternatives and consequence. Do not escalate routine debugging or missing requirements that the manual already answers.

At session end, update templates/SESSION_HANDOFF.md in the repository with the exact task, revisions, fixture, failing observation, next experiment and commands/tests already run. Evidence must survive the session.

## 7. Package integrity

The bundle includes the user-supplied manual and original research/plan documents. It contains no retail binary, extracted game art, copied external guide corpus or prebuilt checkpoint. Source links and their access status are registered.

To check an unpacked bundle locally:

    python3 tools/verify_bundle.py .

The verifier checks file hashes listed in SHA256SUMS.json and reports missing or changed files. It does not contact the network, install software, execute game code, or prove the roadmap's game claims. If documents are intentionally edited during implementation, generate a new version or retain the original research snapshot rather than claiming its original manifest still matches.
