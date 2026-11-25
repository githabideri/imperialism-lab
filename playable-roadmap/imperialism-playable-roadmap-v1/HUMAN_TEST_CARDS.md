# Human test cards

Status: proposed acceptance framework, 25 November 2026. These are invitations for future builds, not a request to test the current lab. Durations are suggested limits, not commitments from the user. The agent owns implementation, setup, regression testing, browser rehearsal and evidence capture.

## Purpose and division of responsibility

A human session should answer a question that an experienced player can judge: can I understand the situation, make a deliberate choice, carry it out, and recognize its consequence? It should not determine whether an endpoint accepts a command or whether a service restarts. Those are agent responsibilities.

Each invitation requires a complete player decision loop. The agent must rehearse the advertised task through the browser with the same information and controls available to the player. It may use APIs to assert results afterward; it may not use them to perform missing browser actions and call that a browser rehearsal.

A reproducible setup must exist before the invitation. Pre-capital reset uses deterministic session setup; regular checkpoints remain restricted to PlayerOrders with no pending stop. The agent records the build and patch versions, content version, game mode, nation, difficulty, starting state or checkpoint, action history and expected observable outcomes. Preserve the tester's state. Use isolated test games and branches instead of resetting an active game to demonstrate a fix. Capture relevant event and error logs automatically, and mask credentials in any captures.

The user receives one ready-to-open game and one short task card. No bearer-token discovery, SSH, console commands, service configuration, manual phase walking or inspection of internal state is part of human testing. The agent handles setup and recovery. If access itself remains broken, resolve that before inviting play.

### Rules applying to every card

- The player can stop immediately when necessary information, a control, or an explanation is missing. This is useful feedback, not an incomplete assignment.
- The task states an intention, not a click recipe or an optimal strategy.
- Display current facts separately from forecasts. A forecast must disclose uncertainty and assumptions. Do not reveal undiscovered resources or other information the original player would not know.
- Errors, disabled actions and pending decisions use game terms with reasons. Internal phase names and command identifiers belong in diagnostics.
- A human is not responsible for arithmetic reconciliation, deterministic replay, checking every unit or testing every country. The agent completes those checks where required.
- The agent records observations, reproduces faults and updates the backlog. A sentence such as “I could not tell which food would reach the city” is enough; the user need not prepare a bug report.
- A known gap that prevents the advertised choice blocks the invitation. A separate documented later feature does not block an earlier complete loop.

## H1 — Choose a capital deliberately

**Stage:** P1, after P0 foundations. **Suggested session:** 10–15 minutes.

**Player-facing invitation:** “Explore your country, compare at least two possible capital locations, and choose one for reasons that make sense to you. After placement, check where the capital is and what it can draw on. Tell us where the information or controls left you guessing.”

### Hard agent prerequisites

The initial screen names the nation and locates its territory before any consequential click. Political ownership has labels or a legend; the map supports a useful local scale, movement around the map and returning to the home area. Terrain, visible resources, towns, rivers and coasts remain distinguishable. Hit testing and displayed adjacency agree with the game's topology.

Selecting a candidate is reversible inspection. Placement is a separate deliberate action. The candidate panel explains legality and relevant initial consequences, including the site's resource collection area and capital-placement effects. It separates visible potential from what the capital can actually obtain. The core report's healthy-population support and total-local-food/maximum quantity-based support figures are mandatory, with their meanings explained. Later-turn allocation, trade or migration may remain uncertain; state those limits separately rather than omitting the site report or inventing a surplus. The placed capital has an unmistakable marker, a selected-state explanation and a reliable way to find it again.

The agent has rehearsed two legal candidates, an illegal candidate, cancellation, deliberate placement and returning to the capital. It has verified that inspection and zooming do not mutate the game or consume RNG. It has checked the preview's documented local quantities against patched placement results, separately from later warehouse delivery/consumption and exercised a second geography that exposes different coast, river or border conditions.

### What the human judges

Can I tell where I am? Can I compare locations without guessing what colors or dots mean? Can I explain why I chose this site? Do I remain oriented after placement? Does the distinction between present resources and future access make sense?

### Stop conditions and outcome

Stop at the first need to click randomly, infer ownership from error messages, guess a resource icon, or search blindly for the capital. The agent records that point and fixes the missing decision support. H1 succeeds when the player can make and explain a choice independently. An optimized opening is unnecessary.

## H2 — Make a small economy work

**Stage:** P2 economy, transport and a minimal complete trade session. **Suggested session:** 20–30 minutes.

**Player-facing invitation:** “Starting from a readable position, choose an economic problem or opportunity and work on it for several turns. You might improve food access, connect a useful resource, increase production, train workers or trade for something you need. Follow the consequences and tell us what you cannot understand or control.”

### Hard agent prerequisites

The browser exposes stocks, incoming resources, transport allocations, worker needs, available labor, production commitments and money in compatible terms. Food information distinguishes sources, delivery, reserves and consumption; it explains a warning without claiming starvation is inevitable. A player can inspect why an order is limited, change a competing allocation where legal, and see the effect. Workforce training shows the resulting worker category or productive capacity, not only the saved order quantity.

Civilian selection, movement and the construction needed by the task are available in the browser. A completed depot or port has a visible location, connection status and economic effect. Construction, production and recruitment report completion or a concrete blocking reason. The initial unbuilt mills/factories are constructible with visible recipes and costs. Early trading diplomacy includes minor exports/relations, eligible consulates and subsidies. Trade allows inspection of the commodity, quantity, price, cash and shipping implications, and provides real accept/reject decisions when the game calls for them. Reports summarize transactions instead of standing in for those decisions.

The agent has completed a legitimate economy-to-outcome sequence, including a real constraint resolved through play. It has demonstrated an actual trained worker, a produced recruit where advertised, one constructed transport connection and a resulting delivery or production benefit. It has exercised accepted and rejected trade offers and compared the financial and inventory consequences. The rehearsal runs full turns, handles genuine choices and returns to player control reliably. Setup recovery is proven; the user never needs to restore a service manually.

### What the human judges

Can I find the cause of a shortage and choose a response? Do costs and competing demands make sense? Can I predict roughly what my order is trying to accomplish and then see whether it happened? Can I follow trade and turn reports without reading a machine log?

### Stop conditions and outcome

Stop if useful actions require a CLI, if every order is blocked without an actionable explanation, if a decision is silently accepted or rejected, or if the player cannot locate the outcome. H2 succeeds when the player can pursue a self-chosen economic plan and understand a setback as well as a success. Profit, perfect food balance and a particular sequence of orders are not human pass criteria.

## H3 — Respond to the world and plan development

**Stage:** P3 complete diplomacy, technology and progression. **Suggested session:** 20–30 minutes, using a prepared position if necessary.

**Player-facing invitation:** “Review your neighbors and trading relationships, choose a diplomatic or technological investment, and respond to the opportunities or requests that follow. Explain what you expected and whether the game made the consequences clear.”

### Hard agent prerequisites

The player can inspect country identity, known relationships, agreements, offers and relevant world status while considering a choice. Costs, prerequisites and commitment consequences are visible before submission. Offers remain pending while supporting information is inspected. Technology distinguishes availability, purchase or research status, completion and newly usable capabilities. The interface does not confuse a locked slot with an available zero-cost order.

The agent has rehearsed a diplomatic action through its response and consequence, an incoming choice with both acceptance and refusal branches, and a technology transition through an actual changed capability. Any scenario or checkpoint used to avoid waiting many turns is identified honestly. It must be a reproducible game state; debug-created fixtures are labelled and never presented as proof of normal campaign reachability. Read-only inspection and refresh cannot shift capability timing or advance decisions.

### What the human judges

Can I see why this relationship or investment matters? Do I have enough context to choose without guessing what a treaty does? Are time, money and opportunity costs understandable? Do world events help me revise my plan?

### Stop conditions and outcome

Stop if offers disappear while browsing, if hidden automatic choices commit the country, or if a claimed unlock has no understandable result. H3 succeeds when the player can connect world information to a deliberate policy and interpret its outcome. The user need not validate diplomatic coefficients.

If an unsuppressed event in the H3 fixture requires an unavailable military response, the invitation is blocked. Continue the necessary P4 development instead of asking the user to ignore the event.

## H4 — Use armies and navies strategically

**Stage:** P4 strategic military and naval control. **Suggested session:** 25–40 minutes. The invitation must name its supported resolution mode. Strategic resolution may be the intermediate scope; tactical combat delegated to the Defence Minister is a different mode.

**Player-facing invitation:** “Assess a military situation and decide how to protect an interest or pursue an objective. Organize and move the forces you need, then examine what happened and its effect on your economy and territory.”

### Hard agent prerequisites

Actual military recruitment and warship production are reachable in the advertised economy. Rosters expose location, composition, orders and relevant readiness. Land movement, naval orders and any advertised embarkation or landing operation have usable previews, legal-target explanations and visible completion. Diplomatic permission, war status, transport or fleet requirements and economic consequences are shown where they affect the choice.

The agent has rehearsed a land operation and a naval operation, including invalid orders and a resulting battle, blockade or supply consequence appropriate to the implemented scope. Reports identify losses, survivors, changed territory and follow-on state. No user action should be needed merely to push an undocumented continuation through the engine.

The invitation explicitly states whether strategic resolution or tactical delegation is implemented and offered to the player. The agent verifies that exact mode. Strategic-only resolution is a provisional milestone; it is not evidence that tactical control exists. The agent proves deterministic continuation and recoverability around the supported battle boundary before using a valuable player campaign.

### What the human judges

Can I tell which forces are where, what they can do and why an order is unavailable? Can I understand the strategic effect of a fleet or army action? Does the result provide enough information to plan the next move?

### Stop conditions and outcome

Stop if units become unlocatable, unexplained orders disappear, or combat results cannot be connected to the map. H4 succeeds when strategic military decisions are understandable and executable within the declared scope. Winning the encounter is unnecessary.

## H5 — Play a coherent campaign, including tactics

**Stage:** P5 tactical control and complete campaign. **Suggested session:** 45–60 minutes, optionally split across resumed sessions. The agent performs long-duration regression runs independently.

**Player-facing invitation:** “Play toward a goal of your own, using the economy, diplomacy and military systems together. Include a tactical encounter and a save/resume where practical. Tell us where the game stops feeling coherent or faithful.”

### Hard agent prerequisites

Previous loops are integrated, with no required campaign decision silently bypassed. Tactical deployment, initiative, movement/firing limits, target/range information, End Move/opportunity fire, health/morale, General rally, engineer tunneling/breaching, retreat, delegated control and results are supported for the target game's tactical scope. Campaign objectives, progress, defeat and victory are visible. Save and resume are usable from the player workflow; the agent has verified restored continuation, later-created identities and relevant external content dependencies.

The agent has exercised a sustained normal campaign, representative historical scenarios and prepared late-game checkpoints, including progression transitions and terminal outcomes. Isolated fixtures cover rare branches; reports distinguish those from outcomes reached through an ordinary campaign. Resolve long-running failures and unsupported decisions before inviting play; do not ask the human to wait for rare events.

### What the human judges

Do the systems form a recognizable game? Can I retain a plan across turns and sessions? Are tactical decisions legible and controllable? Do major consequences, progression and outcomes feel faithful to the intended Imperialism experience?

### Stop conditions and outcome

Stop at a broken decision loop or loss of meaningful control. H5 provides campaign-level acceptance feedback; it does not certify every seed or guarantee absence of defects. The agent remains responsible for coverage, compatibility and regressions.

## Work continues without user micromanagement

Human feedback changes priorities and resolves questions of experience or intent. It is not an approval queue for every implementation task. The agent follows the dependency backlog, fixes reproducible failures, prepares the next complete loop and maintains evidence without repeatedly asking what to do next. While a human review is pending, continue independent work that does not overwrite the reviewed build or pre-empt an unresolved user-specific design choice. Escalate only a material ambiguity the evidence and agreed product direction cannot settle.
