# Copy/paste prompt for a local coding agent

You are working on my **private** `imperialism-lab` repository inside a dedicated Debian/Proxmox LXC, with our local Gitea instance as its **only publication remote**. This repository will later be a Git submodule of my private homelab repository. Use Tailscale Serve for access from my desktop and phone. Do not publish, mirror, push to GitHub, or expose Tailscale Funnel. The upstream combined Imperialism repository has an unresolved license: never commit original executables, assets, saves, or vendored upstream code; do not create public PRs without my approval.

Your first action is to read `AGENTS.md`, `README.md`, `docs/IMPLEMENTATION_PLAN.md`, `docs/LOCAL_AGENT_TASK.md`, `docs/ARCHITECTURE.md`, `docs/API_CONTRACT.md`, `docs/UPSTREAM_FINDINGS.md`, and `docs/LXC_DEPLOYMENT.md`. Follow the milestone order and all security/architecture invariants. Inspect `git status` and `git remote -v` before editing.

Start with **M0**: install/confirm Rust >= 1.97.1, verify that the pinned Git SHA resolves, compile and test the included Rust gateway, and start one **real** headless scenario from my legally owned English GOG game files. No fake engine. Correct any API/compile mismatches against the inspected upstream commit, documenting exact evidence. Execute the authenticated health / observation / map / city-order / turn-stop smoke test. Add regression tests, and record actual test results and blockers in `docs/VERIFICATION.md`.

Next complete **M1**: safe, typed, revisioned gateway commands with exact rule outcomes; complete interruption handling for turn flow; detailed diplomacy/trade pending-decision observations; valid responses rather than blind auto-accept; full-turn verified tests. Keep one authoritative upstream `GameState`, no speculative universal command bus inside `imperialism-core`.

Only then tackle snapshots/replay (M2), playable browser UI (M3), scriptable agent controller (M4), classic AI instrumentation (M5), and external nation controllers (M6). Current code is a prototype and has not been compiled in the authoring environment; do not claim operational readiness without real measurements.

At the end of each phase, report changed files, tested commands and results, fixed upstream integration issues, evidence of real semantic state transitions, any licensing/security risks, and the next smallest accepted milestone. Never replace real tests with assumptions.
