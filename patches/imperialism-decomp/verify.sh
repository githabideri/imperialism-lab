#!/bin/bash
# Verify the live upstream checkout equals pin + the full ordered patch set,
# using a content-addressed TREE comparison (R09) instead of a textual
# `git diff`:
#   * independent of git's abbreviated-hash width (no diff index headers);
#   * staged, unstaged AND untracked non-ignored state are all captured by
#     construction (a stale staged edit can no longer hide behind `git diff`).
#
# The working tree is replayed into a throwaway index and a throwaway object
# store (with the checkout's objects mounted read-only as alternates), so this
# is READ-ONLY with respect to the repository: it never writes to .git and
# needs no write permission on the checkout (the build user can run it).
# The resulting tree-object hash is compared to the manifest's expected_tree.
# Tree-object hashes are content-addressed, so the value is identical
# regardless of which object store holds the blobs.
set -u
HERE="$(cd "$(dirname "$0")" && pwd)"
CHECKOUT="${1:-/srv/imperialism-lab/upstream}"

# 1. manifest integrity first: pin, expected_tree (40-hex), every patch hash.
bash "$HERE/manifest-check.sh" "$CHECKOUT" || exit 1
expected=$(grep "^expected_tree=" "$HERE/manifest.txt" | head -1 | cut -d= -f2-)
[ -n "$expected" ] || { echo "FAIL: manifest has no expected_tree" >&2; exit 1; }

# 2. rebuild the tree from the live checkout. The tree is always computed from
#    the repository toplevel (any path within the checkout is accepted and
#    normalised), so the exclude pathspecs stay repo-root-relative.
ROOT=$(git -C "$CHECKOUT" rev-parse --show-toplevel) || { echo "FAIL: $CHECKOUT is not a git checkout" >&2; exit 1; }
# Documented build-output excludes. target/ and friends are already
# gitignored upstream and never enter the tree; these cover the build outputs
# that are NOT gitignored:
#   rust/Cargo.lock  — cargo rewrites it on any direct workspace build;
#                      dependency-resolution state, not patch source.
#   **/*.orig        — git apply backup files left by a failed/partial apply.
#   **/*.rej         — git apply rejection files, same origin.
EXCL=( ":(exclude)rust/Cargo.lock" ":(exclude,glob)**/*.orig" ":(exclude,glob)**/*.rej" )

# 3. throwaway object store + index. The checkout's objects are alternates
#    (read-only); new blobs written during `add` land in the temp store, so
#    the repository is never modified.
TMP=$(mktemp -d /var/tmp/imp-verify.XXXXXX)
OBJ="$TMP/objects"
mkdir -p "$OBJ/info"
COMMON=$(git -C "$ROOT" rev-parse --git-common-dir)
case "$COMMON" in /*) : ;; *) COMMON="$ROOT/$COMMON" ;; esac
export GIT_OBJECT_DIRECTORY="$OBJ"
export GIT_ALTERNATE_OBJECT_DIRECTORIES="$COMMON/objects"
export GIT_INDEX_FILE="$TMP/index"
trap 'rm -rf "$TMP"' EXIT
git -c advice.addIgnoredFile=false -C "$ROOT" read-tree HEAD
git -c advice.addIgnoredFile=false -C "$ROOT" add -A -- . "${EXCL[@]}"
actual=$(git -C "$ROOT" write-tree)

if [ "$actual" = "$expected" ]; then
  echo "OK: checkout tree equals pin + the full ordered patch set ($actual)"
  exit 0
fi
echo "FAIL: checkout tree $actual != expected $expected" >&2
echo "--- paths that differ from the expected tree ---" >&2
# Both tree objects are reachable from the (temp) object store + alternate.
git -C "$ROOT" diff --name-status "$expected" "$actual" 2>/dev/null | head -40 || true
exit 1
