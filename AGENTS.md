# imperialism-lab agent instructions

- `imperialism-core` (upstream) is the only authoritative simulation.
  Do not add a parallel rule engine, a second state store, or a universal
  command bus here. The gateway is an adapter: sessions, validated commands,
  projections, events, persistence.
- The gateway reads core state through serde (fields are `pub(crate)`
  upstream). Keep that single read path; do not mirror state into JSON blobs
  that outlive a request.
- Wrong-phase commands are answered by the gateway's phase gate (409), never
  by letting an upstream `assert` panic the process.
- Bearer token on every state route, loopback bind, no Funnel, no anonymous
  mutation. Never commit tokens, GOG assets, Tailscale keys or infra values.
- Upstream stays at its pinned commit (docs/UPSTREAM_FINDINGS.md). A pin bump
  is a separate, explicitly discussed change.
- Determinism: a session is identified by (scenario, human nation, seed).
  Checkpointing (M2) must preserve RNG + transient turn state.
