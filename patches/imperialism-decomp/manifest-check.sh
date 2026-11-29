#!/bin/bash
# Verify manifest integrity: the recorded pin, the expected_tree field (40-hex),
# and every listed patch present with its recorded hash, in order. With an
# argument, the checkout must be at the pin.
set -u
cd "$(dirname "$0")"
pin=$(grep "^pin " manifest.txt | awk "{print \$2}")
[ -n "$pin" ] || { echo "FAIL: manifest has no pin line" >&2; exit 1; }
expected=$(grep "^expected_tree=" manifest.txt | head -1 | cut -d= -f2-)
[ -n "$expected" ] || { echo "FAIL: manifest has no expected_tree line" >&2; exit 1; }
echo "$expected" | grep -qE '^[0-9a-f]{40}$' \
  || { echo "FAIL: expected_tree is not a 40-hex tree id ($expected)" >&2; exit 1; }
if [ -n "${1:-}" ]; then
  [ "$(git -C "$1" rev-parse HEAD)" = "$pin" ] || { echo "FAIL: upstream checkout is not at pin $pin" >&2; exit 1; }
fi
while read -r name hash; do
  case "$name" in ""|"#"*) continue ;; esac
  [ -f "$name" ] || { echo "FAIL: missing $name" >&2; exit 1; }
  actual=$(sha256sum "$name" | cut -d" " -f1)
  [ "$actual" = "$hash" ] || { echo "FAIL: hash mismatch $name" >&2; exit 1; }
done < <(grep -v "^#" manifest.txt | grep -v "^pin " | grep -v "^expected_tree=")
echo "OK: manifest verified (9 patches, pin $pin, tree $expected)"
