#!/usr/bin/env python3
"""OpenCode-backed Evaluation Execution Adapter.

This phase plans and classifies Canary executions. It does not invoke providers,
read OAuth tokens, copy credentials, or implement refresh.
"""

from __future__ import annotations

import argparse
import base64
import json
import os
import re
import secrets
import subprocess
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from model_smoke_harness import validate_response


BASE = Path(__file__).resolve().parent.parent
DEFAULT_CANARY = BASE / "control" / "model_canary_plan.yaml"
DEFAULT_REGISTRY = BASE / "control" / "model_registry.yaml"
DEFAULT_SMOKE_PLAN = BASE / "control" / "model_smoke_test_plan.yaml"
DEFAULT_EVIDENCE_SCHEMA = BASE / "schemas" / "MODEL_EVALUATION_EVIDENCE_SCHEMA.json"
OPENCODE_AUTH_STORE = Path.home() / ".local" / "share" / "opencode" / "auth.json"
PRODUCTION_AGENTS = {
    "01_helpdesk",
    "02_platform",
    "03_network",
    "04_security",
    "05_coder",
    "06_designer",
}


if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")


def load_json_yaml(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def redact_error_message(message: str | None) -> str | None:
    if not message:
        return None
    redacted = re.sub(r"(?i)(bearer|token|sk-|api[_-]?key)[^\s,;]*", "[REDACTED]", message)
    return redacted[:500]


ASSISTANT_METADATA_SOURCE = "opencode.assistant_message.metadata"


def split_runtime_ref(runtime_ref: str) -> tuple[str, str]:
    provider, _, model = runtime_ref.partition("/")
    if not provider or not model:
        raise ValueError(f"invalid runtime_ref: {runtime_ref}")
    return provider, model


def extract_assistant_identity(payload: dict[str, Any] | None) -> dict[str, Any]:
    """Read executed identity only from AssistantMessage metadata.

    Text parts, user-message model assignment, and requested IDs are ignored.
    """
    if not isinstance(payload, dict):
        return {
            "executed_provider": None,
            "executed_model_id": None,
            "identity_evidence_source": "missing",
        }

    candidates: list[dict[str, Any]] = []
    info = payload.get("info")
    if isinstance(info, dict):
        candidates.append(info)
    if payload.get("role") == "assistant":
        candidates.append(payload)
    message = payload.get("message")
    if isinstance(message, dict):
        if message.get("role") == "assistant":
            candidates.append(message)
        nested = message.get("info")
        if isinstance(nested, dict):
            candidates.append(nested)

    for item in candidates:
        if not isinstance(item, dict):
            continue
        if item.get("role") != "assistant":
            continue
        provider = item.get("providerID")
        model = item.get("modelID")
        if isinstance(provider, str) and provider and isinstance(model, str) and model:
            return {
                "executed_provider": provider,
                "executed_model_id": f"{provider}/{model}",
                "identity_evidence_source": ASSISTANT_METADATA_SOURCE,
            }
    return {
        "executed_provider": None,
        "executed_model_id": None,
        "identity_evidence_source": "missing",
    }


def verify_runtime_identity(
    requested_provider: str,
    requested_model_id: str,
    payload: dict[str, Any] | None,
) -> dict[str, Any]:
    extracted = extract_assistant_identity(payload)
    executed_provider = extracted["executed_provider"]
    executed_model_id = extracted["executed_model_id"]
    source = extracted["identity_evidence_source"]
    verified = (
        source == ASSISTANT_METADATA_SOURCE
        and executed_provider == requested_provider
        and executed_model_id == requested_model_id
    )
    if source == "missing":
        status = "invalid-identity-unverified"
        executed_provider = None
        executed_model_id = None
    elif not verified:
        status = "invalid-model-mismatch"
    else:
        status = "completed"
    return {
        "requested_provider": requested_provider,
        "requested_model_id": requested_model_id,
        "executed_provider": executed_provider,
        "executed_model_id": executed_model_id,
        "identity_evidence_source": "missing" if status == "invalid-identity-unverified" else source,
        "identity_verified": verified,
        "execution_status": status,
        "evaluation_disposition": "capability" if verified else "invalid",
        "capability_evidence_admissible": verified,
        "capability_outcome": "not-evaluated",
        "runtime_reliability_outcome": "available" if verified else "not-evaluated",
    }


def classify_identity(requested_model_id: str, executed_model_id: str | None) -> dict[str, Any]:
    requested_provider, _ = split_runtime_ref(requested_model_id)
    payload = None
    if executed_model_id:
        executed_provider, executed_key = split_runtime_ref(executed_model_id)
        payload = {"info": {"role": "assistant", "providerID": executed_provider, "modelID": executed_key}}
    return verify_runtime_identity(requested_provider, requested_model_id, payload)


def classify_provider_error(http_status: int | None, message: str | None) -> dict[str, Any] | None:
    text = (message or "").lower()
    if http_status == 429 or "rate limit" in text or "too many requests" in text:
        status = "rate-limit"
    elif http_status in {408, 504} or "timeout" in text:
        status = "timeout"
    elif http_status is not None and http_status >= 500:
        status = "provider-error"
    elif http_status is not None and http_status >= 400:
        status = "provider-error"
    elif message:
        status = "transport-error"
    else:
        return None
    return {
        "execution_status": status,
        "evaluation_disposition": "reliability",
        "capability_evidence_admissible": False,
        "capability_outcome": "not-evaluated",
        "runtime_reliability_outcome": status,
        "provider_error": {
            "http_status": http_status,
            "code": status,
            "message": redact_error_message(message),
        },
    }


IDENTITY_FIXTURES = [
    {
        "name": "assistant-metadata-match",
        "requested_provider": "openai",
        "requested_model_id": "openai/gpt-5.6-sol",
        "payload": {
            "info": {
                "role": "assistant",
                "providerID": "openai",
                "modelID": "gpt-5.6-sol",
                "parts": [{"type": "text", "text": "I am gpt-5.4"}],
            }
        },
        "expect": {"identity_verified": True, "executed_model_id": "openai/gpt-5.6-sol", "evaluation_disposition": "capability"},
    },
    {
        "name": "ignore-text-self-report",
        "requested_provider": "openai",
        "requested_model_id": "openai/gpt-5.6-sol",
        "payload": {
            "info": {
                "role": "assistant",
                "parts": [{"type": "text", "text": "executed model is openai/gpt-5.6-sol"}],
            }
        },
        "expect": {"identity_verified": False, "executed_model_id": None, "evaluation_disposition": "invalid"},
    },
    {
        "name": "user-message-model-is-not-executed",
        "requested_provider": "openai",
        "requested_model_id": "openai/gpt-5.6-sol",
        "payload": {
            "info": {
                "role": "user",
                "model": {"providerID": "openai", "modelID": "gpt-5.6-sol"},
            }
        },
        "expect": {"identity_verified": False, "executed_model_id": None, "evaluation_disposition": "invalid"},
    },
    {
        "name": "provider-mismatch",
        "requested_provider": "openai",
        "requested_model_id": "openai/gpt-5.6-sol",
        "payload": {
            "info": {"role": "assistant", "providerID": "xai", "modelID": "gpt-5.6-sol"}
        },
        "expect": {
            "identity_verified": False,
            "executed_model_id": "xai/gpt-5.6-sol",
            "evaluation_disposition": "invalid",
            "execution_status": "invalid-model-mismatch",
        },
    },
    {
        "name": "model-mismatch",
        "requested_provider": "openai",
        "requested_model_id": "openai/gpt-5.6-sol",
        "payload": {
            "info": {"role": "assistant", "providerID": "openai", "modelID": "gpt-5.4"}
        },
        "expect": {
            "identity_verified": False,
            "executed_model_id": "openai/gpt-5.4",
            "evaluation_disposition": "invalid",
            "execution_status": "invalid-model-mismatch",
        },
    },
]


def run_identity_self_test() -> dict[str, Any]:
    results: list[dict[str, Any]] = []
    errors: list[str] = []
    for fixture in IDENTITY_FIXTURES:
        actual = verify_runtime_identity(
            fixture["requested_provider"],
            fixture["requested_model_id"],
            fixture["payload"],
        )
        expected = fixture["expect"]
        failed = {key: {"expected": value, "actual": actual.get(key)} for key, value in expected.items() if actual.get(key) != value}
        if failed:
            errors.append(fixture["name"])
        results.append({"name": fixture["name"], "actual": actual, "failed": failed})
    return {
        "mode": "self-test",
        "provider_api_calls_executed": 0,
        "auth_store_opened": False,
        "identity_source_of_truth": ASSISTANT_METADATA_SOURCE,
        "results": results,
        "validation": "PASS" if not errors else "FAIL",
        "errors": errors,
    }


def planned_evidence(
    evaluation_id: str,
    registry_id: str,
    model: dict[str, Any],
    test_case: dict[str, Any],
) -> dict[str, Any]:
    requested = model["runtime_ref"]
    requested_provider, _ = split_runtime_ref(requested)
    return {
        "evaluation_id": evaluation_id,
        "model_id": requested,
        "provider": model["provider"],
        "model_registry_status": model["status"],
        "test_case_id": test_case["test_case_id"],
        "prompt_version": test_case["prompt_version"],
        "runtime_configuration": {
            "model": requested,
            "prompt": test_case["prompt_version"],
            "tools": "none",
            "context": "model-management-control-context",
            "structured_output_contract": test_case["test_case_id"],
            "production_agent": None,
        },
        "result": {
            "capability_outcome": "not-evaluated",
            "runtime_reliability_outcome": "not-evaluated",
            "evaluation_disposition": "planned",
            "capability_evidence_admissible": False,
            "validator_details": {"validator_type": test_case["validator"]["validator_type"]},
            "judge_recommendation": None,
            "human_review": None,
        },
        "validator_type": test_case["validator"]["validator_type"],
        "evidence_basis": ["unknown"],
        "latency": {"time_to_first_token_ms": None, "total_duration_ms": None},
        "error": None,
        "evaluated_at": utc_now(),
        "raw_response_ref": None,
        "audit_reference": f"canary:{evaluation_id}:{registry_id}",
        "execution": {
            "requested_provider": requested_provider,
            "requested_model_id": requested,
            "executed_provider": None,
            "executed_model_id": None,
            "identity_evidence_source": "planned",
            "identity_verified": False,
            "provider": model["provider"],
            "started_at": None,
            "completed_at": None,
            "latency_ms": None,
            "execution_status": "planned",
            "provider_error": None,
            "automatic_fallback_used": False,
        },
    }


def required_evidence_fields(schema: dict[str, Any]) -> set[str]:
    required = set(schema.get("required", []))
    execution_required = set(schema["properties"]["execution"]["required"])
    return required | {f"execution.{field}" for field in execution_required}


def validate_evidence_shape(record: dict[str, Any], schema: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    for field in schema.get("required", []):
        if field not in record:
            errors.append(f"missing {field}")
    execution = record.get("execution")
    if not isinstance(execution, dict):
        errors.append("missing execution")
        return errors
    for field in schema["properties"]["execution"]["required"]:
        if field not in execution:
            errors.append(f"missing execution.{field}")
    result = record.get("result", {})
    for field in schema["properties"]["result"]["required"]:
        if field not in result:
            errors.append(f"missing result.{field}")
    return errors


OBSERVABILITY_ALLOWED_KEYS = {
    "http_status",
    "body_envelope_type",
    "body_top_level_keys",
    "text_location_detection",
    "extraction_path_used",
    "text_part_count",
    "extracted_text_length",
    "top_parts_length",
    "parts_inventory",
}
OBSERVABILITY_ENVELOPES = {"dict", "list", "str", "null", "other"}
OBSERVABILITY_LOCATIONS = {"top.parts", "info.parts", "message.parts", "message.info.parts", "none"}


def validate_observability_block(record: dict[str, Any]) -> list[str]:
    """Validate the optional Phase A observability sidecar. Required-field checks are unchanged.

    Absent block means a pre-observability record and is valid. A present block must
    contain only the allowlisted metadata keys; raw text, tokens, and payload values
    are never valid here (and are never emitted by compute_response_observability).
    """
    errors: list[str] = []
    execution = record.get("execution")
    if not isinstance(execution, dict):
        return errors
    block = execution.get("observability")
    if block is None:
        return errors
    if not isinstance(block, dict):
        return ["observability must be an object or null"]
    errors.extend(f"observability unexpected key: {key}" for key in sorted(set(block) - OBSERVABILITY_ALLOWED_KEYS))
    status = block.get("http_status")
    if status is not None and not isinstance(status, int):
        errors.append("observability.http_status must be an integer or null")
    envelope = block.get("body_envelope_type")
    if envelope is not None and envelope not in OBSERVABILITY_ENVELOPES:
        errors.append("observability.body_envelope_type has unknown value")
    keys = block.get("body_top_level_keys")
    if keys is not None and (not isinstance(keys, list) or any(not isinstance(k, str) for k in keys)):
        errors.append("observability.body_top_level_keys must be an array of strings or null")
    locations = block.get("text_location_detection")
    if locations is not None and (
        not isinstance(locations, list) or any(loc not in OBSERVABILITY_LOCATIONS for loc in locations)
    ):
        errors.append("observability.text_location_detection has unknown value")
    path = block.get("extraction_path_used")
    if path is not None and path != "top.parts":
        errors.append("observability.extraction_path_used must be top.parts or null")
    for field in ("text_part_count", "extracted_text_length"):
        value = block.get(field)
        if value is not None and (not isinstance(value, int) or value < 0):
            errors.append(f"observability.{field} must be a non-negative integer or null")
    top_length = block.get("top_parts_length")
    if top_length is not None and (not isinstance(top_length, int) or top_length < 0):
        errors.append("observability.top_parts_length must be a non-negative integer or null")
    inventory = block.get("parts_inventory")
    if inventory is not None:
        if not isinstance(inventory, list):
            errors.append("observability.parts_inventory must be an array or null")
        else:
            for entry in inventory:
                if not isinstance(entry, dict) or set(entry) != {"location", "part_type", "count"}:
                    errors.append("observability.parts_inventory entries must hold exactly location/part_type/count")
                    break
                if entry.get("location") not in OBSERVABILITY_LOCATIONS - {"none"}:
                    errors.append("observability.parts_inventory has unknown location")
                    break
                part_type = entry.get("part_type")
                if not isinstance(part_type, str) or not (1 <= len(part_type) <= 64):
                    errors.append("observability.parts_inventory part_type must be a 1-64 char string")
                    break
                if sanitize_part_type(part_type) != part_type:
                    errors.append("observability.parts_inventory part_type is not sanitized")
                    break
                count = entry.get("count")
                if not isinstance(count, int) or count < 1:
                    errors.append("observability.parts_inventory count must be a positive integer")
                    break
    return errors


PART_TYPE_SAFE_PATTERN = r"[A-Za-z0-9._-]+"


def sanitize_part_type(value: Any) -> str:
    """Reduce an arbitrary part type to a safe metadata identifier.

    Non-string, empty, overlong, or charset-violating values collapse to a
    sentinel. Only the identifier is ever stored; part bodies are never read.
    """
    if not isinstance(value, str) or not value:
        return "non-string"
    value = value[:64]
    if re.fullmatch(PART_TYPE_SAFE_PATTERN, value):
        return value
    return "invalid-identifier"


def compute_parts_inventory(payload: dict[str, Any] | None) -> tuple[int | None, list[dict[str, Any]]]:
    """Read-only per-location part-type inventory. Type names sanitized; values never stored."""
    if not isinstance(payload, dict):
        return None, []
    nodes = [
        ("top.parts", payload),
        ("info.parts", payload.get("info")),
        ("message.parts", payload.get("message")),
        (
            "message.info.parts",
            payload.get("message", {}).get("info")
            if isinstance(payload.get("message"), dict)
            else None,
        ),
    ]
    inventory: list[dict[str, Any]] = []
    top_length: int | None = None
    for name, node in nodes:
        parts = node.get("parts") if isinstance(node, dict) else None
        if not isinstance(parts, list):
            continue
        if name == "top.parts":
            top_length = len(parts)
        counts: dict[str, int] = {}
        for part in parts:
            part_type = sanitize_part_type(part.get("type") if isinstance(part, dict) else None)
            counts[part_type] = counts.get(part_type, 0) + 1
        for part_type in sorted(counts):
            inventory.append({"location": name, "part_type": part_type, "count": counts[part_type]})
    return top_length, inventory


def compute_response_observability(
    payload: dict[str, Any] | None,
    http_status: int | None,
    extracted_text: str,
) -> dict[str, Any]:
    """Phase A observability sidecar. Detection only; extraction behavior is unchanged.

    The extractor still reads top-level parts exclusively. This function additionally
    scans (read-only) the known nested locations for text items so a future empty
    extraction can be classified as source-empty vs shape-mismatch. No payload
    values, response text, or tokens are stored in the returned block.
    """
    top_length: int | None = None
    inventory: list[dict[str, Any]] | None = None
    if payload is None:
        envelope: str | None = "null"
        top_keys: list[str] | None = None
        locations: list[str] | None = None
        count: int | None = None
    elif isinstance(payload, dict):
        envelope = "dict"
        top_keys = sorted(str(key) for key in payload)
        locations = detect_text_locations(payload)
        count = count_top_text_parts(payload)
        top_length, inventory = compute_parts_inventory(payload)
    elif isinstance(payload, list):
        envelope = "list"
        top_keys = []
        locations = ["none"]
        count = 0
        inventory = []
    elif isinstance(payload, str):
        envelope = "str"
        top_keys = []
        locations = ["none"]
        count = 0
        inventory = []
    else:
        envelope = "other"
        top_keys = []
        locations = ["none"]
        count = 0
        inventory = []
    return {
        "http_status": http_status,
        "body_envelope_type": envelope,
        "body_top_level_keys": top_keys,
        "text_location_detection": locations,
        "extraction_path_used": "top.parts",
        "text_part_count": count,
        "extracted_text_length": len(extracted_text),
        "top_parts_length": top_length,
        "parts_inventory": inventory,
    }


def _iter_text_items(node: Any) -> Any:
    if isinstance(node, dict):
        parts = node.get("parts")
        if isinstance(parts, list):
            for part in parts:
                if isinstance(part, dict) and part.get("type") == "text" and isinstance(part.get("text"), str):
                    yield part["text"]


def detect_text_locations(payload: dict[str, Any]) -> list[str]:
    """Return which candidate locations hold at least one text item. Metadata only."""
    found: list[str] = []
    if any(True for _ in _iter_text_items(payload)):
        found.append("top.parts")
    info = payload.get("info")
    if isinstance(info, dict) and any(True for _ in _iter_text_items(info)):
        found.append("info.parts")
    message = payload.get("message")
    if isinstance(message, dict):
        if any(True for _ in _iter_text_items(message)):
            found.append("message.parts")
        nested = message.get("info")
        if isinstance(nested, dict) and any(True for _ in _iter_text_items(nested)):
            found.append("message.info.parts")
    return found if found else ["none"]


def count_top_text_parts(payload: dict[str, Any]) -> int:
    """Count text items on the extraction path (top-level parts) only."""
    return sum(1 for _ in _iter_text_items(payload))


def build_dry_run(canary: dict[str, Any], registry: dict[str, Any], smoke: dict[str, Any], schema: dict[str, Any]) -> dict[str, Any]:
    errors: list[str] = []
    models = registry.get("models", {})
    test_case = next(
        (item for item in smoke.get("test_cases", []) if item.get("test_case_id") == canary.get("test_case_id")),
        None,
    )
    if test_case is None:
        errors.append(f"canary test case not found: {canary.get('test_case_id')}")
        test_case = {"test_case_id": canary.get("test_case_id"), "prompt_version": "unknown", "validator": {"validator_type": "deterministic"}}

    evaluation_id = "canary-20260830-planned"
    planned: list[dict[str, Any]] = []
    for registry_id in canary.get("targets", []):
        model = models.get(registry_id)
        if not isinstance(model, dict):
            errors.append(f"missing registry target: {registry_id}")
            continue
        if model.get("status") != "discovered":
            errors.append(f"target status is not discovered: {registry_id}")
        record = planned_evidence(evaluation_id, registry_id, model, test_case)
        errors.extend(f"{registry_id}: {item}" for item in validate_evidence_shape(record, schema))
        planned.append(
            {
                "registry_id": registry_id,
                "requested_model_id": model.get("runtime_ref"),
                "provider": model.get("provider"),
                "model_registry_status": model.get("status"),
                "test_case_id": canary.get("test_case_id"),
                "invocations": canary.get("invocations_per_target", 1),
                "fallback": False,
                "evidence_path": f"output/model_evaluation/canary/{evaluation_id}/{registry_id}.json",
                "evidence": record,
            }
        )

    if len(planned) * int(canary.get("invocations_per_target", 1)) > int(canary.get("max_model_invocations", 4)):
        errors.append("planned invocations exceed canary max")

    auth_store_exists = OPENCODE_AUTH_STORE.exists()
    return {
        "mode": "dry-run",
        "plan_id": canary.get("plan_id"),
        "provider_api_calls_executed": 0,
        "production_agents_used": [],
        "automatic_fallback": False,
        "auth_boundary": {
            **canary.get("auth_boundary", {}),
            "auth_store_exists": auth_store_exists,
            "auth_store_opened": False,
            "auth_store_path_recorded_without_read": True,
        },
        "transport": canary.get("transport"),
        "planned_models": [
            {
                "registry_id": item["registry_id"],
                "requested_model_id": item["requested_model_id"],
                "provider": item["provider"],
                "model_registry_status": item["model_registry_status"],
            }
            for item in planned
        ],
        "planned_test_case": {
            "test_case_id": canary.get("test_case_id"),
            "prompt_version": test_case.get("prompt_version"),
            "validator_type": test_case.get("validator", {}).get("validator_type"),
            "repeat_count": 1,
        },
        "estimated_invocation_count": {
            "model_invocations": len(planned) * int(canary.get("invocations_per_target", 1)),
            "max_model_invocations": canary.get("max_model_invocations"),
            "reliability_fault_injection": 0,
        },
        "expected_evidence_outputs": [item["evidence_path"] for item in planned],
        "evidence_schema_fields": sorted(required_evidence_fields(schema)),
        "identity_verification": {
            "source_of_truth": ASSISTANT_METADATA_SOURCE,
            "request_path": "POST /session/{id}/message body.model.{providerID,modelID}",
            "executed_path": "SessionPromptResponses.200.info.providerID/modelID (AssistantMessage)",
            "rejected_sources": [
                "parts[].text",
                "model self-identification",
                "UserMessage.model",
                "copy of requested_model_id",
            ],
            "auth_store_read": False,
        },
        "classification_examples": {
            "model_mismatch": classify_identity("openai/gpt-5.6-sol", "openai/gpt-5.4"),
            "rate_limit_429": classify_provider_error(429, "Too Many Requests"),
            "timeout": classify_provider_error(504, "gateway timeout"),
            "identity_ok": classify_identity("xai/grok-4.6", "xai/grok-4.6"),
            "metadata_missing": verify_runtime_identity(
                "openai",
                "openai/gpt-5.6-sol",
                {"info": {"role": "assistant", "parts": [{"type": "text", "text": "I am openai/gpt-5.6-sol"}]}},
            ),
        },
        "unavailable_prerequisites": [
            {
                "id": "opencode-runtime-invoke",
                "status": "unavailable",
                "detail": "Live OpenCode local runtime invocation is deferred; this dry-run does not start a session or call providers",
            }
        ],
        "out_of_scope": canary.get("out_of_scope"),
        "model_status_changes": [],
        "profile_changes": [],
        "agent_definition_changes": [],
        "planned_invocations": planned,
        "validation": {"status": "PASS" if not errors else "FAIL", "errors": errors},
    }


def find_opencode_cli() -> Path:
    candidates = [
        Path(os.environ["LOCALAPPDATA"])
        / "Zed"
        / "external_agents"
        / "registry"
        / "opencode"
        / "v_1.18.10_f8a620a866aaf7f2_1cbaf4cdded19ee4"
        / "opencode.exe",
        Path(os.environ["LOCALAPPDATA"])
        / "Zed"
        / "external_agents"
        / "opencode"
        / "opencode"
        / "v_1.15.9_2e2a72b6c36572ba_8f3aaca1b58f2933"
        / "opencode.exe",
    ]
    for path in candidates:
        if path.is_file():
            return path
    raise FileNotFoundError("opencode CLI not found")


def http_json(
    method: str,
    url: str,
    payload: dict[str, Any] | None = None,
    timeout: int = 120,
    basic: tuple[str, str] | None = None,
) -> tuple[int, dict[str, Any] | None, str]:
    data = None if payload is None else json.dumps(payload).encode("utf-8")
    headers = {"Content-Type": "application/json", "Accept": "application/json"}
    if basic:
        token = base64.b64encode(f"{basic[0]}:{basic[1]}".encode("utf-8")).decode("ascii")
        headers["Authorization"] = f"Basic {token}"
    request = urllib.request.Request(
        url,
        data=data,
        method=method,
        headers=headers,
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            body = response.read().decode("utf-8", errors="replace")
            parsed = json.loads(body) if body else None
            return response.status, parsed, body
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        parsed = None
        try:
            parsed = json.loads(body) if body else None
        except json.JSONDecodeError:
            parsed = None
        return exc.code, parsed, body


def extract_text_parts(payload: dict[str, Any] | None) -> str:
    if not isinstance(payload, dict):
        return ""
    parts = payload.get("parts")
    if not isinstance(parts, list):
        return ""
    texts = [part.get("text", "") for part in parts if isinstance(part, dict) and part.get("type") == "text"]
    return "\n".join(text for text in texts if isinstance(text, str))


def start_opencode_server(cli: Path, port: int) -> tuple[subprocess.Popen[str], str, tuple[str, str]]:
    username = "opencode"
    password = secrets.token_urlsafe(24)
    env = os.environ.copy()
    env["OPENCODE_SERVER_USERNAME"] = username
    env["OPENCODE_SERVER_PASSWORD"] = password
    proc = subprocess.Popen(
        [str(cli), "serve", f"--hostname=127.0.0.1", f"--port={port}"],
        cwd=str(BASE),
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=env,
    )
    output = ""
    deadline = time.time() + 20
    while time.time() < deadline:
        if proc.poll() is not None:
            rest = proc.stdout.read() if proc.stdout else ""
            raise RuntimeError(f"opencode serve exited: {output}{rest}")
        assert proc.stdout is not None
        line = proc.stdout.readline()
        if not line:
            time.sleep(0.1)
            continue
        output += line
        if "opencode server listening" in line:
            match = re.search(r"on\s+(https?://[^\s]+)", line)
            if not match:
                raise RuntimeError(f"failed to parse serve URL: {line}")
            return proc, match.group(1).rstrip("/"), (username, password)
    proc.terminate()
    raise TimeoutError("timeout waiting for opencode serve")


def execute_one(
    base_url: str,
    evaluation_id: str,
    registry_id: str,
    model: dict[str, Any],
    test_case: dict[str, Any],
    basic: tuple[str, str],
) -> dict[str, Any]:
    requested = model["runtime_ref"]
    requested_provider, requested_key = split_runtime_ref(requested)
    started = datetime.now(timezone.utc)
    started_at = started.isoformat()
    record = planned_evidence(evaluation_id, registry_id, model, test_case)
    record["execution"]["started_at"] = started_at
    record["execution"]["identity_evidence_source"] = "missing"

    try:
        session_status, session_body, session_raw = http_json(
            "POST",
            f"{base_url}/session",
            {"title": f"eval-canary-{registry_id}"},
            timeout=30,
            basic=basic,
        )
        if session_status >= 400 or not isinstance(session_body, dict) or not session_body.get("id"):
            reliability = classify_provider_error(session_status, session_raw)
            completed = datetime.now(timezone.utc)
            record["execution"]["completed_at"] = completed.isoformat()
            record["execution"]["latency_ms"] = (completed - started).total_seconds() * 1000
            if reliability:
                record["result"].update(
                    {
                        "capability_outcome": "not-evaluated",
                        "runtime_reliability_outcome": reliability["runtime_reliability_outcome"],
                        "evaluation_disposition": "reliability",
                        "capability_evidence_admissible": False,
                    }
                )
                record["execution"]["execution_status"] = reliability["execution_status"]
                record["execution"]["provider_error"] = reliability["provider_error"]
                record["error"] = {
                    "category": reliability["execution_status"],
                    "message": reliability["provider_error"]["message"] or "",
                    "counts_as_capability_fail": False,
                }
            else:
                record["result"]["evaluation_disposition"] = "invalid"
                record["execution"]["execution_status"] = "harness-error"
                record["error"] = {
                    "category": "harness-error",
                    "message": redact_error_message(session_raw) or f"session create HTTP {session_status}",
                    "counts_as_capability_fail": False,
                }
            record["execution"]["observability"] = compute_response_observability(None, session_status, "")
            return record

        session_id = session_body["id"]
        prompt_status, prompt_body, prompt_raw = http_json(
            "POST",
            f"{base_url}/session/{session_id}/message",
            {
                "model": {"providerID": requested_provider, "modelID": requested_key},
                "agent": "general",
                "system": "Isolated evaluation runtime. Follow the user message exactly. Do not call tools.",
                "parts": [{"type": "text", "text": test_case["prompt"]}],
            },
            timeout=120,
            basic=basic,
        )
        completed = datetime.now(timezone.utc)
        record["execution"]["completed_at"] = completed.isoformat()
        record["execution"]["latency_ms"] = (completed - started).total_seconds() * 1000
        record["latency"]["total_duration_ms"] = record["execution"]["latency_ms"]
        record["evaluated_at"] = completed.isoformat()

        if prompt_status >= 400:
            reliability = classify_provider_error(prompt_status, prompt_raw) or {
                "execution_status": "provider-error",
                "evaluation_disposition": "reliability",
                "capability_evidence_admissible": False,
                "capability_outcome": "not-evaluated",
                "runtime_reliability_outcome": "provider-error",
                "provider_error": {
                    "http_status": prompt_status,
                    "code": "provider-error",
                    "message": redact_error_message(prompt_raw),
                },
            }
            record["result"].update(
                {
                    "capability_outcome": "not-evaluated",
                    "runtime_reliability_outcome": reliability["runtime_reliability_outcome"],
                    "evaluation_disposition": "reliability",
                    "capability_evidence_admissible": False,
                }
            )
            record["execution"]["execution_status"] = reliability["execution_status"]
            record["execution"]["provider_error"] = reliability["provider_error"]
            record["error"] = {
                "category": reliability["execution_status"],
                "message": (reliability.get("provider_error") or {}).get("message") or "",
                "counts_as_capability_fail": False,
            }
            record["evidence_basis"] = ["observed"]
            record["execution"]["observability"] = compute_response_observability(None, prompt_status, "")
            return record

        identity = verify_runtime_identity(requested_provider, requested, prompt_body if isinstance(prompt_body, dict) else None)
        record["execution"]["requested_provider"] = identity["requested_provider"]
        record["execution"]["requested_model_id"] = identity["requested_model_id"]
        record["execution"]["executed_provider"] = identity["executed_provider"]
        record["execution"]["executed_model_id"] = identity["executed_model_id"]
        record["execution"]["identity_evidence_source"] = identity["identity_evidence_source"]
        record["execution"]["identity_verified"] = identity["identity_verified"]
        record["execution"]["execution_status"] = identity["execution_status"]
        record["result"]["evaluation_disposition"] = identity["evaluation_disposition"]
        record["result"]["capability_evidence_admissible"] = identity["capability_evidence_admissible"]
        record["result"]["runtime_reliability_outcome"] = identity["runtime_reliability_outcome"]
        record["evidence_basis"] = ["observed"]

        if not identity["identity_verified"]:
            record["result"]["capability_outcome"] = "not-evaluated"
            record["error"] = {
                "category": identity["execution_status"],
                "message": "runtime identity missing or mismatched; capability evidence not admitted",
                "counts_as_capability_fail": False,
            }
            return record

        text = extract_text_parts(prompt_body if isinstance(prompt_body, dict) else None)
        record["execution"]["observability"] = compute_response_observability(
            prompt_body if isinstance(prompt_body, dict) else None, prompt_status, text
        )
        validation = validate_response(test_case, text)
        passed = validation.get("outcome") == "pass"
        record["result"]["capability_outcome"] = "pass" if passed else "fail"
        record["result"]["validator_details"] = validation
        record["result"]["capability_evidence_admissible"] = True
        record["result"]["evaluation_disposition"] = "capability"
        record["evidence_basis"] = ["observed", "tested"]
        if not passed:
            record["error"] = {
                "category": "validator-fail",
                "message": "; ".join(validation.get("errors") or ["structured output validation failed"]),
                "counts_as_capability_fail": True,
            }
        return record
    except (TimeoutError, urllib.error.URLError):
        completed = datetime.now(timezone.utc)
        record["execution"]["completed_at"] = completed.isoformat()
        record["execution"]["latency_ms"] = (completed - started).total_seconds() * 1000
        record["execution"]["execution_status"] = "timeout"
        record["result"].update(
            {
                "capability_outcome": "not-evaluated",
                "runtime_reliability_outcome": "timeout",
                "evaluation_disposition": "reliability",
                "capability_evidence_admissible": False,
            }
        )
        record["error"] = {
            "category": "timeout",
            "message": "request timeout",
            "counts_as_capability_fail": False,
        }
        record["execution"]["observability"] = compute_response_observability(None, None, "")
        return record


def summarize(records: list[dict[str, Any]]) -> dict[str, int]:
    def count(pred) -> int:
        return sum(1 for record in records if pred(record))

    return {
        "planned_invocations": 4,
        "actual_invocations": len(records),
        "successful_executions": count(lambda r: r["execution"].get("identity_verified") and r["execution"].get("execution_status") == "completed"),
        "rate_limited": count(lambda r: r["execution"].get("execution_status") == "rate-limit"),
        "provider_errors": count(lambda r: r["execution"].get("execution_status") in {"provider-error", "timeout", "transport-error"}),
        "identity_verified": count(lambda r: r["execution"].get("identity_verified") is True),
        "identity_invalid": count(lambda r: r["result"].get("evaluation_disposition") == "invalid"),
        "capability_PASS": count(lambda r: r["result"].get("capability_outcome") == "pass"),
        "capability_FAIL": count(lambda r: r["result"].get("capability_outcome") == "fail"),
        "capability_NOT_EVALUATED": count(lambda r: r["result"].get("capability_outcome") == "not-evaluated"),
    }


def execute_canary(canary: dict[str, Any], registry: dict[str, Any], smoke: dict[str, Any]) -> dict[str, Any]:
    test_case = next(item for item in smoke["test_cases"] if item["test_case_id"] == canary["test_case_id"])
    evaluation_id = datetime.now(timezone.utc).strftime("canary-%Y%m%dT%H%M%SZ")
    cli = find_opencode_cli()
    port = 40963
    proc, base_url, basic = start_opencode_server(cli, port)
    records: list[dict[str, Any]] = []
    result_dir = BASE / "output" / "model_evaluation" / "canary" / evaluation_id
    result_dir.mkdir(parents=True, exist_ok=True)
    try:
        for registry_id in canary["targets"][: int(canary.get("max_model_invocations", 4))]:
            model = registry["models"][registry_id]
            try:
                record = execute_one(base_url, evaluation_id, registry_id, model, test_case, basic)
            except Exception as exc:  # noqa: BLE001 - keep remaining targets independent
                record = planned_evidence(evaluation_id, registry_id, model, test_case)
                record["execution"]["execution_status"] = "harness-error"
                record["result"]["evaluation_disposition"] = "invalid"
                record["error"] = {
                    "category": "harness-error",
                    "message": redact_error_message(str(exc)) or "harness error",
                    "counts_as_capability_fail": False,
                }
            records.append(record)
            (result_dir / f"{registry_id}.json").write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()

    summary = {
        "mode": "execute",
        "evaluation_id": evaluation_id,
        "plan_id": canary.get("plan_id"),
        "provider_api_calls_executed": len(records),
        "production_agents_used": [],
        "automatic_fallback": False,
        "auth_store_opened": False,
        "model_status_changes": [],
        "profile_changes": [],
        "agent_definition_changes": [],
        "summary": summarize(records),
        "records": [
            {
                "registry_id": registry_id,
                "requested_model_id": record["execution"]["requested_model_id"],
                "executed_model_id": record["execution"]["executed_model_id"],
                "identity_verified": record["execution"]["identity_verified"],
                "execution_status": record["execution"]["execution_status"],
                "capability_outcome": record["result"]["capability_outcome"],
                "evaluation_disposition": record["result"]["evaluation_disposition"],
                "latency_ms": record["execution"]["latency_ms"],
                "evidence_path": f"output/model_evaluation/canary/{evaluation_id}/{registry_id}.json",
            }
            for registry_id, record in zip(canary["targets"], records, strict=False)
        ],
    }
    (result_dir / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--dry-run", action="store_true")
    mode.add_argument("--self-test", action="store_true")
    mode.add_argument("--execute", action="store_true")
    parser.add_argument("--canary-plan", type=Path, default=DEFAULT_CANARY)
    parser.add_argument("--registry", type=Path, default=DEFAULT_REGISTRY)
    parser.add_argument("--smoke-plan", type=Path, default=DEFAULT_SMOKE_PLAN)
    parser.add_argument("--evidence-schema", type=Path, default=DEFAULT_EVIDENCE_SCHEMA)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()

    try:
        if args.self_test:
            result = run_identity_self_test()
            output = json.dumps(result, ensure_ascii=False, indent=2)
            print(output)
            if args.output:
                target = args.output if args.output.is_absolute() else BASE / args.output
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(output + "\n", encoding="utf-8")
            return 0 if result["validation"] == "PASS" else 1
        canary = load_json_yaml(args.canary_plan)
        registry = load_json_yaml(args.registry)
        smoke = load_json_yaml(args.smoke_plan)
        schema = load_json_yaml(args.evidence_schema)
        if canary.get("context", {}).get("automatic_fallback") is not False:
            raise ValueError("canary automatic_fallback must be false")
        if set(PRODUCTION_AGENTS) & set(canary.get("transport", {}).values()):
            raise ValueError("production agents are not allowed in evaluation transport")
        if args.execute:
            result = execute_canary(canary, registry, smoke)
            output = json.dumps(result, ensure_ascii=False, indent=2)
            print(output)
            if args.output:
                target = args.output if args.output.is_absolute() else BASE / args.output
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(output + "\n", encoding="utf-8")
            return 0
        result = build_dry_run(canary, registry, smoke, schema)
        output = json.dumps(result, ensure_ascii=False, indent=2)
        print(output)
        if args.output:
            target = args.output if args.output.is_absolute() else BASE / args.output
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(output + "\n", encoding="utf-8")
        return 0 if result["validation"]["status"] == "PASS" else 1
    except (OSError, UnicodeError, ValueError, json.JSONDecodeError, KeyError) as exc:
        print(json.dumps({"status": "FAIL", "error": str(exc)}, ensure_ascii=False, indent=2))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
