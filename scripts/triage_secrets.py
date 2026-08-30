#!/usr/bin/env python3
"""Extract lines 640-700 from the server design document for secret triage."""
import sys
from pathlib import Path

base = Path(__file__).resolve().parent.parent
reports = base / "migration_sources" / "opencode_legacy" / "03_reports"

target = None
for f in sorted(reports.iterdir()):
    if f.name.startswith("20260701153000") and f.suffix == ".md":
        target = f
        break

if target is None:
    print("ERROR: file not found", file=sys.stderr)
    sys.exit(1)

print(f"File: {target.name}")
print(f"Path: {target}")
print()

with target.open("r", encoding="utf-8") as fh:
    lines = fh.readlines()

print(f"Total lines in file: {len(lines)}")
print()

for i in range(639, min(700, len(lines))):
    print(f"L{i+1}: {lines[i].rstrip()}")
