#!/bin/bash
# Build the gateway (the core is a path dependency and stays cached).
# Usage: build-gateway.sh [profile]   (default: release)
# Invoke as: su -s /bin/bash imperialism -c "bash /srv/imperialism-lab/scripts/build-gateway.sh [debug|release]"
# (script form avoids multi-layer ssh/su quoting of the RUSTUP/CARGO env.)
set -e
cd /srv/imperialism-lab/gateway
export RUSTUP_HOME=/srv/imperialism-lab/.rustup
export CARGO_HOME=/srv/imperialism-lab/.cargo
export PATH="$CARGO_HOME/bin:$PATH"
case "$1" in release) cargo build --release;; *) cargo build;; esac
