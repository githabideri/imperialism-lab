#!/bin/bash
# Build the gateway and the town-rename utility, gated on verified source
# identity (R09).
#
# Steps:
#   1. verify.sh — the upstream checkout must be exactly pin + the ordered
#      patch set (content-addressed tree hash). Refuses to build otherwise.
#   2. generate a compile-time build stamp (gateway/src/build_stamp.json)
#      that the gateway embeds (include_str!) and reports on /v1/health, so a
#      running binary says what it was compiled from, not what the checkout
#      says now.
#   3. build the gateway, then the standalone town-rename crate (one heavy
#      job at a time; CARGO_BUILD_JOBS=2).
#   4. write a public-safe build-identity receipt under receipts/ (committed;
#      history is kept) with the pin, ordered patch hashes, the expected tree,
#      the built artifact hashes and a generic build-host class.
#
# The receipt and the stamp are public-safe: no host names, no IPs, no
# domains (the lab repo is public-mirrored; anything internal in them is a
# leak).
#
# Usage: build-gateway.sh [profile]   (default: release)
# Invoke as: su -s /bin/bash imperialism -c "bash /srv/imperialism-lab/scripts/build-gateway.sh [debug|release]"
set -e
LAB=/srv/imperialism-lab
PROFILE="${1:-release}"
PROFLIB=$( [ "$PROFILE" = "release" ] && echo release || echo debug )
export RUSTUP_HOME=$LAB/.rustup
export CARGO_HOME=$LAB/.cargo
export PATH="$CARGO_HOME/bin:$PATH"
export CARGO_BUILD_JOBS=2

PATCHDIR=$LAB/patches/imperialism-decomp
MANIFEST=$PATCHDIR/manifest.txt
UP=$LAB/upstream

echo "== 1/4 verifying upstream checkout identity =="
bash "$PATCHDIR/verify.sh" "$UP" || { echo "FATAL: upstream failed verification; not building" >&2; exit 1; }

echo "== 2/4 generating compile-time build stamp =="
STAMP=$LAB/gateway/src/build_stamp.json
pin=$(grep '^pin ' "$MANIFEST" | awk '{print $2}')
tree=$(grep '^expected_tree=' "$MANIFEST" | head -1 | cut -d= -f2-)
python3 - "$MANIFEST" "$pin" "$tree" "$STAMP" <<'PY'
import sys, json
manifest, pin, tree, out = sys.argv[1:5]
patches = []
for line in open(manifest):
    line = line.strip()
    if not line or line.startswith('#') or line.startswith('pin ') or line.startswith('expected_tree='):
        continue
    name, sha = line.split(None, 1)
    patches.append({"name": name, "sha256": sha})
doc = {
    "upstream_pin": pin,
    "expected_tree": tree,
    "build_host_class": "private lxc",
    "patches": patches,
}
open(out, "w").write(json.dumps(doc, indent=2, sort_keys=False) + "\n")
print("wrote", out, "(tree", tree, ",", len(patches), "patches)")
PY

echo "== 3/4 building gateway then town-rename (one heavy job at a time) =="
if [ "$PROFILE" = "release" ]; then FLAG="--release"; else FLAG=""; fi
cd "$LAB/gateway"
cargo build $FLAG
cd "$LAB/tools/town-rename"
cargo build $FLAG
GW_BIN=$LAB/gateway/target/$PROFLIB/imperialism-lab-gateway
TR_BIN=$LAB/tools/town-rename/target/$PROFLIB/town-rename
[ -x "$GW_BIN" ] || { echo "FATAL: gateway binary not produced at $GW_BIN" >&2; exit 1; }
[ -x "$TR_BIN" ] || { echo "FATAL: town-rename binary not produced at $TR_BIN" >&2; exit 1; }

echo "== 4/4 writing public-safe build-identity receipt =="
RECEIPTS=$LAB/receipts
mkdir -p "$RECEIPTS"
TS=$(date -u +%Y%m%dT%H%M%SZ)
RECEIPT=$RECEIPTS/build-identity-$TS.json
[ -e "$RECEIPT" ] && RECEIPT=$RECEIPTS/build-identity-$TS-$$ .json
python3 - "$MANIFEST" "$pin" "$tree" "$GW_BIN" "$TR_BIN" "$PROFILE" "$RECEIPT" <<'PY'
import sys, json, hashlib, datetime
manifest, pin, tree, gw, tr, profile, out = sys.argv[1:9]
def sha256(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(65536), b""):
            h.update(b)
    return h.hexdigest()
patches = []
for line in open(manifest):
    line = line.strip()
    if not line or line.startswith('#') or line.startswith('pin ') or line.startswith('expected_tree='):
        continue
    name, sha = line.split(None, 1)
    patches.append({"name": name, "sha256": sha})
doc = {
    "receipt": "imperialism-lab build identity",
    "profile": profile,
    "upstream_pin": pin,
    "expected_tree": tree,
    "patches": patches,
    "artifacts": {
        "gateway": {"sha256": sha256(gw), "path": "gateway/target/%s/imperialism-lab-gateway" % profile},
        "town_rename": {"sha256": sha256(tr), "path": "tools/town-rename/target/%s/town-rename" % profile},
    },
    "build_host_class": "private lxc",
    "generated_at": datetime.datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ"),
}
open(out, "w").write(json.dumps(doc, indent=2, sort_keys=False) + "\n")
print("wrote", out)
PY
echo "build complete (profile=$PROFILE): gateway + town-rename; receipt at $RECEIPT"
