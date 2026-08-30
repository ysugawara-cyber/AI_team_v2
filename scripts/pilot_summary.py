#!/usr/bin/env python3
"""Phase 4.2 Pilot Summary Report."""
import json
import sys
from pathlib import Path

base = Path(__file__).resolve().parent.parent
inv_path = base / "output" / "inventory_mechanical.json"
scan_path = base / "output" / "secrets_scan_raw.json"

with open(inv_path, encoding="utf-8") as f:
    inv = json.load(f)
with open(scan_path, encoding="utf-8") as f:
    scan = json.load(f)

# 03_reports files only
reports = [r for r in inv["records"] if "03_reports" in r.get("relative_path", "")]

total_bytes = sum(r.get("size_bytes", 0) for r in reports)
ext_dist = {}
sha_map = {}
dups = []
for r in reports:
    ext = r.get("extension", "none")
    ext_dist[ext] = ext_dist.get(ext, 0) + 1
    sha = r.get("sha256", "")
    if sha in sha_map:
        dups.append((sha, sha_map[sha], r["filename"]))
    else:
        sha_map[sha] = r["filename"]

secrets = [f for f in scan["findings"] if f["category"] == "secret"]
sensitive = [f for f in scan["findings"] if f["category"] == "sensitive"]

sens_types = {}
for s in sensitive:
    t = s["type"]
    sens_types[t] = sens_types.get(t, 0) + 1

sec_types = {}
for s in secrets:
    t = s["type"]
    sec_types[t] = sec_types.get(t, 0) + 1

errors = [r for r in inv["records"] if r.get("error")]

print("=== Phase 4.2 Pilot Summary ===")
print(f"File count: {len(reports)}")
print(f"Total bytes: {total_bytes}")
print(f"Extension distribution: {ext_dist}")
print(f"Duplicate SHA-256: {len(dups)} groups")
for d in dups:
    print(f"  SHA {d[0][:16]}... : {d[1]} <-> {d[2]}")
print(f"Secret findings: {len(secrets)}")
print(f"Secret types: {sec_types}")
print(f"Sensitive findings: {len(sensitive)}")
print(f"Sensitive types: {sens_types}")
print(f"Errors: {len(errors)}")
for e in errors:
    print(f"  {e.get('relative_path', 'unknown')}: {e.get('error', '')}")
print(f"Skipped files: {inv.get('summary', {}).get('files_skipped', 0)} (non-03_reports .gitkeep files)")
print(f"Source verification: unavailable (original docs/03_reports/ had only .gitkeep)")
print(f"Import method: manual_copy")
print(f"Import batch: pilot_03reports_20260826")
