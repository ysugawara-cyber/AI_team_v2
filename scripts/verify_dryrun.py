#!/usr/bin/env python3
"""Full dry-run prompt extraction for all 3 pilot documents."""
import json
import sys
from pathlib import Path

base = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(base / "scripts"))

from inventory_classification import build_classification_prompt

# Load pilot input
pilot_path = base / "output" / "pilot_stage3_input_20260826.json"
with pilot_path.open("r", encoding="utf-8") as f:
    pilot_data = json.load(f)

print(f"=== Pilot Input: {len(pilot_data['files'])} documents ===\n")

for i, entry in enumerate(pilot_data["files"], 1):
    filename = entry["filename"]
    prompt = build_classification_prompt(entry)

    # Verify constraints in THIS specific prompt
    checks = {
        "current_validity / unknown": "current_validity" in prompt and "unknown" in prompt,
        "Do NOT invent (dependencies)": "Do NOT invent" in prompt,
        "NOT Authorization": "NOT authorization" in prompt.lower() or "access control" in prompt.lower(),
        "basis distinction": all(x in prompt for x in ["explicit", "inferred", "assigned"]),
        "confidence ≠ truth": "classification certainty" in prompt.lower() or "factual truth" in prompt.lower(),
        "ownership inferred not fact": "inferred" in prompt and "confidence" in prompt,
        "Hallucination check": "hallucination" in prompt.lower() or "Do NOT create entities" in prompt,
        "Missing status handling": "missing" in prompt.lower() and "status" in prompt.lower(),
    }

    print(f"--- Document {i}: {filename} ---")
    print(f"Prompt length: {len(prompt)} chars")
    print(f"\nConstraint checks:")
    for name, result in checks.items():
        status = "✓" if result else "✗"
        print(f"  {status} {name}")

    # Print full prompt
    print(f"\n{'='*60}")
    print(prompt)
    print(f"{'='*60}\n\n")
