#!/bin/bash
set -e
# F20: pipefail so a failing cargo cannot hide behind tail's exit status.
set -o pipefail
cd /srv/imperialism-lab/gateway
export RUSTUP_HOME=/srv/imperialism-lab/.rustup
export CARGO_HOME=/srv/imperialism-lab/.cargo
export PATH="$CARGO_HOME/bin:$PATH"
cargo check 2>&1 | tail -15
