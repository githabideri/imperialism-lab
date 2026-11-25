# External player-resource research

Research date: 2026-11-25. Scope: Imperialism I (1997), with explicit warnings for sources covering both games. This is an original source guide, not a collection of copied articles. Public web pages were read; no private lab was operated and no original executable session was observed.

## Findings that should change the roadmap

1. **Map comprehension is a release prerequisite.** The player must identify their nation, compare candidate sites, inspect the terrain and resources under every overlay, and understand which food sources become usable. The screenshot and user report already demonstrate failure of this prerequisite. Merely enlarging colored tiles leaves the information deficit unresolved. The independent GOG tile-confusion report shows why an auditable source breakdown is useful even after icons exist (EXT-04).
2. **Expose the complete resource path.** Distinguish resources physically present, discovered, developed, connected, allocated for transport, delivered, held in stock, and consumed. Treat capital-placement improvements and possible under-capital resources explicitly. A single number called food is insufficient. Exact food preferences and costs must come from the supplied manual, applicable errata and the reconstructed rule path, not this research synthesis.
3. **The economic playtest needs an actual choice.** Player strategies in the guides differ: local raw-material development, importing materials, diplomacy and early conquest all appear. Test that the interface supports the consequences of chosen plans. Do not turn one contributor’s optimization advice into the game rules (EXT-01, EXT-02, EXT-03, EXT-05, EXT-06).
4. **Turn interruptions are part of gameplay.** The mirrored release readme says diplomatic offers support inspecting world status, and trade offers provide economic information. An accept/reject screen lacking that context fails the same way as blank capital placement. Tutorial-specific advice to dismiss offers must not become campaign behavior (EXT-10).
5. **Town development belongs in the economic loop.** A connected town, a developed resource and a delivered item are different facts. Provincial production may matter even where a raw resource is not directly collected; verify the exact behavior before displaying forecasts (EXT-09).
6. **Preserve long-horizon risks.** Trade competition, naval protection and the consequences of alliances appear throughout player reports. A starter economy test may avoid immediate war but the roadmap cannot defer world status until military controls are finished (EXT-03, EXT-06, EXT-07).
7. **Separate tutorials from campaigns.** Original-release readme text explicitly limits tutorials to short subject exercises. Use them as narrow regressions; demonstrate sustained play on a normal random or historical game (EXT-10).
8. **Keep source conflicts visible.** The manual has documented errata; community accounts can disagree, use other versions, or describe Imperialism II. Record target executable/version, document provenance, current reconstruction behavior, and unresolved differences. Two mirrors of the same guide are one source (EXT-02, EXT-10).

## Suggested agent-owned acceptance evidence

- Fresh-session orientation test: show nation name and map focus before mutation; hover/select two legal sites and one illegal site; read visible resources, costs/consequences and invalid reason; cancel without changing state; choose and then find the capital again.
- Resource-accounting test: reconcile a tile/province explanation with connection and allocation panels, then with the next processed turn. Include a source hidden beneath a capital icon and a disconnected source. Never reveal unprospected minerals merely because the engine knows them.
- Economy test: resolve a real binding constraint through legal play, verify a trained worker and a newly recruited unit, deliver a constructed transport improvement’s economic benefit, and report both opportunity costs and actual results.
- Offer test: inspect stocks, cash, trade capacity and relevant diplomatic context without dismissing the current choice; accept and decline different offers; verify actual outcomes. Passive report acknowledgement is distinct from a decision.
- Browser-only test: carry out the complete supported loop through visible UI, using the API only as an observation oracle for test assertions. No console calls or SSH should be required of the human.
- Human invitation: ask for judgement of clarity, control and recognizable strategic tradeoffs only after the agent supplies evidence that the loop is executable. The human should not be assigned smoke/regression checks or asked to diagnose why a zero-limit order exists.

## Source register

### EXT-01 — Imperialism – Strategy Guide

- URL: https://gamefaqs.gamespot.com/pc/197614-imperialism/faqs/80226
- Author/source: triplefox
- Document date: 2022-11-24; accessed 2026-11-25
- Version/scope: Imperialism I; focuses random maps and early low-tech play; executable version unstated
- Evidence: community strategy guide; Full page read
- Reading note: Connects capital siting, food, useful raw materials, education, shipping and industry bottlenecks. Advocates an aggressive strategy; that advice is optional and disputed by other players. Useful for a connected economy test, not as a specification for AI conduct.
- Use: Capital tradeoffs; bottleneck visibility; worker training; transport and naval consequences
- Retrieval references: turn155086217view0, turn460906898view1

### EXT-02 — The Daily Imperialist: Ed Randtke’s Guide

- URL: https://archive.kontek.net/dailyimperialist.strategyplanet.gamespy.com/imp1/randtke.htm
- Author/source: Ed Randtke
- Document date: not established; accessed 2026-11-25
- Version/scope: Author explicitly says Imperialism 1.1.7
- Evidence: archived community strategy guide; Full page read
- Reading note: Treats markets, colonies, specialists and navies as an interdependent system. Includes resource and labor opportunity costs when specialists are recruited or disbanded. The same guide appears associated with GameFAQs author bored; mirrors are not independent corroboration.
- Use: Cross-screen economy and military loops; alternative diplomatic and conquest paths
- Retrieval references: turn836611393view0, turn460906898view2

### EXT-03 — Imperialism 1 Strategy Normal

- URL: https://www.gog.com/forum/imperialism_series/imperialism_1_strategy_normal/page1
- Author/source: GOG community discussion
- Document date: 2013 discussion; later replies also present; accessed 2026-11-25
- Version/scope: Imperialism I; Normal and harder difficulty opinions
- Evidence: player experience and strategy discussion; Full page read
- Reading note: Players discuss early materials, factories, trade partners, specialists and naval risk, and describe being surprised by diplomatic and end-turn changes. Advice differs by map and difficulty. Shows the need for visible economic constraints and a readable turn summary.
- Use: Acceptance scenarios with multiple viable strategies; diplomatic warning visibility
- Retrieval references: turn155086217view2

### EXT-04 — Imperialism 1, understanding how tiles work

- URL: https://www.gog.com/forum/imperialism_series/imperialism_1_understanding_how_tiles_work
- Author/source: sMull and GOG replies
- Document date: 2024-10-03 to 2024-10-12; accessed 2026-11-25
- Version/scope: Imperialism I; executable version unstated
- Evidence: player confusion report with community explanations; Full thread read; linked screenshots not inspected
- Reading note: A player cannot reconcile visible grain tiles with the transport total. Replies point to farm improvements and the terrain underneath the capital. This establishes a usability problem, not verified yield arithmetic.
- Use: Show the source tiles and development effects behind yields; do not hide the underlying capital tile
- Retrieval references: turn802416884view1, turn326947183view3

### EXT-05 — IMP1: Map keys and development strategies

- URL: https://www.gog.com/forum/imperialism_series/imp1_map_keys_and_development_strategies
- Author/source: GOG community discussion
- Document date: 2022 discussion; accessed 2026-11-25
- Version/scope: Imperialism I; map-specific opening prescriptions
- Evidence: community strategy discussion; Full page read
- Reading note: Compares province resource mixes, capital placement, town industrialization and importing materials instead of raw resources. Recommends particular aggressive openings; these are examples for test diversity, not mandatory gameplay.
- Use: Province summaries; town development explanations; choices among ports, rails and trade
- Retrieval references: turn287483608view0

### EXT-06 — Everything you ever wanted to know about courting minor nations and more (IMP1 and IMP2)

- URL: https://www.gog.com/forum/imperialism_series/everything_you_ever_wanted_to_know_about_courting_minor_nations_and_more_imp1_and_imp2
- Author/source: gnarbrag
- Document date: 2015-08-03; accessed 2026-11-25
- Version/scope: Explicitly compares Imperialism I and II
- Evidence: community rules/strategy explanation; Full page read
- Reading note: Explains consulates, embassies, subsidies, development access and intervention. It marks major differences between I and II; individual numerical or causal assertions require verification against the target game.
- Use: Diplomacy progression test; preserve information before accepting offers; avoid sequel-rule contamination
- Retrieval references: turn836611393view1

### EXT-07 — Imp 1, economic and diplomacy

- URL: https://www.gog.com/forum/imperialism_series/imp_1economic_and_diplomacy/page1
- Author/source: GOG community discussion
- Document date: 2017 discussion; accessed 2026-11-25
- Version/scope: Imperialism I
- Evidence: player advice and troubleshooting; Relevant thread contents read
- Reading note: Connects capital industry, provincial output, minor nations and naval protection. Players describe tension between economic development and military preparation. Useful evidence that these screens must explain shared constraints.
- Use: Economy-to-defense campaign fixture; rankings and status visibility
- Retrieval references: turn836611393view2

### EXT-08 — Ven’s Play-by-Play notes on Nigh On Impossible

- URL: https://www.gog.com/forum/imperialism_series/vens_playbyplay_notes_on_nigh_on_impossible
- Author/source: Veneteaou
- Document date: 2012-12-12 onward; accessed 2026-11-25
- Version/scope: Imperialism I; hardest difficulty; map key Sawash
- Evidence: community playthrough notes; Opening thread read; linked saved games and screenshots not retrieved
- Reading note: An explicit reproducible opening chooses a map key and nation, then evaluates capital access, nearby resources and worker support. Useful as a model for recording player intent and a fixture recipe, but not a verified replay for the reconstruction.
- Use: Named fixture recipe with rationale, map key, nation, difficulty and chosen actions
- Retrieval references: turn460906898view0

### EXT-09 — Town development (Imp1)

- URL: https://imperialism.fandom.com/wiki/Town_development_(Imp1)
- Author/source: Imperialism Game Wiki contributors
- Document date: not established; accessed 2026-11-25
- Version/scope: Imperialism I; separate comparison with II
- Evidence: community mechanics explanation quoting manual and adding derived timing; Page text read
- Reading note: Describes the relationship between connected provincial towns, province resources and capital factory capacity. Gives additional timing and capacity claims beyond the manual; those claims should be treated as hypotheses until measured.
- Use: Longer economic progression fixture; distinguish connection, production and delivery
- Retrieval references: turn287483608view1

### EXT-10 — README.TXT

- URL: https://imperialism.fandom.com/wiki/README.TXT
- Author/source: Strategic Simulations, Inc., as reproduced by Imperialism Game Wiki
- Document date: 1997-08-15 in document; accessed 2026-11-25
- Version/scope: Original release readme; compare installed target copy before elevating exact content
- Evidence: official-origin text via community mirror; Full page read
- Reading note: Documents manual errata and additional interface behavior: tutorials are short subject exercises; difficulty benefits changed; diplomacy offers expose world information; trade offers have recommendation and stock information; Great Powers cannot be invited to join an empire despite manual wording.
- Use: Errata register; tutorial fixture boundaries; decision context at turn interruptions
- Retrieval references: turn836611393view3

### EXT-11 — The Daily Imperialist: Imperialism I

- URL: https://archive.kontek.net/dailyimperialist.strategyplanet.gamespy.com/imp1/index.htm
- Author/source: Archived fan resource collection
- Document date: not established; accessed 2026-11-25
- Version/scope: Imperialism I section; archived resource links may be dead
- Evidence: resource catalog; Page read; linked utilities not downloaded or executed
- Reading note: Indexes a guide, scenario utilities and map editing tools. Useful for discovery and documenting the ecosystem, not proof that linked tools or downloads remain functional.
- Use: Optional later scenario tooling investigation
- Retrieval references: turn848961980view0

### EXT-12 — Imperialism: The Official Strategy Guide — bibliography

- URL: https://archive.kontek.net/dailyimperialist.strategyplanet.gamespy.com/imp1/strategy_guide/index.htm
- Author/source: The Daily Imperialist listing Michael Knight / Prima Lifestyles
- Document date: not established; accessed 2026-11-25
- Version/scope: Imperialism I; ISBN 0761510915; 240 pages listed
- Evidence: bibliographic reference only; Listing read; book content not obtained
- Reading note: Identifies a historical official strategy guide. It is a future reference lead, not content consulted during this research.
- Use: Optional deeper original-game reference if legally accessible later
- Retrieval references: turn848961980view1

### EXT-13 — Imperialism downloads

- URL: https://adistantmirror.com/imperialism-downloads/
- Author/source: A Distant Mirror
- Document date: not established; accessed 2026-11-25
- Version/scope: Clearly separate Imp1 and Imp2 sections
- Evidence: fan resource catalog; Page read; no game binaries downloaded
- Reading note: Lists the manual, scenarios, patches, utilities and save-backup tooling; some exact patch provenance is uncertain even in the catalog. Use as a locator, verify version and rights before bundling third-party files.
- Use: Resource inventory and future comparison tools; prefer supplied manual and user-owned assets
- Retrieval references: turn848961980view2

### EXT-14 — Let’s Play Imperialism — Episode 01

- URL: https://www.youtube.com/watch?v=czOJDn0heZg
- Author/source: kebzero
- Document date: 2016-05-21; accessed 2026-11-25
- Version/scope: Imperialism 1997 stated in description; exact executable version unknown
- Evidence: candidate visual reference; Search metadata/description verified; playback and transcript not inspected
- Reading note: First episode of a named Imperialism campaign playlist. Suitable for a later visual workflow audit after actual viewing; no frame-level claim is based on it here.
- Use: Original UI workflow reference lead
- Retrieval references: turn460906898youtube8

### EXT-15 — Imperialism gameplay (PC Game, 1997)

- URL: https://www.youtube.com/watch?v=u1cF-dzLQDo
- Author/source: Squakenet
- Document date: 2015-03-04; accessed 2026-11-25
- Version/scope: 1997 PC game as described; exact executable version unknown
- Evidence: candidate visual reference; Search metadata/description verified; playback and transcript not inspected
- Reading note: Description says it shows several rounds on a modern Windows system with original sound. Useful future UI comparison lead, with no mechanics verified from footage in this research.
- Use: Original UI, audio and turn sequence reference lead
- Retrieval references: turn287483608youtube11

## Further leads and access limits

- https://www.gog.com/en/game/imperialism — publisher/distributor storefront; current search retrieval lists manual and quick reference card among bonus content. Source ref turn287483608search0. Local agent can use the user-owned install’s readme, quick reference and asset files if available. This research did not acquire the card.
- https://imperialism.fandom.com/wiki/README11.TXT — patch readme lead; page could not be fetched. Do not claim its full contents were verified. Some quoted fragments appear on the Diplomacy and Transport wiki pages, which are not a substitute for the target installed readme.
- https://imperialism.fandom.com/wiki/Starting_a_game_of_Imperialism — targeted search excerpts were available, but page fetch failed. Use as a future lead rather than a fully reviewed source.
- https://gamefaqs.gamespot.com/pc/197614-imperialism/faqs/16042 — guide attributed to bored; page fetch failed in this run. The accessible Randtke mirror states v1.1.7 and contains matching text; do not count these as independent evidence.
- https://imperialism.fandom.com/wiki/Military_strategy_guide — discovered but full body not read; mixed Imp1/Imp2 categories require checking the exact section.
- Web access errors and dead historical links do not justify bypassing access restrictions. Preserve the title, URL, access status and next verification step instead.
- The user-supplied manual may be included in the handoff. Link external guides and provide original short annotations; do not bundle entire copyrighted pages or game binaries from download indexes.
