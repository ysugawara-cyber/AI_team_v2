#!/usr/bin/env python3
"""Differential diagnosis phase 1 executor (approval-gated, max 1 invocation).

Minimal deterministic text request to openai/gpt-5.3-codex-spark on the same
runtime path as the DOMAIN runs. Classification uses ONLY the pre-fixed
ruleset: TEXT_CAPTURED / EMPTY_TOP_PARTS / NON_TEXT_TOP_PARTS / INDETERMINATE.
No capability evaluation; spark DOMAIN capability stays NOT_EVALUATED.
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
    split_runtime_ref,
    start_opencode_server,
    verify_runtime_identity,
)

BASE = Path(__file__).resolve().parent.parent
APPROVAL_PATH = BASE / "output" / "domain_reason_differential_diagnosis_approval.json"
CONTRACT_PATH = BASE / "output" / "domain_reason_differential_request_contract.json"

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def write_json(path: Path, obj: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def classify(obs: dict[str, Any], identity_verified: bool) -> dict[str, Any]:
    top_len = obs.get("top_parts_length")
    inv = obs.get("parts_inventory") or []
    txt_n = obs.get("text_part_count")
    txt_len = obs.get("extracted_text_length")
    if identity_verified and isinstance(txt_n, int) and txt_n > 0 and isinstance(txt_len, int) and txt_len > 0:
        return {"class": "TEXT_CAPTURED",
                "basis": "text captured with minimal request on the same runtime path; "
                         "NOT spark capability, NOT proof the DOMAIN cause was the prompt"}
    if (identity_verified and obs.get("http_status") == 200 and obs.get("body_envelope_type") == "dict"
            and top_len == 0 and txt_n == 0 and txt_len == 0 and inv == []):
        return {"class": "EMPTY_TOP_PARTS",
                "basis": "same empty observation reproduced with minimal request; NOT model/provider failure"}
    if (identity_verified and isinstance(top_len, int) and top_len > 0 and txt_n == 0
            and txt_len == 0 and len(inv) > 0
            and any(e.get("part_type") != "text" for e in inv if isinstance(e, dict))):
        return {"class": "NON_TEXT_TOP_PARTS",
                "basis": "non-text parts observed; record only, no extractor fix"}
    return {"class": "INDETERMINATE", "basis": "no pre-fixed rule matched; no cause assigned"}


def main() -> int:
    approval = json.loads(APPROVAL_PATH.read_text(encoding="utf-8"))
    if approval.get("decision") != "APPROVE_DIFFERENTIAL_DIAGNOSIS_PHASE_1":
        print(json.dumps({"status": "REFUSED", "reason": "differential phase 1 not approved"}, ensure_ascii=False, indent=2))
        return 2
    if int(approval["approved_scope"]["max_provider_invocations"]) != 1:
        print(json.dumps({"status": "REFUSED", "reason": "max invocations != 1"}, ensure_ascii=False, indent=2))
        return 2
    contract = json.loads(CONTRACT_PATH.read_text(encoding="utf-8"))

    registry = json.loads((BASE / "control" / "model_registry.yaml").read_text(encoding="utf-8"))
    candidate_id = approval["approved_scope"]["candidate"]["registry_id"]
    candidate_ref = registry["models"][candidate_id]["runtime_ref"]

    diff_id = datetime.now(timezone.utc).strftime("differential-%Y%m%dT%H%M%SZ")
    result_dir = BASE / "output" / "model_evaluation" / "differential" / diff_id
    top_path = BASE / "output" / "domain_reason_differential_execution_result.json"
    summary: dict[str, Any] = {
        "differential_id": diff_id,
        "approval_id": approval["approval_id"],
        "request_contract_id": contract["contract_id"],
        "mode": "differential-phase-1",
        "provider_invocations": 0,
        "max_provider_invocations": 1,
        "candidate": {"registry_id": candidate_id, "runtime_ref": candidate_ref},
        "spark_domain_capability": "NOT_EVALUATED",
        "automatic_retry_used": False,
        "fallback_used": False,
    }

    cli = find_opencode_cli()
    proc, base_url, basic = start_opencode_server(cli, 40977)
    try:
        provider, key = split_runtime_ref(candidate_ref)
        session_status, session_body, session_raw = http_json(
            "POST", f"{base_url}/session", {"title": f"domain-reason-{diff_id}"},
            timeout=30, basic=basic)
        if session_status >= 400 or not isinstance(session_body, dict) or not session_body.get("id"):
            rel = classify_provider_error(session_status, session_raw) or {}
            summary.update({"provider_invocations": 1, "status": "HALTED",
                            "halt_reason": "session failure",
                            "classification": {"class": "INDETERMINATE",
                                               "basis": f"session creation failed ({rel.get('execution_status', 'transport-error')})"}})
            write_json(result_dir / "candidate.json",
                       {"differential_id": diff_id, "error": "session failure",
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
                 "system": contract["system"],
                 "parts": [{"type": "text", "text": contract["prompt"]}]},
                timeout=180, basic=basic)
        except Exception as exc:  # noqa: BLE001 - single attempt, no retry
            summary.update({"provider_invocations": 1, "status": "HALTED",
                            "halt_reason": f"transport/timeout: {exc}",
                            "classification": {"class": "INDETERMINATE",
                                               "basis": "transport or timeout; no response envelope"}})
            write_json(result_dir / "candidate.json",
                       {"differential_id": diff_id, "error": "transport/timeout",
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
                            "classification": {"class": "INDETERMINATE",
                                               "basis": f"HTTP {prompt_status}; no assessable envelope"}})
            write_json(result_dir / "candidate.json",
                       {"differential_id": diff_id, "error": "message failure",
                        "observability": compute_response_observability(None, prompt_status, "")})
            write_json(result_dir / "summary.json", summary)
            write_json(top_path, summary)
            print(json.dumps(summary, ensure_ascii=False, indent=2))
            return 1

        identity = verify_runtime_identity(provider, candidate_ref, prompt_body)
        raw_text = extract_text_parts(prompt_body)
        obs = compute_response_observability(prompt_body, prompt_status, raw_text)
        classification = classify(obs, identity["identity_verified"])
        record = {"differential_id": diff_id, "model_id": candidate_ref,
                  "request_contract_id": contract["contract_id"],
                  "request_prompt": contract["prompt"],
                  "evaluated_at": utc_now(), "identity": identity, "raw_text": raw_text,
                  "observability": obs, "classification": classification,
                  "content_match_evaluated": False,
                  "spark_domain_capability": "NOT_EVALUATED",
                  "capability_reassessment": False}
        summary.update({"status": "COMPLETED_STOP", "identity_verified": identity["identity_verified"],
                        "observability": obs, "classification": classification})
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
