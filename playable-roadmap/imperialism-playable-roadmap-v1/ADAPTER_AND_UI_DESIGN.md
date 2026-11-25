# Technical implementation note: player observations and actions

**Status:** proposed design, 2026-11-25. No routes, schemas, or private-lab changes described below have been implemented or verified by this research. Route names and field names are illustrative. Reconcile the design with the local repository's actual API contract before coding. Source IDs U01–U18 refer to `references/SOURCE_REGISTER.json`; all source inspection is pinned to `a46830297f984167c4e0bfb9633030b284476e19`.

## 1. Keep the simulation authoritative; add a player-facing projection

The browser needs an explicit projection of what the current player can know, decide, and observe. It should not receive an unfiltered serialization of `GameState`, nor an automatically generated list of all internal enum variants.

Retain the current separation:

- **Core:** authoritative state, rules, RNG, typed operations and turn continuation.
- **Gateway:** authenticated player identity, input validation, legal player-action surface, consistent observations, revision checking, and persistence orchestration.
- **Browser:** camera, zoom, selection, comparison, panels and player language.
- **Agent/CLI:** the same player observations and actions as the browser, with machine-readable values.

The upstream core has direct typed operations rather than a universal command bus; preserve that design [U02]. The native frontend is useful evidence of legal player interactions and presentation, but its Bevy screen tree is not an architecture to transplant into a browser [U18].

A proposed observation envelope could contain `game_id`, `revision`, `viewer_nation`, `calendar`, `interaction_context`, `map_view`, `selection`, `economy_summary`, `pending_decision`, and `available_actions`. These names are suggestions, not an API migration requirement. Each value should have a documented source and meaning. Use stable typed IDs for identity and separate human labels for presentation.

Do not infer the player from a selected unit or tile. State the active player's country, show its color alongside a text name, and provide “show my country” and “show capital” navigation. Calendar year should derive from the actual display calendar, not `diplomacy_year_term_raw` [U08, U09].

## 2. Make observation a pure operation

Produce an observation from one coherent state revision. If several panels use separate requests, each response must identify the revision so the browser cannot silently combine old affordability with new stocks or a previous turn's selected unit.

Read-only requests, hover, map navigation, tooltips, previews and cancellation must not:

- advance the turn or consume a stop;
- consume any gameplay RNG;
- alter resource yields, orders, identity counters or selection in the simulation;
- create a checkpoint implicitly;
- expose hidden state through error details or debug fields.

Use immutable core getters when available. The capital validator/report and food forecast provide useful pure entry points [U03, U10]. Some upstream UI handlers do perform refreshes: Transport entry invokes a yield rebuild [U17]. Determine whether that refresh belongs at a domain transition, or compute a detached derived snapshot. Copying a native UI entry handler into a GET route would not automatically preserve purity.

Prove this with a meaningful invariant: take the full checkpoint/runtime digest, issue a varied batch of observation and preview requests, and confirm unchanged state and RNG. Also compare an actual turn sequence with and without extra polling. Test the observation projection against hidden information separately; “the request is read-only” does not prove it is a legal player view.

## 3. Capital placement: inspect, preview, then commit

Implement the first player workflow using the existing source behavior:

1. Open a readable local map centered on the active nation, with an overview and legend.
2. Selecting a candidate highlights the exact center and six neighbors involved in the core report.
3. Call `validate_capital_site_selection` and return its legal/illegal result in player language.
4. For a legal candidate, call `capital_site_report` and show resource yields, total food and supported population.
5. Allow comparison, cancellation and another selection without mutation.
6. Place only after an explicit “Establish capital here” action. Revalidate against the current revision.
7. Keep the new capital visibly selected and explain the next player-facing screen or decision.

The upstream frontend follows this validate → report → confirm/cancel structure [U03, U04]. The resource calculation uses core geometry, ownership, development and capabilities [U05]. Do not duplicate that calculation in JavaScript or approximate its footprint using distance on the rendered map.

An illustrative `capital-preview` response could include candidate tile ID, legality, rejection reason, footprint tile IDs, per-resource report values, total food, supported population, assumptions, and state revision. All are proposed fields. The footprint should derive from the same geometry/rules used in the report, not from the drawing library.

Label this a **local site report**. It is not a promise that the city can never starve: population growth, food mix, transport allocation, trade and later events can change the outcome. Validate the report's own local quantities against patched placement. Reconcile the first economic resolution separately through transport, production and consumption. If a discrepancy exists, investigate the rule/projection boundary rather than silently substituting a more reassuring UI number.

## 4. Legality requires more than affordability

A legal player action must satisfy the relevant phase, active-player ownership, action class, capability/unlock, target and resource constraints. An internal primitive's acceptance is insufficient.

The clearest example is specialist recruitment. The generic order API accepts `CivilianRecruit(kind)` and calculates arithmetic limits [U07]. The University binds only seven player-recruitable kinds and also checks technology availability [U06]. Therefore:

- Do not build the player order list by dumping every enum variant.
- Do not treat a positive order limit as proof that an action belongs in the player interface.
- Reject a non-player-recruitable Developer through the normal browser/API route, even if the primitive can produce one.
- Demonstrate successful recruitment with an allowed, unlocked specialist.
- Audit other generic rows for the same class of omission, including ship slots, expansion types and capability-dependent actions.

Prefer a shared typed “player action availability” function used by previews and execution when the core lacks one. It should compose existing predicates and documented UI gates, not reimplement recipes or simulation effects. Keep any sandbox/admin state manipulation explicitly outside the campaign player contract.

For civilian map actions, preserve the distinction between movement, prospecting, developing, constructing, buying and selecting. The browser can present a contextual action menu, but a request named “move” must not secretly execute a development operation. The local lab's reported MoveUnit-only restriction should remain true until additional actions are exposed under their own semantics.

A command response should distinguish rejection, accepted order, in-progress work and completed outcome. Displaying “accepted” must not imply a unit, building or trade has already materialized.

## 5. Map geometry, visibility and rendering

Use core `MapGeometry` as the source of tile IDs, neighbors and topology [U12]. At this pin the map is 108×60 with odd-row six-neighbor adjacency. The native detail view uses staggered 64-pixel square sprites [U13]. A modern browser can use a different visual style, but the screen must preserve the same adjacency and accurate picking.

Required map layers are terrain/rivers/coasts, ownership boundaries, known resources and development, infrastructure/connection status, units and current selection. Ownership tint must not erase the resource and terrain information needed for a decision. A world overview should remain an overview; the player needs a zoomable local scale with readable symbols and an inspector.

Use one projection/inverse-projection pair for drawing and hit-testing. Validate alternating rows, both map edges, wrapping seams, zoom levels and high-density displays. A selected tile's inspector, visible highlight, action preview and committed target must resolve to the same tile ID.

Apply visibility before serializing the player view. Upstream rendering restricts undeveloped prospectable resources using per-nation discovery state [U14]. Do not send the hidden deposit and merely omit its icon. A tile can report the player's survey status without revealing whether a deposit exists underneath. Reuse the same projection for agent observations; access to JSON must not confer omniscience.

## 6. Economy observations should explain causes and changes

Expose enough typed state to answer “what can I do, what limits it, and what happened?” The first economy panel needs:

- population and worker skill bands;
- total versus currently available labor;
- relevant stocks, planned consumption and production;
- transport capacity, commitments and delivered supply;
- treasury and committed costs;
- current orders, binding constraints and expected completion;
- observed changes after resolution.

The core already exposes population count, baseline labor, available production labor, strength and pending labor deltas [U10]. The native training/armory view demonstrates those observations [U11]. Training completion should therefore be proven by the relevant before/after bands, not merely an order quantity.

Use `forecast_population_food` for its documented question and inputs. It consumes nation need targets plus the city's current canned-food stock in a pure forecast and reports substitution/starvation effects [U10]. Show the applicable phase/horizon and assumptions. Do not relabel it “next turn guaranteed balance” without checking ordering, transport and trade dependencies. A forecast and a completed-turn outcome should be clearly distinguishable.

Tie constraints to useful quantities: workforce required versus available, resources needed versus held, unlock missing, transport unavailable, or budget committed. The UI should not require the human to reverse-engineer “Workforce/Resources” or 47 raw rows.

## 7. Route stops into player decisions, with revision-safe commands

The upstream frontend maps `TurnStop` variants to concrete screens such as trade offers, deal book, newspaper, diplomacy, battle reports and council [U16]. Reproduce the decision contract, not a menu of raw phase codes.

“End turn” should invoke the actual player-orders completion path and continue through automatic transitions until a meaningful decision/report boundary. At that boundary show the content and choices. A blank “close newspaper” button and generic “advance” are not a newspaper or a playable turn flow. Never automatically accept/reject deals or dismiss decisions merely to keep a regression loop moving.

Proposed command inputs may include `expected_revision`, stable target IDs and an operation-specific payload. Reject stale decisions cleanly and refresh the relevant view. A per-game mutation lock or equivalent serialization must prevent two requests committing from the same assumed state. Whether the current lab needs request IDs/idempotency should be determined from its transport/retry behavior; do not add a framework without a concrete duplicate-submission risk.

Keep engine phase and diagnostic stop IDs available in an optional developer view. Normal player labels should describe the task: “Review trade offer,” “Read newspaper,” “Orders complete,” or “Resolve battle.”

## 8. Assets and checkpoint reproducibility

Create a local asset manifest from the installed retail files the project actually uses: executable resources, the four picture archives, localized strings, news tables and scenario files [U15]. Record file identity/hash, language/version, extraction tool version, and required versus optional resources. A private renderer can reuse extracted assets where appropriate; a clear original symbol set is also acceptable for early readability. Missing art must not suppress necessary information.

Do not assume the public repository contains all retail assets or grants redistribution rights. The handoff should link loaders and document local acquisition/extraction, rather than bundle an unreviewed game installation. News catalogs and labels are functional inputs as well as presentation resources.

Retain the distinction between retail saves and lab checkpoints. The upstream README documents runtime state omitted from retail saves and separate evidence classes [U02]. A lab checkpoint intended for exact continuation must preserve the complete relevant state, including RNG and identity counters such as the region counter identified in the local reports. The reported checkpoint v2 work is useful evidence but must be reconciled against the actual deployed build.

A reproducible fixture should name the lab revision, upstream pin, ordered patch hashes, checkpoint version, game/scenario setup, relevant asset fingerprints, complete runtime seed/state inputs and command sequence. Restore into an isolated test instance, replay the same commands, and compare state and visible outcomes. Treat legacy restore semantics explicitly; never silently promise exact continuation for a format that lacks required metadata.

## Implementation order

First wire the player observation model and pure capital preview into a readable map; then add revision-safe confirmation and a complete opening-turn presentation. Next expose food/workforce/production observations and legal specialist/construction workflows. Expand trade, diplomacy and military only with their own complete decisions and outcomes.

The completion gate for each increment is: the agent performs the entire workflow through the same browser interface, supplies a deterministic fixture and evidence, and verifies that the player can see the information needed before committing. Human testing then evaluates comprehension, strategic choice and resemblance to the original game—not whether raw commands can be invoked.

