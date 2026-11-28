# Build baseline (P0 record, 2026-11-25)

Per the playable-roadmap P0: the exact identity of what is deployed, so
reports never depend on session memory.

| Item | Value |
|---|---|
| Upstream pin | `agluszak/imperialism-decomp @ a46830297f984167c4e0bfb9633030b284476e19` (verified by `patches/imperialism-decomp/verify.sh`) |
| Local patches | 0001 (town-naming fidelity), 0002 (capital placement: SetTileSubtype rebind + harvest ring + fort/garrison), 0003 (scenario sea-zone densification), 0004 (region-marker checkpoint accessors) |
| Gateway repo | this repo, `main` (commit history in Gitea `gitea/imperialism-lab`; the deployed binary is built from it, `scripts/build-gateway.sh release`) |
| Toolchain | Rust 1.97.1, release profile (gateway-only rebuilds ~30-60 s; core changes ~38 min) |
| Retail assets | `/srv/imperialism/retail` (GOG install; `Imperialism.exe` md5 `7dc20de2f44b…`; 86 files, md5-verified at deploy 2026-11-24). The manual (references/Imperialism-Manual.pdf) and its searchable extraction sit outside git in the same directory tree. |
| Game data at boot | the retail strings archive `Data/STR#ENU.GOB` (loaded into `RetailAssets` at boot; source of season names, town-name pools, UI strings) |
| Checkpoint format | lab v2 (version field `2`: full `GameState` JSON incl. RNG + the live `next_region_marker_id` metadata; PlayerOrders-only boundary). v1 (no counter) remains restorable with the retail-faithful reset. |
| Standard fixture | random game, difficulty Normal, nation 2 (Prussia), seed-text 42, clock 0, runtime seed 42 |
| Production | systemd service on a dedicated lab LXC (a Proxmox container in the owner's home lab), gateway bound to loopback only, bearer token from a 0640 env file outside the repo (never in docs), reached over Tailscale Serve; `Restart=no` by design; in-memory game resets on service restart, checkpoints survive in the checkpoint directory |

## Known display corrections applied 2026-11-25 (P0 audits)

- **Q04 calendar**: the status line now shows the retail display
  calendar (`year = 1815 + economic_turn/4`, season from retail string
  group 10000), not `diplomacy_year_term_raw` (an internal term; it
  reads the campaign *end* year at turn 0, which is why the first
  screen showed 1914 at turn 0 of a game that begins in 1815).
- **Q02 recruitment legality**: the university recruits exactly seven
  specialist kinds (miner, prospector, farmer, forester, engineer,
  rancher, driller; upstream `university.rs` `UNIVERSITY_ROWS`, manual
  pp.23/28). Non-row kinds (developer, fisherman) and capability-locked
  kinds are refused with 422 / shown as locked; legal recruitment
  (farmer) proven with an observed roster outcome.
