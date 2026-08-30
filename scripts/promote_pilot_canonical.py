#!/usr/bin/env python3
"""Fail-closed Canonical promotion for the Phase 4.2 three-document Pilot.

This script intentionally supports only the approved Pilot candidates. It uses
the repository's constrained frontmatter shape and the Python standard library;
it does not attempt to be a general YAML implementation.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import tempfile
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any


if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")


BASE = Path(__file__).resolve().parent.parent
CANDIDATE_DIR = BASE / "knowledge" / "candidates"
CANONICAL_DIR = BASE / "knowledge" / "canonical"
MIGRATION_DIR = BASE / "migration_sources"
TAXONOMY_DIR = BASE / "control" / "taxonomy"

ACTOR_RE = re.compile(r"^human:[A-Za-z0-9._-]+$")
FRONTMATTER_RE = re.compile(r"\A---\s*\n(.*?)\n---\s*\n?(.*)\Z", re.DOTALL)

PILOT_DECISIONS: dict[str, dict[str, Any]] = {
    "pilot-architecture-20260701153000.md": {
        "id": "20260701153000",
        "domain": [
            "information-technology/infrastructure",
            "information-technology/network",
        ],
        "owning_unit": "情報センター",
        "owner_role": "infrastructure-engineer",
        "visibility": "restricted",
        "data_classification": "confidential",
        "current_validity": "unknown",
    },
    "pilot-procedure-20260701170000.md": {
        "id": "20260701170000",
        "domain": ["information-technology/infrastructure"],
        "owning_unit": "情報センター",
        "owner_role": "infrastructure-engineer",
        "visibility": "restricted",
        "data_classification": "confidential",
        "current_validity": "unknown",
    },
    "pilot-explanation-20260703180500.md": {
        "id": "20260703180500",
        "domain": [
            "information-technology/security",
            "information-technology/application",
        ],
        "owning_unit": "情報センター",
        "owner_role": "security-engineer",
        "visibility": "organization",
        "data_classification": "business",
        "current_validity": "unknown",
    },
}


@dataclass
class Document:
    frontmatter: str
    body: str


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def logical_text_sha256(path: Path) -> str:
    # Candidate generation used read_text(), so reproduce newline normalization.
    return sha256_bytes(path.read_text(encoding="utf-8").encode("utf-8"))


def raw_file_sha256(path: Path) -> str:
    return sha256_bytes(path.read_bytes())


def parse_document(text: str) -> Document:
    match = FRONTMATTER_RE.match(text)
    if not match:
        raise ValueError("missing or malformed YAML frontmatter envelope")
    return Document(match.group(1), match.group(2))


def yaml_unquote(value: str) -> str:
    value = value.strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in "'\"":
        return value[1:-1]
    return value


def yaml_quote(value: str) -> str:
    return json.dumps(value, ensure_ascii=False)


def top_scalar(frontmatter: str, key: str) -> str | None:
    match = re.search(rf"^{re.escape(key)}:\s*(.*?)\s*$", frontmatter, re.MULTILINE)
    return yaml_unquote(match.group(1)) if match else None


def top_block(frontmatter: str, key: str) -> str | None:
    lines = frontmatter.splitlines()
    start = next((i for i, line in enumerate(lines) if line == f"{key}:"), None)
    if start is None:
        return None
    end = start + 1
    while end < len(lines) and (lines[end].startswith(" ") or not lines[end].strip()):
        end += 1
    return "\n".join(lines[start + 1 : end])


def block_scalar(frontmatter: str, block: str, key: str) -> str | None:
    content = top_block(frontmatter, block)
    if content is None:
        return None
    match = re.search(rf"^  {re.escape(key)}:\s*(.*?)\s*$", content, re.MULTILINE)
    return yaml_unquote(match.group(1)) if match else None


def parse_inline_list(value: str | None) -> list[str]:
    if value is None:
        return []
    value = value.strip()
    if not (value.startswith("[") and value.endswith("]")):
        raise ValueError(f"expected inline list, got: {value}")
    inner = value[1:-1].strip()
    if not inner:
        return []
    return [yaml_unquote(item.strip()) for item in inner.split(",")]


def block_inline_list(frontmatter: str, block: str, key: str) -> list[str]:
    content = top_block(frontmatter, block)
    if content is None:
        raise ValueError(f"missing block: {block}")
    match = re.search(rf"^  {re.escape(key)}:\s*(.*?)\s*$", content, re.MULTILINE)
    if not match:
        raise ValueError(f"missing {block}.{key}")
    return parse_inline_list(match.group(1))


def load_taxonomy_domains() -> set[str]:
    domains: set[str] = set()
    for path in sorted(TAXONOMY_DIR.glob("*.md")):
        text = path.read_text(encoding="utf-8")
        namespace_match = re.search(r"所属:\s*`([a-z0-9-]+)/\*`", text)
        section_match = re.search(r"^## subdomain\s*$\n(.*?)(?=^## |\Z)", text, re.MULTILINE | re.DOTALL)
        if not namespace_match or not section_match:
            continue
        namespace = namespace_match.group(1)
        for subdomain in re.findall(r"^-\s+`([a-z0-9-]+)`\s+—", section_match.group(1), re.MULTILINE):
            domains.add(f"{namespace}/{subdomain}")
    if not domains:
        raise ValueError("Taxonomy Validator loaded zero domain IDs")
    return domains


def remove_top_block(lines: list[str], key: str) -> list[str]:
    start = next((i for i, line in enumerate(lines) if line == f"{key}:"), None)
    if start is None:
        return lines
    end = start + 1
    while end < len(lines) and (lines[end].startswith(" ") or not lines[end].strip()):
        end += 1
    return lines[:start] + lines[end:]


def add_provenance_fields(lines: list[str], candidate_ref: str, candidate_sha256: str) -> list[str]:
    start = lines.index("provenance:")
    end = start + 1
    while end < len(lines) and lines[end].startswith(" "):
        end += 1
    additions = [
        f"  candidate_ref: {yaml_quote(candidate_ref)}",
        f"  candidate_sha256: {candidate_sha256}",
    ]
    return lines[:end] + additions + lines[end:]


def mark_unverified_retrieval_excluded(lines: list[str]) -> list[str]:
    if "unverified:" not in lines:
        return lines
    start = lines.index("unverified:")
    end = start + 1
    while end < len(lines) and lines[end].startswith(" "):
        end += 1
    additions = [
        "  canonical_domain: false",
        "  retrieval_filter_eligible: false",
        "  note: \"domain_candidates are retained for audit only; they are not Canonical Domain values.\"",
    ]
    return lines[:end] + additions + lines[end:]


def set_classification_basis_verified(lines: list[str]) -> list[str]:
    """Mark only the Human-reviewed Canonical attributes as verified."""
    if "classification_basis:" not in lines:
        return lines
    start = lines.index("classification_basis:")
    end = start + 1
    while end < len(lines) and lines[end].startswith(" "):
        end += 1
    block = lines[start:end]
    targets = {"domain", "owner_role", "visibility", "data_classification"}
    current: str | None = None
    rewritten: list[str] = []
    for line in block:
        attribute_match = re.match(r"^  ([a-z_]+):\s*$", line)
        if attribute_match:
            current = attribute_match.group(1)
        if current in targets and re.match(r"^    basis:", line):
            line = "    basis: 'verified'"
        if current in {"visibility", "data_classification"} and re.match(r"^    policy:", line):
            continue
        rewritten.append(line)
    return lines[:start] + rewritten + lines[end:]


def parse_iso8601(value: str | None) -> bool:
    if not value:
        return False
    try:
        datetime.fromisoformat(value.replace("Z", "+00:00"))
        return True
    except ValueError:
        return False


def resolve_legacy_path(source_path: str) -> Path:
    path = (MIGRATION_DIR / source_path).resolve()
    migration_root = MIGRATION_DIR.resolve()
    if path != migration_root and migration_root not in path.parents:
        raise ValueError("provenance.source_path escapes migration_sources")
    return path


def validate_schema_candidate(frontmatter: str, expected_id: str) -> tuple[bool, list[str]]:
    errors: list[str] = []
    for field in ("title", "id", "date", "tags", "status"):
        if top_scalar(frontmatter, field) is None:
            errors.append(f"missing core field: {field}")
    if top_scalar(frontmatter, "id") != expected_id:
        errors.append("Knowledge ID does not match Pilot decision")
    if top_scalar(frontmatter, "status") != "candidate":
        errors.append("source document status must be candidate")
    for block in ("source", "provenance", "ownership", "access", "dependencies", "scope", "lifecycle", "evidence"):
        if top_block(frontmatter, block) is None:
            errors.append(f"missing block: {block}")
    if block_scalar(frontmatter, "lifecycle", "current_validity") != "unknown":
        errors.append("Pilot current_validity must remain unknown")
    return not errors, errors


def check_duplicates(candidate_ref: str, knowledge_id: str, expected_path: Path) -> tuple[bool, str]:
    if not CANONICAL_DIR.exists():
        return True, "no Canonical directory; no duplicate found"
    conflicts: list[str] = []
    for path in sorted(CANONICAL_DIR.glob("*.md")):
        try:
            doc = parse_document(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, ValueError) as exc:
            return False, f"cannot inspect existing Canonical {path.name}: {exc}"
        existing_id = top_scalar(doc.frontmatter, "id")
        existing_ref = block_scalar(doc.frontmatter, "provenance", "candidate_ref")
        if existing_id == knowledge_id or existing_ref == candidate_ref:
            if path.resolve() != expected_path.resolve():
                conflicts.append(path.as_posix())
            elif existing_id != knowledge_id or existing_ref != candidate_ref:
                conflicts.append(f"{path.as_posix()} (identity mismatch)")
    if conflicts:
        return False, "conflicting Canonical identity: " + ", ".join(conflicts)
    if expected_path.exists():
        return True, "same Knowledge ID and Candidate reference already use the deterministic output path"
    return True, "no matching Knowledge ID or Candidate reference found"


def build_canonical(
    candidate_text: str,
    candidate_ref: str,
    candidate_raw_sha: str,
    source_expected_sha: str,
    source_actual_sha: str,
    actor: str,
    approved_at: str,
) -> str:
    doc = parse_document(candidate_text)
    lines = doc.frontmatter.splitlines()
    lines = ["status: canonical" if line.startswith("status:") else line for line in lines]
    for key in ("approval", "quality", "migration_audit", "review_metadata", "lifecycle"):
        lines = remove_top_block(lines, key)
    lines = add_provenance_fields(lines, candidate_ref, candidate_raw_sha)
    lines = mark_unverified_retrieval_excluded(lines)
    lines = set_classification_basis_verified(lines)

    insert_at = lines.index("evidence:") if "evidence:" in lines else len(lines)
    canonical_blocks = [
        "approval:",
        "  approved_by_role: null",
        f"  approved_by_actor: {yaml_quote(actor)}",
        f"  approved_at: {yaml_quote(approved_at)}",
        "  review_scope:",
        "    ownership: reviewed",
        "    access_classification: reviewed",
        "    domain_taxonomy: validated",
        "quality:",
        "  source_integrity:",
        "    algorithm: sha256",
        f"    expected: {source_expected_sha}",
        f"    actual: {source_actual_sha}",
        "    verified: true",
        "  redaction:",
        "    state: unredacted",
        "    purpose: internal-review-fidelity",
        "  dependency_detection:",
        "    result: no-explicit-references-detected",
        "    method: stage-3",
        "migration_audit:",
        "  promotion_method: copy-first-non-destructive",
        "  candidate_immutable: true",
        "  pipeline_notes:",
        "    - \"ensure_ascii=False normalization confirmed; WAF/Tokenizer root cause unconfirmed.\"",
        "    - \"Pre-promotion access/domain review metadata was superseded by Human Approval.\"",
        "lifecycle:",
        "  current_validity: unknown",
        "  superseded_by: null",
    ]
    lines = lines[:insert_at] + canonical_blocks + lines[insert_at:]
    return "---\n" + "\n".join(lines) + "\n---\n\n" + doc.body.lstrip()


def validate_canonical_text(text: str, expected: dict[str, Any], candidate_ref: str) -> tuple[bool, list[str]]:
    errors: list[str] = []
    try:
        doc = parse_document(text)
    except ValueError as exc:
        return False, [str(exc)]
    fm = doc.frontmatter
    if top_scalar(fm, "id") != expected["id"]:
        errors.append("Canonical Knowledge ID changed")
    if top_scalar(fm, "status") != "canonical":
        errors.append("status is not canonical")
    actor = block_scalar(fm, "approval", "approved_by_actor")
    if not actor or not ACTOR_RE.fullmatch(actor):
        errors.append("Canonical approval actor is not human:*")
    if block_scalar(fm, "lifecycle", "current_validity") != "unknown":
        errors.append("current_validity is not unknown")
    lifecycle = top_block(fm, "lifecycle") or ""
    for forbidden in ("last_verified", "review_cycle", "next_review"):
        if re.search(rf"^  {forbidden}:", lifecycle, re.MULTILINE):
            errors.append(f"Canonical lifecycle must omit {forbidden}")
    if block_scalar(fm, "provenance", "candidate_ref") != candidate_ref:
        errors.append("candidate_ref missing or changed")
    for field in ("source_path", "source_sha256", "import_batch", "candidate_sha256"):
        if not block_scalar(fm, "provenance", field):
            errors.append(f"provenance.{field} missing")
    try:
        if block_inline_list(fm, "scope", "domain") != expected["domain"]:
            errors.append("Canonical scope.domain differs from Human Review decision")
    except ValueError as exc:
        errors.append(str(exc))
    unverified = top_block(fm, "unverified") or ""
    if "  retrieval_filter_eligible: false" not in unverified:
        errors.append("unverified domain retrieval exclusion is missing")
    quality = top_block(fm, "quality") or ""
    if "  source_integrity:" not in quality or "  redaction:" not in quality:
        errors.append("machine-readable integrity/redaction quality blocks are missing")
    return not errors, errors


def evaluate_candidate(
    filename: str,
    decision: dict[str, Any],
    valid_domains: set[str],
    actor: str | None,
    approved_at: str | None,
    allow_identity_preserving_replace: bool,
) -> dict[str, Any]:
    candidate_path = CANDIDATE_DIR / filename
    candidate_ref = candidate_path.relative_to(BASE).as_posix()
    output_path = CANONICAL_DIR / f"{decision['id']}.md"
    result: dict[str, Any] = {
        "candidate": candidate_ref,
        "canonical_id": decision["id"],
        "output_path": output_path.relative_to(BASE).as_posix(),
    }

    if not candidate_path.exists():
        result.update({"promotion_eligibility": "FAIL", "error": "Candidate not found"})
        return result

    candidate_text = candidate_path.read_text(encoding="utf-8")
    candidate_raw_sha = raw_file_sha256(candidate_path)
    result["candidate_sha256_before"] = candidate_raw_sha
    try:
        doc = parse_document(candidate_text)
    except ValueError as exc:
        result.update({"promotion_eligibility": "FAIL", "error": str(exc)})
        return result

    schema_ok, schema_errors = validate_schema_candidate(doc.frontmatter, decision["id"])
    result["schema_validation"] = {"status": "PASS" if schema_ok else "FAIL", "errors": schema_errors}

    try:
        candidate_domains = block_inline_list(doc.frontmatter, "scope", "domain")
        undefined_domains = [domain for domain in candidate_domains if domain not in valid_domains]
        domain_ok = candidate_domains == decision["domain"] and not undefined_domains
        domain_detail = {
            "status": "PASS" if domain_ok else "FAIL",
            "domains": candidate_domains,
            "undefined": undefined_domains,
            "unverified_domain_candidates_used": False,
        }
    except ValueError as exc:
        domain_ok = False
        domain_detail = {"status": "FAIL", "domains": [], "undefined": [], "error": str(exc)}
    result["domain_validation"] = domain_detail

    ownership_actual = {
        "owner_role": block_scalar(doc.frontmatter, "ownership", "owner_role"),
        "owning_unit": block_scalar(doc.frontmatter, "ownership", "owning_unit"),
    }
    ownership_expected = {key: decision[key] for key in ("owner_role", "owning_unit")}
    ownership_ok = ownership_actual == ownership_expected
    result["ownership_human_review"] = {
        "status": "PASS" if ownership_ok else "FAIL",
        "decision_match": ownership_ok,
    }

    access_actual = {
        "visibility": block_scalar(doc.frontmatter, "access", "visibility"),
        "data_classification": block_scalar(doc.frontmatter, "access", "data_classification"),
    }
    access_expected = {key: decision[key] for key in ("visibility", "data_classification")}
    access_ok = access_actual == access_expected
    result["access_human_review"] = {
        "status": "PASS" if access_ok else "FAIL",
        "decision_match": access_ok,
    }

    actor_ok = bool(actor and ACTOR_RE.fullmatch(actor))
    time_ok = parse_iso8601(approved_at)
    approval_ok = actor_ok and time_ok
    result["human_approval_validation"] = {
        "status": "PASS" if approval_ok else "FAIL",
        "actor_namespace_valid": actor_ok,
        "approved_at_valid": time_ok,
        "error": None if approval_ok else "--approved-by-actor human:<id> and ISO-8601 --approved-at are required",
    }

    provenance_fields = {
        field: block_scalar(doc.frontmatter, "provenance", field)
        for field in ("source_path", "source_sha256", "import_batch")
    }
    provenance_ok = all(provenance_fields.values())
    source_path: Path | None = None
    source_actual_sha: str | None = None
    body_match = False
    integrity_error: str | None = None
    try:
        if not provenance_ok:
            raise ValueError("source_path, source_sha256, or import_batch missing")
        source_path = resolve_legacy_path(provenance_fields["source_path"] or "")
        if not source_path.is_file():
            raise ValueError(f"Legacy Source not found: {source_path}")
        source_actual_sha = logical_text_sha256(source_path)
        source_doc_text = source_path.read_text(encoding="utf-8")
        try:
            source_body = parse_document(source_doc_text).body.lstrip()
        except ValueError:
            source_body = source_doc_text
        body_match = doc.body.lstrip() == source_body.lstrip()
        integrity_ok = source_actual_sha == provenance_fields["source_sha256"] and body_match
    except (OSError, UnicodeError, ValueError) as exc:
        integrity_ok = False
        integrity_error = str(exc)
    result["integrity_validation"] = {
        "status": "PASS" if integrity_ok else "FAIL",
        "source_sha256_match": bool(source_actual_sha and source_actual_sha == provenance_fields["source_sha256"]),
        "candidate_body_matches_legacy_body": body_match,
        "error": integrity_error,
    }
    result["provenance_validation"] = {
        "status": "PASS" if provenance_ok else "FAIL",
        "candidate_ref": candidate_ref,
        "legacy_source": provenance_fields["source_path"],
        "import_batch": provenance_fields["import_batch"],
        "source_sha256": provenance_fields["source_sha256"],
    }

    duplicate_ok, duplicate_detail = check_duplicates(candidate_ref, decision["id"], output_path)
    result["duplicate_check"] = {
        "status": "PASS" if duplicate_ok else "FAIL",
        "detail": duplicate_detail,
    }

    checks = (schema_ok, domain_ok, ownership_ok, access_ok, approval_ok, integrity_ok, provenance_ok, duplicate_ok)
    eligible = all(checks)
    result["promotion_eligibility"] = "PASS" if eligible else "FAIL"

    if eligible and source_actual_sha and actor and approved_at:
        canonical_text = build_canonical(
            candidate_text,
            candidate_ref,
            candidate_raw_sha,
            provenance_fields["source_sha256"] or "",
            source_actual_sha,
            actor,
            approved_at,
        )
        canonical_ok, canonical_errors = validate_canonical_text(canonical_text, decision, candidate_ref)
        result["planned_canonical_validation"] = {
            "status": "PASS" if canonical_ok else "FAIL",
            "errors": canonical_errors,
        }
        if not canonical_ok:
            result["promotion_eligibility"] = "FAIL"
        if output_path.exists():
            try:
                existing_text = output_path.read_text(encoding="utf-8")
                if existing_text == canonical_text:
                    result["duplicate_check"] = {
                        "status": "PASS",
                        "detail": "existing Canonical matches the same Knowledge ID, Candidate reference, and promotion payload",
                    }
                    result["promotion_action"] = "no-op-existing"
                else:
                    if allow_identity_preserving_replace:
                        result["duplicate_check"] = {
                            "status": "PASS",
                            "detail": "authorized regeneration: existing Canonical has the same Knowledge ID and Candidate reference",
                        }
                        result["promotion_action"] = "replace-existing"
                    else:
                        result["duplicate_check"] = {
                            "status": "FAIL",
                            "detail": "deterministic output path exists but its promotion payload differs",
                        }
                        result["promotion_eligibility"] = "FAIL"
                        result["promotion_action"] = "fail-conflict"
            except (OSError, UnicodeError) as exc:
                result["duplicate_check"] = {
                    "status": "FAIL",
                    "detail": f"cannot compare existing Canonical payload: {exc}",
                }
                result["promotion_eligibility"] = "FAIL"
                result["promotion_action"] = "fail-conflict"
        else:
            result["promotion_action"] = "create"
        result["_canonical_text"] = canonical_text
        result["_source_path"] = str(source_path)
        result["_source_raw_sha_before"] = raw_file_sha256(source_path)
    return result


def public_result(result: dict[str, Any]) -> dict[str, Any]:
    return {key: value for key, value in result.items() if not key.startswith("_")}


def promote(results: list[dict[str, Any]]) -> None:
    if not all(result.get("promotion_eligibility") == "PASS" for result in results):
        raise RuntimeError("fail-closed: not all Pilot candidates are eligible")

    # Prepare every payload before creating/changing the Canonical directory.
    payloads: list[tuple[Path, str, bool]] = []
    for result in results:
        path = BASE / result["output_path"]
        text = result["_canonical_text"]
        if path.exists():
            existing_text = path.read_text(encoding="utf-8")
            if existing_text != text and result.get("promotion_action") != "replace-existing":
                raise RuntimeError(f"fail-closed: existing Canonical differs: {path}")
            payloads.append((path, text, existing_text == text))
        else:
            payloads.append((path, text, False))

    CANONICAL_DIR.mkdir(parents=True, exist_ok=True)
    temporary: list[tuple[Path, Path]] = []
    try:
        for path, text, already_exists in payloads:
            if already_exists:
                continue
            with tempfile.NamedTemporaryFile(
                mode="w", encoding="utf-8", newline="\n", delete=False, dir=CANONICAL_DIR, prefix=".promotion-", suffix=".tmp"
            ) as handle:
                handle.write(text)
                temporary.append((Path(handle.name), path))
        for temp_path, final_path in temporary:
            temp_path.replace(final_path)
    finally:
        for temp_path, _ in temporary:
            if temp_path.exists():
                temp_path.unlink()

    # Post-promotion Canonical validation and immutable evidence checks.
    for result in results:
        canonical_path = BASE / result["output_path"]
        canonical_text = canonical_path.read_text(encoding="utf-8")
        candidate_text = (BASE / result["candidate"]).read_text(encoding="utf-8")
        decision = PILOT_DECISIONS[Path(result["candidate"]).name]
        valid, errors = validate_canonical_text(canonical_text, decision, result["candidate"])
        canonical_body = parse_document(canonical_text).body.lstrip()
        candidate_body = parse_document(candidate_text).body.lstrip()
        body_integrity = canonical_body == candidate_body
        if not body_integrity:
            errors.append("Canonical body differs from the approved Candidate body")
            valid = False
        result["post_promotion_canonical_validation"] = {
            "status": "PASS" if valid else "FAIL",
            "errors": errors,
        }
        result["canonical_body_integrity"] = {
            "status": "PASS" if body_integrity else "FAIL",
            "candidate_body_sha256": sha256_bytes(candidate_body.encode("utf-8")),
            "canonical_body_sha256": sha256_bytes(canonical_body.encode("utf-8")),
        }
        candidate_after = raw_file_sha256(BASE / result["candidate"])
        source_after = raw_file_sha256(Path(result["_source_path"]))
        immutable = candidate_after == result["candidate_sha256_before"] and source_after == result["_source_raw_sha_before"]
        result["immutability_validation"] = {
            "status": "PASS" if immutable else "FAIL",
            "candidate_unchanged": candidate_after == result["candidate_sha256_before"],
            "legacy_source_unchanged": source_after == result["_source_raw_sha_before"],
        }
        if not valid or not immutable:
            raise RuntimeError(f"post-promotion validation failed: {canonical_path}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--dry-run", action="store_true", help="validate only; do not create Canonical files")
    mode.add_argument("--promote", action="store_true", help="promote only when every preflight check passes")
    parser.add_argument("--approved-by-actor", help="required human:<id> approval actor")
    parser.add_argument("--approved-at", help="required ISO-8601 Human Approval timestamp")
    parser.add_argument(
        "--replace-existing",
        action="store_true",
        help="explicitly regenerate an existing Canonical only when Knowledge ID and Candidate reference are unchanged",
    )
    parser.add_argument("--report", type=Path, help="optional JSON report path under the workspace")
    args = parser.parse_args()

    try:
        valid_domains = load_taxonomy_domains()
    except (OSError, UnicodeError, ValueError) as exc:
        print(json.dumps({"status": "FAIL", "error": str(exc)}, ensure_ascii=False, indent=2))
        return 1

    results = [
        evaluate_candidate(
            filename,
            decision,
            valid_domains,
            args.approved_by_actor,
            args.approved_at,
            args.replace_existing,
        )
        for filename, decision in PILOT_DECISIONS.items()
    ]
    all_pass = all(result.get("promotion_eligibility") == "PASS" for result in results)

    if args.promote:
        if not all_pass:
            print("FAIL-CLOSED: Promotion was not executed because preflight did not pass for all candidates.", file=sys.stderr)
        else:
            try:
                promote(results)
            except (OSError, UnicodeError, ValueError, RuntimeError) as exc:
                print(f"FAIL-CLOSED: {exc}", file=sys.stderr)
                all_pass = False

    report = {
        "mode": "promote" if args.promote else "dry-run",
        "overall": "PASS" if all_pass else "FAIL",
        "approval": {
            "approved_by_actor": args.approved_by_actor,
            "approved_at": args.approved_at,
            "scope": sorted(decision["id"] for decision in PILOT_DECISIONS.values()),
            "current_validity_approval": False,
        },
        "taxonomy_domain_count": len(valid_domains),
        "promotion_executed": bool(args.promote and all_pass),
        "results": [public_result(result) for result in results],
    }
    output = json.dumps(report, ensure_ascii=False, indent=2)
    print(output)

    if args.report:
        report_path = args.report if args.report.is_absolute() else BASE / args.report
        try:
            report_path.resolve().relative_to(BASE.resolve())
        except ValueError:
            print("FAIL-CLOSED: --report must be inside the workspace", file=sys.stderr)
            return 1
        report_path.parent.mkdir(parents=True, exist_ok=True)
        report_path.write_text(output + "\n", encoding="utf-8")

    return 0 if all_pass else 1


if __name__ == "__main__":
    sys.exit(main())
