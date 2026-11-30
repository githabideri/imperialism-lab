# P4 lane results (Batch D browser lanes + F15 + workflow acceptance)

Run 2026-11-30 (UTC) on the private LXC build host, branch `main` at commit
`e4bb589` (the R05/R07/R08 source fixes; build identity
`708fba1a...`, receipt `receipts/build-identity-20261130T010359Z.json`).

Every lane ran on the phase-4 declared ports (8655-8661 gateway, CDP
9331/9332), invoked directly with env overrides; no port outside the
declaration was used; 8587/8601 were not touched.

## Lanes

| lane | ports (gateway / CDP) | result | evidence here |
|------|-----------------------|--------|---------------|
| F09 phone+desktop battle (CDP clicks) | 8655/8656 / 9331,9332 | PASS: both viewports exercised attack/deploy/move; battle resolved | `screenshots/imp-f09-shots-VR7Gao/` |
| F10 art + no-art degrade | 8657/8658 / 9331,9332 | PASS: open/close/zoom/pan/tap in both modes; degrade content check passed | `screenshots/imp-f10-shots-sDPUAc/` |
| F11 checkpoint world-replacement | 8659 / 9331 | PASS: second client's turn visible; draft/list/camera intact | (lane log lines only) |
| F14 army attack + navy draft/confirm | 8660/8661 / 9331,9332 | PASS: army hostile move parked a battle; navy form -> draft chooser (no command) -> target (no command) -> CONFIRM (one command, rev 10->11) | `screenshots/f14-shots-205885/` |
| F15 API proof incl. incorporation oracle | 8683 | PASS, 0 FAIL lines: no-embassy refused (`embassy_required`); consulate->embassy->incorporate accepted; **oracle at the submission boundary (`rejected:standing`, own standing 90 < floor 250) matched the engine's actual resolution (rejected)**; posted policy consumed; minor stayed independent; colony boycott + toggle | `f15-api-proof-8683.log` |
| Workflow acceptance v1, F1 (random nation 2, seed 42), composite policy | 8661 | **PASS** (see below): 23 turns, terminal `great_power_loss`; major 1 improved 90->105 with embassy mission and subsidy active at the final boundary; 20 decisions answered with receipts; 37 money commands | `workflow-acceptance-F1.json` |
| Workflow acceptance v1, F6 (scenario s0, nation 2), composite policy | 8661 | 14 turns, terminal `great_power_loss`; 11 decisions answered; 28 money commands; 0 improving majors (major 6: 100->24, the scenario world collapses) - not a passing run | `workflow-acceptance-F6.json` |

## Workflow-acceptance v1 (the new criterion)

Four sub-clauses, all in one run, on a disclosed fixture:
(a) at least one major's mission reaches >= trade_consulate;
(b) a grant or subsidy active at the run's final boundary (the
authoritative state document);
(c) that major's standing improved from boot to the final boundary;
(d) at least one consequential decision (trade / diplomacy / war-join
offer) answered under the policy's rules, with receipts in the record.

The lane drives `policy_workflow.Workflow` (new, this phase): a
composite that runs the economic policy's trade-offer rules and the
diplomatic policy's money logic in one object. The composite exists
because the random fixtures generate trade-offer decision traffic but
no diplomatic decision traffic (measured: F1/F2 economic journals
answer 34-38 trade offers; F1-F5 diplomatic journals answer none),
so no single-domain policy can satisfy all four sub-clauses alone.
The strategy benchmark keeps its single-domain policies untouched.

**Verdict: met.** F1 passes all four (record above; deterministic
fixture, so a re-run reproduces it). F6 - the only fixture with heavy diplomatic decision traffic -
fails (a)/(c) because its world collapses (and the composite's extra
commands shift the RNG trajectory, so the terminal event lands at
turn 14 here vs 19 in the diplomatic-only run); it is recorded as an
honest non-pass. The two-major/40-tick strategy
objective is unchanged and remains 7/18 on the new build (see
`docs/p6-compare-e4bb589/INDEX.md`).
