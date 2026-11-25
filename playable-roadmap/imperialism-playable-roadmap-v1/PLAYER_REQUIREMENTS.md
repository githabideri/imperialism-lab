# Player decision coverage

This is the coverage register for the roadmap, not a claim that the private lab currently implements these rows. Every requirement maps to implementation tasks. The local agent maintains observed status and evidence in its repository. The source manual is in references/Imperialism-Manual.pdf; printed page n corresponds to PDF page n+4. Read applicable errata before resolving conflicts. PLAYER_REQUIREMENTS.json is the structured equivalent.

## P0

### LAB-LEGALITY - Shared player action restrictions

Required information: Phase, authority, original-facing eligibility and affordability.

Player control: Use same legal actions through browser/API.

Observable outcome: Illegal internal primitives cannot become player cheats.

Tasks: B03, M01, A01. Evidence: U06 U07.

### LAB-ASSETS - Text and asset completeness

Required information: Actual labels, news/help catalog and scenario provenance.

Player control: Read meaningful reports and see distinct symbols.

Observable outcome: Deterministic missing content is not called complete.

Tasks: B06, M07, C05. Evidence: U15.

## P1

### MAN-SETUP - Game setup and difficulty

Required information: Nation, map/scenario, territory, difficulty and starting conditions.

Player control: Choose nation/mode/difficulty; start or return.

Observable outcome: Correct player and readable starting state.

Tasks: M03, M07, M09. Evidence: MANUAL pp3-6.

### MAN-HELP - Help, warnings and reports

Required information: Relevant warning, cause, consequence and report content.

Player control: Open advice/history and inspect related state.

Observable outcome: Player can explain warning without raw logs.

Tasks: B06, M07, E15. Evidence: MANUAL pp7-10.

### MAN-SAVE - Saving and loading

Required information: Name, nation, turn/date, supported boundary and compatibility.

Player control: Save/load at lawful lab boundary; reopen prepared start.

Observable outcome: Exact continuation and no silent fresh-game replacement.

Tasks: M08, C03. Evidence: MANUAL pp17-17.

### MAN-CAPITAL - Capital selection

Required information: Ownership, water/terrain, footprint, per-resource yield, healthy and maximum quantity-based food support.

Player control: Inspect/compare/select; explicit confirm/cancel.

Observable outcome: Capital appears where chosen; location and local effects visible.

Tasks: M05, M06, M09. Evidence: MANUAL pp18-18.

### MAN-TERRAIN - Borders, terrain, towns and capital resources

Required information: Terrain, rivers/coast, visible resources, development, borders and structures.

Player control: Inspect without issuing an order; toggle overlays.

Observable outcome: Underlying tile and appropriate unknowns remain readable.

Tasks: M02, M04. Evidence: MANUAL pp19-20.

### MAN-NAVIGATION - Zoom, minimap and unit cycling

Required information: Local detail, overview extent, selected object and idle units.

Player control: Pan/zoom/minimap/select/cycle/go to capital.

Observable outcome: Display and picking agree with core topology at every scale.

Tasks: M02, M03, M04. Evidence: MANUAL pp20-21.

### MAN-SCENARIOS - Historical scenarios

Required information: Named historical situation, dates, nation and actual supported files.

Player control: Choose/start/play appropriate scenario.

Observable outcome: Boot and continuing gameplay proven separately.

Tasks: B01, M09, D07, C04. Evidence: MANUAL pp91-92.

### LAB-PURITY - Pure and fair observations

Required information: State revision and allowed player knowledge.

Player control: Inspect/poll/zoom/cancel without mutation.

Observable outcome: Same state/RNG/continuation regardless of observation frequency.

Tasks: M01, M04, D08, A01. Evidence: U03 U10 U14 U17.

### LAB-REPLAY - Exact lab checkpoints

Required information: Full runtime identity, content/build/schema and boundary.

Player control: Save/restore through supported workflow.

Observable outcome: Exact future continuation including post-restore identities.

Tasks: B02, M08, C03, A02. Evidence: LOCAL-REPORTS.

### LAB-REVIEW - Human testing readiness

Required information: Complete player goal and tested browser route.

Player control: Human judges clarity/control/fidelity.

Observable outcome: No manual QA/micromanagement or machine-room steps.

Tasks: B07, M09, E16, D07, W07, C06. Evidence: USER-SCREEN.

### LAB-FAILURES - Recoverable errors and stable session

Required information: What failed, what changed, recovery and compatibility.

Player control: Retry safely or load supported save.

Observable outcome: No duplicate purchase or silent new-game reset.

Tasks: B02, M08, C03. Evidence: LOCAL-REPORTS.

## P2

### MAN-TURN - Player orders and resolution order

Required information: Editable orders, pending decisions, phase timing and expected work.

Player control: End Turn; answer genuine choices; review reports.

Observable outcome: Full economic turn completes without silent decisions.

Tasks: M07, E15. Evidence: MANUAL pp11-12.

### MAN-ACTIONS - Contextual commands and selections

Required information: Selected unit, lawful target, mode, cost, work status and cancellation rule.

Player control: Move/work/prospect/build; cancel/idle/sleep/done/disband as eligible.

Observable outcome: Intentional command with progress, result or clear rejection.

Tasks: B03, E08, E09. Evidence: MANUAL pp22-24.

### MAN-CIVILIANS - Development and prospecting

Required information: Specialist capability, discovered resource, development level, tech and access.

Player control: Prospect or improve appropriate site.

Observable outcome: Discovery/improvement affects visible and usable supply through real rules.

Tasks: E07, E08, E11. Evidence: MANUAL pp25-28.

### MAN-NETWORK - Transport connections

Required information: Gatherer, footprint, rail/water route, port-depot interaction and blockades.

Player control: Build/connect/inspect routes and disrupted links.

Observable outcome: Additional usable resources or explained disconnection.

Tasks: E09, E10, E11. Evidence: MANUAL pp44-45.

### MAN-TRANSPORT - Transport allocation and demand

Required information: Connected availability, desired/allocated quantities, stocks and shared capacity.

Player control: Allocate/reduce commodities and raise capacity.

Observable outcome: Correct delivery/food/production consequences.

Tasks: E05, E10, E11. Evidence: MANUAL pp46-48.

### MAN-INDUSTRY - Industry, stock and production recipes

Required information: Warehouse, reservations, recipe, labor/capacity and timing.

Player control: Set/reduce/revise production.

Observable outcome: Inputs and actual outputs reconcile at right boundary.

Tasks: E01, E02, E03. Evidence: MANUAL pp50-52.

### MAN-TRAINING - Workers, training and migration

Required information: Skill bands, available/committed labor, training/migration costs and food.

Player control: Train/migrate; free labor by changing competing orders.

Observable outcome: Actual workforce bands, health and labor change.

Tasks: E04, E06, E07. Evidence: MANUAL pp53-53.

### MAN-FOOD - Food consumption, sickness and starvation

Required information: Food by type, transport, stock, canned reserves, preferences and forecast assumptions.

Player control: Allocate/produce/buy canned food/change migration and related orders.

Observable outcome: Healthy/sick/starved outcomes distinct; no guaranteed uncertain trade.

Tasks: E05, E06, E10. Evidence: MANUAL pp53-54.

### MAN-RECRUIT - Unit construction

Required information: Legitimate unlocked unit types, expert/army workforce costs, hull/material/cash constraints.

Player control: Recruit/build legal units; disband where available.

Observable outcome: Specific new units or merchant capacity; workforce/material cost observed.

Tasks: B03, E07, W01, W03. Evidence: MANUAL pp55-57.

### MAN-BUILDINGS - Industrial construction and expansion

Required information: Unbuilt versus locked facility, recipe, costs and resulting capacity.

Player control: Construct/expand/cancel under actual rules.

Observable outcome: Capacity becomes available; expenses and timing visible.

Tasks: E02, E03. Evidence: MANUAL pp57-59.

### MAN-RAILYARD - Transport-capacity production

Required information: Capacity addition recipe, lumber/steel/labor and nonpersistent order semantics.

Player control: Order transport capacity.

Observable outcome: Actual capacity changes and next-turn order behavior explained.

Tasks: E10, E03. Evidence: MANUAL pp60-60.

### MAN-TRADEPLAN - Trade planning and merchant shipping

Required information: Tradable catalog, permitted bid count, stock after reservations, prior price, relations and cargo.

Player control: Set permitted bids/sale offers; choose eligible consulate/subsidy.

Observable outcome: Plans persist as intended; market access/cargo constraints visible.

Tasks: E12, E17. Evidence: MANUAL pp61-66.

### MAN-TRADEOFFERS - Live trade offers and market inspection

Required information: Seller, price, quantity, cash, remaining cargo and permitted market/stock context.

Player control: Accept all/some; decline; stop offers for item; inspect while pending.

Observable outcome: Chosen transaction committed; unresolved choices preserved.

Tasks: E13. Evidence: MANUAL pp67-69.

### MAN-DEALBOOK - Trade accounting and debt

Required information: Actual/missed deals, profits, upkeep, debt/interest and relevant account totals.

Player control: Review pages/details without repeating transactions.

Observable outcome: Treasury/stock/cargo report reconciles; borrowing mechanism not invented.

Tasks: E14. Evidence: MANUAL pp69-70.

### MAN-TUT-CIV - Civilian tutorial

Required information: Manual focused tutorial instructions and real scenario mapping.

Player control: Agent exercises prospect/build/develop/cancel/disband.

Observable outcome: Focused regression only; normal integration still required.

Tasks: E08, E09, E11. Evidence: MANUAL pp93-97.

### MAN-TUT-TRANSPORT - Transport tutorial

Required information: Tutorial available/demanded quantities and capacity.

Player control: Agent adjusts allocation.

Observable outcome: Deliveries and shortage effects verified.

Tasks: E10, E11. Evidence: MANUAL pp101-102.

### MAN-TUT-INDUSTRY - Industry tutorial

Required information: Tutorial stock/capacity/workforce and recipes.

Player control: Agent produces/expands/recruits legal Miner/trains/migrates.

Observable outcome: Actual changes verified; no generic Developer workaround.

Tasks: E02, E03, E06, E07. Evidence: MANUAL pp102-105.

### MAN-TUT-TRADE - Trade tutorial

Required information: Tutorial bids/offers, market visibility and cargo.

Player control: Agent answers real offers and reviews deals.

Observable outcome: Accepted/declined/partial outcomes correctly accounted.

Tasks: E12, E13, E14. Evidence: MANUAL pp105-107.

### MAN-STRATEGY - Strategy ideas

Required information: Relevant options and tradeoffs from several documented approaches.

Player control: Player chooses strategy; agent diversifies fixtures.

Observable outcome: UI supports alternatives without hardcoding an optimal opening.

Tasks: E16, D07, W07, C04. Evidence: MANUAL pp112-113.

## P3

### MAN-PROVINCES - Countries, provinces, conquest and colonies

Required information: Tile/province/country/colony identity and known control.

Player control: Inspect and choose correct geographic scale.

Observable outcome: Control changes propagate to readable economy/world state.

Tasks: M04, D01, D05, W06. Evidence: MANUAL pp13-14.

### MAN-DEVELOPER - Developer and overseas development

Required information: Reward/uniqueness eligibility, embassy/land access, cost and resources.

Player control: Receive lawful reward; purchase/develop eligible non-food overseas land.

Observable outcome: Real overseas profits/development; no University creation.

Tasks: B03, D06. Evidence: MANUAL pp28-31.

### MAN-TOWNS - Transported wealth and town industry

Required information: Provincial production/capacity, wealth resources, transport and development.

Player control: Connect/develop/inspect provincial sources.

Observable outcome: Town output and gold/gems conversion distinguished from raw stock.

Tasks: D05, E01, E11. Evidence: MANUAL pp49-50.

### MAN-DIPLOMACY - Diplomatic information and orders

Required information: Exports, known relations, treaties, favored buyers, rivals and target eligibility.

Player control: Consulates/embassies, aid/subsidies, pact/war/peace and empire proposals as legal.

Observable outcome: Costs, commitments, responses and development access visible.

Tasks: E17, D01, D02, D06. Evidence: MANUAL pp71-79.

### MAN-INCOMING - Incoming diplomatic offers

Required information: Originator, proposal, relations, costs and acceptance/refusal consequences.

Player control: Inspect world and answer pending offer.

Observable outcome: Correct political result; no silent walker decision.

Tasks: D03. Evidence: MANUAL pp80-81.

### MAN-TECH - Technology investment

Required information: Available/owned/purchasing technologies, costs, effects and timing.

Player control: Invest/cancel before commitment; review history.

Observable outcome: Capability unlock affects actual legal actions at coherent boundary.

Tasks: E15, D04, D08. Evidence: MANUAL pp88-90.

### MAN-TUT-DIPLOMACY - Diplomacy tutorial

Required information: Tutorial minor exports/rivals/relationships.

Player control: Agent establishes policy and sees status.

Observable outcome: Diplomatic effect observed; no forced counterpart acceptance.

Tasks: E17, D01, D02. Evidence: MANUAL pp108-110.

## P4

### MAN-ARMY - Regiments and strategic land orders

Required information: Unit/province, mobile vs militia, health/experience, upgrades, route and war status.

Player control: Select/organize/move/redeploy/attack/land/upgrade/retreat as eligible.

Observable outcome: Units, losses, control and recovery clearly located.

Tasks: W01, W02, W05, W06. Evidence: MANUAL pp32-38.

### MAN-NAVY - Fleet and naval missions

Required information: Ships/fleets/admirals, sea zones, strength, aggression, mission and repair state.

Player control: Organize/move/patrol/blockade/escort/landing decisions under actual rules.

Observable outcome: Mission and economic/combat effects visible.

Tasks: W03, W04, W05. Evidence: MANUAL pp38-44.

### MAN-TUT-ARMY - Military tutorial

Required information: Tutorial army situation and mobility restrictions.

Player control: Agent rehearses scouting/attack/report/healing.

Observable outcome: Specific combat outcome observed; not a long campaign claim.

Tasks: W02, W05, W07. Evidence: MANUAL pp97-99.

### MAN-TUT-NAVY - Naval tutorial

Required information: Tutorial fleet, aggression and sea-zone context.

Player control: Agent rehearses patrol/blockade.

Observable outcome: Naval result with actual mission state.

Tasks: W04, W07. Evidence: MANUAL pp99-100.

## P5

### MAN-VICTORY - Council victory

Required information: Council goals, nominations/votes, control and final reason.

Player control: Review election/progress and terminal results.

Observable outcome: Victory/defeat/time-limit recognized and reviewable.

Tasks: C02, C04. Evidence: MANUAL pp15-15.

### MAN-COMBAT - Battle resolution, reports and tactics

Required information: Resolution mode, deployment, initiative, range, health/morale and terrain.

Player control: Choose strategic or supported tactical mode; deploy/move/fire/End Move/rally/sap/retreat/delegate.

Observable outcome: Opportunity fire, losses, forced surrender and campaign continuation understandable.

Tasks: W05, C01. Evidence: MANUAL pp82-87.

### MAN-HOTKEYS - Screen and command shortcuts

Required information: Discoverable current controls and navigation.

Player control: Use supported keyboard alternatives.

Observable outcome: Accessible controls without requiring exact1997 key binding.

Tasks: M07, C05. Evidence: MANUAL pp111-111.

## Coverage conventions

Some systems first appear in an early limited workflow and expand later: early trading diplomacy is P2, full international commitments P3; strategic combat is P4, tactical control P5. The phase shown is the primary acceptance phase, not permission to omit necessary information earlier. Any real stop encountered by an advertised workflow must be handled or the invitation is blocked. Multiplayer, exact historical skin, audio and broad AI experiments are outside the first campaign target; their absence must not conceal missing single-player decisions.
