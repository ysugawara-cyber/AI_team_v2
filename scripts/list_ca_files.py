#!/usr/bin/env python3
"""List all files in content_analysis JSON."""
import json
from pathlib import Path

base = Path(__file__).resolve().parent.parent
output = base / "output"
ca_files = sorted(output.glob("content_analysis_*.json"))
print("CA files:", [f.name for f in ca_files])

with open(ca_files[-1]) as f:
    data = json.load(f)

for entry in data["files"]:
    print(f"  {entry['filename']}")
