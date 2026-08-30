#!/usr/bin/env python3
"""Verify prompt constraints in inventory_classification.py."""
import re
import sys
from pathlib import Path

base = Path(__file__).resolve().parent.parent
script_path = base / "scripts" / "inventory_classification.py"

with script_path.open("r", encoding="utf-8") as f:
    script_text = f.read()

# Extract the prompt template
prompt_match = re.search(r'prompt = f"""(.*?)"""', script_text, re.DOTALL)
if not prompt_match:
    print("ERROR: Could not find prompt template")
    sys.exit(1)

prompt = prompt_match.group(1)

print("=== Prompt Constraint Verification ===\n")

constraints = [
    ("factual validity / no valid without review", [
        "current_validity",
        "unknown",
    ]),
    ("do not fabricate dependencies", [
        "Do NOT invent",
        "not present",
    ]),
    ("access metadata ≠ Authorization", [
        "NOT access control",
        "NOT authorization",
    ]),
    ("ownership not assumed as fact", [
        "infer",
        "confidence",
    ]),
    ("inferred / assigned / explicit distinction", [
        "basis",
        "inferred",
        "explicit",
        "assigned",
    ]),
    ("confidence ≠ truth", [
        "confidence",
        "certainty of classification",
    ]),
    ("hallucination control", [
        "Do NOT invent",
        "not present",
    ]),
]

all_ok = True
for name, keywords in constraints:
    found = any(kw.lower() in prompt.lower() for kw in keywords)
    status = "✓" if found else "✗"
    if not found:
        all_ok = False
    print(f"  {status} {name}")
    for kw in keywords:
        if kw.lower() in prompt.lower():
            print(f"      keyword: '{kw}'")
    print()

# Print full prompt for manual review
print("\n=== Full Prompt ===")
print(prompt[:500])
print("...")
print(prompt[-500:])

# Also check the build_record function for lifecycle.current_validity hardcoding
print("\n=== Lifecycle Validation ===")
if '"current_validity": "unknown"' in script_text or "'current_validity': 'unknown'" in script_text:
    print("  ✓ current_validity hardcoded to 'unknown'")
else:
    print("  ✗ current_validity not hardcoded to 'unknown'")
    all_ok = False

if all_ok:
    print("\n✓ All constraints verified in prompt and code.")
else:
    print("\n✗ Some constraints missing — prompt needs update.")
