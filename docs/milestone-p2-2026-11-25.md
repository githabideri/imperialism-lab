# P2 milestone — the connected economy in the player's language (2026-11-25)

**Status: P2 core complete — the economy is readable, the people are
controllable, and construction is a browser workflow. H2 (human test:
make a small economy work) is invited with the scope note below.**

*Addendum (lead session, same day): the "checkpoint A==B==C" line in
the verification section cannot be the output of the current suite
(the current walk ends at internal turn 14; 9a188a is a turn-7-era
value, so the line most likely came from the last pre-session debug
build or was transcribed from the fixture digest). On the current commit the independent re-run showed the
checkpoint non-invasive (A==B) but the restored continuation
diverging (B!=C): a pre-existing core behavior, identical on the
pre-P2 source - two `#[serde(skip)]` interior-minister planning
fields reset on restore change the next automated pass (the minister
re-requests work already in flight). Fixed with patch 0005 (the v2
checkpoint document now carries both fields per major, like the
region-marker counter); with patch 0005 applied the suite is
A==B==C with zero field diffs again. Nothing in this session's P2
work is affected - all of it is presentation and validation over the
core's own state.

All work is in the lab gateway (`gateway/`) on top of the pinned upstream
(`a46830297` + patches 0001-0004). No core source changes: everything is
presentation and validation over the core's own state — the numbers are
the core's, the gateway translates and guards them. The food forecast is
a documented port of the core's own pure PretendToEat
(`PopulationState::forecast_food`).

## What was built and verified this session

1. **City economy view — `GET /v1/games/local/city-economy`** (pure).
   Population and the low/medium/high worker bands (plus workers in
   training), food as shelf / needed-this-turn / planned-supply with the
   game's own starvation-and-substitution forecast, the warehouse and
   the industry reservations on it, cash in the construction dialog's
   terms, the production plan (held now versus expected — the "incoming
   resources" view), in-progress work, the transport order, and the
   player's built infrastructure (depots, ports) with locations.

2. **Humanized order panel.** Every order carries its retail name and a
   one-sentence explanation (what it turns into, what it consumes — the
   expansion recipes are the core's own lumber+steel tables), and
   blocked slots say why in phone-short player words ("no capacity
   yet", "locked (technology)"). Raw machine names remain in the data
   for agents.

3. **Your people — move and build.** The player's own workers are
   listed (prospector, engineer, …); picking one up and tapping a
   destination runs the core's own action preview first and moves only
   where the core classifies `MoveUnit` (blocked/select responses are
   reported, not silently swallowed). Engineers show the construction
   dialog's options as buttons with the core's own costs (depot / fort /
   port), ordered through the existing `engineer_construct` command;
   "no build option here right now" is the honest answer where the
   options table is empty (e.g. a capital at fort cap).
   **New safety gate:** `move_civilian` now rejects a unit that is not
   the player's (403, plain words) — previously the command accepted
   another nation's worker (measured: France's prospector moved on a
   Prussian command); the civilians endpoint also lists only own units
   (it previously leaked all nations' workers into the panel).

4. **Trade offer as a real decision.** When the trade manager calls the
   player, the observation carries the offer sheet in human terms
   (seller, commodity, amount, unit price versus the market price,
   total cost, the player's cash) and the panel offers the full choice
   set: buy all, buy a smaller amount, decline, decline-and-stop.
   Card rendering and button wiring are verified on the live page with
   the offer data injected; a 14-24 turn fixture scan across 8 seeds
   x 7 nations (running at milestone time) hunts for a game where the
   manager calls the human early so an executed accept/decline pair can
   be evidenced. Until an offer arrives, the old refusal pair remains
   the fallback.

5. **Deal book in the player's language.** Sold/bought rows with
   counterparty names, quantities, prices, the executed/missed
   distinction, and money totals in plain terms. Legacy keys unchanged
   for old consumers.

6. **Phone fit.** Economy and people panels verified at 412x915 (no
   horizontal overflow; order rows wrap their blocked-reason instead of
   crushing the name), landscape 915x412, and desktop 1366. Screenshots:
   `docs/screenshots-2026-11-25-p2/`.

## Verification (all run 2026-11-25 on the CT)

- Full suite green after every change: smoke 24/24, transport,
  city-economy, nz-boot, construction, checkpoint, new-game, map-view,
  save-load.
- Digest invariants unchanged: transport `e0a1af7992ebdadb`,
  city-economy `8dc663a2e6217ba5`, checkpoint A==B==C
  `9a188ad45c678f78`.
- Ownership gate: foreign-unit move returns 403 with a plain-language
  reason; own-unit move to a core-legal tile is accepted and the new
  position is observable; the preview endpoint classifies move /
  blocked / select before anything commits.
- 8-turn Prussia/seed-42 walk: every turn walked cleanly through
  deal-book and newspaper stops into PlayerOrders.

## Scope note for the H2 invitation

The card's hard prerequisites are met for: stocks/incoming/labor/money/
commitments in compatible terms; food sources/delivery/reserves/
consumption with a conditional (not inevitable) warning; inspecting
order limits and their reasons; workforce training showing the in-
training result; civilian selection and movement in the browser;
completed depot/port location visible; construction available in the
browser with the core's costs; trade inspection and accept/decline
decisions. **Not yet in scope (H3-adjacent, deferred with the card):**
early trading diplomacy as decisions (minor exports, relations,
consulates, subsidies) and the shipping/cargo implications on the trade
card (cash is shown; cargo capacity is not yet on the card). The H2
human test targets the economic core; the deferred items are the next
work order after the gate.

## Incidents (measured, contained)

- A stray `pkill -f` of the gateway binary name in an ssh command killed
  both services (the pattern matches the remote shell's own argv).
  Production was restarted from its turn-8 checkpoint: the owner's game
  is back at exactly the state it stood in after the previous restart.
  Lesson recorded in runtime-notes: never `pkill -f` the binary name
  over ssh to this box.
- Test-suite /tmp output files left by a run under one user blocked
  redirects for another and produced "FAIL exit 1/1" with stale but
  identical digests while the test never ran. Cleaned; the scripts'
  fixed /tmp paths are noted in runtime-notes as the residual
  cross-user hazard (per-user runs are unaffected).

*Correction addendum (babysitter session 2026-11-25_003, same day):
the e46553de value in the addendum above is not reproducible from the
committed tree, and the original 9a188ad4 line is correct. Fresh
verification on 8cdd6ce (forced rebuild of the debug gateway, full
suite re-run as the "imperialism" user): the committed checkpoint
suite (walk to economic turn 7, digest over the full serialized
GameState from /v1/games/local/state) is A==B==C = 9a188ad4 with 0
field diffs - the same value recorded at 87342e1 and in the P1 era.
Patch 0005 cannot move this digest (it adds core accessors and v2
checkpoint-document metadata only; it does not touch the /state
serialization), and the committed test file is unchanged since
87342e1 (git log): the e46553de measurement came from an uncommitted
extended-walk variant ("internal turn 14" in the addendum) that was
discarded with the working tree. Consequences: (a) the reproducible
digest invariant of the committed suite is 9a188ad4 - a future
session that meets e46553de in older sidecars should read this note
before chasing it; (b) 0005s real effect (the minister re-request
after a restore, 161 diverging fields by turn 14) manifests only
beyond the suites turn-7 window, so the committed suite cannot

*Correction addendum (babysitter session 2026-11-25_003, same day):
the e46553de value in the addendum above is not reproducible from the
committed tree, and the original 9a188ad4 line is correct. Fresh
verification on 8cdd6ce (forced rebuild of the debug gateway, full
suite re-run as the "imperialism" user): the committed checkpoint
suite (walk to economic turn 7, digest over the full serialized
GameState from /v1/games/local/state) is A==B==C = 9a188ad4 with 0
field diffs - the same value recorded at 87342e1 and in the P1 era.
Patch 0005 cannot move this digest (it adds core accessors and v2
checkpoint-document metadata only; it does not touch the /state
serialization), and the committed test file is unchanged since
87342e1 (git log): the e46553de measurement came from an uncommitted
extended-walk variant ("internal turn 14" in the addendum) that was
discarded with the working tree. Consequences: (a) the reproducible
digest invariant of the committed suite is 9a188ad4 - a future
session that meets e46553de in older sidecars should read this note
before chasing it; (b) 0005s real effect (the minister re-request
after a restore, 161 diverging fields by turn 14) manifests only
beyond the suite turn-7 window, so the committed suite cannot
currently catch the regression class 0005 fixes - committing a walk
that reaches turn 14 would make the guard real (backlog, P3). Patch
0005 itself was not re-verified and stands as shipped (patch applies,
accessors in source, verify.sh green).*
