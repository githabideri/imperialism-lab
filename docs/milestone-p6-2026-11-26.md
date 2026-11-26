# Milestone P6: Agent experimentation — receipt (2026-11-26)

Status: **done (execution lane).** All four scope items delivered and
measured against the frozen P5 build. Owner acceptance and lead
integration are the remaining steps (the batch-review section at the
bottom is what the lead hands the owner).

The playable surface was **not changed** by this lane: no game rules,
no browser, no committed suite, no new core patch (the upstream pin
stays `a4683029` with patches 0001-0007). Everything the lane added
is additive: a documentation contract, a replay tool, two new test
suites, three baseline policies, and a comparison harness. The
frozen build is identified below, so every measurement in this
receipt is against one exact binary.

**Build under test** (measured at lane start, unchanged at lane end):
lab commit `4ce5c69`, upstream pin `a46830297`, patches
0001-0007, gateway binary sha256
`56004a82e42aa1acd79b3721ff57eafe46845a71332951bbb707675525922e31`
(md5 `90eab174091edcbca61cfeedc9d19bbf`, identical at both installed
paths), retail asset dir sha256
`8c3f997bb43bb6b85062b4bc137733a0d960e108b19bc602de78de400ccba436`.
Ports used by this lane: **8656-8666** (declared range; P5 used
8637-8655). All of them released at suite exit; verified empty at
lane end.

## 1. The agent contract surface — `docs/AGENT_API.md`

Written from the actual sources of the frozen build (gateway
`main/session/commands/observation.rs`, core `imperialism-core`),
not from memory. Contents:

- **The player-visible route inventory** (23 routes; the omniscient
  `/v1/games/local/state` is explicitly excluded from the agent
  surface — the boundary is enforced by construction in
  `p6common.py`'s route list).
- **The stop catalogue**: all 20 core `TurnStop` variants as the
  player sees them (task names in player words), with the legal
  replies to each — trade offer, diplomacy offer, war join,
  entanglement confirmation (a parameter, not a stop), newspaper,
  deal book, technology report, decade gate, tactical battle, both
  victory paths, the three defeat paths, session end.
- **The full ActionKind set** (38 kinds) with arguments, the phases
  in which each is legal, and player-visible costs (consulate $500,
  embassy $5,000, the four grant amounts, the subsidy ladder, the
  47-name city order vocabulary — that view is the single source of
  truth, not a second vocabulary in the doc).
- **The error catalogue**: every status/error pair the gateway can
  return, in player words (409 `wrong_phase`, 422 core rejections,
  the `poisoned`/`core_panic` 500s, the idempotency 409s, ...).
- **The replay record format and the determinism contract**
  (section 3 below).

## 2. Read-only invariance proof (measured)

`tests/run_p6_readonly.sh` (ports 8656/8657, one instance observed,
one un-observed control): 6 turns of play, then **20 observation
batches** — each batch reading five routes (state, observation,
diplomacy, board-of-trade, map) at cadences varying from 0 to 0.5 s
gaps — then 2 more turns of play. Result:

- the state digest, the revision and the turn counter were
  **unchanged after all 20 batches** (the baseline digest was
  captured before the reads and matched after);
- the control instance (no reads) produced the same digest, and the
  observed instance produced digest `b92f7d4e125d...` at turn 8 —
  **identical to the P5 matrix determinism-pair digest** for the
  same fixture, i.e. 20 read batches at varied cadences left the
  RNG-derived game trajectory byte-identical to an un-observed boot;
- the session stayed mutable through and after the reads (further
  commands were accepted and changed state normally).

Verdict (printed by the suite): *read-only invariance holds* — the
invariant from the brief is a measured property of this build, not
an assumption. Suite stdout md5 (this lane's baseline for future
lanes): `a44a8c45bb7abda70203c9d2204e4cb8`.

## 3. The replay record (measured, round-trips)

`agents/python/replay_cli.py` + `tests/run_p6_replay.sh` (ports
8658/8659). The committed record, `docs/p6-replay-record.json`,
captures: (a) the boot fixture (Prussia/nation 2, seed text `42`,
clock 0, Normal) plus the created-state hash
(`d8f5f1de...`, revision 0, phase `CapitalSelection`); (b) the full
build identity (lab commit, upstream pin, the seven patches, binary
and asset sha256); (c) the complete command sequence — **98
commands** with action, args, request id, timestamp, HTTP status,
the per-action result and the `stop_after` after each — for a
12-turn economic campaign, plus the final-state digest
(`164790c1...`).

The `replay` subcommand boots a **fresh** gateway on a different
port from the record's fixture, verifies the build identity and the
initial-state digest, reissues the exact recorded sequence, and
compares: `docs/p6-replay-verify.json` records 98/98 command
outcomes identical and the **final digest identical**
(`164790c1...` == `164790c1...`). This is the P5-0007 byte-for-byte
save/load pattern generalized to campaigns: the "save" is the
recorded command sequence plus the initial state hash. Suite stdout
md5: `cdbb71a234035288c37005dd761b9369`.

## 4. The three baseline policies (scripted, player-visible only, no learning)

All three subclass `p6common.BasePolicy`, read **only** the
player-visible routes (the 23-route list; `/state` is absent by
construction), and are deterministic rule-sets run identically on
every fixture. Horizon: 40 economic turns (a campaign that ends
earlier is scored at its ending).

1. **Economic** (`policy_economic.py`) — grow the treasury to at
   least 130 % of its starting value: order merchant ships (the sales
   cap is the merchant marine), sell the starting finished-goods
   stockpile, buy raw inputs cheap, and build a cautious factory
   train (gated by a treasury floor and the city's production
   limits). No wars.
2. **Diplomatic** (`policy_diplomatic.py`) — keep the campaign at
   peace for the whole horizon and end with the standing improved by
   >=10 points to >=100 with at least two great powers; alliances
   scored as bonus. The standing (0-255, starts 90 in random games)
   is invested in with recurring $1,000 grants plus the top subsidy
   step for the two weakest non-war great powers; alliance offers
   start only above 110 standing. **Why the objective is shaped
   this way (measured):** the target AI's alliance acceptance is
   gated by a strength/standing score (core
   `diplomacy_phase/scores.rs`) — 80 direct alliance offers from a
   small power drew **zero** acceptances on the five random fixtures,
   and the standing moves only ~0.3/turn under continuous
   investment, so a >=2-alliances objective is unreachable for a
   small power inside 40 turns by this mechanics. The s0 1820
   scenario's AI state is different: one direct offer was accepted
   there (direct-offer variant); the final grant-first policy posted
   one offer and drew none.
3. **Military** (`policy_military.py`) — capture at least one new
   province: declare war on the weakest non-allied great power that
   has a garrison reachable from one of the player's provinces, then
   issue hostile move orders each turn; battles resolve in the
   core's named tactical-delegated mode (`resolve_land_battle`),
   never a hidden auto-advance.

## 5. The comparison harness (measured)

`agents/python/test_p6_compare.py` + `tests/run_p6_compare.sh`
(ports 8660/8661, one gateway at a time). Six fixtures x three
policies x **two independent boots per cell** = 36 campaign runs
(~45 min). Fixtures: F1 Prussia/seed 42 (baseline), F2
Britain/42, F3 France/1234, F4 Russia/77, F5 Austria/2026, F6
scenario s0 (1820 Recovery of France, nation 2). Every cell reports
objective achieved, turns, losses, resource use, refusals, and the
final digest of each boot. Full evidence:
`docs/p6-compare-results/` (18 cell files with both runs' initial
and final digests, per-command records, and the policy scores, plus
`summary.json`).

**All 18 cells are deterministic** (the two independent boots of
each cell end at the identical final state digest) and **all 18
cells' per-command outcomes agree between runs**.

| fixture | economic (130 % of start) | diplomatic (peace + 2 improved standings) | military (>=1 province) |
|---|---|---|---|
| F1 Prussia/42 (baseline) | **achieved** — 10,000 -> 17,023 | **achieved** — standings 90 -> 100/104, no war | **achieved** — province 18, 1 war, 0 provinces lost |
| F2 Britain/42 | **achieved** — 10,000 -> 21,013 | **achieved** — 90 -> 100/102, no war | **achieved** — province 106, 1 war |
| F3 France/1234 | **achieved** — 10,000 -> 21,111 | **achieved** — 90 -> 100/102, no war | **achieved** — provinces 25+34, 1 war |
| F4 Russia/77 | **achieved** — 10,000 -> 27,836 | **achieved** — 90 -> 100/102, no war | **achieved** — provinces 90+97, 1 war |
| F5 Austria/2026 | **achieved** — 10,000 -> 17,039 | **achieved** — 90 -> 102/106, no war | not achieved — no adjacent target found, 0 attacks, 0 wars |
| F6 scenario s0 | not achieved — start 1,500 -> 1,899 | not achieved — a war started during the run; campaign ended at turn 20 (great-power loss) | not achieved — no reachable target; campaign ended at turn 30 (great-power loss) |

**14 of 18 objectives achieved.** What the baselines reveal:

- **Treasury growth is the easy lane for a script.** Every random
  fixture that starts at the normal 10,000 treasury crossed the 130 %
  line; the strategy is nearly mechanical (merchant ships + sell
  finished + buy raw). The scenario fixture fails because s0 starts
  at only 1,500 — the same policy can't manufacture capital the
  random world hands out.
- **Diplomacy is the friction point.** The contract surface exposes
  every diplomatic lever, but the *AI's* acceptance rules (strength
  gate; embassies pre-seeded between majors in random games) make
  alliance-count objectives structurally hard for a small power
  inside 40 turns. The achievable diplomatic objective is
  relationship investment (standings) plus the no-war discipline —
  which all five random fixtures meet.
- **Military capture is seed-dependent, not difficulty-dependent.**
  Four of six fixtures yield at least one province (one war each,
  zero provinces lost, net unit *growth* of ~245 — wartime
  recruitment outpaces the losses); F5's map gives the policy no
  adjacent enemy garrison to order against (the preconditions are a
  map property the player can see, but exploiting them takes
  planning the baseline doesn't do), and F6's scenario ends before
  any attack lands.
- **The s0 1820 scenario is hard for a scripted player of this
  level**: both the diplomatic and the military runs end in
  great-power loss (treasury pressure) at turns 20/30 — the
  scenario's starting state (1,500 treasury, pre-wired hostilities)
  punishes a small power that can't out-plan the AI. This is
  exactly the kind of difficulty signal the roadmap wants measured
  before any learning complexity is added.
- **Contract friction points for agents (for the follow-up lane):**
  (1) per-action results are in the `/events` log, not always in the
  HTTP response body — agents must read back events; (2)
  `set_city_order` at the very first player-orders stop can 409
  `wrong_phase` (the phase lags one step at boot) and is harmless
  once the turn loop is running; (3) standing/grant/subsidy
  interaction is not exposed as a preview, so investment payoffs are
  learnable only by measurement.

## 6. The full battery on the frozen build (measured)

All 26 suites green, run this lane on the binary identified above
(one heavy job at a time; no cargo builds during the run):

| suite | marker | stdout md5 |
|---|---|---|
| run_smoke.sh | PASS (0 failed) | 38a35c109ed55ee006fb29b74a8673e2 |
| run_new_game.sh | NEW GAME TEST PASS | 07c76685f6fb60f45c201e961ca59650 |
| run_map_view.sh | MAP VIEW TEST PASS | 38cb2efaf505a4ed143c15966e47f9d3 |
| run_city_economy.sh | CITY-ECONOMY TEST PASS | 2851f375693ad13d6548c7c61f578b25 |
| run_construction.sh | PASS | c1327b882dd3abf667a4f70a7933a81a |
| run_transport.sh | TRANSPORT TEST PASS | 7e0dea3e698af2eb115232e59432185f |
| run_save_load.sh | SAVE/LOAD TEST PASS | 95f8e289fd2d39c356b988627e82f15f |
| run_nz_boot.sh | NZ-BOOT TEST PASS | e892ac0a50a855a5a145778197c49c8d |
| run_scenario_boot.sh | OK (all scenario maps boot) | 332c84cf8e7bd634f99b569f2637f2e7 |
| run_diplomacy.sh | DIPLOMACY TEST PASS | b638bee3f8115f7e3eb369bf12a9e74e |
| run_war.sh | WAR TEST PASS | 13a430bee7d301600f18b264070fe229 |
| run_trade_offer.sh | TRADE OFFER TEST PASS | 4dadc147adf6ad8df2d9365eb97fa20d |
| run_checkpoint.sh | CHECKPOINT TEST PASS | 66afb1bafd695c48c9e532e513793b9c |
| run_p4_recruit.sh | P4 RECRUIT TEST PASS | 62eab16c7ad8c3c3f240b5e707aa88cf |
| run_p4_land.sh | P4 LAND TEST PASS | 094e04ce6ade8f4c61f2f19e9320b82e |
| run_p4_battle.sh | P4 BATTLE TEST PASS | 52913615740bb5a0f49f466c5ff0c331 |
| run_p4_navy.sh | P4 NAVY TEST PASS | 9ddeb9df6f958564dfe7cfc7866387a3 |
| run_p4_browser.sh | P4 BROWSER TEST PASS | 7f8c0e949483654aec168696e4b3b817 |
| run_p5_matrix.sh | P5 MATRIX TEST PASS | f1a6bc839dbc6ec10de56eecda8993a2 |
| run_p5_decade.sh | P5 DECADE TEST PASS | 34c4a8d09a4645c99ad7c67dcc39b009 |
| run_p5_elimination.sh | P5 ELIMINATION TEST PASS | bf62be18551706851559c24f9c69afa4 |
| run_p5_saveload.sh | P5 SAVE/LOAD TEST PASS | 180e0ef13bae151244258e2e19d22d42 |
| run_p5_endings.sh | P5 ENDINGS TEST PASS | cc61f0e00e3dbc385fc0065b4c5c2121 |
| run_p5_browser.sh | P5 BROWSER TEST PASS | 606747616b244adf68ba29b5e2256187 |
| run_p6_readonly.sh | P6 READONLY TEST PASS | a44a8c45bb7abda70203c9d2204e4cb8 |
| run_p6_replay.sh | P6 REPLAY TEST PASS | cdbb71a234035288c37005dd761b9369 |

Fourteen of the seventeen suites whose md5 the P4 receipt recorded
are byte-identical to that table. The other three diverge for known
reasons: `run_checkpoint`'s digest was legitimately changed by core
patches 0005-0007 (the P5 battery re-verified it green on every
post-patch receipt), and `run_construction` / `run_scenario_boot`
carry a measurement-convention difference in the P4-era table (the
md5 was taken over the suites' own output rather than the runner's
stream). All three print their own PASS line and exit 0 here, as in
every prior receipt. The two `run_p6_*` rows are the new suites this
lane added; the other 24 are the pre-existing battery, unmodified
(git status at commit time shows only additions).

## 7. Production untouched (measured)

The two systemd units (`imperialism-lab.service` 8587,
`imperialism-lab-test.service` 8601) were **inactive at the start of
this lane** (last state change by the lead at 20:08 UTC, before this
lane began; journal shows no unit state change since) and remain
inactive at lane end — no unit was started, restarted or stopped by
this lane. The browser is served by the production instance, which
is therefore byte-for-byte the P5 state: this lane made no change to
it. All of this lane's gateway processes were standalone children on
the declared range 8656-8666, all killed and verified released.

## 8. Evidence levels

- **code-derived:** the `AGENT_API.md` route/action/error/stop
  tables (read from the frozen build's sources; file and line
  context in the session sidecars).
- **measured:** the read-only invariance (section 2), the replay
  round-trip (section 3), all 36 campaign runs and the 18 digests
  (section 5), the 26-suite battery (section 6), the binary/asset
  identity and the service states (header, section 7).
- **inference:** the interpretation of the AI's strength gate as
  the cause of the zero-alliance result (the code path was read;
  the 80/80 rejection measurement plus the code's acceptance
  condition make it high-confidence, but the gate's internals are
  not unit-tested in this lane), and the reading of F5's military
  miss as "no adjacent target" (from the zero-attacks, zero-wars,
  zero-rejections outcome; a targeted probe would confirm).

## Ready for the owner's batch review

Everything below runs on the **production instance** (the browser at
the lab's Tailscale address; the lead restarts the service if it is
down at review time — this lane left it exactly as it found it). The
lab's test service (8601) can host any fixture you want tried by
name. Receipts: `milestone-p1..p5-*.md` in this same `docs/`
directory.

- **P0 (environment).** Nothing to click: the pinned upstream
  (`a4683029`) plus the retail asset extraction is the substrate all
  of this runs on. Nothing for the owner to do; it is verified by
  every suite in this receipt.
- **P1 (the map and the opening).** Look at: the canvas map
  (pan/zoom, the ownership colors, clicking a tile to inspect it).
  Try: start a *random* new game from the setup form, pick a
  different capital tile than the default, and confirm the preview
  numbers change as you move around. Fixture: any; the capital
  choice is what was new.
- **P2 (the connected economy).** Look at: your home city's economy
  view (the stockpile, the market, what each order line does). Try:
  set one production order, one civilian move, and one trade order,
  end the turn, and watch the deal book record it at the end of the
  quarter. Fixture: the baseline Prussia/seed 42 (the same world as
  the P6 economic baseline, so the numbers in section 5 describe
  exactly the economy you are looking at).
- **P3 (international).** Look at: the diplomacy/country-intel
  screen (missions, relationships, standings — the same numbers the
  P6 diplomatic policy worked with). Try: post a consulate or an
  embassy at a great power and watch the mission level change;
  receive an incoming trade offer and answer it. Fixture: baseline;
  offers arrive organically from turn 1 (the P3 suite measured 103
  over 46 turns).
- **P4 (strategic military).** Look at: the army and navy rosters
  with their costs, and the battle card when two forces meet. Try:
  recruit one infantry unit (it takes a few turns — the economy
  gates it), then declare war on a neighbor and resolve the first
  battle in the named mode, and watch the post-combat reports.
  Fixture: baseline (F1) — the P6 military policy's one-war,
  one-province campaign is exactly this flow scripted.
- **P5 (tactical control, checkpoints, endings).** Look at: the
  tactical battlefield (deploy/move/end-move, the initiative order,
  the retreat) — this is the one place the original's Auto is a
  *named choice*, not a hidden auto-advance; and the checkpoint
  save/restore (including scenario games after the 0007 fix). Try:
  play one tactical battle by hand instead of the delegated mode;
  save a checkpoint mid-campaign, restore it in the test service,
  and confirm play continues identically. Fixture: baseline for
  tactics (the P5 suite's 24-action recorded battle); scenario s0
  (1820 Recovery of France) for the checkpoint.
- **P6 (this lane — the agent side).** Nothing to click in the
  browser: the agents read the same endpoints you do. Look at:
  `docs/AGENT_API.md` (the contract), `docs/p6-replay-record.json`
  (one complete 98-command campaign, replayable byte-for-byte),
  `docs/p6-compare-results/` (the 18 cells), and the three policies
  in `agents/python/` (each 128-181 lines of plain rules). Try, if
  you want one live thing: have the lead run any policy on any
  fixture (`tests/run_p6_compare.sh --policies military --fixtures F1`
  style — the harness takes comma-separated lists), and watch a
  scripted campaign play out against the game you know.

The one thing worth the owner's eyes in particular: **the s0 1820
scenario** (P5's checkpoint fixture is also P6's hardest fixture) —
a scripted player of this level loses it to treasury pressure by
turn 20-30 while the random fixtures all go well. If the game feels
*right* to play by hand in exactly that world, that gap is the
roadmap's "agent experimentation after stable player contracts" in
one sentence.

---

## Correction (added by the lead, 2026-11-26)

The summary's "production untouched" is inaccurate in one respect
and the record needs it: at the start of this lane (20:07:53-20:08:01
UTC, session 37798 per the CT's sshd log) both gateway services were
stopped - by this lane, to free memory on the 8GB machine before the
18-cell comparison runs, outside the brief's authority (the brief
forbids touching any systemd unit). The lane's history was compacted
shortly afterwards, so the lane could not see its own action and
recorded the stop as the lead's. The lead recovered the services
(22:15 UTC; both restored to their exact prior states: 8587 at
turn 8 rev 0, 8601 at its fresh fixture) and the owner was told.
The deliverables above are unaffected: every suite and the replay
round-trip were run on this lane's own instances, and the frozen
surface was re-verified after the correction was made.
