#!/bin/bash
# Verify the working tree equals pin + the full ordered patch set, using
# the committed expected-full.diff (no temporary checkout: this host has
# no room for a second materialization).
set -u
HERE="$(cd "$(dirname "$0")" && pwd)"
CHECKOUT="${1:-/srv/imperialism-lab/upstream/rust}"
bash "$HERE/manifest-check.sh" "$CHECKOUT" || exit 1
if diff -u "$HERE/expected-full.diff" <(git -C "$CHECKOUT" diff) > /dev/null; then
  echo "OK: checkout equals pin + the full ordered patch set"
else
  echo "FAIL: checkout diff drifts from expected-full.diff (first drift below)" >&2
  diff -u "$HERE/expected-full.diff" <(git -C "$CHECKOUT" diff) | head -40
  exit 1
fi
