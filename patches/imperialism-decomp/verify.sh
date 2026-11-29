#!/bin/bash
# Verify the live upstream checkout equals pin + the full ordered patch set,
# using a content-addressed TREE comparison (R09) instead of a textual
# `git diff`:
#   * independent of git's abbreviated-hash width (no diff index headers);
#   * staged, unstaged AND untracked non-ignored state are all captured by
#     construction (a stale staged edit can no longer hide behind `git diff`).
# The working tree is replayed into a temporary index (pin tree + `add -A`,
# minus the documented build-output excludes) and its tree-object hash is
# compared to the manifest's expected_tree.
set -u
HERE="$(cd "$(dirname "$0")" && pwd)"
CHECKOUT="${1:-/srv/imperialism-lab/upstream}"

# 1. manifest integrity first: pin, expected_tree (40-hex), every patch hash.
bash "$HERE/manifest-check.sh" "$CHECKOUT" || exit 1
expected=$(grep "^expected_tree=" "$HERE/manifest.txt" | head -1 | cut -d= -f2-)
[ -n "$expected" ] || { echo "FAIL: manifest has no expected_tree" >&2; exit 1; }

# 2. rebuild the tree from the live checkout. The tree is always computed
#    from the repository toplevel (any path within the checkout is accepted
#    and normalised), so the exclude pathspecs stay repo-root-relative.
ROOT=$(git -C "$CHECKOUT" rev-parse --show-toplevel) || { echo "FAIL: $CHECKOUT is not a git checkout" >&2; exit 1; }
# Documented build-output excludes. target/ and friends are already
# gitignored upstream and never enter the tree; these cover the build
# outputs that are NOT gitignored:
#   rust/Cargo.lock  — cargo rewrites it on any direct workspace build;
#                      dependency-resolution state, not patch source.
#   **/*.orig        — git apply backup files left by a failed/partial apply.
#   **/*.rej         — git apply rejection files, same origin.
EXCL=( ":(exclude)rust/Cargo.lock" ":(exclude,glob)**/*.orig" ":(exclude,glob)**/*.rej" )

IDX="/var/tmp/imp-verify-idx.$$"
rm -f "$IDX"
trap 'rm -f "$IDX"' EXIT
export GIT_INDEX_FILE="$IDX"
git -C "$ROOT" -c advice.addIgnoredFile=false read-tree HEAD
git -C "$ROOT" -c advice.addIgnoredFile=false add -A -- . "${EXCL[@]}"
actual=$(git -C "$ROOT" write-tree)
rm -f "$IDX"; trap - EXIT

if [ "$actual" = "$expected" ]; then
  echo "OK: checkout tree equals pin + the full ordered patch set ($actual)"
  exit 0
fi
echo "FAIL: checkout tree $actual != expected $expected" >&2
echo "--- paths that differ from the expected tree ---" >&2
git -C "$ROOT" diff --name-status "$expected" "$actual" 2>/dev/null | head -40 || true
exit 1
