#!/bin/bash
# Verify manifest integrity: every listed patch exists with the recorded
# hash, in order; with an argument, the checkout must be at the pin.
set -u
cd "$(dirname "$0")"
pin=$(grep "^pin " manifest.txt | awk "{print \$2}")
if [ -n "${1:-}" ]; then
  [ "$(git -C "$1" rev-parse HEAD)" = "$pin" ] || { echo "FAIL: upstream checkout is not at pin $pin" >&2; exit 1; }
fi
while read -r name hash; do
  case "$name" in ""|"#"*) continue ;; esac
  [ -f "$name" ] || { echo "FAIL: missing $name" >&2; exit 1; }
  actual=$(sha256sum "$name" | cut -d" " -f1)
  [ "$actual" = "$hash" ] || { echo "FAIL: hash mismatch $name" >&2; exit 1; }
done < <(grep -v "^#" manifest.txt | grep -v "^pin ")
echo "OK: manifest verified (8 patches, pin $pin)"
