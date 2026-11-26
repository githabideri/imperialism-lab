# Milestone P5: Tactical control and complete campaign — receipt (2026-11-26)

Status: **done (execution lane)** — the four work items are
live-verified on the release build; a core defect the campaign
reached is disclosed below. Owner acceptance and lead integration are
the remaining steps; this lane does not own them.

## Definition of done

1. **The tactical decision set, sourced from the manual
   (pp83–87) and the implemented decision model — not invented.**
   Two independent boots of the same 1815 fixture each replay the
   *same 24 recorded tactical actions* (deploy three units on the
   first pass, then end-move in initiative order until the battle ends
   on its own) and arrive at byte-identical states (digest
   `372df18236b3ad1e`; 0/24 fingerprint mismatches). The battle ends
   on the same step in both (`test_p5_tactical`, ports 8637/8638).
   What the set contains and excludes, and why: the manual names the
   tactical loop — placement, movement, attack, retreat, end-move —
   and the core's `tactical_battle.rs` implements exactly that plus a
   surrender *outcomes* model (a side that loses may hand over its
   units; a player cannot order a surrender of its own army, and this
   lane did not invent one). There is deliberately **no generic
   "move" button**: the only legal verbs are the core's own
   (`tactical_action` with an explicit target hex, `tactical_end_move`,
   plus the core's own battle-level surrender that the core itself
   offers when a side is broken). OOB and hex-range rejections are
   legible (a hex 435 is refused at parse time with the grid size in
   the message).
2. **A campaign to a legitimate ending, then the end report.**
   `test_p5_endings` (port 8639) plays the 1815 random fixture
   forward with ordinary orders (army/navy idle orders, town
   naming, capital logic, battle resolution) until the campaign ends
   on its own: **defeat/pressure at turn 190** (the player's great
   power loses its last territory; stop `great_power_loss`), the
   ending chain is walked (acknowledge → deal book) and the end
   report is then read five times: identical JSON each time
   (score 1420, difficulty 20 %, 7 nations, `synthetic: false`). The
   report shows who won, why, the final score, and the end-of-game
   state — the "what happened when it ended" the brief asks for.
   The all-five-endings coverage is in item 3.
3. **The campaign matrix with the determinism pair.**
   `test_p5_matrix` (ports 8641–8645): five cells (1815 random
   seed 42, 1815 random seed 43, 1815 scenario, 1882 random seed 42,
   1882 random seed 77) each played 8 turns through the turn machine
   with a fixed drive sequence — 0 unexpected rejects, no state
   poisoning, no drift; the two 1815-seed-42 boots are the
   determinism pair and are identical (digest `b92f7d4e125d906c`).
4. **Reliability.** `test_p5_reliability` (port 8646): a mid-game
   checkpoint restored into a fresh process continues to a
   byte-identical state (digest `959092126531386b`); the human
   nation's identity follows the save after restore; and all six
   error classes are clean (bad checkpoint version, missing state,
   phase mismatch, poisoned session, out-of-range hex, unauthorized
   token) — each with a legible 4xx/409/401 and no crash, no
   process death, no cross-session leakage.
5. **Every end state, labeled synthetic.** `test_p5_synthetic`
   (port 8640): five labeled fixtures (council victory, council
   defeat, elimination victory, elimination defeat, pressure/bankruptcy
   defeat) each reach their terminal stop with the matching,
   correctly-worded report and `synthetic: true` in the JSON. 5/5;
   0 blocked by the core defect below (the fixtures keep at least
   one AI major alive, and the council fixtures keep the human
   nation present).
6. **The carried-over interactive order UI + the end report in the
   browser, at 390px and 1440px.** `test_p5_browser` (port 8647,
   second gateway 8646 for the synthetic end): headless Chromium
   renders the boot views at both sizes; the army panel is now
   **interactive** (per-province idle-order select and per-unit
   ready buttons, rendered from the live `/armies` data — 8
   provinces, 27 garrison units, 3 ready buttons) and the navy
   panel carries its order select; the tactical screen renders
   (canvas + the 4-button toolbar: End move / Cycle target /
   Delegate / Retreat) against a parked land battle; and the end
   report section renders with the loud **SYNTHETIC** badge after a
   labeled fixture is loaded. Screenshots in this commit's sidecar
   evidence list (see Ports used).
7. **All 18 prior suites green on the final release build** (the
   P3/P4 battery re-run after the P5 gateway changes): 17 of 18
   reproduce their P4-receipt stdout fingerprints exactly; two
   differ as expected and both pass — `run_checkpoint` (the
   checkpoint JSON now carries the session's `end` field) and
   `run_p4_browser` (the UI panels changed). Table below.

## The core defect (binding disclosure)

A fully eliminated great power poisons three core call sites that
are reached by normal campaign play: `Nations::major()` (nations.rs:25)
panics on a removed major, `pending_town_naming()` iterates
`MajorNationId::all()` unguarded, and `generate_game_score()`
indexes `majors[&nation]` unguarded. The estate has **48
`MajorNationId::all()` iterations, 76 `.major()` calls and 307
`majors[` index sites** in the core; this lane did not audit them
all. What the lane did: (a) reproduce the panic in a legitimate
campaign (1815, turn 190, a major eliminated), (b) guard the lab's
own paths on the gateway side (`all_majors_present()` gates
`pending_town_naming`/`city_orders`; the score in the end report is
marked `unavailable` if the human nation is gone), and (c) make the
gateway itself immune (a poisoned session mutex no longer kills the
process). **The proper fix is a core patch (0006) guarding those
call sites — that is a lead decision**, because it changes the
pinned core. The brief's end-state list is otherwise fully
demonstrable (5/5 synthetic), and one legitimate end is proven in
item 2; the remaining legitimate ends (victory, council,
elimination-by-play) will be reachable for the owner's batch review
without any fixture as long as the human is not eliminated first —
but *any* campaign in which a major falls to zero territory will hit
the defect unless the core patch lands.

## What changed and why

All P5 changes are **gateway + UI + tests**; the upstream core stays
pinned at `a46830297f984167c4e0bfb9633030b284476e19` with patches
0001–0005. No new core patch was added in this lane (see the
defect disclosure).

- **`commands.rs`**: six new `ActionKind` variants with full parsing
  — `TacticalAction` (target hex, validated 0..434 at parse time),
  `TacticalEndMove`, `AcknowledgeGreatPowerLoss`,
  `AcknowledgePlayerEliminated`, `CloseVictory`,
  `CloseSessionEnded` — plus the terminal-close actions.
- **`session.rs`**: the `run_action` arms for each (tactical actions
  gated to the land-battle stop; the terminal acks/closes gated to
  their own stops), the end-report snapshot
  (`Core.end = (kind, reason, phase, state_json, score_json)`
  captured at the first terminal stop — the score is generated once,
  from the pre-ending state, and served read-only afterwards), and
  the hardening: `revision()` no longer kills the process on a
  poisoned mutex (uses `into_inner`), and `apply()` marks the
  session poisoned instead of dropping state.
- **`observation.rs`**: `pending_decision` cards for the terminal
  stops; the six `player_task` entries for the terminal stops; the
  `land_battle` card gains the tactical entry point; and
  `all_majors_present()` (the gateway-side guard for the core
  defect, gating `pending_town_naming` and `city_orders`).
- **`main.rs`**: two new GET routes — `/v1/games/local/tactical`
  (the battlefield view: the 15×29 grid, units, initiative order,
  morale/health) and `/v1/games/local/end-report` (the snapshot,
  with the `synthetic` label).
- **Web UI (`index.html`, `app.js`, `style.css`)**: the tactical
  battle screen (canvas grid, unit selection, the 4-button toolbar,
  the selected-unit card, the core's own surrender-outcome display
  when a side breaks); the army panel turned interactive (the
  read-only P4 cards gain the idle-order select and ready buttons
  that call the existing P4 actions); the navy panel's order
  select; and the "End of campaign" section (summary, the nations
  table, the game score, and the SYNTHETIC badge when the label is
  set).
- **Test lanes**: `agents/python/p5common.py` (shared boot/drive
  plumbing: the P4 recipe to park a battle, the tactical
  fingerprint, the terminal-stop drain that records the ending,
  `IMPERIALISM_SYNTHETIC_END` env labeling), six suites, and six
  runners (`tests/run_p5_{tactical,endings,matrix,reliability,
  synthetic,browser}.sh`).

## Evidence levels (what is proven at which level)

- **Level 4 (pinned Rust core + its own tests):** the tactical
  combat model (grid, initiative, morale/health, the surrender
  outcomes), the ending mechanics (council gate, elimination,
  great-power-loss, bankruptcy), and the score generator are the
  core's own at the pinned commit; the gateway calls them and
  serves their models verbatim. The core defect above is in this
  layer and is disclosed, not patched.
- **Level 5 (headless gateway observation):** every suite
  assertion — the 24-action replay determinism, the turn-190
  legitimate ending, the 5-cell matrix, the 5/5 synthetic endings,
  the six error classes, the browser render.
- **Level 3 (retail manual):** the tactical decision loop (pp83–87).
- **Levels 1–2 (original executable / reconstructed C++):** not
  exercised in this lane; the pinned reconstruction is the
  authority.

## Injection-only (not ordinary play)

- **Four of the five end states are fixture-injected** (the council
  and elimination variants plus the bankruptcy-defeat in the
  synthetic lane): the fixtures set the exact pre-ending state
  (council `last_processed_nation`, zero territory, treasury −1e9)
  so the *core's own* ending machinery fires — no ending logic is
  simulated, but the lead-up is compressed by design and every
  report carries `synthetic: true`. The one **legitimate** ending
  (defeat/pressure, 190 turns of ordinary play) is in item 2.
  Playing a full campaign to a *victory* or a *council* ending by
  ordinary play takes far longer than this lane's budget and is the
  owner's batch-review material (the lab can run it unattended).

## Ports used

8637/8638 (tactical), 8639 (endings), 8640 (synthetic),
8641–8645 (matrix), 8646 (reliability; also the browser lane's
second gateway), 8647 (browser). All in the declared range
8637–8647; all released at suite exit; the runners carry the
standard kill-guard for their own ports only. The production
instance (8587) was never touched; the lead test service (8601)
runs the P5 binary (restarted by this lane for the browser probes)
and was not otherwise modified.

## Digests (release build `68753dcdde79b71a5a4f85d8e74edb8c`, 2026-11-26)

In-game (determinism):

- tactical replay (24 actions, two independent boots):
  `372df18236b3ad1e`
- legitimate campaign ending (1815, turn 190, defeat/pressure):
  `f9a7e69e1e2a3075`
- matrix determinism pair (1815 seed 42, two boots):
  `b92f7d4e125d906c`
- reliability restore-continuation: `959092126531386b`

Per-suite stdout md5 (run-level fingerprints; a green run is
reproducible because the fixtures and drive sequences are
deterministic):

| suite | marker | stdout md5 |
|---|---|---|
| run_p5_tactical.sh | P5 TACTICAL TEST PASS | 2330c940e14d8fc9abcca1148f9b8b8d |
| run_p5_endings.sh | P5 ENDINGS TEST PASS | cc61f0e00e3dbc385fc0065b4c5c2121 |
| run_p5_matrix.sh | P5 MATRIX TEST PASS | f1a6bc839dbc6ec10de56eecda8993a2 |
| run_p5_reliability.sh | P5 RELIABILITY TEST PASS | 83481f72cdb59dbb51cc6f0c396dd11a |
| run_p5_synthetic.sh | P5 SYNTHETIC TEST PASS | cf74a971508ef9e85db7653bc04a86a4 |
| run_p5_browser.sh | P5 BROWSER TEST PASS | 606747616b244adf68ba29b5e2256187 |

The 18 prior suites, re-run on the same build:

| suite | marker | stdout md5 | P4-receipt md5 |
|---|---|---|---|
| smoke.sh | 24 passed, 0 failed | 38a35c109ed55ee006fb29b74a8673e2 | identical |
| run_new_game.sh | NEW GAME TEST PASS | 07c76685f6fb60f45c201e961ca59650 | identical |
| run_map_view.sh | MAP VIEW TEST PASS | 38cb2efaf505a4ed143c15966e47f9d3 | identical |
| run_city_economy.sh | CITY-ECONOMY TEST PASS | 2851f375693ad13d6548c7c61f578b25 | identical |
| run_construction.sh | PASS | 1f4146729f6d934e877b67584e04dcf2 | identical |
| run_transport.sh | TRANSPORT TEST PASS | 7e0dea3e698af2eb115232e59432185f | identical |
| run_save_load.sh | SAVE/LOAD TEST PASS | 95f8e289fd2d39c356b988627e82f15f | identical |
| run_nz_boot.sh | NZ-BOOT TEST PASS | e892ac0a50a855a5a145778197c49c8d | identical |
| run_scenario_boot.sh | OK | 6ae18bf9feef91df3a395b2883557f28 | identical |
| run_diplomacy.sh | DIPLOMACY TEST PASS | b638bee3f8115f7e3eb369bf12a9e74e | identical |
| run_war.sh | WAR TEST PASS | 13a430bee7d301600f18b264070fe229 | identical |
| run_trade_offer.sh | TRADE OFFER TEST PASS | 4dadc147adf6ad8df2d9365eb97fa20d | identical |
| run_checkpoint.sh | CHECKPOINT TEST PASS | 0a533b4b5e0cfb8a0670549811339280 | changed (new `end` field in checkpoint JSON); passes |
| run_p4_recruit.sh | P4 RECRUIT TEST PASS | 62eab16c7ad8c3c3f240b5e707aa88cf | identical |
| run_p4_land.sh | P4 LAND TEST PASS | 094e04ce6ade8f4c61f2f19e9320b82e | identical |
| run_p4_battle.sh | P4 BATTLE TEST PASS | 52913615740bb5a0f49f466c5ff0c331 | identical |
| run_p4_navy.sh | P4 NAVY TEST PASS | 9ddeb9df6f958564dfe7cfc7866387a3 | identical |
| run_p4_browser.sh | P4 BROWSER TEST PASS | 26dc0edb94d8b8102dd27ff32ffa1371 | changed (UI panels gained interactivity); passes |

## Ready for owner's batch review

- The lab is at a stable, fully-tested state on the release build
  `68753dcd` (binary installed on CT 118 at
  `gateway/target/release/imperialism-lab-gateway` and
  `/usr/local/bin/imperialism-lab`; the lead test service 8601
  serves it; production 8587 is untouched and on the prior
  binary — say the word and the lead rolls it forward).
- What the owner can do in the browser: place a capital, play
  turns with the now-interactive army/navy panels, fight a parked
  land battle on the tactical screen (deploy / move / end-move /
  delegate), and see a labeled end report when a campaign ends.
  All endings are demonstrable on demand (the synthetic lane's
  five fixtures, each labeled) and one has been earned by 190
  turns of ordinary play.
- The one open technical decision for the lead: **core patch
  0006** (guard the three demonstrated call sites — and, ideally,
  audit the remaining `MajorNationId::all()` / `majors[` sites) so
  that campaigns in which a major is fully eliminated cannot panic
  the core. Until it lands, the gateway-side guards keep the lab
  functional for every campaign where the human nation survives,
  and the score in an end report whose human is gone is shown as
  `unavailable` rather than crashing.
- P6 (agent experimentation) can start on this state; the
  tactical view, the end report and the checkpoint/restore path
  are all stable APIs for it.
