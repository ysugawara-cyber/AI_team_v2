#!/usr/bin/env python3
"""Extract only secret findings from secrets_scan_raw.json."""
import json
from pathlib import Path

base = Path(__file__).resolve().parent.parent
scan_path = base / "output" / "secrets_scan_raw.json"

with scan_path.open("r", encoding="utf-8") as f:
    data = json.load(f)

secrets = [f for f in data["findings"] if f["category"] == "secret"]
print(f"Total secret findings: {len(secrets)}")
for s in secrets:
    print(f"\n--- File: {s['file_path']} | Line: {s['line_number']} | Type: {s['type']}")
    print(f"  Matched value: {s['matched_value']}")
    print(f"  Preview: {s['line_preview'][:120]}...")
