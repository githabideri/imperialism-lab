#!/usr/bin/env python3
"""Check this research bundle's local file integrity. No network or game execution."""
import hashlib
import json
from pathlib import Path
import sys

root = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else Path(__file__).resolve().parents[1]
manifest_path = root / "SHA256SUMS.json"
if not manifest_path.is_file():
    raise SystemExit("Missing SHA256SUMS.json; pass the unpacked bundle directory.")
manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
failures = []
for entry in manifest["files"]:
    file_path = root / entry["path"]
    if not file_path.is_file():
        failures.append("missing: " + entry["path"])
        continue
    digest = hashlib.sha256(file_path.read_bytes()).hexdigest()
    if digest != entry["sha256"]:
        failures.append("changed: " + entry["path"])
if failures:
    print("\n".join(failures))
    raise SystemExit(1)
print("Verified", len(manifest["files"]), "files. This checks bundle integrity, not gameplay.")
