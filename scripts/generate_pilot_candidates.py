#!/usr/bin/env python3
"""Generate Pilot Knowledge Candidates for the 3 approved documents."""

import hashlib
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

# ============================================================================
# Configuration
# ============================================================================
BASE = Path(__file__).resolve().parent.parent
STAGE3_PATHS = sorted((BASE / "output").glob("inventory_classification_*.json"))
if not STAGE3_PATHS:
    print("ERROR: No inventory_classification JSON found")
    sys.exit(1)
STAGE3_PATH = STAGE3_PATHS[-1]

SOURCE_DIR = BASE / "migration_sources" / "opencode_legacy" / "03_reports"
OUTPUT_DIR = BASE / "knowledge" / "candidates"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

TAXONOMY_DIR = BASE / "control" / "taxonomy"

# ============================================================================
# Load Taxonomy Domains
# ============================================================================
valid_domains = set()
for tax_file in TAXONOMY_DIR.glob("*.md"):
    # Pattern: `- `namespace/subdomain`
    matches = re.findall(r"`([a-z0-9_-]+/[a-z0-9_-]+(?:/[a-z0-9_-]+)*)`", tax_file.read_text())
    valid_domains.update(matches)

print(f"Loaded {len(valid_domains)} valid domain IDs from Taxonomy.")

# ============================================================================
# Load Stage 3 Results
# ============================================================================
with open(STAGE3_PATH, encoding="utf-8") as f:
    stage3_data = json.load(f)

results = stage3_data.get("results", [])
print(f"Found {len(results)} Stage 3 results.")

# ============================================================================
# Processing
# ============================================================================
generated_files = []

for res in results:
    filename = res.get("filename", "")
    print(f"\nProcessing: {filename}")

    # Locate Source File
    source_file = SOURCE_DIR / filename
    if not source_file.exists():
        print(f"  SKIP: Source file not found")
        continue

    # Read Source Content
    raw_text = source_file.read_text(encoding="utf-8")

    # Extract Body (remove existing Frontmatter if present)
    fm_match = re.match(r"^---\s*\n(.*?)\n---\s*\n(.*)$", raw_text, re.DOTALL)
    if fm_match:
        old_fm = fm_match.group(1)
        body = fm_match.group(2)
        # Strip leading whitespace from body
        body = body.lstrip()
    else:
        body = raw_text

    # Compute SHA-256 of the *Body* (to verify content integrity later)
    body_sha256 = hashlib.sha256(body.encode("utf-8")).hexdigest()

    # Compute SHA-256 of the *Full File* (for provenance)
    full_sha256 = hashlib.sha256(raw_text.encode("utf-8")).hexdigest()

    # Extract ID from filename (YYYYMMDDHHMMSS)
    id_match = re.match(r"(\d{14})", filename)
    doc_id = id_match.group(1) if id_match else filename.split(".")[0]
    
    # Extract Date
    try:
        dt = datetime.strptime(doc_id, "%Y%m%d%H%M%S")
        date_str = dt.strftime("%Y-%m-%d")
    except ValueError:
        date_str = "1970-01-01"

    # Domain Validation
    inferred_domains = res.get("scope", {}).get("domain", [])
    valid_doms = []
    invalid_doms = []
    for d in inferred_domains:
        if d in valid_domains:
            valid_doms.append(d)
        else:
            invalid_doms.append(d)

    # Build Frontmatter
    # We use a list of lines to build valid YAML manually
    fm_lines = []
    
    def add(key, val):
        fm_lines.append(f"{key}: {val}")

    def add_block(key):
        fm_lines.append(f"{key}:")

    def add_item(key, val, indent=0):
        pad = "  " * indent
        fm_lines.append(f"{pad}- {val}") # Simple list

    def add_dict_item(key, d, indent=0):
        pad = "  " * indent
        fm_lines.append(f"{pad}{key}:")
        for k, v in d.items():
            v_str = f"'{v}'" if isinstance(v, str) else v
            fm_lines.append(f"{pad}  {k}: {v_str}")

    # Core
    add("title", f"'{res.get('title', '')}'")
    add("aliases", f"[{filename}]")
    add("id", doc_id)
    add("date", date_str)
    add("tags", "[report, pilot]")
    add("status", "candidate")
    
    # Source
    add_block("source")
    add("  runtime", "opencode")
    add("  coordinator", "null")
    add("  agents", "[05_coder]")
    add("  handoff_id", "null")

    # Provenance
    add_block("provenance")
    add("  source_class", "legacy")
    add("  source_bucket", "opencode_legacy")
    add("  source_path", f"'opencode_legacy/03_reports/{filename}'")
    add("  source_sha256", full_sha256)
    add("  import_datetime", "2026-08-30T02:55:52+00:00") # Approx from run time
    add("  import_batch", "pilot_03reports_20260826")
    add("  verification", "unavailable")

    # Ownership
    add_block("ownership")
    add("  owner_role", f"'{res.get('ownership', {}).get('owner_role', 'null')}'")
    add("  owning_unit", f"'{res.get('ownership', {}).get('owning_unit', 'null')}'")
    add("  reviewer_role", "null")

    # Access
    add_block("access")
    add("  visibility", f"'{res.get('access', {}).get('visibility', 'organization')}'")
    add("  data_classification", f"'{res.get('access', {}).get('data_classification', 'business')}'")

    # Dependencies
    add_block("dependencies")
    add("  knowledge", "[]")
    add("  internal", "[]")
    add("  external", "[]")
    add("  operational", "[]")

    # Review Metadata
    add_block("review_metadata")
    add("  dependency_note", "'Stage 3 detected no explicit references in text.'")
    add("  content_integrity", "'Unredacted for fidelity (Internal Review)'")
    add("  access_status", "'Unapproved / Pending'")
    add("  domain_validation", "'Taxonomy Validator check: Unverified'")
    add("  technical_notes", "'ensure_ascii=False normalization confirmed. WAF/Tokenizer root cause unconfirmed.'")

    # Scope
    add_block("scope")
    add("  organization", "null")
    # Organizational Units
    units = res.get('scope', {}).get('organizational_units', [])
    if units:
        add("  organizational_units", str(units).replace("'", ""))
    else:
        add("  organizational_units", "[]")
    add("  project", "null")
    # Systems
    systems = res.get('scope', {}).get('system', [])
    if systems:
        add("  system", str(systems).replace("'", ""))
    else:
        add("  system", "[]")
    # Domain (Only Valid)
    add("  domain", str(valid_doms).replace("'", ""))

    # Unverified
    add_block("unverified")
    add("  domain_candidates", "[]") if not invalid_doms else None
    if invalid_doms:
        # Manually write list of dicts
        pad = "  "
        fm_lines.append(f"{pad}domain_candidates:")
        for d in invalid_doms:
            fm_lines.append(f"{pad}  - value: '{d}'")
            fm_lines.append(f"{pad}    basis: 'inferred'")
            fm_lines.append(f"{pad}    confidence: 0.6")

    # Classification Basis
    basis = res.get("classification_basis", {})
    add_block("classification_basis")
    # Simplified dumping for known keys
    keys = ["document_type", "domain", "owner_role", "audience", "tags"]
    for k in keys:
        if k in basis:
            v = basis[k]
            basis_str = v.get("basis", "unknown")
            conf = v.get("confidence")
            line = f"  {k}:\n    basis: '{basis_str}'"
            if conf is not None:
                line += f"\n    confidence: {conf}"
            fm_lines.append(line)
    # Add static ones
    fm_lines.append("  visibility:\n    basis: 'assigned'\n    policy: 'default: organization'")
    fm_lines.append("  data_classification:\n    basis: 'assigned'\n    policy: 'default: business'")

    # Lifecycle
    add_block("lifecycle")
    add("  current_validity", "unknown")
    add("  last_verified", "null")
    add("  review_cycle", "none")
    add("  next_review", "null")
    add("  superseded_by", "null")

    # Evidence
    add_block("evidence")
    add("  level", "unverified")

    # Join Frontmatter
    fm_text = "\n".join(fm_lines)

    # Construct Output
    # Filename: pilot-{type}-{id}.md
    doc_type = res.get("document_type", "other")
    out_filename = f"pilot-{doc_type}-{doc_id}.md"
    out_path = OUTPUT_DIR / out_filename

    final_content = f"---\n{fm_text}\n---\n\n{body}"

    # Write
    out_path.write_text(final_content, encoding="utf-8")
    print(f"  -> Wrote: {out_path}")
    
    # Verification
    # Re-read and check body
    new_text = out_path.read_text(encoding="utf-8")
    new_fm_match = re.match(r"^---\s*\n(.*?)\n---\s*\n(.*)$", new_text, re.DOTALL)
    if new_fm_match:
        new_body = new_fm_match.group(2).lstrip()
        new_body_sha = hashlib.sha256(new_body.encode("utf-8")).hexdigest()
        
        if new_body_sha == body_sha256:
            print(f"  [PASS] Content SHA-256 Integrity Verified.")
        else:
            print(f"  [FAIL] Content SHA-256 Mismatch!")
            print(f"    Expected: {body_sha256}")
            print(f"    Got:      {new_body_sha}")
    else:
        print(f"  [FAIL] Could not parse generated Frontmatter.")

    generated_files.append(out_filename)

print(f"\n=== Generation Summary ===")
print(f"Files generated: {len(generated_files)}")
for f in generated_files:
    print(f"  - {f}")
