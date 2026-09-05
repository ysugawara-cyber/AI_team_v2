#!/usr/bin/env python3
"""Phase A observability deterministic validation (synthetic fixtures only).

Zero provider invocations. Verifies:
  1. Observability sidecar values per fixture (http_status, envelope, keys,
     text locations, path, counts, lengths).
  2. Extractor output is byte-identical to legacy top.parts-only semantics,
     ESPECIALLY when nested text is detected (detection must not change output).
  3. No raw text / token values leak into the observability block.
  4. Required-field checks unchanged; pre-observability records still valid.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from model_evaluation_adapter import (
    compute_response_observability,
    extract_text_parts,
    validate_evidence_shape,
    validate_observability_block,
)

BASE = Path(__file__).resolve().parent.parent
SECRET_CANARY = "CANARY-MARKER-NEVER-STORE-7f3a9c"

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")


FIXTURES = [
    {
        "name": "top-parts-text",
        "payload": {"info": {"role": "assistant", "providerID": "openai", "modelID": "x"},
                    "parts": [{"type": "text", "text": '{"a": 1}'}, {"type": "text", "text": "tail"}]},
        "http_status": 200,
        "legacy_extraction": '{"a": 1}\ntail',
        "expect_locations": ["top.parts"],
    },
    {
        "name": "nested-info-parts-only",
        "payload": {"info": {"role": "assistant", "providerID": "openai", "modelID": "x",
                             "parts": [{"type": "text", "text": "nested-text " + SECRET_CANARY}]},
                    "parts": []},
        "http_status": 200,
        "legacy_extraction": "",
        "expect_locations": ["info.parts"],
    },
    {
        "name": "empty-top-parts-no-nested",
        "payload": {"info": {"role": "assistant", "providerID": "openai", "modelID": "x"},
                    "parts": []},
        "http_status": 200,
        "legacy_extraction": "",
        "expect_locations": ["none"],
    },
    {
        "name": "no-parts-key",
        "payload": {"info": {"role": "assistant", "providerID": "openai", "modelID": "x"}},
        "http_status": 200,
        "legacy_extraction": "",
        "expect_locations": ["none"],
    },
    {
        "name": "non-dict-body",
        "payload": ["unexpected", "list"],
        "http_status": 200,
        "legacy_extraction": "",
        "expect_locations": ["none"],
    },
    {
        "name": "null-payload-transport",
        "payload": None,
        "http_status": None,
        "legacy_extraction": "",
        "expect_locations": None,
        "expect_top_length": None,
        "expect_inventory": None,
    },
    {
        "name": "empty-parts-array",
        "payload": {"info": {"role": "assistant", "providerID": "x", "modelID": "y"}, "parts": []},
        "http_status": 200,
        "legacy_extraction": "",
        "expect_locations": ["none"],
        "expect_top_length": 0,
        "expect_inventory": [],
    },
    {
        "name": "nontext-only-parts",
        "payload": {"info": {"role": "assistant", "providerID": "x", "modelID": "y"},
                    "parts": [{"type": "reasoning", "payload": SECRET_CANARY},
                              {"type": "tool_call", "name": "search"},
                              {"type": "reasoning", "payload": "more"}]},
        "http_status": 200,
        "legacy_extraction": "",
        "expect_locations": ["none"],
        "expect_top_length": 3,
        "expect_inventory": [{"location": "top.parts", "part_type": "reasoning", "count": 2},
                             {"location": "top.parts", "part_type": "tool_call", "count": 1}],
    },
    {
        "name": "mixed-text-and-nontext",
        "payload": {"info": {"role": "assistant", "providerID": "x", "modelID": "y"},
                    "parts": [{"type": "step-finished", "ok": True},
                              {"type": "text", "text": "hello"}]},
        "http_status": 200,
        "legacy_extraction": "hello",
        "expect_locations": ["top.parts"],
        "expect_top_length": 2,
        "expect_inventory": [{"location": "top.parts", "part_type": "step-finished", "count": 1},
                             {"location": "top.parts", "part_type": "text", "count": 1}],
    },
    {
        "name": "nested-nontext-parts",
        "payload": {"info": {"role": "assistant", "providerID": "x", "modelID": "y",
                             "parts": [{"type": "reasoning_trace", "payload": SECRET_CANARY}]},
                    "parts": []},
        "http_status": 200,
        "legacy_extraction": "",
        "expect_locations": ["none"],
        "expect_top_length": 0,
        "expect_inventory": [{"location": "info.parts", "part_type": "reasoning_trace", "count": 1}],
    },
    {
        "name": "adversarial-part-types",
        "payload": {"info": {"role": "assistant", "providerID": "x", "modelID": "y"},
                    "parts": [{"type": "A" * 100, "v": SECRET_CANARY},
                              {"type": "evil;type $x", "v": 1},
                              {"type": 123},
                              {"novalue": True}]},
        "http_status": 200,
        "legacy_extraction": "",
        "expect_locations": ["none"],
        "expect_top_length": 4,
        "expect_inventory": [{"location": "top.parts", "part_type": "A" * 64, "count": 1},
                             {"location": "top.parts", "part_type": "invalid-identifier", "count": 1},
                             {"location": "top.parts", "part_type": "non-string", "count": 2}],
    },
]


def main() -> int:
    errors: list[str] = []
    cases: list[dict] = []
    for fx in FIXTURES:
        payload = fx["payload"]
        extracted = extract_text_parts(payload if isinstance(payload, dict) else None)
        byte_identical = extracted == fx["legacy_extraction"]
        block = compute_response_observability(
            payload if isinstance(payload, dict) else payload, fx["http_status"], extracted)
        block_errors = validate_observability_block({"execution": {**{k: None for k in ()}, "observability": block}})
        leaked = SECRET_CANARY in json.dumps(block, ensure_ascii=False)
        loc_ok = block["text_location_detection"] == fx["expect_locations"]
        top_ok = fx.get("expect_top_length", "skip") in ("skip", block["top_parts_length"])
        inv_ok = fx.get("expect_inventory", "skip") in ("skip", block["parts_inventory"])
        if not byte_identical:
            errors.append(f"{fx['name']}: extraction output differs from legacy semantics")
        if block_errors:
            errors.append(f"{fx['name']}: observability block invalid: {block_errors}")
        if leaked:
            errors.append(f"{fx['name']}: secret canary leaked into observability block")
        if not loc_ok:
            errors.append(f"{fx['name']}: locations {block['text_location_detection']} != {fx['expect_locations']}")
        if not top_ok:
            errors.append(f"{fx['name']}: top_parts_length {block['top_parts_length']} != {fx['expect_top_length']}")
        if not inv_ok:
            errors.append(f"{fx['name']}: parts_inventory {block['parts_inventory']} != {fx['expect_inventory']}")
        cases.append({"name": fx["name"], "byte_identical_to_legacy": byte_identical,
                      "locations": block["text_location_detection"],
                      "text_part_count": block["text_part_count"],
                      "extracted_text_length": block["extracted_text_length"],
                      "top_parts_length": block["top_parts_length"],
                      "parts_inventory": block["parts_inventory"],
                      "envelope": block["body_envelope_type"],
                      "block_valid": not block_errors, "secret_leaked": leaked})

    # Backward compatibility: pre-observability record validates; required sets unchanged.
    schema = json.loads((BASE / "schemas" / "MODEL_EVALUATION_EVIDENCE_SCHEMA.json").read_text(encoding="utf-8"))
    old_record = json.loads((BASE / "output" / "model_evaluation" / "wave1" / "wave1-20260902T003910Z"
                             / "openai-gpt-5-3-codex-spark" / "IF-JA-001-r1.json").read_text(encoding="utf-8"))
    shape_errors = validate_evidence_shape(old_record, schema)
    obs_absent_errors = validate_observability_block(old_record)
    exec_required = schema["properties"]["execution"]["required"]
    if shape_errors:
        errors.append(f"regression: old record shape errors: {shape_errors}")
    if obs_absent_errors:
        errors.append(f"regression: absent observability block rejected: {obs_absent_errors}")
    if len(exec_required) != 12 or "observability" in exec_required:
        errors.append("regression: execution required set changed")
    if "observability" not in schema["properties"]["execution"]["properties"]:
        errors.append("schema amendment missing")

    report = {"mode": "fixture-validation", "provider_invocations": 0,
              "cases": cases,
              "backward_compatibility": {"old_record_shape_errors": shape_errors,
                                         "absent_block_accepted": not obs_absent_errors,
                                         "execution_required_count": len(exec_required)},
              "validation": "PASS" if not errors else "FAIL", "errors": errors}
    out = BASE / "output" / "observability_fixture_validation.json"
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if not errors else 1


if __name__ == "__main__":
    raise SystemExit(main())
