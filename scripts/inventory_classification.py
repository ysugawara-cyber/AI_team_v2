#!/usr/bin/env python3
"""Stage 3: Classification — LLM-based metadata inference.

Reads content analysis results, infers organizational knowledge attributes,
and outputs classification records with basis/confidence tracking.

LLM API usage: Yes (configurable via env vars).
"""

import argparse
import csv
import json
import os
import re
import sys
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path


# ============================================================================
# Core Taxonomy (deployment-independent)
# ============================================================================

VALID_TYPES = {
    "troubleshooting", "procedure", "runbook", "architecture",
    "investigation", "decision", "reference", "report",
    "project-record", "handoff", "explanation",
}

VALID_VISIBILITY = {"public", "organization", "team", "restricted"}
VALID_DATA_CLASS = {"public", "business", "confidential", "secret"}
VALID_PORTABILITY = {"generic", "organization_specific", "unit_specific",
                     "system_specific", "non_portable"}
VALID_AUDIENCE = {"technical", "mixed", "non-technical", "executive"}
VALID_VALIDITY = {"unknown", "valid", "review-needed", "superseded", "expired"}
VALID_REVIEW_CYCLE = {"monthly", "quarterly", "annually", "on-change", "none"}
VALID_BASIS = {"explicit", "verified", "assigned", "inferred", "unknown"}
VALID_DEP_TYPE = {"knowledge", "internal", "external", "operational"}
VALID_DEP_RELATION = {"prerequisite", "related", "supersedes", "alternative"}
VALID_BLOCKER_TYPE = {"missing_credentials", "missing_access",
                      "unverified_dependency", "pending_review", "other"}
VALID_BLOCKER_STATUS = {"pending", "in-progress", "resolved", "accepted-risk"}

DEFAULT_VISIBILITY = "organization"
DEFAULT_DATA_CLASS = "business"
DEFAULT_PORTABILITY = "organization_specific"
DEFAULT_AUDIENCE = "technical"


# ============================================================================
# LLM API client (standard library only)
# ============================================================================

def call_llm(prompt: str) -> str:
    """Call LLM API via OpenAI-compatible endpoint."""
    api_key = os.environ.get("LLM_API_KEY", "")
    api_base = os.environ.get("LLM_API_BASE", "https://api.openai.com/v1")
    model = os.environ.get("LLM_MODEL", "gpt-4o-mini")

    if not api_key:
        raise RuntimeError(
            "LLM_API_KEY environment variable is not set. "
            "Set it or use --dry-run."
        )

    api_base = api_base.rstrip("/")
    url = f"{api_base}/chat/completions"

    payload = json.dumps({
        "model": model,
        "messages": [{"role": "user", "content": prompt}],
        "temperature": 0.1,
        "max_tokens": 8192,
    }, ensure_ascii=False).encode("utf-8")

    print(f"[API DEBUG] Prompt length: {len(prompt)} chars | Payload size: {len(payload)} bytes", flush=True)

    req = urllib.request.Request(
        url,
        data=payload,
        headers={
            "Content-Type": "application/json",
            "User-Agent": "AI-Team-Stage3-Classifier/0.1",
            "Authorization": f"Bearer {api_key}",
        },
        method="POST",
    )

    try:
        with urllib.request.urlopen(req, timeout=120) as resp:
            raw_bytes = resp.read()
            resp_body = raw_bytes.decode("utf-8", errors="replace")
            print(f"[DEBUG] raw_bytes len: {len(raw_bytes)}", flush=True)
            print(f"[DEBUG] resp_body repr: {repr(resp_body)}", flush=True)
            
            if not resp_body or not resp_body.strip():
                print(f"\n[DEBUG] Empty/Whitespace response from API.", flush=True)
                raise RuntimeError("Empty response from API")
            
            try:
                data = json.loads(resp_body)
                return data["choices"][0]["message"]["content"]
            except json.JSONDecodeError as e:
                print(f"\n[JSON PARSE ERROR] {e}", flush=True)
                print(f"[JSON PARSE ERROR] Response length: {len(resp_body)}", flush=True)
                print(f"[JSON PARSE ERROR] Response preview: {resp_body[:200]}", flush=True)
                raise
    except urllib.error.HTTPError as e:
        # Capture diagnostic info without leaking secrets or request body
        status = e.code
        reason = e.reason
        try:
            err_body_bytes = e.read()
            err_body = err_body_bytes.decode("utf-8", errors="replace")
        except Exception:
            err_body = "<unreadable>"

        # Limit output length for safety
        max_len = 2048
        if len(err_body) > max_len:
            err_body = err_body[:max_len] + "...<truncated>"

        # Try parsing as JSON for structured logging
        try:
            err_json = json.loads(err_body)
            print(f"\n[HTTP ERROR DIAG] Status: {status} | Reason: {reason}")
            print(f"[HTTP ERROR DIAG] Response JSON: {json.dumps(err_json, indent=2, ensure_ascii=False)}")
        except json.JSONDecodeError:
            print(f"\n[HTTP ERROR DIAG] Status: {status} | Reason: {reason}")
            print(f"[HTTP ERROR DIAG] Response Body (raw): {err_body}")

        raise  # Re-raise to maintain fail-closed behavior


# ============================================================================
# Classification prompt builder
# ============================================================================

def build_classification_prompt(entry: dict) -> str:
    """Build the LLM prompt for a single document classification."""
    title = entry.get("title", "") or entry.get("filename", "")
    content_preview = entry.get("content_preview", "")[:3000]
    headings = entry.get("headings", [])[:20]
    products = entry.get("referenced_products_systems", [])

    # Extract key text from headings
    heading_text = "\n".join(f"- {h}" for h in headings)

    prompt = f"""You are classifying a knowledge document for an organizational knowledge base.

## Document
Title: {title}
Headings:
{heading_text}

Products/Systems mentioned: {products}

Content preview (first 3000 chars):
{content_preview}

## Task
Return a JSON object with the following structure. Do NOT output anything except valid JSON.

```json
{{
  "document_type": "<one of: troubleshooting, procedure, runbook, architecture, investigation, decision, reference, report, project-record, handoff, explanation>",
  "document_type_confidence": <0.0-1.0>,
  "domain_candidates": ["<namespace/subdomain>", ...],
  "domain_confidence": <0.0-1.0>,
  "owner_role": "<role id or null>",
  "owner_role_confidence": <0.0-1.0>,
  "audience": "<one of: technical, mixed, non-technical, executive>",
  "audience_confidence": <0.0-1.0>,
  "portability": "<one of: generic, organization_specific, unit_specific, system_specific, non_portable>",
  "system_candidates": ["<system id>", ...],
  "org_unit_candidates": ["<org unit name>", ...],
  "knowledge_dependencies": ["<KB-id>", ...],
  "external_dependency_urls": ["<url>", ...],
  "blockers": [{{"type": "...", "description": "..."}}],
  "topics": ["<topic>", ...]
}}
```

## CRITICAL CONSTRAINTS

1. **NO REASONING / THINKING OUTPUT**: Do NOT output any thinking process, reasoning, or explanations. Output ONLY the JSON object.
2. **JSON ONLY**: The response must start with `{{` and end with `}}`.
3. If uncertain, use confidence < 0.5.
4. For owner_role, infer from content domain with appropriate confidence.
5. For domain, use namespace/subdomain format.
6. For org_unit_candidates, extract ONLY organizational units explicitly mentioned.
7. Do NOT invent information not present in the document.
"""
    return prompt


# ============================================================================
# JSON response parser
# ============================================================================

def parse_llm_response(text: str) -> dict:
    """Extract JSON from LLM response."""
    # Try to find JSON block
    match = re.search(r"```(?:json)?\s*\n(.*?)\n```", text, re.DOTALL)
    if match:
        return json.loads(match.group(1))
    # Fallback: try parsing the whole text
    return json.loads(text)


# ============================================================================
# Build classification record
# ============================================================================

def build_record(entry: dict, llm_result: dict | None) -> dict:
    """Build the full classification record."""
    has_llm = llm_result is not None

    doc_type = llm_result.get("document_type", "other") if has_llm else "other"
    doc_type_conf = llm_result.get("document_type_confidence", 0.0) if has_llm else 0.0
    if doc_type not in VALID_TYPES:
        doc_type = "other"
        doc_type_conf = 0.0

    domains = llm_result.get("domain_candidates", []) if has_llm else []
    domain_conf = llm_result.get("domain_confidence", 0.0) if has_llm else 0.0
    systems = llm_result.get("system_candidates", []) if has_llm else []
    org_units = llm_result.get("org_unit_candidates", []) if has_llm else []
    owner_role = llm_result.get("owner_role") if has_llm else None
    owner_role_conf = llm_result.get("owner_role_confidence", 0.0) if has_llm else 0.0
    audience = llm_result.get("audience", DEFAULT_AUDIENCE) if has_llm else DEFAULT_AUDIENCE
    audience_conf = llm_result.get("audience_confidence", 0.0) if has_llm else 0.0
    if audience not in VALID_AUDIENCE:
        audience = DEFAULT_AUDIENCE
    portability = llm_result.get("portability", DEFAULT_PORTABILITY) if has_llm else DEFAULT_PORTABILITY
    if portability not in VALID_PORTABILITY:
        portability = DEFAULT_PORTABILITY

    return {
        "filename": entry.get("filename", ""),
        "title": entry.get("title", ""),
        "document_type": doc_type,
        "domain": domains,
        "topic": llm_result.get("topics", []) if has_llm else [],
        "owner_role": owner_role,
        "audience": audience,
        "portability": portability,
        "system": systems,
        "organizational_units": org_units,
        "dependencies": {
            "knowledge": [{"ref": r, "relation": "prerequisite"}
                          for r in (llm_result.get("knowledge_dependencies", []) if has_llm else [])],
            "internal": [],
            "external": [{"url": u, "title": "", "credential_ref": None,
                          "verified_at": None, "status": "unknown"}
                         for u in (llm_result.get("external_dependency_urls", []) if has_llm else [])],
            "operational": [],
        },
        "blockers": llm_result.get("blockers", []) if has_llm else [],
        "classification_basis": {
            "title": {"basis": "explicit"},
            "document_type": {
                "basis": "inferred" if has_llm else "unknown",
                "confidence": round(doc_type_conf, 2),
            },
            "domain": {
                "basis": "inferred" if has_llm else "unknown",
                "confidence": round(domain_conf, 2),
                "domains": domains,
            },
            "owner_role": {
                "basis": "inferred" if has_llm and owner_role else "unknown",
                "confidence": round(owner_role_conf, 2),
            },
            "audience": {
                "basis": "inferred" if has_llm else "assigned",
                "confidence": round(audience_conf, 2),
            },
            "visibility": {
                "basis": "assigned",
                "policy": "default: organization",
            },
            "data_classification": {
                "basis": "assigned",
                "policy": "default: business",
            },
            "tags": {"basis": "explicit"},
            "organizational_units": {
                "basis": "explicit" if org_units else "unknown",
            },
        },
        "ownership": {
            "owner_role": owner_role,
            "owning_unit": org_units[0] if org_units else None,
            "reviewer_role": None,
        },
        "access": {
            "visibility": DEFAULT_VISIBILITY,
            "data_classification": DEFAULT_DATA_CLASS,
        },
        "transferability": {
            "handover_ready": False,
            "portability": portability,
            "audience": audience,
            "blockers": [],
            "transfer_notes": None,
        },
        "scope": {
            "organization": None,
            "organizational_units": org_units,
            "project": None,
            "system": systems,
            "domain": domains,
        },
        "lifecycle": {
            "current_validity": "unknown",  # NEVER set to valid via AI
            "last_verified": None,
            "review_cycle": "none",
            "next_review": None,
            "superseded_by": None,
        },
    }


# ============================================================================
# Main
# ============================================================================

def main() -> int:
    parser = argparse.ArgumentParser(
        description="Stage 3: LLM-based classification of knowledge documents."
    )
    parser.add_argument(
        "--input",
        type=Path,
        default=None,
        help="Path to content analysis JSON (auto-discovered if not specified).",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("output"),
        help="Output directory.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Build classification prompt only; do not call LLM API.",
    )
    parser.add_argument(
        "--max-files",
        type=int,
        default=None,
        help="Maximum number of files to classify (for testing).",
    )
    args = parser.parse_args()

    base = Path(__file__).resolve().parent.parent

    # Auto-discover content analysis JSON
    if args.input:
        ca_path = args.input
    else:
        output_dir = base / "output"
        ca_files = sorted(output_dir.glob("content_analysis_*.json"))
        if not ca_files:
            print("ERROR: No content analysis JSON found in output/", file=sys.stderr)
            return 1
        ca_path = ca_files[-1]

    with ca_path.open("r", encoding="utf-8") as f:
        ca_data = json.load(f)

    files = ca_data.get("files", [])
    if args.max_files:
        files = files[:args.max_files]

    results = []
    errors = []

    for i, entry in enumerate(files):
        filename = entry.get("filename", f"unknown_{i}")
        try:
            if args.dry_run:
                prompt = build_classification_prompt(entry)
                print(f"[DRY-RUN] Prompt for {filename}:")
                print(prompt[:200] + "...\n")
                llm_result = None
            else:
                prompt = build_classification_prompt(entry)
                raw = call_llm(prompt)
                llm_result = parse_llm_response(raw)

            record = build_record(entry, llm_result)
            results.append(record)
            print(f"Classified: {filename} -> type={record['document_type']}")

        except Exception as e:
            errors.append({"filename": filename, "error": str(e)})
            print(f"ERROR classifying {filename}: {e}", file=sys.stderr)

    # Write outputs
    args.output_dir.mkdir(parents=True, exist_ok=True)
    ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")

    json_path = args.output_dir / f"inventory_classification_{ts}.json"
    with json_path.open("w", encoding="utf-8") as f:
        json.dump({"results": results, "errors": errors}, f,
                  ensure_ascii=False, indent=2)

    csv_path = args.output_dir / f"inventory_classification_{ts}.csv"
    fieldnames = [
        "filename", "title", "document_type", "domain", "topic",
        "owner_role", "audience", "portability", "system",
        "organizational_units", "lifecycle.current_validity",
    ]
    with csv_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for r in results:
            row = {
                "filename": r["filename"],
                "title": r["title"],
                "document_type": r["document_type"],
                "domain": "; ".join(r["domain"]),
                "topic": "; ".join(r["topic"]),
                "owner_role": r["ownership"]["owner_role"] or "",
                "audience": r["transferability"]["audience"],
                "portability": r["transferability"]["portability"],
                "system": "; ".join(r["scope"]["system"]),
                "organizational_units": "; ".join(r["scope"]["organizational_units"]),
                "lifecycle.current_validity": r["lifecycle"]["current_validity"],
            }
            writer.writerow(row)

    # Summary
    type_dist = {}
    for r in results:
        t = r["document_type"]
        type_dist[t] = type_dist.get(t, 0) + 1

    print(f"\n=== Stage 3 Classification Summary ===")
    print(f"Files classified: {len(results)}")
    print(f"Errors: {len(errors)}")
    print(f"Document type distribution: {type_dist}")
    print(f"\nJSON: {json_path}")
    print(f"CSV:  {csv_path}")

    return 0


if __name__ == "__main__":
    sys.exit(main())
