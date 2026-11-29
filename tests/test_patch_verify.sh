#!/usr/bin/env bash
# test_patch_verify.sh — proof for R09 (deterministic patch verification).
#
# It exercises the content-addressed tree verifier (patches/imperialism-decomp/
# verify.sh) and shows it:
#   (a) passes on the live checkout with git core.abbrev set to 7, 9 and 12
#       (no abbreviated-hash sensitivity — the old textual diff failed on
#       identical source when the checkout's abbrev width differed);
#   (b) FAILS when an unrelated tracked file is modified AND staged (the
#       old `git diff` excluded staged changes, so this canary slipped through);
#   (c) FAILS on a stray untracked, non-excluded file;
#   (d) PASSES on an untracked file that is on the build-output exclude list.
#
# (b)/(c)/(d) are injected into a throwaway worktree materialized from the
# pinned upstream repo and torn down at the end; the live upstream checkout is
# never modified. The upstream repo path defaults to the lab host's checkout
# and can be overridden as $1 (point it at any clone that has the pin).
set -u
cd "$(dirname "$0")/.."
# Absolute HERE so `git -C <worktree> apply "$HERE/$name"` resolves the patch
# file from the lab repo, not from inside the worktree.
HERE="$(pwd)/patches/imperialism-decomp"
UP="${1:-/srv/imperialism-lab/upstream}"
PIN=$(grep '^pin ' "$HERE/manifest.txt" | awk '{print $2}')
[ -n "$PIN" ] || { echo "FATAL: no pin in manifest" >&2; exit 1; }
command -v git >/dev/null 2>&1 || { echo "FATAL: git not found" >&2; exit 1; }

PASS=0; FAIL=0
ok()  { echo "PASS: $1"; PASS=$((PASS+1)); }
bad() { echo "FAIL: $1"; FAIL=$((FAIL+1)); }

# Run verify.sh against $1, optionally injecting core.abbrev=$2 via the git
# environment (the on-disk config of the checkout is never touched).
run_verify() { # $1=checkout [$2=abbrev]
  local a=${2:-}
  if [ -n "$a" ]; then
    GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=core.abbrev GIT_CONFIG_VALUE_0="$a" \
      bash "$HERE/verify.sh" "$1" >/dev/null 2>&1
  else
    bash "$HERE/verify.sh" "$1" >/dev/null 2>&1
  fi
  return $?
}

# --------------------------------------------------------------------------
# (a) live checkout verifies across different abbrev widths
# --------------------------------------------------------------------------
echo "== (a) abbreviation independence on the live checkout =="
for a in 7 9 12; do
  if run_verify "$UP" "$a"; then
    ok "a: live checkout verifies with core.abbrev=$a"
  else
    bad "a: live checkout FAILED to verify with core.abbrev=$a"
  fi
done

# --------------------------------------------------------------------------
# (b)/(c)/(d) drift cases, all in a throwaway worktree
# --------------------------------------------------------------------------
WT="/var/tmp/imp-pv-wt-$$"
cleanup() { git -C "$UP" worktree remove --force "$WT" >/dev/null 2>&1 || rm -rf "$WT"; git -C "$UP" worktree prune >/dev/null 2>&1 || true; }
trap cleanup EXIT

if ! git -C "$UP" worktree add --detach "$WT" "$PIN" >/dev/null 2>&1; then
  echo "FATAL: could not materialize the pin at $WT" >&2; exit 1
fi
while read -r name hash; do
  case "$name" in ""|"#"*) continue ;; esac
  git -C "$WT" apply "$HERE/$name" || { echo "FATAL: $name did not apply in scratch" >&2; exit 1; }
done < <(grep -v "^#" "$HERE/manifest.txt" | grep -v "^pin " | grep -v "^expected_tree=")

# sanity: the clean, patch-applied scratch verifies.
if run_verify "$WT"; then ok "sanity: clean patch-applied scratch verifies"; else bad "sanity: clean scratch did NOT verify"; fi

# (b) an unrelated tracked file, modified and STAGED (git diff shows nothing).
echo "# canary: staged unrelated edit" >> "$WT/AGENTS.md"
git -C "$WT" add AGENTS.md
if run_verify "$WT"; then bad "b: a staged unrelated tracked edit was NOT detected"; else ok "b: a staged unrelated tracked edit makes verification FAIL"; fi
git -C "$WT" checkout HEAD -- AGENTS.md   # restore index AND worktree to HEAD

# (c) a stray untracked file that is NOT on the exclude list.
echo "stray" > "$WT/rust/STRAY_CANARY.txt"
if run_verify "$WT"; then bad "c: a stray untracked non-excluded file was NOT detected"; else ok "c: a stray untracked non-excluded file makes verification FAIL"; fi
rm -f "$WT/rust/STRAY_CANARY.txt"

# (d) an untracked file that IS on the build-output exclude list (.rej).
echo "reject junk" > "$WT/rust/foo.rej"
if run_verify "$WT"; then ok "d: an untracked .rej (on the exclude list) is ignored"; else bad "d: an untracked .rej was NOT ignored"; fi
rm -f "$WT/rust/foo.rej"

cleanup; trap - EXIT

echo
echo "PATCH VERIFY: PASS=$PASS FAIL=$FAIL"
[ "$FAIL" -eq 0 ] && { echo "RESULT: PASS"; exit 0; }
echo "RESULT: FAIL"
exit 1
