#!/bin/bash
# Build + run the retail art exporter.
# Usage: export-retail-art.sh [retail_dir] [out_dir]
#   defaults: /srv/imperialism/retail /srv/imperialism-lab-assets/art
# The output (game art) lives OUTSIDE the git repo and must never be committed.
set -e
cd /srv/imperialism-lab/tools/retail-art-export
export RUSTUP_HOME=/srv/imperialism-lab/.rustup
export CARGO_HOME=/srv/imperialism-lab/.cargo
export PATH="$CARGO_HOME/bin:$PATH"
cargo build
RETAIL=${1:-/srv/imperialism/retail}
OUT=${2:-/srv/imperialism-lab-assets/art}
./target/debug/retail-art-export "$RETAIL" "$OUT"
chown -R imperialism:imperialism "$OUT" 2>/dev/null || true
chmod -R a+rX "$OUT"
