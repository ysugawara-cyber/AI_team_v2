#!/usr/bin/env python3
"""Validate updated Pilot Candidates."""

import re
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
CANDIDATES_DIR = BASE / "knowledge" / "candidates"

files = {
    "pilot-architecture-20260701153000.md": {
        "domain": ["information-technology/infrastructure", "information-technology/network"],
        "owner_role": "infrastructure-engineer",
        "visibility": "restricted",
        "data_class": "confidential"
    },
    "pilot-procedure-20260701170000.md": {
        "domain": ["information-technology/infrastructure"],
        "owner_role": "infrastructure-engineer",
        "visibility": "restricted",
        "data_class": "confidential"
    },
    "pilot-explanation-20260703180500.md": {
        "domain": ["information-technology/security", "information-technology/application"],
        "owner_role": "security-engineer",
        "visibility": "organization",
        "data_class": "business"
    }
}

print("=== Schema Validation for Updated Candidates ===\n")

for filename, expected in files.items():
    filepath = CANDIDATES_DIR / filename
    if not filepath.exists():
        print(f"FAIL: {filename} - File not found")
        continue

    content = filepath.read_text(encoding="utf-8")
    errors = []

    # 1. Frontmatter check
    fm_match = re.match(r"^---\s*\n(.*?)\n---\s*\n", content, re.DOTALL)
    if not fm_match:
        print(f"FAIL: {filename} - Missing frontmatter")
        continue

    fm = fm_match.group(1)

    # 2. Check required keys
    for key in ["title", "id", "status"]:
        if not re.search(rf"^{key}:", fm, re.MULTILINE):
            errors.append(f"Missing key: {key}")

    # 3. Check updated values
    # domain
    domain_list = expected["domain"]
    domain_pattern = r"domain:\s*\[(.*?)\]"
    domain_match = re.search(domain_pattern, fm)
    if domain_match:
        found_domains = [d.strip() for d in domain_match.group(1).split(",")]
        for d in domain_list:
            if d not in found_domains:
                errors.append(f"Domain mismatch: expected {d}, found {found_domains}")
    else:
        errors.append("Domain key missing or invalid format")

    # owner_role
    if f"owner_role: '{expected['owner_role']}'" not in fm:
        errors.append(f"Owner role mismatch: expected {expected['owner_role']}")

    # visibility
    if f"visibility: '{expected['visibility']}'" not in fm:
        errors.append(f"Visibility mismatch: expected {expected['visibility']}")

    # data_classification
    if f"data_classification: '{expected['data_class']}'" not in fm:
        errors.append(f"Data class mismatch: expected {expected['data_class']}")

    # 4. Check YAML structure (no broken keys)
    if re.search(r"owner_role:'", fm):
        errors.append("YAML format error: owner_role missing space")
    if re.search(r"visibility:'", fm):
        errors.append("YAML format error: visibility missing space")
    if re.search(r"data_classification:'", fm):
        errors.append("YAML format error: data_classification missing space")

    if errors:
        print(f"FAIL: {filename}")
        for e in errors:
            print(f"  - {e}")
    else:
        print(f"PASS: {filename}")

print("\n=== Validation Complete ===")
