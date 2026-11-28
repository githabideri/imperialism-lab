# imperialism-lab

Headless Rust gateway over the **decompiled Imperialism (1997) core**
(`agluszak/imperialism-decomp`, pinned — see `docs/UPSTREAM_FINDINGS.md`),
plus a minimal browser client and a Python agent client.

One authoritative simulation (upstream `imperialism-core`), one adapter
(this repo's `gateway/`), no mirrored game state, no Bevy at runtime.

## Layout

```
gateway/          Rust gateway (axum, loopback bind, bearer token)
  static/         v0 browser client (map canvas, turn panel, actions, events)
agents/python/    labcli.py — stdlib HTTP client / scripted turn driver
tests/smoke.sh    end-to-end smoke (boot, auth, observation, commands, replay)
deploy/           systemd unit (Restart=no until checkpoints are proven)
docs/             API contract, upstream findings, verification evidence
upstream/         (gitignored) pinned checkout of agluszak/imperialism-decomp
```

## What this repo is (and is not)

An adapter project: our Rust gateway, a small browser client, a Python
agent client, patches against the upstream, tests, and documentation.
It is **not** the game, and it vendors no game code and no game assets
(see `NOTICE`): the upstream decompilation is a pinned build
dependency, and the retail art is extracted from a local retail install
at runtime and served by the gateway, never committed.

Building needs a Rust toolchain (the upstream declares 1.97.1), a
checkout of the upstream at the pinned commit under `upstream/`, and a
retail install of the game (for the art export; the gateway runs
without it, on the standard map).


## Run (on the lab LXC)

```sh
export IMPERIALISM_RETAIL_DIR=/srv/imperialism/retail
export IMPERIALISM_BIND=127.0.0.1:8587
export IMPERIALISM_SCENARIO_INDEX=0
export IMPERIALISM_LAB_TOKEN="$(openssl rand -hex 32)"
./target/release/imperialism-lab-gateway
```

Then (same env, same token):

```sh
python3 agents/python/labcli.py observe
python3 agents/python/labcli.py play-turns 2
```

Or open the browser UI on the Tailscale Serve address.

## Security model

- Gateway binds **loopback only**; Tailscale Serve fronts the port (no Funnel).
- Every state-reading or mutating route requires the bearer token;
  `/v1/health` is the only public route (liveness + pinned commit).
- Game assets live outside git; nothing here is published (private Gitea only)
  until the upstream license is clarified.

## Status

See `STATUS.md` and `docs/VERIFICATION.md`.
