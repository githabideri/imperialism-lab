# Deployment: Proxmox LXC, Gitea submodule, Tailscale

**Design assumption:** one dedicated Debian 13 (or suitably recent Debian) **unprivileged** LXC. Suggested starting resources: 4 vCPU, 8 GiB RAM, 25 GiB disk plus separate space for privately copied game data and snapshots. These are development estimates, not measured capacity requirements. Do not run other untrusted workloads in this container.

## 1. Container and network

In Proxmox create an unprivileged container with working DNS and outbound internet for Rust/crate downloads. Tailscale's [official LXC guidance](https://tailscale.com/docs/features/containers/lxc/lxc-unprivileged) says to add `/dev/net/tun` as a **Device Passthrough** in Resources and restart the container. With recent Proxmox, the documented CLI equivalent on the host is:

```bash
pct set <CTID> --dev0 /dev/net/tun
```

Replace `<CTID>` with the chosen numeric container ID. On older Proxmox versions, refer to the Tailscale page for `lxc.cgroup2.devices.allow` and `lxc.mount.entry`. Do not enable nesting/keyctl unless they are actually required in your configuration. If Tailscale already runs elsewhere, you can instead use an ACL-protected tailnet reverse proxy, but keep the game gateway bound to localhost.

Check `/dev/net/tun` inside the LXC before starting Tailscale. Secure inbound rules; the gateway never listens on `0.0.0.0`.

## 2. Packages and service account (inside LXC)

```bash
apt update
apt install -y git ca-certificates curl build-essential pkg-config openssl python3 nodejs
useradd --system --home-dir /srv/imperialism-lab --shell /usr/sbin/nologin imperialism || true
install -d -o imperialism -g imperialism -m 0750 /srv/imperialism/retail
install -d -o imperialism -g imperialism -m 0750 /srv/imperialism-lab
```

Install Rust using the [official rustup instructions](https://rustup.rs/) **as the build user**. Set a toolchain compatible with upstream `rust-version = 1.97.1`, for example `rustup toolchain install 1.97.1` and use it locally. Do not assume Debian's packaged Cargo satisfies that version. `gateway` does not require the Bevy/GStreamer runtime for headless operation.

## 3. Game assets

Privately copy the files of your owned **English GOG Imperialism (1997)** installation into `/srv/imperialism/retail`, including the expected `Scenario/` tree and game data. The GOG installer itself is not automatically the extracted install tree. Confirm what `RetailAssets::open` expects before installing. Do not commit these assets or move them into the lab Git repository.

For the first gateway boot, the code picks `IMPERIALISM_SCENARIO_INDEX=0` and uses that retail scenario's `preview_nation` and difficulty. More scenario/nation controls come later.

## 4. Git and private Gitea

The provided archive contains **no remote**. Initialize and push only to a **private** Gitea repository after verifying its settings:

```bash
cd /srv/imperialism-lab
# If .git does not exist after importing the archive:
git init -b main
git add .
git commit -m 'chore: initialize private imperialism-lab'
git remote add origin 'ssh://git@YOUR-PRIVATE-GITEA-HOST/OWNER/imperialism-lab.git'
git push -u origin main
```

This is an example; replace the Gitea URL only on the LXC, never in committed files. Do not add `github.com` as a **lab remote**. Cargo fetching read-only public upstream crate sources is separate from publishing the lab.

When ready, from the existing private homelab repository:

```bash
git submodule add 'ssh://git@YOUR-PRIVATE-GITEA-HOST/OWNER/imperialism-lab.git' path/to/imperialism-lab
git add .gitmodules path/to/imperialism-lab
git commit -m 'chore: add imperialism-lab submodule'
```

Make the **Gitea remote private first** and verify no inherited public mirrors, CI artifacts or automated replication are enabled.

## 5. Build and first interactive test

```bash
cd /srv/imperialism-lab
./tests/smoke.sh
cd gateway
cargo fetch
cargo fmt -- --check
cargo test
cargo clippy --all-targets -- -D warnings
cargo build --release
```

All Cargo steps remain **unverified until performed in the LXC**; resolve pinned upstream compile/API issues before service installation. For a manual run create an untracked `dev.env` outside the repository, read into environment safely (no token printed). Example:

```bash
export IMPERIALISM_RETAIL_DIR=/srv/imperialism/retail
export IMPERIALISM_BIND=127.0.0.1:8587
export IMPERIALISM_SCENARIO_INDEX=0
export IMPERIALISM_LAB_TOKEN="$(openssl rand -hex 32)"
./target/release/imperialism-lab-gateway
```

In another terminal (with the **same** token), run `python3 agents/python/labcli.py observe` from repo root. If `cargo` fails, do not deploy service; record precise evidence.

## 6. Service management (after first successful smoke)

Store a *persistent* random secret and paths in `/etc/imperialism-lab.env`, **outside repo**:

```bash
cd /srv/imperialism-lab
install -m 0600 -o root -g root /dev/null /etc/imperialism-lab.env
# Edit file: IMPERIALISM_RETAIL_DIR=..., IMPERIALISM_BIND=..., IMPERIALISM_LAB_TOKEN=...
install -m 0644 deploy/imperialism-lab.service /etc/systemd/system/imperialism-lab.service
systemctl daemon-reload
systemctl enable --now imperialism-lab
systemctl status imperialism-lab
```

The service user cannot read a 0600 root-owned `EnvironmentFile` itself; **systemd manager reads and passes it**. Check which binaries/build directories are readable/executable by `imperialism`, and ensure the private game directory is readable by that account. `Restart=no` is deliberate: current process state is not durable. Do not turn on auto-restart until M2 checkpoint/restore is validated.

## 7. Tailscale Serve (tailnet only)

Install Tailscale inside the LXC using its official Linux install steps, authorize the node, and restrict access using tailnet ACL. The [official CLI reference](https://tailscale.com/docs/reference/tailscale-cli/serve) documents:

```bash
tailscale serve --bg 8587
tailscale serve status
```

This proxies the local HTTP service on port 8587 through a tailnet HTTPS address. **Do not run `tailscale funnel`**, disable public Funnel exposure for this node if appropriate, and verify the endpoint is accessible from your own tailnet phone but not from the public internet. Tailscale Serve may require HTTPS certificates to be enabled in tailnet settings. The gateway also requires its bearer secret, even over Serve.

For more detail: [Tailscale LXC](https://tailscale.com/docs/features/containers/lxc/lxc-unprivileged), [Serve](https://tailscale.com/docs/reference/tailscale-cli/serve) and [Proxmox troubleshooting](https://tailscale.com/docs/reference/troubleshooting/containers/proxmox).

## 8. Security / operational verification

- `ss -lntp | grep 8587` shows `127.0.0.1` only.
- `curl http://127.0.0.1:8587/v1/health` works after startup.
- Unauthenticated `GET /v1/games/local/observation` returns 401.
- Correct token returns a real scenario state with `revision=0`.
- Off-tailnet requests cannot reach the service; tailnet ACL disallows unrelated devices/users.
- `git status` contains no original game assets, saves, token or private endpoints.
- A restart currently loses game progress: that is expected and must not be hidden.

## Recovery / backup

Until verified checkpointing exists, there is **no durable game save**. Back up only private Gitea and source, not an imagined persistent session. After M2, put checkpoints in a separate non-Git data directory with retention and backups. Use Proxmox LXC snapshots for environmental rollbacks, not as a substitute for deterministic game saves.
