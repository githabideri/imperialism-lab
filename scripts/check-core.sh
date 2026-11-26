#!/bin/bash
set -e
cd /srv/imperialism-lab/gateway
export RUSTUP_HOME=/srv/imperialism-lab/.rustup
export CARGO_HOME=/srv/imperialism-lab/.cargo
export PATH="$CARGO_HOME/bin:$PATH"
cargo check 2>&1 | tail -15
