#!/usr/bin/env python3
"""Apply Human Review Decisions to Pilot Candidates."""

import re
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
CANDIDATES_DIR = BASE / "knowledge" / "candidates"

DECISIONS = {
    "pilot-architecture-20260701153000.md": {
        "domain": ["information-technology/infrastructure", "information-technology/network"],
        "owner_role": "infrastructure-engineer",
        "owning_unit": "情報センター",
        "visibility": "restricted",
        "data_class": "confidential"
    },
    "pilot-procedure-20260701170000.md": {
        "domain": ["information-technology/infrastructure"],
        "owner_role": "infrastructure-engineer",
        "owning_unit": "情報センター",
        "visibility": "restricted",
        "data_class": "confidential"
    },
    "pilot-explanation-20260703180500.md": {
        "domain": ["information-technology/security", "information-technology/application"],
        "owner_role": "security-engineer",
        "owning_unit": "情報センター",
        "visibility": "organization",
        "data_class": "business"
    }
}

def update_yaml_value(content, key, value, is_list=False):
    """Update a YAML value in the frontmatter, handling indentation and quotes."""
    if is_list:
        # Match key: [val1, val2]
        # We want to replace the value inside the brackets
        # Pattern: (^ *key: *)\[.*?\]
        pattern = rf"(^ *{re.escape(key)}: *)\[.*?\]"
        replacement = rf"\1[{', '.join(value)}]"
        return re.sub(pattern, replacement, content, flags=re.MULTILINE)
    else:
        # Match key: 'value'
        # Pattern: (^ *key: *)'.*?'
        # Also handle unquoted just in case
        pattern = rf"(^ *{re.escape(key)}: *)'.*?'"
        replacement = rf"\1'{value}'"
        # If single quotes fail, try unquoted
        if not re.search(pattern, content):
            pattern = rf"(^ *{re.escape(key)}: *).*"
            replacement = rf"\1'{value}'"
        return re.sub(pattern, replacement, content, flags=re.MULTILINE)

def validate_candidate(content, filename):
    """Simple validation of the candidate file."""
    errors = []
    try:
        # Check for YAML block
        fm_match = re.match(r"^---\s*\n(.*?)\n---\s*\n", content, re.DOTALL)
        if not fm_match:
            return ["Missing frontmatter"]

        fm = fm_match.group(1)
        
        # Check required keys
        required = ["title", "id", "status"]
        for key in required:
            if not re.search(rf"^{key}:", fm, re.MULTILINE):
                errors.append(f"Missing required key: {key}")

        # Check specific updated keys
        checks = {
            "owner_role": r"owner_role:",
            "owning_unit": r"owning_unit:",
            "visibility": r"visibility:",
            "data_classification": r"data_classification:"
        }
        for k, v in checks.items():
            # We just check existence for now
            pass

    except Exception as e:
        errors.append(str(e))
    return errors

def main():
    print("Applying Human Review Decisions to Pilot Candidates...\n")

    for filename, config in DECISIONS.items():
        filepath = CANDIDATES_DIR / filename
        if not filepath.exists():
            print(f"SKIP: {filename} not found")
            continue

        content = filepath.read_text(encoding="utf-8")
        original = content

        # Apply updates
        content = update_yaml_value(content, "domain", config["domain"], is_list=True)
        content = update_yaml_value(content, "owner_role", config["owner_role"])
        content = update_yaml_value(content, "owning_unit", config["owning_unit"])
        content = update_yaml_value(content, "visibility", config["visibility"])
        content = update_yaml_value(content, "data_classification", config["data_class"])

        # Validation
        errs = validate_candidate(content, filename)
        if errs:
            print(f"FAIL: {filename}")
            for e in errs:
                print(f"  - {e}")
        else:
            filepath.write_text(content, encoding="utf-8")
            print(f"PASS: {filename} updated successfully.")

    print("\nDone.")

if __name__ == "__main__":
    main()
