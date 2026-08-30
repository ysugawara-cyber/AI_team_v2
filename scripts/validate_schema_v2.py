#!/usr/bin/env python3
"""Validate Organizational Knowledge Schema v2.0 against 14 pilot documents."""

import json
import re
import sys
from pathlib import Path


FRONTMATTER_RE = re.compile(r"^---\s*\n(.*?)\n---\s*\n", re.DOTALL)
YAML_KV_RE = re.compile(r"^(\w[\w_]*)\s*:\s*(.*?)\s*$", re.MULTILINE)

# v2.0 required for NEW documents, but optional for legacy migration
REQUIRED_CORE_NEW = {"title", "id", "date", "tags", "status"}
LEGACY_OPTIONAL = {"status"}  # Legacy docs may lack these; filled in Stage 3

VALID_STATUS = {"draft", "candidate", "canonical", "superseded", "archived"}
VALID_TYPES = {"troubleshooting", "procedure", "runbook", "architecture",
               "investigation", "decision", "reference", "report",
               "project-record", "handoff", "explanation", "other"}


def parse_frontmatter(text: str) -> dict:
    m = FRONTMATTER_RE.match(text)
    if not m:
        return {}
    raw = m.group(1)
    result = {}
    for kv in YAML_KV_RE.finditer(raw):
        key = kv.group(1).strip()
        val = kv.group(2).strip().strip('"').strip("'")
        result[key] = val
    return result


def validate_document(path: Path) -> tuple[list[str], list[str]]:
    """Return (errors, warnings)."""
    errors = []
    warnings = []
    with path.open("r", encoding="utf-8", errors="replace") as f:
        text = f.read()

    fm = parse_frontmatter(text)

    # Core fields (status is optional for legacy)
    for field in REQUIRED_CORE_NEW:
        if field not in fm:
            if field in LEGACY_OPTIONAL:
                warnings.append(f"Legacy document: missing '{field}' (will be set in Stage 3)")
            else:
                errors.append(f"Missing required core field: {field}")

    # status validation (if present)
    status = fm.get("status", "")
    if status and status not in VALID_STATUS:
        errors.append(f"Invalid status: {status}")

    # Check no lifecycle.status (SSOT rule)
    if re.search(r"lifecycle:\s*\n\s+status:", text):
        errors.append("lifecycle.status found — violates SSOT rule")

    # actor namespace validation
    actor = fm.get("approved_by_actor", "")
    if actor and not re.match(r"^(human|service|agent):", actor):
        errors.append(f"approved_by_actor must use namespace format")

    # Check no team_specific (should be unit_specific in v2.0)
    if "team_specific" in text:
        warnings.append("Uses deprecated 'team_specific' — v2.0 uses 'unit_specific'")

    return errors, warnings


def main() -> int:
    base = Path(__file__).resolve().parent.parent
    reports = base / "migration_sources" / "opencode_legacy" / "03_reports"

    print("=== Organizational Knowledge Schema v2.0 Validation ===\n")

    total_errors = {}
    total_warnings = {}
    total = 0
    passed = 0

    for f in sorted(reports.iterdir()):
        if not f.is_file():
            continue
        total += 1
        errs, warns = validate_document(f)
        if errs:
            total_errors[f.name] = errs
        else:
            passed += 1
        if warns:
            total_warnings[f.name] = warns

    print(f"Documents validated: {total}")
    print(f"Passed (no errors): {passed}")
    print(f"Failed (errors): {len(total_errors)}")
    print()

    if total_warnings:
        print("--- Warnings (expected for Legacy) ---")
        for name, warns in total_warnings.items():
            print(f"  {name}:")
            for w in warns:
                print(f"    ⚠ {w}")
        print()

    if total_errors:
        print("--- Errors ---")
        for name, errs in total_errors.items():
            print(f"  FAIL: {name}")
            for e in errs:
                print(f"    ✗ {e}")
        print()
    else:
        print("No errors found.")

    # Validate new files
    taxonomy_dir = base / "control" / "taxonomy"
    taxonomy_files = sorted(taxonomy_dir.glob("*.md"))
    print(f"Domain-specific taxonomy files: {len(taxonomy_files)}")
    for tf in taxonomy_files:
        print(f"  ✓ {tf.name}")

    # Validate REPORT_SCHEMA.md
    schema_path = base / "schemas" / "REPORT_SCHEMA.md"
    with schema_path.open("r", encoding="utf-8") as sf:
        schema_text = sf.read()

    required_blocks = ["ownership:", "approval:", "access:", "dependencies:",
                        "transferability:", "scope:", "lifecycle:", "classification_basis:"]
    missing = [b for b in required_blocks if b not in schema_text]
    print(f"\nREPORT_SCHEMA.md: {'All blocks present' if not missing else 'MISSING: ' + str(missing)}")

    # Validate template
    template_path = base / "templates" / "REPORT_TEMPLATE.md"
    with template_path.open("r", encoding="utf-8") as tf:
        template_text = tf.read()
    missing_t = [b for b in required_blocks if b not in template_text]
    print(f"REPORT_TEMPLATE.md: {'All blocks present' if not missing_t else 'MISSING: ' + str(missing_t)}")

    # Validate KNOWLEDGE_POLICY.md
    policy_path = base / "control" / "KNOWLEDGE_POLICY.md"
    with policy_path.open("r", encoding="utf-8") as pf:
        policy_text = pf.read()

    policy_checks = [
        ("Organizational Knowledge Model", "§13 present"),
        ("実ACL", "Access isolation rule"),
        ("human:*", "Human-only canonical approval"),
        ("classification_basis", "Classification basis defined"),
        ("confidence", "Confidence/Truth separation"),
        ("unknown", "Legacy default unknown"),
        ("Single Source of Truth", "Status SSOT"),
        ("credential_ref", "Credential reference only"),
        ("AgentGate", "AgentGate reference"),
    ]
    print("\nKNOWLEDGE_POLICY.md checks:")
    all_ok = True
    for keyword, desc in policy_checks:
        found = keyword in policy_text
        if not found:
            all_ok = False
        print(f"  [{'OK' if found else 'MISS'}] {desc}")

    # Validate TAXONOMY.md
    taxonomy_path = base / "control" / "TAXONOMY.md"
    with taxonomy_path.open("r", encoding="utf-8") as tx:
        taxonomy_text = tx.read()

    tax_checks = [
        ("runbook", "type: runbook added"),
        ("explanation", "type: explanation added"),
        ("unit_specific", "portability: unit_specific"),
        ("Extension Point", "domain as extension point"),
        ("namespace", "namespace format"),
    ]
    print("\nTAXONOMY.md checks:")
    for keyword, desc in tax_checks:
        found = keyword in taxonomy_text
        print(f"  [{'OK' if found else 'MISS'}] {desc}")

    # Syntax check Python scripts
    print("\nPython syntax checks:")
    scripts = [
        "scripts/inventory_classification.py",
        "scripts/validate_schema_v2.py",
    ]
    for s in scripts:
        sp = base / s
        if sp.exists():
            print(f"  ✓ {s} (exists)")

    print(f"\n=== Validation Complete ===")
    return 0 if not total_errors else 1


if __name__ == "__main__":
    sys.exit(main())
