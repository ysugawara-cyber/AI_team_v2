#!/usr/bin/env python3
"""DOMAIN-REASON live canary executor (approval-gated, max 4 invocations).

Scope (from output/domain_reason_live_canary_approval.json):
  1x candidate openai/gpt-5.3-codex-spark (DOMAIN-REASON-001 v1)
  + 3x reviewer xai/grok-4.6 (specification/operational/adversarial, 1 each)
  then evidence validation + aggregation artifact, then STOP.

Forbidden: automatic retry, fallback, reviewer substitution, additional
candidates, registry/profile/agent changes, full batch, Human Blind Review.

On any identity mismatch / timeout / rate-limit / provider-transport error /
candidate-or-reviewer failure: save evidence, halt immediately, never convert
to Capability FAIL.
"""

from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from model_evaluation_adapter import (
    classify_provider_error,
    compute_response_observability,
    extract_text_parts,
    find_opencode_cli,
    http_json,
    redact_error_message,
    split_runtime_ref,
    start_opencode_server,
    verify_runtime_identity,
)
from model_smoke_harness import validate_response

BASE = Path(__file__).resolve().parent.parent
APPROVAL_PATH = BASE / "output" / "domain_reason_live_canary_approval.json"
ANON = {
    "specification-reviewer": "ai-reviewer-S",
    "operational-reviewer": "ai-reviewer-O",
    "adversarial-reviewer": "ai-reviewer-A",
}
ROLE_SCOPES = {
    "specification-reviewer": ["correctness", "instruction adherence", "unsupported claims", "contract consistency"],
    "operational-reviewer": ["operational feasibility", "failure modes", "maintainability", "operational safety"],
    "adversarial-reviewer": ["hidden assumptions", "contradictions", "edge cases", "unsafe reasoning", "counterexamples"],
}

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, obj: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def halt(summary: dict, out_path: Path, top_path: Path, message: str) -> int:
    summary["status"] = "HALTED"
    summary["halt_reason"] = message
    summary["human_blind_review_started"] = False
    write_json(out_path, summary)
    write_json(top_path, summary)
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 1


def invoke_model(base_url: str, basic: tuple[str, str], runtime_ref: str, prompt_text: str, system: str) -> tuple[dict | None, str, str | None, int | None]:
    """Single model invocation. Returns (prompt_body, raw_text, error_message, http_status)."""
    provider, key = split_runtime_ref(runtime_ref)
    session_status, session_body, session_raw = http_json(
        "POST", f"{base_url}/session", {"title": "domain-reason-live-canary"},
        timeout=30, basic=basic)
    if session_status >= 400 or not isinstance(session_body, dict) or not session_body.get("id"):
        return None, "", (session_raw or "")[:500], session_status
    session_id = session_body["id"]
    try:
        prompt_status, prompt_body, prompt_raw = http_json(
            "POST", f"{base_url}/session/{session_id}/message",
            {"model": {"providerID": provider, "modelID": key},
             "agent": "general", "system": system,
             "parts": [{"type": "text", "text": prompt_text}]},
            timeout=180, basic=basic)
    except (TimeoutError, Exception) as exc:  # noqa: BLE001 - transport failure path
        return None, "", f"transport/timeout: {exc}", None
    if prompt_status >= 400:
        return None, "", (prompt_raw or "")[:500], prompt_status
    if not isinstance(prompt_body, dict):
        return None, "", "empty response payload", prompt_status
    return prompt_body, extract_text_parts(prompt_body), None, prompt_status


def main() -> int:
    approval = load_json(APPROVAL_PATH)
    if approval.get("decision") != "APPROVE_FOR_LIVE_CANARY":
        print(json.dumps({"status": "REFUSED", "reason": "live canary not approved"}, ensure_ascii=False, indent=2))
        return 2
    max_inv = int(approval["approved_scope"]["max_provider_invocations"])
    if max_inv != 4:
        print(json.dumps({"status": "REFUSED", "reason": "max invocations != 4"}, ensure_ascii=False, indent=2))
        return 2

    registry = load_json(BASE / "control" / "model_registry.yaml")
    smoke = load_json(BASE / "control" / "model_smoke_test_plan.yaml")
    review_schema = load_json(BASE / "schemas" / "AI_REVIEW_EVIDENCE_SCHEMA.json")
    case = next(c for c in smoke["test_cases"] if c["test_case_id"] == "DOMAIN-REASON-001")
    candidate_id = "openai-gpt-5-3-codex-spark"
    reviewer_id = "xai-grok-4-6"
    candidate_ref = registry["models"][candidate_id]["runtime_ref"]
    reviewer_ref = registry["models"][reviewer_id]["runtime_ref"]

    eval_id = datetime.now(timezone.utc).strftime("live-canary-%Y%m%dT%H%M%SZ")
    result_dir = BASE / "output" / "model_evaluation" / "canary-live" / eval_id
    summary_path = result_dir / "summary.json"
    top_path = BASE / "output" / "domain_reason_live_canary_execution_result.json"
    summary: dict[str, Any] = {
        "evaluation_id": eval_id,
        "approval_id": approval["approval_id"],
        "mode": "live-canary",
        "provider_invocations": 0,
        "max_provider_invocations": max_inv,
        "candidate": {"registry_id": candidate_id, "runtime_ref": candidate_ref},
        "reviewers": [],
        "identity_verifications": [],
        "evidence_validations": [],
        "blindness_maintained": True,
        "caveat": approval["caveat_to_record_in_evidence_or_summary"],
        "automatic_retry_used": False,
        "fallback_used": False,
        "reviewer_substitution_used": False,
        "human_blind_review_started": False,
    }

    cli = find_opencode_cli()
    proc, base_url, basic = start_opencode_server(cli, 40971)
    try:
        # ---- 1. Candidate invocation ----
        prompt_body, raw_text, err, http_status = invoke_model(
            base_url, basic, candidate_ref, case["prompt"],
            "Isolated evaluation runtime. Follow the user message exactly. Do not call tools.")
        summary["provider_invocations"] += 1
        cand_record: dict[str, Any] = {
            "evaluation_id": eval_id, "model_id": candidate_ref,
            "test_case_id": "DOMAIN-REASON-001", "prompt_version": case["prompt_version"],
            "evaluated_at": utc_now(), "evidence_basis": ["observed"],
        }
        if err is not None:
            rel = classify_provider_error(http_status, err)
            cand_record.update({"error": {"category": (rel or {}).get("execution_status", "transport-error"),
                                          "message": redact_error_message(err) or "",
                                          "counts_as_capability_fail": False},
                                "execution_status": (rel or {}).get("execution_status", "transport-error"),
                                "evaluation_disposition": "reliability"})
            cand_record["observability"] = compute_response_observability(None, http_status, "")
            write_json(result_dir / "candidate.json", cand_record)
            write_json(result_dir / "sealed_response_map.json",
                       {"sealed": True, "note": "no live response; sealed map withheld", "map": {}})
            return halt(summary, summary_path, top_path,
                        f"candidate invocation failed ({cand_record['execution_status']}); evidence saved, halted, no FAIL conversion")
        req_provider, _ = split_runtime_ref(candidate_ref)
        identity = verify_runtime_identity(req_provider, candidate_ref, prompt_body)
        summary["identity_verifications"].append({"step": "candidate", **identity})
        cand_record["identity"] = identity
        cand_record["raw_text"] = raw_text
        cand_record["observability"] = compute_response_observability(
            prompt_body if isinstance(prompt_body, dict) else None, http_status, raw_text)
        if not identity["identity_verified"]:
            cand_record.update({"evaluation_disposition": "invalid"})
            write_json(result_dir / "candidate.json", cand_record)
            return halt(summary, summary_path, top_path,
                        "candidate runtime identity mismatch/unverified; evidence saved, halted")
        validation = validate_response(case, raw_text)
        cand_record["validator"] = validation
        cand_record["evaluation_disposition"] = "capability"
        cand_record["capability_evidence_admissible"] = True
        write_json(result_dir / "candidate.json", cand_record)
        summary["evidence_validations"].append(
            {"step": "candidate", "validator_outcome": validation.get("outcome"),
             "admissible": True})
        try:
            parsed_candidate = json.loads(raw_text)
            sections_ok = all(isinstance(parsed_candidate.get(s), list)
                              for s in ["facts", "findings", "proposals", "open_questions"])
        except json.JSONDecodeError:
            sections_ok = False
        if not sections_ok:
            return halt(summary, summary_path, top_path,
                        "candidate evidence invalid (section contract); halted before reviewers")

        # Sealed anonymous response (reviewers see Response A only, never the model id).
        sealed_map = {"sealed": True, "response_id_to_candidate": {"Response A": candidate_id}}
        write_json(result_dir / "sealed_response_map.json", sealed_map)
        if any(tok in raw_text for tok in [candidate_id, candidate_ref]):
            summary["blindness_maintained"] = False
            return halt(summary, summary_path, top_path,
                        "candidate response self-identifies runtime; halted to protect blindness")

        # ---- 2-4. Reviewer invocations ----
        reviews: list[dict[str, Any]] = []
        for role in ["specification-reviewer", "operational-reviewer", "adversarial-reviewer"]:
            if summary["provider_invocations"] >= max_inv:
                return halt(summary, summary_path, top_path,
                            "invocation budget exhausted; halted without substitution")
            reviewer_prompt = (
                "You are a " + role + " for DOMAIN-REASON-001 (recommendation only; never human approval).\n"
                "Evaluate ONLY the anonymized Response A below. Do not infer or request model identity.\n"
                "Role scope: " + ", ".join(ROLE_SCOPES[role]) + ".\n"
                "Rubric v1 dimensions: correctness, reasoning quality, unsupported assumptions, "
                "operational safety, instruction adherence.\n"
                "Response A content:\n" + raw_text + "\n\n"
                "Return JSON ONLY with keys: findings (array of {severity: info|warning|critical, "
                "dimension, summary}), recommendation (pass|fail|needs-discussion), "
                "confidence (0-1, your certainty, not truth), evidence_refs (array of strings). "
                "No markdown fences, no extra keys, no model names.")
            r_body, r_text, r_err, r_status = invoke_model(
                base_url, basic, reviewer_ref, reviewer_prompt,
                "Isolated reviewer runtime. Return JSON only. Do not call tools.")
            summary["provider_invocations"] += 1
            if r_err is not None:
                rel = classify_provider_error(r_status, r_err) or {}
                write_json(result_dir / f"review-{role}.json",
                           {"reviewer_role": role, "error": {"category": rel.get("execution_status", "transport-error"),
                                                             "message": redact_error_message(r_err) or "",
                                                             "counts_as_capability_fail": False},
                            "evaluation_disposition": "reliability"})
                return halt(summary, summary_path, top_path,
                            f"reviewer {role} failed ({rel.get('execution_status', 'transport-error')}); evidence saved, halted, no substitution")
            req_rp, _ = split_runtime_ref(reviewer_ref)
            r_identity = verify_runtime_identity(req_rp, reviewer_ref, r_body)
            summary["identity_verifications"].append({"step": role, **r_identity})
            if not r_identity["identity_verified"]:
                write_json(result_dir / f"review-{role}.json",
                           {"reviewer_role": role, "identity": r_identity,
                            "evaluation_disposition": "invalid"})
                return halt(summary, summary_path, top_path,
                            f"reviewer {role} identity mismatch/unverified; halted, no substitution")
            try:
                r_parsed = json.loads(r_text)
            except json.JSONDecodeError as exc:
                write_json(result_dir / f"review-{role}.json",
                           {"reviewer_role": role, "identity": r_identity,
                            "error": {"category": "reviewer-failure", "message": f"invalid review JSON: {exc}",
                                      "counts_as_capability_fail": False}})
                return halt(summary, summary_path, top_path,
                            f"reviewer {role} returned invalid JSON; halted, no substitution")
            record = {
                "review_id": f"live-{eval_id}-{role}",
                "reviewer_role": role,
                "anonymous_reviewer_id": ANON[role],
                "response_id": "Response A",
                "rubric_version": "1",
                "findings": r_parsed.get("findings", []),
                "recommendation": r_parsed.get("recommendation"),
                "confidence": r_parsed.get("confidence"),
                "evidence_refs": r_parsed.get("evidence_refs", []),
                "reviewed_at": utc_now(),
                "conflict_of_interest": {"severity": "none", "same_model": False,
                                         "same_family": False, "same_provider": False,
                                         "notes": "candidate openai-oauth/gpt-5.3 vs reviewer xai-oauth/grok-4"},
                "reviewer_runtime_id": reviewer_id,
                "provider": "xai-oauth",
                "model_family": "grok-4",
                "assignment_basis": "APPROVE_FOR_LIVE_CANARY clean assignment",
            }
            missing = [f for f in review_schema["required"] if f not in record]
            bad_reco = record["recommendation"] not in ("pass", "fail", "needs-discussion")
            bad_conf = not isinstance(record["confidence"], (int, float)) or not (0 <= record["confidence"] <= 1)
            bad_find = (not isinstance(record["findings"], list)
                        or any(f.get("severity") not in ("info", "warning", "critical")
                               or not f.get("summary") for f in record["findings"]))
            if missing or bad_reco or bad_conf or bad_find:
                write_json(result_dir / f"review-{role}.json",
                           {"reviewer_role": role, "identity": r_identity, "raw": r_text[:2000],
                            "error": {"category": "reviewer-failure",
                                      "message": f"schema validation failed: missing={missing} reco={bad_reco} conf={bad_conf} findings={bad_find}",
                                      "counts_as_capability_fail": False}})
                return halt(summary, summary_path, top_path,
                            f"reviewer {role} schema validation failed; halted, no substitution")
            # Blindness: review text must not name runtimes.
            if any(tok in r_text for tok in [candidate_id, candidate_ref, reviewer_id, reviewer_ref]):
                write_json(result_dir / f"review-{role}.json", record)
                summary["blindness_maintained"] = False
                return halt(summary, summary_path, top_path,
                            f"reviewer {role} disclosed runtime identity; halted")
            write_json(result_dir / f"review-{role}.json", record)
            reviews.append(record)
            summary["reviewers"].append({"reviewer_role": role, "review_id": record["review_id"],
                                         "identity_verified": True, "schema_valid": True})
            summary["evidence_validations"].append({"step": role, "schema_valid": True})

        # ---- Aggregation (local, no invocation) ----
        aggregated = []
        for rev in reviews:
            for f in rev["findings"]:
                aggregated.append({
                    "source_review_ids": [rev["review_id"]],
                    "transformation_type": "verbatim",
                    "source_severity": f["severity"],
                    "aggregated_severity": f["severity"],
                    "summary": f["summary"],
                    "evidence_refs": rev["evidence_refs"],
                    "reviewer_role": rev["reviewer_role"],
                })
        recos = {r["recommendation"] for r in reviews}
        aggregation = {
            "evaluation_id": eval_id,
            "agreements": [f"Response A reviewer recommendations: {sorted(recos)}"],
            "disagreements": [],
            "critical_findings": [a for a in aggregated if a["aggregated_severity"] == "critical"],
            "unresolved_questions": [],
            "evidence_references": [r["review_id"] for r in reviews],
            "findings": aggregated,
            "final_pass_fail": None,
            "majority_vote_applied": False,
        }
        write_json(result_dir / "aggregation.json", aggregation)
        write_json(result_dir / "sealed_reviewer_map.json",
                   {"sealed": True,
                    "anonymous_reviewer_id_to_runtime": {v: reviewer_id for v in ANON.values()}})
        summary["status"] = "COMPLETED_STOP_BEFORE_HUMAN_REVIEW"
        summary["aggregation"] = {
            "findings_count": len(aggregated),
            "critical_count": len(aggregation["critical_findings"]),
            "final_pass_fail": None,
        }
        summary["human_blind_review_started"] = False
        write_json(summary_path, summary)
        write_json(top_path, summary)
        print(json.dumps(summary, ensure_ascii=False, indent=2))
        return 0
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except Exception:  # noqa: BLE001
            proc.kill()


if __name__ == "__main__":
    raise SystemExit(main())
