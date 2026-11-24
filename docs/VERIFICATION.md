# Verification evidence

All evidence below was produced on the lab LXC (a Proxmox container in the owner's home lab) on
2026-11-24, against the pinned upstream commit
`a46830297f984167c4e0bfb9633030b284476e19`, Rust 1.97.1, owned GOG retail
tree at `/srv/imperialism/retail`.

## Upstream (M0)

- `cargo check --workspace`: PASS, zero source changes.
- `cargo test --workspace`: **561 passed / 0 failed** (141 ignored,
  C++-oracle-gated).
- `cargo fmt --check`, `cargo clippy --all-targets -- -D warnings`: PASS.
- `RetailAssets::open` on the GOG tree: 86 files, 7 single-player
  scenarios (s9–s15).

## Gateway (M0/M1 v0)

- `cargo build --release`: PASS (release binary
  `gateway/target/release/imperialism-lab-gateway`).
- `tests/smoke.sh` (gateway booted on a test port): **13/13 PASS** —
  health public + pinned commit, observation 401 without token,
  observation with token (phase CapitalSelection, revision 0, legal
  actions), map (6480 tiles), stale revision 409, capital confirm
  accepted (revision bumps to 1), idempotent replay (same id + payload →
  same answer), id conflict 409 (same id, different payload),
  wrong-phase 409.

## Multi-turn headless play (priority A, first evidence)

`labcli.py play-turns 3` on scenario s9 ("Tutorial One: Civilian Units",
human nation 2 = Prussia, seed 42):

```
[turn 0] CapitalSelection -> name_pending_town (x3, tutorial pre-places towns)
[turn 0] CapitalSelection -> name_pending_town -> stop_after=newspaper (rev 4)
[turn 0] ReturnToMap -> advance -> stop_after=player_orders (rev 5)
[turn 0] finish_player_orders -> stop_after=deal_book (rev 6, economic_turn=45)
[turn 1] QuarterGate -> advance -> stop_after=newspaper (rev 7)
[turn 1] ReturnToMap -> advance -> stop_after=player_orders (rev 8)
[turn 1] finish_player_orders -> stop_after=deal_book (rev 9, economic_turn=46)
[turn 2] QuarterGate -> advance -> stop_after=newspaper (rev 10)
[turn 2] ReturnToMap -> advance -> stop_after=player_orders (rev 11)
[turn 2] finish_player_orders -> stop_after=diplomacy_offer (rev 12, economic_turn=47)
```

`economic_turn` advanced 44 → 47; the driver cycled
CapitalSelection → SeasonAdvance → Diplomacy → Trade → Civilians → … →
ReturnToMap → PlayerOrders per season, and parked at a genuine
interactive decision (`diplomacy_offer`) with `pending_decision` filled.
No panics, no process death across all commands.

## Browser UI (verified in a real browser, 2026-11-24)

- Served with correct content types (`text/html` / `text/javascript` /
  `text/css`); the first deployment served everything as `text/plain`,
  which made browsers display the HTML source instead of rendering —
  fixed in the static routes.
- Full interaction verified with an automated browser (agent-browser)
  against `the lab's Tailscale Serve URL`: page renders the
  108x60 map (seven major nations colour-coded, water/terrain otherwise),
  turn panel (turn 44 / 1914 / Prussia), current stop (pending town
  naming), action button; clicking `name_pending_town` prompts for a
  name, the gateway accepts it (revision 0 → 1, event
  `name_pending_town → town_naming`), and the UI refreshes to the next
  pending town. The bearer token is persisted in localStorage.

## Town-naming suggestion flow (verified, 2026-11-24 evening)

- `name_pending_town` accepts `name` (custom) or `use_suggestion`. The
  suggestion path first tries the retail dialog pool (STR group 0x1C52,
  one RNG draw at naming time), which is **absent from the English retail
  assets** *(measured: string ids 4104-4115 all StringNotFound — the
  group*100 id arithmetic wraps 16-bit)*; it then falls back to the
  game's own random-game name pool. *(measured in a real browser: first
  suggestion on the live tutorial returned "Faliro"; custom names work
  via a prompt; the event log records the chosen name, nation and tile.)*

## Known gaps (not claimed)

- Deal book stops are currently walked through with `advance` (the core
  closes them); per-deal inspection/accept is not exposed yet.
- Land/naval battle stops, town-naming UI beyond a plain name, and
  diplomacy offer inspection beyond the offer prompt are not wired.
- No checkpoints (M2): process restart = fresh scenario.
