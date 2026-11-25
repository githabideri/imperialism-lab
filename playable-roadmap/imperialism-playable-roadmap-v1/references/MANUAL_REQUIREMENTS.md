# Imperialism I manual: player requirements and acceptance evidence

Research date: 25 November 2026. Prepared from the user-supplied manual, independently of the private lab's implementation reports.

## Source and how to cite it

Source file: `Imperialism-Manual.pdf`, extracted unchanged from the supplied `imperialism_manual.zip`.

SHA-256: `bbf6715cc0cd7ef17be80fdd539db51714ef4b1b4404a5c2054a4f15528df70f`.

The PDF has 120 physical pages. **Printed page N is PDF page N + 4** for the numbered content, printed pp. 1-115. PDF page 1 and final pages are blank; title and contents precede the numbered text. All page references below use printed pages. For a PDF viewer use `#page=N+4`.

The title identifies Imperialism and Frog City / Strategic Simulations. The PDF metadata gives a 1999 creation date; this does not establish which executable patch the text describes. This is the first game's manual, not Imperialism II. Treat the rules below as **documented intended behavior**, and the requirements and tests as **design recommendations derived from that behavior**. They are not measurements of either the retail executable or the lab. The text of pp. 1-113 was read, with close attention to all major player workflows and the seven tutorials. Rendered pp. 18, 46, and 54 were visually checked against text extraction.

## Findings that change the immediate roadmap

1. **Capital placement was a missing decision workflow, not a usable completed feature.** Page 18 explicitly provides a candidate-site dialog: “Local food can sustain n healthy population (x maximum).” The game also provides terrain inspection (p. 19), zoom (p. 20), borders, and a political minimap (pp. 19, 21). A raw clickable tile map omits the information needed to place a capital.
2. **On Normal, the industrial buildings are not supplied.** The player constructs the mills and factories (pp. 5, 57-59). A production table with every capacity at zero is not an intelligible opening unless it explains “not built” and offers the construction workflow with costs and output recipes. A low-level production order endpoint cannot by itself start the normal economy.
3. **A successful Developer recruitment order is not proof of faithful civilian recruitment.** Pages 23 and 28 explicitly exclude the Developer from the University; it is a diplomatic reward, with at most one per Great Power. The lab report's `civilian_recruit:developer` result must be checked against the retail-facing eligibility rules. Demonstrate recruitment with an ordinary available civilian such as a Miner or Engineer as well.
4. **Capital, depot, and port are not interchangeable construction milestones.** Page 45 says the capital is already a connected depot and connected port. The required development loop is access to additional useful resources through another connected site, not construction of a redundant depot on a capital simply to exercise an endpoint.
5. **Trading contains decisions between turns.** Accept/reject/partial-quantity choices belong to Offer Sheets (pp. 67-68). The Deal Book is a subsequent transaction report (pp. 69-70). A generic stop-walker must not silently make or bypass these player decisions.
6. **The food display must distinguish adequate quantity from an adequate diet.** Pages 53-54 distinguish healthy workers, sick workers who provide no labour, and deaths from starvation. Even an exact food total is insufficient without the food mix, stockpile fallback, and actual transport allocation.
7. **The map is a primary control surface throughout the game.** Civilian decisions are at terrain-tile scale, military decisions at province scale, and fleets at sea-zone scale (pp. 14, 19-20, 35, 38-39). A single low-resolution political view does not support all three.

## A. The capital decision, reconstructed as a complete player task

### Documented behavior

- In Normal, Hard, and Nigh-On Impossible, the player places the capital; Introductory and Easy provide it (pp. 5-6, 18).
- The site must be flat terrain with water access; an illegal choice produces an explanation (p. 18).
- While selecting the site, scrolling is restricted to the player's country (p. 18). The exact information visibility must be checked in the runtime; do not use this sentence as authority to reveal hidden minerals.
- Selecting a site opens the food-support dialog, with a healthy-population number and a maximum number (p. 18).
- The manual recommends nearby food and timber, wool, or cotton, and describes the defensive tradeoff of an inland river capital (p. 18). These are strategy suggestions, not mandatory legal constraints.
- Most terrain resources are apparent from the terrain type. Minerals and oil require prospecting (pp. 19, 26).
- A capital produces its underlying terrain resource at the best level allowed by technology; only an Engineer works on the capital tile (p. 20).
- Farms and orchards adjacent to the capital initially become Level I (p. 27).
- The capital is a connected depot and port; connected facilities gather from their own and adjacent owned tiles (p. 45). The civilian tutorial explicitly describes a port's own tile and six surrounding tiles (p. 95).

### Required browser experience

Show the player's nation name, national color/shape key, difficulty, map/scenario name and current turn before asking for a site. Center and zoom to the player's territory. Retain recognizable terrain, rivers/coast, ownership boundaries, and a legible legend together. A political color must not erase the terrain needed for the decision.

Inspection and selection must not immediately commit placement. A selected candidate should have a visible outline, an information panel, and a separate confirmation action. The panel should state legal/illegal with the actual reason, show the documented healthy and maximum support figures, and identify the local resource catchment. It should distinguish resources available immediately from resources requiring later prospecting, development, transport, or technology. Use the core's own legality and yield evaluation, with an explicit player-view filter; do not duplicate game rules in browser JavaScript.

The food preview must account for the actual placement behavior, including any automatic local improvements and the capital tile's own yield. If the core has no non-mutating evaluator, extract or wrap the actual evaluator; a map-color heuristic is not an acceptable substitute. A preview must not consume RNG or mutate the game. Show only those minerals the player is entitled to know, and show unexplored mineral potential as unknown.

After confirmation, visibly mark and label the capital, offer “go to capital,” keep the selected position apparent, and show the resulting resource and population summary. The player should be able to answer “Where is my capital, what does it collect, and what will I need to improve?” without developer assistance.

### Agent-owned acceptance evidence before human review

- Start fresh Normal games on both a random map and one supported scenario with player choice available; select two legal candidate sites with different food/resource outcomes.
- Confirm candidate previews against a separate reproducible setup run with actual placement (regular checkpoints remain at PlayerOrders) and subsequent core resource calculation. Check both healthy support and maximum support; do not assume they are the same.
- Exercise wrong-owner, unsuitable-terrain and insufficient-water sites; no mutation and an intelligible reason.
- Inspect and zoom around the country without placing anything; verify repeated preview does not alter world/RNG/counter state.
- Ensure the world view, tile inspector, hit testing, capital ring and core six-neighbor topology agree, including map edges/wrap.
- Confirm that hidden minerals remain hidden and food potential is not represented as guaranteed future deliveries.
- Check the user's actual screenshot-sized desktop plus a smaller desktop viewport; labels, controls and tile targeting must remain usable.
- Record a short browser walkthrough that needs no CLI and no verbal coaching.

The human test then asks for a genuine judgment: compare two candidates, explain the tradeoff from the interface, choose one, and find it again. If the player cannot inspect the necessary information, return the milestone to development rather than asking for random clicking.

## B. Food, transport, production, and timing

### Food semantics that must be visible

Each industrial worker eats one food per turn. Preferences repeat in groups of four: grain, fruit, grain, then livestock or fish. Training level does not change preference or consumption (pp. 53-54). Thus, at multiples of four workers, the desired mix is two grain, one fruit, and one meat/fish per four workers. Odd workforce sizes and any allocation edge cases must use the actual core calculation rather than a rounded ratio in the UI.

The documented fallback sequence is: desired food among current transport; desired food in the warehouse; canned food in the warehouse; other raw food, which makes the worker sick; no food, which kills the worker (p. 54). A sick worker remains a worker but contributes no labour that turn (pp. 51, 53). A starved worker is removed. A treasury or generic food warning cannot communicate these different outcomes.

The minimum useful economy panel shows workforce headcount by training class, healthy/sick/dead changes, labour supplied and allocated, food demand by type, connected supply, transport ordered, stockpiles, and expected deficits with clear assumptions. An unsatisfied preferred food is a health problem even when total calories suffice. Trading for canned food can help but should remain visibly uncertain until a deal is accepted and delivered; the original demand indicators explicitly exclude uncertain trade deliveries (p. 47).

Raw food cannot be traded on the world market; canned food can (p. 48). Food processing consumes two grain, one fruit, and one meat/fish to make two canned food, has no building-capacity limit, and does not retain its order by default (p. 54). Labour and actual input limits still apply.

### Transport is a capacity-allocation decision

Connected availability and allocated throughput are different quantities. Improving a resource or constructing a facility expands the possible supply; the total transport capacity limits what reaches industry each turn (p. 44). The player chooses amounts per commodity, sees the available amounts and used/total capacity, and sees demand signals incorporating stockpiles (pp. 46-47).

Depots need a rail route to the capital or to a connected port with a depot in the same tile. Ports generally connect through water, but routes may be lost through conquest downstream or hostile naval control/blockade. A port by itself does not bridge an inland railway without the depot at the port tile (p. 45). The capital always counts as both connected structures. Do not show a depot icon as proof of a working transport connection.

The original map indicates connected versus disconnected depots with green/red signal lights (p. 45); a modern display can use other symbols and text but needs the same fact. A map overlay or inspector should explain which gatherer collects a tile, which route links it, and why it is not currently supplying the capital. Prospected minerals still need a mine; developed minerals still need collection and capacity.

### Industry includes construction before production

Normal requires initial industrial construction (pp. 5, 57). The constructor explains the building's function with input/output equations and the cost; the player confirms or cancels (p. 58). Mills start with capacity two, factories with capacity one. The documented cost is one lumber and one steel per point of constructed capacity (p. 58). Capacity upgrades occur in fixed increments (p. 59). Verify implementation-specific enum names and timing independently.

The basic commodity chains are two cotton/wool to one fabric to one clothing from two fabric; two timber to one paper or lumber; two lumber to one furniture; one coal plus one iron to one steel; two steel to one hardware or armaments; two oil to one fuel (p. 52). Workers and building capacity constrain production as well as stockpiled inputs. The UI needs recipes, available inputs after other reservations, requested quantity, feasible quantity, and reasons for shortfalls. Production in one facility must not appear usable by another earlier than the actual turn sequence permits.

Training costs paper and cash and temporarily removes the worker's labour. Freeing labour allocated to another factory can make training possible (p. 53). Untrained/trained/expert workers supply 1/2/4 labour respectively (pp. 51, 53). Recruitment converts an expert industrial worker into a civilian; it is a significant ongoing labour tradeoff, not merely a cash cost (p. 55). Military recruitment also removes workers permanently (p. 56). Merchant and warship construction does not consume workers, though it consumes substantial commodities (p. 57).

Migration consumes canned food, clothing, and furniture, and is limited by the number of provinces; newly arrived workers also need food (pp. 53, 105). Railyard production raises transport capacity using lumber, steel, and labour, has no industrial-capacity ceiling, and its orders do not persist automatically (p. 60). Factory/mill production orders normally do persist; their target can remain higher than temporarily feasible production (p. 59). These distinct order semantics need honest labels.

### Turn order is part of the player model

The documented post-End-Turn order is (p. 12):

1. Diplomatic offers are exchanged and answered.
2. Trade deals are offered and answered.
3. Industrial production occurs.
4. Military conflicts resolve.
5. Intercepted or blockaded trades are cancelled.
6. Internally transported and successfully delivered trade goods enter the warehouse for the following turn.

This is a manual description, not a proof that the reconstruction presently follows it. The gateway's technical phases should be mapped to a readable player progression. The interface should distinguish orders still editable, choices currently awaiting an answer, reports awaiting review, and the start of the next turn. The agent's automatic walker should stop at decisions requiring player choice unless an explicit player policy applies. “Advance” must not ambiguously mean closing a report, answering a diplomatic demand, purchasing goods, or finishing orders.

## C. Complete decision coverage index

The following is an information/action/feedback inventory. It defines semantic coverage; it does not require copying the 1997 visual skin or exact dialog furniture.

| Player task | Information required before action | Action and observable result | Manual pages |
|---|---|---|---|
| Start a campaign | Map/scenario, nation name and territory, difficulty effects | Choose/start; selected nation and opening conditions clearly shown | 3-6, 91-93 |
| Place capital | Owned region, terrain, water, local resources, healthy/max food support | Inspect, select, confirm; visible marked capital and actual catchment | 18-21, 27, 45 |
| Understand a tile | Terrain/resource, development, owner/province, structures, prospecting knowledge | Inspect without issuing an order; contextual legal actions | 10, 19-26 |
| Navigate and select | Zoom, minimap, capital/units, distinct tile/province/sea-zone boundaries | Pan, zoom, select individual/group, jump to idle unit or resource | 18-24, 35-40 |
| Command civilian | Unit role, work order, location, eligibility, cost, duration | Move/prospect/improve/build/buy; cancel, sleep/done/wake; progress and result | 22-31, 93-97 |
| Build transport connection | Catchment, connection path, terrain/tech constraints, cash | Build rail/depot/port; observe connected additional usable supply | 26, 44-49, 94-97 |
| Allocate transport | Available quantity, target demand, stockpile, total capacity | Set quantities; visible consumption and stock changes after turn | 44-49, 101-102 |
| Build/expand an industry | Missing building, purpose/recipe, lumber/steel cost, new capacity | Construct/expand/cancel; new actual capacity next turn | 5, 57-59, 103 |
| Set production | Recipe, labour, stockpiles, capacity and competing reservations | Set/reduce production; inputs and outputs reconcile after turn | 50-52, 59-60, 102-103 |
| Feed and grow workforce | Food types, supply, reserves, health, training counts | Migration/training/food/transport changes; actual worker/labour outcomes | 48, 51-55, 104-105 |
| Recruit ordinary civilian | Available types, expert worker cost, paper/cash, capability locks | Recruit; correct new unit appears at capital and workforce decreases | 23, 28, 55-56, 104 |
| Recruit army | Unit type, workers/training, armaments, horse/fuel/cash | Recruit; specific mobile regiment appears; workers/resources consumed | 32-37, 56, 104 |
| Build shipping | Available ship types, costs, cargo and speed, no worker cost | Merchant adds cargo capacity; warship appears in fleet/port | 38-43, 57, 66 |
| Plan trade | Stock after industry reservations, prior price, demand, cargo capacity | Up to four buy bids, sale quantities; clearly queued persistent orders | 61-66, 105-106 |
| Decide a trade offer | Supplier, commodity, price, quantity, cash, remaining holds, current stock | Accept some/all, reject, stop offers for type; actual debit and later delivery | 67-69, 106-107 |
| Explain trade results | Accepted/rejected/unavailable deals, sales, purchases, overseas profits, upkeep/debt | Review Deal Book; tie totals to treasury, stock and shipping | 69-70, 107 |
| Choose diplomatic partner | Exports, relations, treaties, favored buyer, rival policies, geography | Open consulate/embassy, grants, subsidies; later status/relationship changes | 71-79, 108-110 |
| Answer diplomacy | Originator, proposal, acceptance/refusal consequences | Accept/reject alliance, peace, intervention or war call; explicit result | 76-81 |
| Develop overseas | Embassy access, discovered resources, land owner/cost, Developer eligibility | Buy non-food tile, develop it; overseas sales/profits and colony progress | 28-31, 70, 75-76 |
| Move/attack with army | Selected regiments, health, experience, militia restrictions, target/war status | Adjacent move, rail redeploy, attack/landing; marked order and report | 32-38, 82, 97-99 |
| Command navy | Selected ships, health/experience, range/speed, sea zones, aggression | Move, patrol, blockade, landing site, port/escort/repair; outcome report | 38-44, 67, 99-100 |
| Fight tactical battle | Active unit/initiative, movement, firing range, enemy threat, health/morale | Deploy, move, fire, hold fire, sap, rally, retreat or delegate | 83-87, 98-99 |
| Use strategic combat | Force composition, selected resolution mode, losses and ownership result | Resolve by supported strategic rule; review detailed report | 6, 38, 82 |
| Invest in technology | Available/researched/locked tech, costs, benefits, dependencies | Purchase/cancel; next-turn unlock visibly changes permitted actions | 20, 88-90 |
| Review events and guidance | Relevant news, warnings, battle/deal history, status charts | Open review at will; make decisions with consequences explained | 7-10, 82, 88 |
| Save, resume, recover | Save name, nation, date/turn, image/summary, revision/compatibility | Save/load; same decisions and continuation available | 2, 17, 21 |
| Understand progress and finish | Council projection/nominations, previous votes, territory/colonies | Election/defeat/victory shown with reason; campaign actually terminates | 9-10, 14-15, 73, 77 |

## D. Required hidden-information discipline

The map can display visible surface resources; it must not reveal unprospected coal, iron, gold, gems, or oil (p. 26). The player may inspect own units precisely while enemy scouting is an estimate influenced by leaders (pp. 23, 35, 41, 43, 97). Trade market details can only be reviewed for commodities on which the player bid (pp. 68, 107). Public diplomatic information is intentionally richer: relations, treaties, exports, and favored partners are part of the original information interface (p. 72).

These distinctions matter for both the browser and future agents. A shared player-observation contract should expose the same entitlement to both. A separate diagnostic endpoint can hold full internal truth for tests, but it must not silently become the gameplay view. If a modern convenience adds genuinely new information, label it as a deliberate departure and keep the fidelity mode well defined.

## E. Tutorial fixtures as automated evidence

The manual supplies seven scripted tutorial topics (p. 93). They are valuable agent-run fixtures because the starting state is designed to make each action reachable. They are not a substitute for integrating the same actions in a Normal campaign.

| Fixture | Manual oracle | What the agent should measure |
|---|---|---|
| Civilian tutorial | pp. 93-97: cancel a deployment, prospect, construct depot, improve mine/forest, disband inappropriate Rancher; depot complete by fourth turn with green lights | Correct legal order effect, cancellation restoration, resource-knowledge transition, construction duration, transport connectivity, improved output, disbanded expert returned |
| Land military tutorial | pp. 97-99: scout Demerest, select Sussex force, leave militia, attack, battle, report, heal | Player-visible scouting, selected regiments only, no militia movement, province result, losses/morale/health, no unhandled stop |
| Naval tutorial | pp. 99-100: patrol home waters, blockade enemy capital with Frigate | Mission differs from movement; aggression selection, fleet state, possible trade interference report. Interception need not happen on the first turn |
| Transport tutorial | pp. 101-102: increase coal until demand met, allocate spare capacity to timber, reducing food produces deficit | Demand values and inventory reconcile; capacity never exceeded; deficits explained without guaranteeing uncertain foreign delivery |
| Industry tutorial | pp. 102-105: produce clothing, expand capacity, recruit Miner, train labour, recruit migrant | Specific input/labour reductions, cap increase on completion, Miner and worker outcomes, migration food-demand increase |
| Trade tutorial | pp. 105-107: place bids/offers, accept/reject, inspect market and Deal Book | Partial quantity, cash/holds, bid visibility restrictions, rejected and completed deals, delivered rather than merely agreed stock |
| Diplomacy tutorial | pp. 108-110: compare exports/relationships, consulates with Issa/Zinlu, observe rival subsidies, choose subsidies | Costs, pending vs active status, policy results, source information available before choices; no hidden automatic responses |

For normal campaign integration, require a legal sequence from the initial state with no developer grants or direct state edits: informed capital placement; initial mills; food-aware allocation; production; useful civilian work and delivery of its resource; trade; a recruited ordinary civilian, a military regiment, and merchant shipping; technology; diplomacy; conflict; continued campaign. Not all of this belongs in the first human test. The agent can construct/check these fixtures and validate numeric outcomes before the user judges strategy and usability.

## F. Points requiring reconciliation instead of confident claims

- **Developer recruitment:** directly conflicts with the latest lab report if the gateway offers it as ordinary University production (pp. 23, 28, 55). Confirm the actual type label and which layer owns eligibility before changing the core.
- **Fort/rail/depot labels:** the manual calls the option “depot” and predicts a depot result (pp. 94, 96). The reported swapped button mapping might be a reconstruction or resource-ID interpretation issue. Agreement between two reconstructed code paths cannot establish an original UI bug. Trace retail labels/resources/dispatch or measure the original executable if available; use outcome names in the interim and do not conceal unresolved fidelity.
- **Capital-connected depot:** the manual already grants the capital depot and port functions (p. 45). A test asking to build a depot there may be misframed even if the province binding bug is real for other reasons.
- **Time/date:** the manual's random campaign begins in 1815 and uses three-month turns (pp. 11, 56). The user's screenshot says turn 1/year 1914. This cannot establish a bug by itself because scenario/loading/test setup is unknown, but the selected scenario/date must be explained and the mapping checked before calling the screen a normal new campaign.
- **Food cross-reference typo:** p. 18 sends the reader to food consumption starting p. 55; the actual food-consumption text is pp. 53-54 in this supplied edition. Cite the actual sections.
- **Alliance refusal nuance:** p. 77 says declining an ally's aggressive war has no penalties, whereas p. 80 says no penalties except loss of the alliance. Do not encode a stronger rule from one sentence without source/runtime reconciliation.
- **Manual is not a complete executable specification:** timing, exact arithmetic, version-specific bugs, refunds/cancellation details, and eligibility need cross-checking with the pinned reconstruction and, for disputed fidelity, the retail executable. The manual's high-level “orders can be cancelled” statement has explicit exceptions such as civilian disbanding (pp. 12, 24, 95).

## G. Chapter-to-delivery map

| Manual range | Delivery implication |
|---|---|
| 3-6, 18-21 | First milestone: identifiable game setup and informed capital placement on a readable map |
| 11-12, 44-60, 101-105 | Second milestone: coherent turn, food, transport, construction and production loop |
| 23-31, 93-97 | Third milestone: useful civilian work with visible completion and economic benefit |
| 61-81, 105-110 | Trading and diplomacy must be integrated as strategic decisions, including incoming offers |
| 32-44, 82-87, 97-100 | Military/naval control and combat resolution, with tactical control an explicit separate scope |
| 88-90 | Technology is a recurring resource-allocation decision; unlocks and obsolescence affect the entire campaign |
| 2, 7-10, 15, 17, 73 | Persistence, guidance, status and victory are part of playable completeness, not decorative extras |
| 112-113 | Strategy suggestions for development/diplomacy/destruction provide scenario ideas, not rules to hard-code or force on a player |

The human should review each milestone only when all information, actions and feedback needed for its decision are present and the agent has exercised it in the actual browser. Numeric reproducibility, wrong-phase errors, persistence round-trips, and token/HTTP plumbing remain agent responsibilities.
