#!/usr/bin/env python3
"""Single reproduction: candidate openai/gpt-5.3-codex-spark x1, DOMAIN-REASON-001 v1.

Approval-gated (APPROVE_SINGLE_REPRODUCTION, max 1 invocation). Purpose is
diagnosing the prior raw_text='', NOT capability reassessment. Stops after
candidate evidence is saved. No reviewers, no retry, no fallback.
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
APPROVAL_PATH = BASE / "output" / "domain_reason_repro_approval.json"

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def write_json(path: Path, obj: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def classify_empty(obs: dict[str, Any]) -> dict[str, Any]:
    locs = obs.get("text_location_detection") or []
    if obs.get("http_status") != 200 or obs.get("body_envelope_type") != "dict":
        return {"class": "capture-problem-likely",
                "basis": "non-2xx status or non-dict envelope"}
    if any(loc != "none" for loc in locs):
        return {"class": "shape-mismatch-likely",
                "basis": f"text detected outside extraction path: {locs}"}
    return {"class": "source-empty-likely",
            "basis": "2xx dict envelope with no text at any scanned location"}


def main() -> int:
    approval = json.loads(APPROVAL_PATH.read_text(encoding="utf-8"))
    if approval.get("decision") != "APPROVE_SINGLE_REPRODUCTION":
        print(json.dumps({"status": "REFUSED", "reason": "reproduction not approved"}, ensure_ascii=False, indent=2))
        return 2
    if int(approval["approved_scope"]["max_provider_invocations"]) != 1:
        print(json.dumps({"status": "REFUSED", "reason": "max invocations != 1"}, ensure_ascii=False, indent=2))
        return 2

    registry = json.loads((BASE / "control" / "model_registry.yaml").read_text(encoding="utf-8"))
    smoke = json.loads((BASE / "control" / "model_smoke_test_plan.yaml").read_text(encoding="utf-8"))
    case = next(c for c in smoke["test_cases"] if c["test_case_id"] == "DOMAIN-REASON-001")
    candidate_id = approval["approved_scope"]["candidate"]["registry_id"]
    candidate_ref = registry["models"][candidate_id]["runtime_ref"]

    repro_id = datetime.now(timezone.utc).strftime("repro-%Y%m%dT%H%M%SZ")
    result_dir = BASE / "output" / "model_evaluation" / "repro" / repro_id
    top_path = BASE / "output" / "domain_reason_repro_execution_result.json"
    summary: dict[str, Any] = {
        "repro_id": repro_id,
        "approval_id": approval["approval_id"],
        "mode": "single-reproduction",
        "purpose": approval["purpose"],
        "provider_invocations": 0,
        "max_provider_invocations": 1,
        "candidate": {"registry_id": candidate_id, "runtime_ref": candidate_ref},
        "automatic_retry_used": False,
        "fallback_used": False,
    }

    cli = find_opencode_cli()
    proc, base_url, basic = start_opencode_server(cli, 40973)
    try:
        provider, key = split_runtime_ref(candidate_ref)
        session_status, session_body, session_raw = http_json(
            "POST", f"{base_url}/session", {"title": f"domain-reason-{repro_id}"},
            timeout=30, basic=basic)
        if session_status >= 400 or not isinstance(session_body, dict) or not session_body.get("id"):
            rel = classify_provider_error(session_status, session_raw) or {}
            summary.update({"provider_invocations": 1, "status": "HALTED",
                            "halt_reason": f"session failure ({rel.get('execution_status', 'transport-error')})",
                            "classification": {"class": "capture-problem-likely",
                                               "basis": "session creation failed"}})
            write_json(result_dir / "candidate.json",
                       {"repro_id": repro_id, "error": "session failure",
                        "observability": compute_response_observability(None, session_status, "")})
            write_json(result_dir / "summary.json", summary)
            write_json(top_path, summary)
            print(json.dumps(summary, ensure_ascii=False, indent=2))
            return 1

        try:
            prompt_status, prompt_body, prompt_raw = http_json(
                "POST", f"{base_url}/session/{session_body['id']}/message",
                {"model": {"providerID": provider, "modelID": key},
                 "agent": "general",
                 "system": "Isolated evaluation runtime. Follow the user message exactly. Do not call tools.",
                 "parts": [{"type": "text", "text": case["prompt"]}]},
                timeout=180, basic=basic)
        except Exception as exc:  # noqa: BLE001 - single attempt, no retry
            summary.update({"provider_invocations": 1, "status": "HALTED",
                            "halt_reason": f"transport/timeout: {exc}",
                            "classification": {"class": "capture-problem-likely",
                                               "basis": "transport or timeout, no response envelope"}})
            write_json(result_dir / "candidate.json",
                       {"repro_id": repro_id, "error": "transport/timeout",
                        "observability": compute_response_observability(None, None, "")})
            write_json(result_dir / "summary.json", summary)
            write_json(top_path, summary)
            print(json.dumps(summary, ensure_ascii=False, indent=2))
            return 1

        summary["provider_invocations"] = 1
        if prompt_status >= 400 or not isinstance(prompt_body, dict):
            rel = classify_provider_error(prompt_status, prompt_raw or "") or {}
            summary.update({"status": "HALTED",
                            "halt_reason": f"message failure ({rel.get('execution_status', 'transport-error')})",
                            "classification": {"class": "capture-problem-likely",
                                               "basis": f"HTTP {prompt_status}"}})
            write_json(result_dir / "candidate.json",
                       {"repro_id": repro_id, "error": "message failure",
                        "observability": compute_response_observability(None, prompt_status, "")})
            write_json(result_dir / "summary.json", summary)
            write_json(top_path, summary)
            print(json.dumps(summary, ensure_ascii=False, indent=2))
            return 1

        identity = verify_runtime_identity(provider, candidate_ref, prompt_body)
        raw_text = extract_text_parts(prompt_body)
        obs = compute_response_observability(prompt_body, prompt_status, raw_text)
        validation = validate_response(case, raw_text)
        try:
            parsed = json.loads(raw_text)
            sections_ok = all(isinstance(parsed.get(s), list)
                              for s in ["facts", "findings", "proposals", "open_questions"])
        except json.JSONDecodeError:
            sections_ok = False

        if not identity["identity_verified"]:
            classification = {"class": "indeterminate-identity-unverified",
                              "basis": "executed identity missing or mismatched; extraction not interpretable"}
        elif raw_text == "":
            classification = classify_empty(obs)
        elif sections_ok:
            classification = {"class": "normal-capture",
                              "basis": "non-empty text passing section contract; prior empty NOT reproduced this run"}
        else:
            classification = {"class": "normal-capture-malformed-content",
                              "basis": "non-empty text failing section contract; capture path delivered content"}

        record = {"repro_id": repro_id, "model_id": candidate_ref,
                  "test_case_id": "DOMAIN-REASON-001", "prompt_version": case["prompt_version"],
                  "evaluated_at": utc_now(), "identity": identity, "raw_text": raw_text,
                  "observability": obs, "validator": validation,
                  "sections_ok": sections_ok, "classification": classification,
                  "capability_reassessment": False}
        summary.update({"status": "COMPLETED_STOP", "identity_verified": identity["identity_verified"],
                        "extracted_text_length": obs["extracted_text_length"],
                        "validator_outcome": validation.get("outcome"),
                        "classification": classification,
                        "prior_empty_reproduced": raw_text == "" and identity["identity_verified"]})
        write_json(result_dir / "candidate.json", record)
        write_json(result_dir / "summary.json", summary)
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
