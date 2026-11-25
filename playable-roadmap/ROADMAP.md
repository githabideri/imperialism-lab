# Imperialism: a roadmap to a playable browser campaign

## Decision and purpose

**The current browser build fails its first player decision. Development should continue before asking the user to playtest again.** The next deliverable is an informed opening: a player can identify their nation, read and navigate its territory, compare capital sites, understand local food and resources, confirm a choice, and find the resulting capital.

This plan changes the unit of progress from an exposed engine operation to a complete player decision. For every decision the player must be able to obtain the relevant information, understand the available choices and constraints, issue an intentional order, observe the result, and recover where the game permits it. An endpoint, a successful response, and a changed state are necessary evidence for some tasks; they do not establish a usable or faithful player workflow.

The user supplies strategic judgement and memories of the original game. The development agent owns requirements discovery, implementation, reproducible fixtures, automated checks, browser rehearsal, defect diagnosis, and release preparation. The user should not need to discover that the first screen has no resource information or explain why a production limit is zero.

Research date: 25 November 2026. Scope: Imperialism I (1997), single-player browser campaign, with a matching player-facing API for subsequent agent experiments. This is a proposed development plan and research handoff. No private lab changes, deployment, or new runtime tests were performed for this document.

## 1. What failed, and what the evidence actually says

The supplied screenshot and the user's experience establish an information failure. The world is rendered as very small colored tiles without a useful ownership legend, a readable local terrain/resource view, or a site report. Internal stop names and raw order rows dominate the controls. After placement, the user cannot identify the capital or assess its food situation. We cannot determine from the screenshot whether that capital will actually starve; the interface provides insufficient evidence either way.

This is more than a map-size issue. Increasing the same image would still leave the missing nation labels, food mix, tile inspection, collection footprint, capital marker, and confirmation step unresolved.

### Findings that change implementation priorities

| Finding | Evidence and qualification | Required response |
| --- | --- | --- |
| Capital placement originally includes an informed choice. | Supplied manual p18; upstream core report and frontend confirm/cancel workflow [U03-U05]. | Use the existing validator and capital-site report. Add readable context before committing. |
| Food quantity and healthy workforce support are different. | Manual pp53-54 distinguishes food preferences, canned-food substitution, sickness and starvation. | Show food by type, support, stocks and forecast inputs. Do not label a total as a guarantee of survival. |
| Normal difficulty requires industrial construction. | Manual pp57-59; default capacity-zero rows may reflect buildings that do not exist. Exact private state is uninspected. | Expose build/expand industry and explain unbuilt facilities before presenting unusable production controls. |
| The reported Developer recruit is not a valid proof of ordinary player recruitment. | Manual pp23,28 excludes the Developer from the University; upstream University lists seven other types and capability gates [U06]. | Reject Developer recruitment through the player interface; re-prove recruitment with a legal, unlocked specialist. Audit enum-derived action lists. |
| Training has observable typed state upstream. | Population and training presentation sources [U10-U11]. | Show workforce bands, available labor and the actual change after training. |
| The screenshot's 1914 label needs a field-mapping audit. | Upstream raw diplomacy term is explicitly not the calendar; frontend derives season/year from economic turn [U08-U09]. | Trace the private response and renderer. Correct presentation if confirmed; do not alter simulation dates to fix a label. |
| A capital is already a connected depot and port. | Manual p45. | Retain province/city-binding correctness work, but remove “build a depot at the capital” as a generic player acceptance goal. Test expansion elsewhere. |
| Offers and the Deal Book serve different purposes. | Manual pp67-69: live offers are decisions; the Deal Book is a later record. | Implement trade-offer acceptance, rejection and quantity separately from viewing completed/missed deals. |
| Source agreement is not direct original-executable proof. | Upstream evidence classes [U02]; no retail execution observed in this research. | Keep manual, errata, reconstruction, measured lab behavior and direct retail evidence distinct. |

The earlier report of a Developer appearing demonstrates a functioning internal path, but also exposes why outcome-only testing needs a legality check. Both conditions matter: the order must be a legitimate player choice and it must produce the correct observable result.

### Current status must be reconciled locally

The latest local report identifies lab commit 73d4eb3 and estate commit b2b5837c, patches 0001-0004, checkpoint v2, and several construction/economy tests. Those are reported results, not independently verified here. The public upstream inspected for this plan is pinned at a46830297f984167c4e0bfb9633030b284476e19. The development agent must record its actual upstream pin, patch hashes, application build and asset set before using any reuse recommendation.

Do not throw away verified core work. Preserve the reported naming correction, scenario loading, capital-binding patch and exact checkpoint metadata as regression foundations. Reclassify player milestones where browser information, legal action filtering, or observable outcomes are missing.

## 2. Product target and scope

A recognizably playable version lets a person conduct a campaign using the browser alone: choose a game and nation; understand the map; develop and transport resources; run industry and a healthy workforce; trade; manage diplomatic relations and technology; recruit and command armies and fleets; resolve battles; understand the Council and end state; save and return to the game.

Original strategic rules and consequential information are the target. The browser can use modern navigation, scalable rendering and clearer labels. Exact 1997 pixels, music, animations and multiplayer are separate work. Correct six-neighbor map topology is required; literal regular hexagon artwork is not. The inspected native frontend uses staggered square sprites [U12-U13].

There are two honest release labels:

- **Browser campaign, strategic combat:** the strategic systems work, and the player can explicitly choose a verified strategic battle-resolution mode. Missing manual tactical controls remain visible in the scope.
- **Browser campaign with tactical control:** manual battle decisions are also implemented and verified. Only this later milestone closes the tactical part of the single-player plan.

Neither label implies byte-identical retail behavior everywhere. Fidelity confidence remains attached to specific claims.

### The player decision contract

Every feature ticket must answer these seven questions before it is considered complete:

1. **Orientation:** where am I, whose state am I viewing, and what situation needs attention?
2. **Information:** what facts may this player know, and where can they inspect them?
3. **Options:** which actions are legal now, and why are others unavailable?
4. **Consequences:** what will be spent, committed, changed or risked, and when?
5. **Control:** can the player select, compare, confirm, cancel or revise as the original rules allow?
6. **Feedback:** what changed, where did it change, and what remains queued?
7. **Continuity:** can the player return to the map, find their decision again, and save/recover at a supported boundary?

For example, “build port” requires site inspection, eligible engineer selection, legality and cost, intentional order, visible remaining work, visible completion, and a measurable connection/resource consequence. A PORT flag by itself closes only one part.

## 3. Architecture and information strategy

### Retain one authoritative game model

Keep the Rust core responsible for game rules and transitions. Add a player-view adapter that returns understandable, authorized observations and legal actions. The browser and the agent API should consume the same player view and invoke the same commands. Do not put an independent food model, movement rule set, recruitment catalog, or construction-price table in JavaScript.

An internal primitive may assume checks performed by the original UI. Therefore “core method exists” is not enough to expose it. Player legality includes the correct phase, player authority, ownership, capability/unlock, visible UI action set, and resource/workforce limits. Put these checks in a shared adapter layer so the browser and API cannot diverge.

Use pure query methods where available. Capital validation/reporting and the population food forecast are immediate reuse candidates [U03, U10]. Some native UI entry code updates caches or yields [U17]; do not move those mutations into HTTP GET handlers. Refresh at explicit domain boundaries or calculate a derived projection without changing the live simulation. Hovering, polling, opening panels and canceling previews must not consume RNG or affect replay outcomes.

### A practical browser structure

Use a large local map with zoom, pan, a world overview, persistent selected-tile detail and clear nation/province labels. Keep a compact status bar for nation, season/year, treasury, relevant food/workforce status and the current player task. Provide separate views for Transport, Industry, Trade, Diplomacy, Forces, Technology and History, with links from warnings to the relevant view.

The right-hand panel should describe the selected place, unit or decision. It should not permanently display 47 unrelated rows beside a miniature world. Keep engine phases, raw enum names, state hashes and trace details in a diagnostics view.

An initial acceptance viewport of 1366x768 and a second check at 1920x1080 are proposed engineering targets, not game rules. At both, the agent must show readable terrain/resource details and usable controls without browser zoom tricks. Test another browser zoom setting and ensure the page can still navigate. Select working tile/icon sizes through rendered inspection; do not make a specific pixel size a substitute for comprehension.

### Preserve the resource chain

The interface must distinguish:

- a resource present on the map;
- a resource discovered by this nation;
- a site developed to a particular level;
- a site collected by a connected capital, depot, port or provincial mechanism;
- available transport capacity and the player's allocation;
- resources expected to arrive, versus actual arrival;
- warehouse stocks, reserved inputs, production, consumption and sales.

Those are separate facts. A tooltip “grain: 2” needs a unit and meaning. A food panel needs its horizon and assumptions. A future delivery dependent on a trade decision must not appear as a guaranteed current stock. The manual also distinguishes production inputs available this turn from goods delivered for a later turn; expose the actual phase timing instead of treating every incoming resource as immediately spendable.

Show the source tiles and collection footprint behind a capital estimate. Show current production and connection separately from potential production after development. Keep unprospected minerals hidden where the original player would not know them [U14]. API users must not gain hidden information that the browser omits.

### Make turn flow a player workflow

End Turn must complete the player's order phase through the appropriate core operation and then process noninteractive internal transitions. Stop at real choices with their necessary context: trade offers, diplomacy, investment decisions where applicable, and battle choices. Display reports as readable reports. Let the player inspect stocks or world relations without dismissing the pending choice.

Do not expose “advance”, “ReturnToMap (18)” or “continuation active” as the explanation of what the player should do. Do not silently reject all offers to make a test proceed. A dismissed newspaper is not evidence that its content existed.

Commands should identify the current game/state revision. Prevent a double click or retried request from buying twice; reject stale decisions without partial mutation. Record queued, completed, canceled and rejected outcomes separately. The exact wire format is an implementation decision; the behavioral guarantees are acceptance criteria.

## 4. Delivery sequence

The phases below define dependency order. The agent may parallelize independent renderer, adapter and test work, but must integrate one complete workflow before claiming the next gate. Human reviews are short judgement sessions, not mandatory approvals of each engineering task.

| Phase | Deliverable | Agent-owned exit evidence | Human review |
| --- | --- | --- | --- |
| P0 | Reconciled baseline, evidence register, legal player contract and stable test environment | Actual revisions/assets recorded; current reports reconciled; test fixture can be restored; known misleading claims corrected | None |
| P1 | Readable world and informed capital placement | Browser-only comparison, cancel, placement and re-location; pure previews; correct topology and visibility | H1: can I make a deliberate opening choice? |
| P2 | Connected early economy, development, transport and complete basic trade | Sustainable normal-game sequence, built industry, delivered resources, training, legal recruitment, real trade outcomes | H2: can I carry out an economic plan and understand its cost? |
| P3 | Diplomacy, technology and overseas development | Inspected/answered offers, relations and policy outcomes, unlocks and longer economic progression | H3: can I pursue and judge an international strategy? |
| P4 | Land/naval strategy with an explicitly chosen battle-resolution mode | Legal army/ship production and commands, combat/blockade/supply effects, usable reports | H4: can I prepare, conduct and understand a conflict? |
| P5 | Tactical controls, full campaign, reliable return to play | Manual combat workflow; sustained random and scenario campaigns; victory/loss and restore coverage | H5: does an uninterrupted campaign hold together? |
| P6 | Fair and reproducible agent experimentation | Same player information/actions; documented observations and replayable experiments | Optional later comparison; no prerequisite for human play |

### P0 - establish the development baseline

Record the actual application revision, upstream pin, patch manifest, compiler/build profile, asset version/hashes, game mode, scenario/map key or seed, nation, difficulty, turn, state revision and checkpoint format. “rev 1” in a live UI must not be confused with a Git revision.

Preserve the user's current game. Use a separate development/test instance and explicit test fixtures; avoid incidental production restarts and fresh-game resets. Provide a stable release URL and a candidate URL or equivalent isolated session. A browser refresh must not create another game. A service restart must have documented behavior and must not silently substitute a fresh campaign for a saved one.

Inventory the actual existing lab files and APIs. The historical attachment names are context, not proof of their current content. If an old attachment is unavailable, use the checked-out repository and record that choice. Update status as implemented in core, exposed by adapter, usable in browser, agent-verified, human-reviewed, and evidence confidence. A single “done” flag hides too much.

Audit the reported Developer recruitment, year display, construction label/effect mapping, and missing newspaper catalog. The construction mapping deserves a focused source/resource-ID or executable check: matching reconstructed enums does not prove that retail deliberately labels a depot as a fort. Manual p94 tells the player to select Depot. Keep the known good port regression while resolving depot/fort labeling.

Preserve checkpoint v2's full runtime identity state, including the region counter. Clearly mark v1 as legacy/non-exact for this lab; do not offer it as an equivalent deterministic resume. Do not reopen the retail save format merely to make lab checkpoints look identical.

**Exit:** the agent can build the candidate, restore a named fixture, identify all versions, and explain every existing completion claim without referring to hidden session memory.

### P1 - informed opening and usable spatial information

Implement an explicit setup/orientation view with browser selection of supported random/scenario mode, named scenario or map seed, nation and difficulty. Verify that the created session uses the chosen configuration. The selected nation must be obvious before the first click. Show the selected country name, its outline/legend and a view centered on its territory. Show whether this is a random world or named historical scenario and what difficulty changes the starting workflow.

Implement the detailed terrain map and minimap with matching projection and hit-testing. Include coast/river distinctions, ownership/province borders, visible resources, cities/capital, infrastructure and selectable units as available. A political overlay may tint or outline territory but must allow terrain/resource inspection. Use symbols/text as well as color.

Separate inspection from action. Clicking a candidate selects it and opens a report; placement occurs only after explicit confirmation. Show validity with the reason for rejection, the collection footprint, visible resource yields, healthy population support and the total-food distinction from the core report. Explain that this is a site estimate under current rules, not a promise covering later migration, blockades or transport allocations.

Allow at least two candidates to be compared without mutating the game. Canceling returns to inspection. After confirmation, highlight the capital, center on it, show its name/location and provide a persistent “Go to capital” control. Validate the report's documented local quantities against actual patched placement effects. Separately reconcile later delivery, production and consumption; a site report is not a first-turn warehouse balance. Flag discrepancies rather than inventing UI-only corrections.

Add browser-accessible recovery for test sessions and normal safe-boundary saves. At minimum the human can reopen a prepared test start and save/load a supported PlayerOrders checkpoint without editing environment files. Resetting a pre-capital test means deterministic session initialization, not an unsupported checkpoint at capital selection. Retain the PlayerOrders/no-pending-stop checkpoint restriction. This can wrap the existing exact checkpoint path; it does not require unattended recovery or a new generalized save format. Explain why saving is temporarily unavailable if a real decision is pending. Do not answer that decision automatically to permit saving.

**Agent proof:** successful browser rehearsal at both target viewports; two legal candidates and an illegal one; cancel leaves authoritative state/RNG unchanged; confirm creates exactly one capital at the selected tile; find it again; no hidden minerals; projection checks for alternating rows and wrap/bounded maps. Record initial, candidate and placed screenshots as test evidence locally.

**H1:** ask the user to choose a site they would be willing to play from and describe anything they cannot judge. No exact click recipe, CLI step or arithmetic audit. If they must guess where their nation is or ask for raw data, the gate fails immediately.

### P2 - a normal economy that the player can actually operate

Build the economy as one connected workflow, including the trade decisions necessary to support it.

**Industry and workforce.** Present existing and unbuilt facilities, build/expand actions, recipes, costs, current capacity, assigned labor and binding constraints. Distinguish unbuilt, locked, short of inputs, short of cash and short of skilled workers. Show warehouse stock and reservations. Support changing/canceling orders according to core rules. Expose training and migration with current and projected workforce by skill, temporary labor costs, permanent workforce transfers to recruits, food effects and observed next-turn results.

**Food and production.** Use the core forecast with explicit inputs and time horizon. Explain food type shortfalls, canned-food reserves, expected substitution/sickness/starvation and available choices to address them. Reconcile preview and actual results for controlled fixtures. Do not guarantee an entire campaign from a capital-site estimate or preemptively force an “optimal” allocation.

**Civilian development.** Complete legal movement and work actions for the relevant unlocked specialists. Show action mode and preview so a map click does not accidentally prospect, buy land or begin construction. Support appropriate cancel/idle/reselect behavior. Resolve construction names by intended effect and evidence. Show remaining work and locate completed infrastructure. Extend a resource connection in a normal game and prove an actual economic benefit, not just a structure flag.

**Transport.** Expose capacity, availability, allocation, connected/disconnected status and source explanations. Distinguish domestic transport from the merchant marine. A rail line, depot or port must be visually connected to what it serves. The capital's existing depot/port roles must be respected. Handle insufficient capacity as a decision the player can inspect.

**Trade.** Include the early trading-diplomacy subset: inspect minor-nation exports and relationships/trading position, establish an eligible trade consulate and set an eligible subsidy. Deeper diplomatic commitments remain in P3. Implement bids/offers, saleable stocks, prices and cargo capacity; then actual offer sheets with seller, commodity, price, quantity, remaining cash/cargo and relevant warehouse/industry context. Support accept, decline and smaller quantity where allowed, as well as stopping further offers for a commodity. Show completed and missed trades in the Deal Book. Use real market outcomes in the fixture; deterministic scripts may choose policies, but must not manufacture counterparties or secretly inject inventory.

**Technology and news needed for this phase.** Load correct game data and display meaningful newspaper/events, not only a close button. When an unlock/investment is encountered, show its effect and lawful choice. The full technology history can wait for P3; decisions encountered in P2 cannot be silently dropped.

**Agent proof:** a named Normal opening executed through legal player commands, with an agent browser rehearsal covering the same workflow. Build required industry, produce useful goods, train a worker, recruit an allowed specialist, complete a resource-collection improvement, accept and reject suitable trade offers, and observe money/stock/labor/transport changes. Maintain the planned food balance for a documented span, provisionally 10-20 full economic turns. Choose the horizon after inspecting the fixture; disclose it. No admin cash, instant completion or synthetic resource injection in the campaign acceptance run.

Negative and boundary fixtures should cover a disconnected source, hidden mineral, exhausted capacity, insufficient skilled labor, locked capability, illegal Developer recruit, canceled order and stale/double command. Synthetic states are appropriate for isolated edge tests, clearly labeled; they do not prove campaign reachability.

**H2:** give the user an opening or early safe checkpoint with several plausible choices. Ask them to develop the economy, keep the workforce viable and pursue one resource/trade improvement. Judge whether they can explain decisions and consequences from the interface. They need not win or reproduce the agent's opening.

### P3 - international strategy and progression

Finish diplomacy as a decision system: world relations, major/minor identities, treaties, offers, trade access, consulates/embassies where available, subsidies/aid, war/peace and empire/colony progress. Show terms, immediate cost, continuing commitments and relevant relations before confirmation. Allow world inspection while an incoming offer remains pending. Preserve target-version limitations from the applicable release errata.

Finish technology investment, cancellation before commitment where legal, cost/effect descriptions, current research status and unlock consequences. A newly available hull or specialist must become available at a defined state transition. Investigate the reported advanced-hull timing variation with identical complete initial state and input order; do not call it cosmetic merely because the first observation is in a display.

Include provincial town development, long transport chains and overseas economic activity. The Developer belongs in this stage through its actual reward/access mechanics, with uniqueness and ownership restrictions verified. Source statements about exact development timing must be tested before becoming forecasts.

**Agent proof:** at least one diplomatic progression and one deliberately declined/changed commitment, a technology purchase and resulting capability change, and a longer economic progression with visible cause and outcome. Check both a random game and an appropriate historical scenario. Expose military threats even before all army controls are complete; a diplomacy test must not hide a war because it is inconvenient. H3 uses a complete diplomatic/economic objective. If an unsuppressed event requires an unavailable military response, postpone that human invitation and complete the necessary P4 work first.

**H3:** ask the user to choose an international objective and assess whether relations, trade and investment decisions support it. Do not prescribe a preferred country, alliance or conquest strategy.

### P4 - strategic land and naval play

Make military recruitment reachable through a valid economy. Show the actual shortages and resolve them through ordinary play; “all limits are zero” is a diagnosis request for the agent, not a reason to mark recruitment complete.

Add land-force rosters, province selection, organization, movement/attacks, garrison and fort context, legal upgrades, readiness/supply/attrition where represented, and loss/occupation reporting. Include terrain and route information at the scale relevant to armies; civilian tile movement and army province movement are different player contracts.

Add shipbuilding for unlocked hulls, fleets/admirals, sea-zone selection, movement and missions, repair and relevant escort/blockade/interception controls. Merchant ships primarily change cargo capacity; do not expect each trader to appear as a warship marker on the map. Show the economic consequences of disrupted shipping and port connections.

Present battle choices and outcomes. For the initial strategic milestone, strategic resolution is acceptable only as an explicit player choice supported by the original game and disclosed in the release scope. Strategic resolution and tactical combat delegated to the Defence Minister are distinct modes (manual p38); name and test the specific implemented mode. A hidden auto-resolve or an unexplained skipped tactical stop does not pass.

**Agent proof:** recruit an actual regiment and warship through legal preconditions, issue meaningful orders, complete a conflict sequence, observe losses/control/supply or commerce effects, and return to playable orders. Use a compact authentic scenario/checkpoint for combat coverage and retain at least one normal-game reachability proof. Test unavailable/illegal moves and refused actions without mutation.

**H4:** ask the user to prepare and conduct a small conflict, then assess whether the interface supplied enough information to understand the outcome. Keep the declared combat scope visible.

### P5 - tactical completeness, campaign outcomes and reliability

Implement the documented tactical decision set: deployment, active-unit initiative, movement/firing restrictions, range and targeting, End Move and opportunity fire, health versus morale, General rally, combat-engineer tunneling/breaching, retreat, delegated control and results (manual pp83-87). Show surrender outcomes; do not invent a player surrender command without source evidence. Preserve tactical phase semantics; do not substitute a generic movement button for combat-specific actions. Naval resolution must follow the target's actual decision model rather than an invented tactical minigame.

Complete Council/voting information, goals, victory, defeat and time-limit outcomes. The player should understand why the campaign ended and be able to review its final state. Validate later technologies, advanced fleets, obsolete capabilities, ownership changes, colonies and longer economic chains.

Run a sustained campaign matrix with representative random seeds/nations and at least one real historical scenario. Include continued play from a midgame checkpoint, post-restore creation of new identities, explicit save/load compatibility errors and failure recovery. Use targeted accelerated or synthetic terminal fixtures to cover rare end states, clearly separate from a campaign played through legitimate orders.

Improve presentation once all necessary information is available: visual hierarchy, icon consistency, original assets where available, responsive layout, keyboard access, readable reports and optional audio. Critical readability is already required in P1; cosmetic polish is not a substitute for missing decisions.

**H5:** offer a stable candidate for an ordinary uninterrupted play session, with no engineer on standby translating machine phases. The user judges whether it feels like a coherent campaign. Their strategic preferences become design feedback, not an instruction to change rules without evidence.

### P6 - agent experimentation after player contracts are stable

Expose the same observable state and legal actions to scripted/AI players. Keep omniscient diagnostics explicitly separate. Document action schemas, costs, timing, errors and stop handling; record complete initial state, build/assets and command sequence for replay. Read-only observation frequency must not change outcomes.

Use baseline policies and meaningful objectives before adding learning complexity. Compare economic, diplomatic and military approaches on fixed fixtures and varied seeds. Score goals, losses and resource use without leaking hidden information. This work should benefit from the playable browser as a debugging and review surface; it must not delay the basic human game.

## 5. Human testing and agent testing have different jobs

The agent owns correctness and executable workflow evidence. That includes source checks, API tests, regression runs, an actual browser rehearsal of the candidate, screenshot review, and a ready fixture. The browser rehearsal must use visible controls; console calls or command-line workarounds do not demonstrate browser completeness. Internal observations are useful assertions, but cannot replace the player's missing information.

The human owns judgements the tests cannot settle well: whether the map is legible, decisions are discoverable, costs and consequences make sense, feedback is sufficient, and the game feels recognizable. The human may choose an unexpected valid strategy. The interface should support it rather than funnel the tester through a scripted success.

Before each invitation the agent provides a short readiness receipt: build and fixture; supported goal; browser-only completion evidence; relevant automated results; known limits that do not block that goal; and a browser recovery path. If there is a missing premise, the agent continues development. It must not invite the human and list the missing premise as a caveat.

Human sessions are optional feedback windows, not permission gates on all subsequent reversible work. The agent can continue independent tasks while preserving the tested build and game. If a human gate fails, fix that workflow before expanding scope or asking for another review.

See HUMAN_TEST_CARDS.md and TESTING_AND_OPERATING_MODEL.md for concrete tasks, abort criteria and release receipts.

## 6. How the agent progresses without user micromanagement

Use the backlog as an ordered queue. Select the highest-priority unblocked task whose evidence can be demonstrated. Read its relevant manual pages, errata and source paths. Implement the smallest complete player workflow. Run the targeted checks, then rehearse the integrated path in the browser. Fix failures, capture evidence, update the requirement/status record, and proceed.

Split code work among focused owners where useful: simulation/adapter, map/interface, and tests/review. One integrator owns state semantics and the milestone evidence. Parallel implementation must not create rival interpretations of food, geometry or legality.

Ask the user only when a material product preference or unresolved fidelity choice cannot be settled from evidence, or an action exceeds existing authorization. Ordinary layout decisions, source lookup, legality checks, reversible code fixes and preparation of test instances are development responsibilities. Do not repeatedly ask whether to do trade or recruitment when their dependency is already in the plan.

When blocked, record a concrete discrepancy: expected behavior and evidence, actual behavior, reproduction, impact on the current player goal, and the smallest next experiment. If the answer can be found by tracing a field or inspecting a screenshot, do that before escalating. Never convert “unmeasured” into “cosmetic” to close a ticket.

Report progress by player outcomes: “The candidate can compare two capital sites and cancel safely; the placement footprint still disagrees on river fish, so H1 remains blocked.” Avoid reporting only commits, endpoint counts, test counts or accepted orders. Those can accompany evidence, but are not the outcome.

Use a living decision log, not a succession of conversational handoffs. At every session boundary update the exact current task, fixture, remaining failure, and next command/test. The next agent should be able to continue from the repository and this package without reconstructing private chat history.

## 7. Evidence, resources and limitations

The research combines the complete supplied 120-page manual, selected public reconstruction sources at a fixed commit, an official-origin release readme mirrored by the community, archived strategy guides, player discussions and resource catalogs. Videos and the official strategy book are labeled reference leads where their contents were not inspected. This is a curated requirements corpus, not a claim to have exhausted every online source.

Use manual printed page numbers throughout; in the supplied PDF, printed page n is PDF page n+4 for the numbered body. The manual has mistakes and release-era changes. The release README mirror is useful errata evidence, but compare it with the actual installed target version before treating every rule as authoritative. Community strategies reveal choices and usability problems; they do not decide the rules. Imperialism II resources must not be imported as Imperialism I behavior.

The pack includes the supplied manual unchanged, its searchable extraction, original research notes, source links, a machine-readable source register, backlog, requirements matrix, agent instructions and test templates. It does not include third-party guide copies, retail executables, extracted game art or verified runtime fixtures. Fixture recipes are specified; the local agent must create and prove them against the actual build.

For retail assets, inventory the existing owned installation and its loader expectations: picture archives, localized names/help strings, newspaper tables and text, scenarios, and optional audio. Missing text/catalog data is a gameplay omission even if deterministic. Use semantic placeholders where necessary to keep development moving; they must still distinguish terrain, resources and actions. Asset packaging for a public release requires a separate decision about the applicable terms.

## 8. Immediate instruction

**Start P0 and P1. Do not ask the user for another playtest on the current interface.**

First reconcile the local baseline and fix misleading player contract/display issues. Then implement the existing capital validator/report behind a readable local map, select/confirm/cancel workflow and visible capital result. Validate the patched preview against actual placement. Rehearse the opening in the browser, record the evidence and only then offer H1.

The work after H1 is already defined: connected economy, industry construction, workforce/food visibility, civilian development, transport and real trade decisions. Proceed through those dependencies without making the user act as the requirements analyst for each missing screen.

## Reading map

- START_HERE.md: short local-agent directive and file map.
- PLAYER_REQUIREMENTS.md: complete system/decision coverage and evidence anchors.
- IMPLEMENTATION_BACKLOG.json: ordered tasks, dependencies, acceptance and tests.
- HUMAN_TEST_CARDS.md: appropriate human review goals and hard prerequisites.
- TESTING_AND_OPERATING_MODEL.md: agent evidence gates and autonomous execution.
- ADAPTER_AND_UI_DESIGN.md: implementation boundaries and reusable source paths.
- EVIDENCE_AND_OPEN_QUESTIONS.md: claims, conflicts and targeted next checks.
- references/MANUAL_REQUIREMENTS.md: manual page index and detailed requirements.
- references/COMMUNITY_RESEARCH.md and UPSTREAM_RESEARCH.md: annotated findings.
- references/SOURCE_REGISTER.json: provenance and access status.
- templates/: milestone receipt, defect report and session handoff.
