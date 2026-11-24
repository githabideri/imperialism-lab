# Upstream patches (imperialism-decomp, pinned)

The lab runs the decompiled Imperialism 1997 core from
`agluszak/imperialism-decomp` at the pin in `PIN.sha`
(`a46830297f984167c4e0bfb9633030b284476e19`). The checkout is a separate
git repository, gitignored by the lab repo (`upstream/`). Any lab
divergence from the pin lives **here, as named patches**, never as
ad-hoc uncommitted state: a fresh clone + `apply.sh` reproduces the
exact build.

## 0001-depot-port-naming-fidelity

One hunk, `rust/crates/imperialism-core/src/civilian_work.rs`,
`push_new_town` — the single constructor for depot/port town markers
(called only by `queue_depot_construction` / `queue_port_construction`,
which serve both the scenario-init path and the
`TCivMgr::CompletedOrders` equivalent `complete_depot_construction` /
`complete_port_construction`).

**What it changes.** The reconstructed code set `town.needs_naming =
auto.is_none()` — i.e. every marker born for a human nation demanded a
player-facing naming stop. That rule does not exist in the original
for these markers:

- The reconstructed `TMapMgr::BuildRailhead` / `BuildPort` create the
  `TTown` with an **explicitly empty name and no user interface of any
  kind** (no dialog, no pose), both in load mode and in normal
  operation.
- In load mode (`g_nSaveFormatVersion == -3`) even news dispatch is
  suppressed, so scenario-initialized markers were never player-visible
  as naming prompts.
- When an engineer *completes* depot/port construction, the original
  `TCivMgr::CompletedOrders` calls those same builders; the completion
  markers (`0x232a` depot, `0x232b` port) are used only for the
  completion sound and, on Introductory difficulty, contextual advice
  (`THelpMgr::CheckUnitAdvice`) — not a naming interface.
- The retail **user manual (pp. 94–97)** documents a depot built over
  turns 1–4 with no naming step at completion (owner's retail
  experience concurs: no naming dialog in normal play).

Evidence class: **strongly supported by the reconstructed C++ and the
original manual** — not yet verified by direct original-executable
observation.

**What it preserves.** The `TTown` records themselves (with their
original empty names), tile flags, `flood_fill_region_marker` region
marking, treasury accounting, `apply_town_transport_links`, port zones,
and every other effect of both queue functions. The conversion case
(depot on an existing port marker, and vice versa) never touched
naming and is unchanged. The pending-naming driver mechanism, the
capital-site placement UI, and the suggestion fallback in the gateway
all remain in place; no code path currently sets the flag on a
depot/port marker. No RNG draw is involved (the flag is set at
construction; the gateway's one suggestion draw only ever fires on an
explicit suggestion request, which nothing triggers anymore in normal
play).

**Application.** From a pristine checkout at the pin:
`./apply.sh [checkout-dir]`. The script refuses any HEAD other than
the pin and any dirty working tree. **Verification** of a running
checkout: `./verify.sh [checkout-dir]` — the uncommitted diff must be
byte-identical to the committed patch. **Reverting** to pristine:
`git -C <checkout> checkout -- .`. A core release rebuild after
changing the patch takes roughly 30 minutes on the lab's 4-vCPU box.

## Process

New divergences get the next number, a README section stating the
evidence class, and an `apply.sh`/`verify.sh` run before the next
build. The upstream repo stays pinned; the lab repo stays private.
