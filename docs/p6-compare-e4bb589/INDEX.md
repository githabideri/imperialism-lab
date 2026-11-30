# P6-compare matrix, phase-4 run (commit e4bb589)

## Provenance

- Repo: `imperialism-lab` (private), branch `main`, work base `c45830a`,
  this run's source tip `e4bb589` (fixes R05/R07/R08 in
  `5490fb9`, `4cea916`, `e4bb589`).
- Gateway binary: sha256 `708fba1a...` (receipt
  `receipts/build-identity-20261130T010359Z.json`; upstream pin
  `a46830297f984167c4e0bfb9633030b284476e19`; 9 patches; tree hash in
  every record's `identity.build`).
- Host: CT 118, 4 CPU cores, `CARGO_BUILD_JOBS=2`;
  runs executed sequentially, one gateway at a time, ports 8653/8654.
- Each cell: two identical runs (same seed text, same checkpoint
  source), 40-tick horizon, difficulty normal, real-time clock.
  `runs[].record_path` points at the command journal (sha256 in the
  record); `runs[].metrics` carries the initial/final state digests.

## Coverage

18 cells = fixtures F1-F6 x policies economic/military/diplomatic
(same fixture table as the reviewed run: F1-F5 random nations with
disclosed seeds, F6 the 1820 "Recovery of France" scenario).
F07-F15 are not matrix cells (single-run lanes; F09-F15 results in
`docs/p4-lane-results/`).

## Results

- **Determinism: 18/18** (final state digest equal across the two runs
  of every cell; command journals equal after request-id normalization).
- **Strategy objective (two majors at >=100 standing improved by >=10,
  peace for the horizon, 40 ticks): 7/18** - F1/F2/F3/F4 military,
  F2/F3/F4 economic; diplomatic 0/6.
- **Outcomes: 18/18 horizon except** F6-diplomatic (terminal
  great_power_loss at turn 19) and F6-military (terminal at turn 50).

## NEW vs REV (this run vs the reviewed `5ab0f08`/`7d4236e`-era run)

Record-level comparison in `before-after-verification.json`. Causes of
every difference:

1. **Economic F1 and F5 flip achieved -> not achieved** (F2/F3/F4
   still pass). Cause: R07 - the policy now reads the top-level trade
   card fields and actually purchases raw inputs (38 accepts /
   ~20k spent on F1 vs 0 before). The purchases are the documented
   objective's own input-buying behavior; they spend treasury that
   the objective (treasury >= 130% of start) measures. This is the
   consequence of fixing the defect, not a retune.
2. **Every cell's final digest and journal differ vs REV** (except
   F6-military, bit-identical) because R08 moved the final boundary
   to the first stable boundary after the 40th observed transition
   (the REV run stopped one stop early) and the m0 snapshot now
   happens after setup. Turn counts are still 40 in all non-terminal
   cells; the extra resolved stops change late-game state.
3. **Military loss metric is now real**: F1/F3/F4 each lost exactly 1
   unit (REV: 0 by the broken metric; the pre-F19 era: negative
   -245..-246 artifacts). `metrics` now carries the per-turn unit-id
   history.
4. **Diplomatic scorecards** (still 0/6 achieved): the observation-
   driven ledger (T5) changes posted counts (e.g. F1 grants 2 -> 4)
   and adds explicit cancel counters; standings move a few points
   (F1 major 0: 100 -> 104) because the money is spent on a
   different turn cadence.

## Before/after verification (the review's four claims, re-measured)

`before-after-verification.json` (script: the verifier that produced
it, run 2026-11-30):

1. Six economic scorecards, pre-F19 (`1b5cd84`) vs reviewed run
   (`5ab0f08`): **all six unchanged** - TRUE.
2. Final digests and normalized command streams, economic + military
   (12 cells, both runs each): **all 24 digests and 24 streams
   unchanged** - TRUE.
3. Military scorecards pre vs reviewed: **only `units_lost` differs**
   (negative artifact -> 0) in all six - TRUE.
4. Diplomatic command streams: **differ in all six**; F1-F5 flip
   achieved -> not achieved (the five former successes), F6 stays
   not achieved - TRUE.
