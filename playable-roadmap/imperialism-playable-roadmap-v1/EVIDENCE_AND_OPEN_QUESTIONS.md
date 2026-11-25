# Evidence and open questions

Research snapshot: 25 November 2026. The user-supplied screenshot/report is direct evidence of the current player experience. Private commits and tests are known through the relayed local-agent reports. This research did not open the private lab, operate the original executable, or rerun those tests.

## Evidence rules

- **Supplied documentation:** what the manual describes as intended behavior. Use printed pages, with PDF page offset+4. Release readme corrections and version differences can supersede a manual statement.
- **Official-origin text on a mirror:** useful release evidence, with provenance qualified until compared with the installed target file.
- **Inspected reconstruction source:** what that pinned implementation does or intends. Rust and reconstructed C++ agreement is not independent original-executable proof.
- **Measured reconstruction:** an observed test/run against the identified lab build and assets. A relayed claim stays reported until its evidence is checked.
- **Measured original executable:** actual target-version observation or differential test. None was performed for this research; video metadata does not qualify.
- **Community account:** strategy, interpretation or reported experience. Use it to identify cases and questions; verify rules independently.
- **Proposal:** a recommended product/engineering design. Acceptance thresholds and phase ordering in this plan are proposals, not historical game rules.

The register contains 36 records: the supplied manual,18 pinned source references,15 external resource entries, the user's observation and relayed local reports. Mirrored copies of a guide are not independent sources. Full external books/videos were not examined where marked as leads.

## Priority findings and discriminating checks

### Q01 - Capital placement was counted before the player decision existed

**Evidence:** User report/screenshot; manual p18; U03-U05 show validator, resource report and confirm/cancel.

**Conclusion:** The current human workflow failed. This is established without knowing whether the capital eventually has enough food.

**Action:** P1 must show nation/location, readable terrain and resources, collection footprint, both support figures, invalid reason, reversible inspection and a visible result. Compare a report with the same scoped post-placement local quantities. Do not compare it naively to a later stockpile after transport/consumption.

**Close with:** Agent browser evidence and assertions, then H1 judgement. Enlarging the existing political bitmap alone is insufficient.

### Q02 - Civilian recruitment proof used the Developer

**Evidence:** Local report says civilian_recruit:developer grew the roster. Manual pp23/28 excludes that unit from the University. U06 lists seven ordinary types and filters by capability. U07 is a generic order interface.

**Conclusion:** The result cannot count as faithful ordinary recruitment. It strongly indicates a missing player-facing legality restriction or a test intentionally invoking an internal path; the private implementation has not been inspected here.

**Action:** Inspect the gateway's catalog and validator, reject Developer from normal recruitment, enforce technology gates, and re-prove with an allowed specialist. Audit other enum-derived options.

**Close with:** One legitimate recruitment outcome plus rejection/no-mutation tests for Developer and a currently locked type. Developer acquisition belongs to the diplomatic reward path.

### Q03 - Normal industrial construction may be absent from the player interface

**Evidence:** Manual pp57-59 says Normal players construct initial industry. Screenshot shows several Capacity0 rows. That image does not identify every facility state.

**Conclusion:** Capacity0 must not be diagnosed uniformly as workforce or cash. Missing facilities are an ordinary initial game state that requires a construction workflow.

**Action:** Expose unbuilt/locked/built distinctions, recipes, construction/expansion costs and actual capacity.

**Close with:** A normal-game browser sequence that builds an appropriate facility and produces an item with accounted inputs.

### Q04 - Calendar display may be reading an internal term

**Evidence:** Screenshot turn1/year1914. U08 explicitly distinguishes diplomacy_year_term_raw from the calendar. U09 computes the visible year/season from economic_turn.

**Conclusion:** A mapping mistake is a strong candidate, not a confirmed private bug. The screenshot's setup provenance remains unverified.

**Action:** Trace the JSON field and renderer. If confirmed, correct the projection and label; do not modify simulation chronology to make the display plausible.

**Close with:** Random and scenario calendar comparisons against the intended source calculation, including season and turn indexing.

### Q05 - Training outcome was called opaque

**Evidence:** Local report says the result is in a retail blob; U10-U11 expose and consume typed population/labor observations.

**Conclusion:** Public upstream has an observation path. The private lab may still need an adapter endpoint; the supplied report does not prove the result was checked.

**Action:** Show skill bands, headcount, productive/committed labor and queued training; measure post-turn changes.

**Close with:** A legal training result visible in both UI and the core observations.

### Q06 - Fort/rail/depot labels remain a fidelity question

**Evidence:** Reports claim confusing label-to-effect mapping is original because both reconstructions agree. Manual pp94-96 instructs a Depot choice and shows depot completion. Capital already acts as depot/port (p45).

**Conclusion:** Reconstruction agreement alone cannot establish an intentional retail UI quirk. Symbol names or resource labels may have been inferred incorrectly. The province/city rebind fix remains a separate question from whether a new depot belongs at a capital.

**Action:** Trace button resource IDs, actual text, return values, work orders, charges/refunds and completion objects; observe the target executable if locally available. Use actual effect labels only after the mapping is understood.

**Close with:** A recorded mapping table and behavioral tests. Do not broaden or rewrite the existing capital patch merely to make a redundant depot-order test pass.

### Q07 - Advanced hull timing variation is not proved cosmetic

**Evidence:** Local report observes differing assignment boundaries and calls them display-only. Ship type/capability is a game-relevant value in upstream sources.

**Conclusion:** The cause is unresolved. Different polling moments or event sequences can explain observations without simulation nondeterminism, but that must be shown.

**Action:** Compare full initial runtime state, assets and exact commands/stops. Stamp responses with state revision. Find the first divergence; inspect whether a GET refresh or UI lifecycle step mutates state.

**Close with:** Repeatable capability transitions at equal boundaries, or a precisely classified remaining defect. Avoid “same seed” as the sole equality condition.

### Q08 - Empty GameData can be reproducible yet incomplete

**Evidence:** Local report says constructors use default data, so restore matches. Public frontend/asset setup uses the retail news catalogs. U15 identifies gameplay data loaders.

**Conclusion:** Matching empty data can support a narrow checkpoint equality claim while still omitting expected newspaper content. Constructor defaults alone do not define a complete playable session.

**Action:** Inspect the private boot and restore initialization. Load intended catalogs or preserve/validate their external identity without changing retail save semantics.

**Close with:** Meaningful content visible in actual news/technology events before and after restore, and the same intended catalog in replay runs.

### Q09 - Checkpoint exactness has a defined scope

**Evidence:** Reported v2 metadata preserves next-region identity; reported continuation now matches including new regions. Reported v1 keeps the retail-like counter reset.

**Conclusion:** Retain v2 as the exact lab continuation path. Do not relabel v1 equivalent. Current runtime proof remains reported until inspected locally.

**Action:** Preserve no-pending PlayerOrders restriction; document build/content/schema compatibility. A pre-capital reset is setup replay, not a v2 checkpoint exception.

**Close with:** Existing strong regression maintained when related code changes, plus browser save/load usability. Avoid an endless new audit of unrelated fields without a concrete risk.

### Q10 - Military recruitment and warship reachability remain open

**Evidence:** Local report has early limits0 and only seasonal militia growth; traders were produced, early warships were not.

**Conclusion:** Order surfaces and militia refresh do not prove recruitment. Starting shortages may be intended; lack of reachability could also expose missing industry, allocation, trade or capability controls.

**Action:** Trace the real constraint and resolve it through a lawful economic sequence. Use synthetic states only for isolated edge coverage.

**Close with:** Specific recruited regiment and built warship, their costs and locations, and player commands using them.

### Q11 - Trade choice and report were conflated

**Evidence:** Manual pp67-69; release README mirror also describes inspecting economic context during offers.

**Conclusion:** “Per-deal decisions in the Deal Book” is the wrong UI model. Offer Sheets are active decisions; the Deal Book is retrospective accounting.

**Action:** Preserve pending offers while inspecting stocks/cargo/world context, support lawful accept/decline/partial decisions, then reconcile the Deal Book.

**Close with:** Accepted, declined and partial outcomes at correct stages, without automatic stop-walker decisions.

### Q12 - Manual and release versions need reconciliation

**Evidence:** Mirrored1997-08-15 README documents difficulty/tutorial/diplomacy changes. Manual has internal page-reference and diplomatic-wording inconsistencies. One archived guide explicitly targets1.1.7; others omit version.

**Conclusion:** The manual is the strongest supplied requirements backbone, but not an infallible executable specification. Never import Imperialism II rules merely because a search result is prominent.

**Action:** Identify the installed target readme/executable/assets, record a rule conflict with source/version and resolve only the affected behavior.

**Close with:** A versioned errata note. Community recommendations remain optional strategic alternatives.

## Resource limits and next-use guidance

The supplied manual is included unchanged and indexed; the image is described rather than copied into the handoff. The external research is original summaries and links, not copied guide or forum archives. The source snapshot is pinned for reproducibility; the local agent must confirm its actual pin before adopting APIs.

The 15 external entries include strategy guides, discussion threads, an official-origin readme mirror, resource catalogs, an official-guide bibliography and two video leads. Access limits are recorded individually. The book text, video footage, downloadable game files and linked saved games were not acquired or used as runtime evidence.

Historical attachment names from earlier messages were available as metadata, but their current bytes were not needed for this plan and are not represented as audited source files. The checked-out private repository is the authoritative location for implementation reconciliation.
