#!/usr/bin/env python3
"""Generate pilot Stage 3 input with only 3 target documents."""
import json
from pathlib import Path

base = Path(__file__).resolve().parent.parent
output = base / "output"

ca_files = sorted(output.glob("content_analysis_*.json"))
if not ca_files:
    print("ERROR: No content_analysis JSON found")
    exit(1)

with ca_files[-1].open("r", encoding="utf-8") as f:
    ca_data = json.load(f)

# Target by date prefix (avoiding encoding issues)
target_prefixes = [
    "20260701153000",  # architecture: サーバー構成設計
    "20260701170000",  # procedure: 構築手順書
    "20260703180500",  # explanation: 非技術者向け説明資料
]

files = ca_data.get("files", [])
pilot_files = [f for f in files if any(f["filename"].startswith(p) for p in target_prefixes)]

print(f"Total files in source: {len(files)}")
print(f"Target prefixes: {len(target_prefixes)}")
print(f"Matched files: {len(pilot_files)}")

for f in pilot_files:
    print(f"  ✓ {f['filename']} (type: {f.get('document_type_candidate', '?')})")

matched_names = {f["filename"] for f in pilot_files}
if len(pilot_files) == 3:
    print(f"\n✓ All 3 targets matched exactly.")
else:
    print(f"\n✗ Expected 3, got {len(pilot_files)}")

pilot_output = {
    "files": pilot_files,
    "errors": [],
    "note": "Pilot Stage 3 input — 3 documents (architecture/procedure/explanation)",
}

pilot_path = output / "pilot_stage3_input_20260826.json"
with pilot_path.open("w", encoding="utf-8") as f:
    json.dump(pilot_output, f, ensure_ascii=False, indent=2)

print(f"\nWrote: {pilot_path}")
