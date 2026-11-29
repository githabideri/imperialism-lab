#!/bin/bash
# Apply the ordered patch set to the pinned upstream checkout.
# The manifest is the single source of order and identity.
set -u
HERE="$(cd "$(dirname "$0")" && pwd)"
CHECKOUT="${1:-/srv/imperialism-lab/upstream/rust}"
bash "$HERE/manifest-check.sh" "$CHECKOUT" || exit 1
if [ -n "$(git -C "$CHECKOUT" status --porcelain 2>/dev/null | grep -v "^??" || true)" ]; then
  echo "refusing: upstream checkout has uncommitted modifications (stash or review first)" >&2
  exit 1
fi
while read -r name hash; do
  case "$name" in ""|"#"*) continue ;; esac
  git -C "$CHECKOUT" apply --check "$HERE/$name" || { echo "FAIL: $name does not apply cleanly" >&2; exit 1; }
  git -C "$CHECKOUT" apply "$HERE/$name"
done < <(grep -v "^#" "$HERE/manifest.txt" | grep -v "^pin " | grep -v "^expected_tree=")
echo "applied all patches in the manifest to $CHECKOUT"
