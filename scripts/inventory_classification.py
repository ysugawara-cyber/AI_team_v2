#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Stage 3: LLM-based classification for content-analysed inventory records.

Requires an OpenAI-compatible chat-completion endpoint. API credentials are read
from environment variables; actual execution happens only when this script is run.
"""
import argparse
import csv
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

DEFAULT_TAXONOMY_PATH = "control/TAXONOMY.md"
DEFAULT_API_BASE = "https://api.openai.com/v1"
DEFAULT_MODEL = "gpt-4o-mini"
DEFAULT_TIMEOUT = 60
DEFAULT_DELAY = 0.5
DEFAULT_MAX_CONTENT_LENGTH = 4_000

DEFAULT_DOMAINS = [
    "network", "infrastructure", "security", "endpoint", "identity", "cloud",
    "application", "corporate-it", "ai", "operations", "procurement",
    "education", "other",
]
DEFAULT_TYPES = [
    "troubleshooting", "procedure", "architecture", "investigation", "decision",
    "reference", "report", "project-record", "handoff",
]
DEFAULT_STATUSES = [
    "draft", "candidate", "canonical", "superseded", "legacy", "archived",
]
DEFAULT_TOPICS = [
    "nutanix", "lvm", "unifi", "fortigate", "netbox", "postfix",
    "google-workspace", "intune", "dns", "vlan", "zero-trust", "backup",
    "automation",
]


def parse_args():
    parser = argparse.ArgumentParser(
        description="Classify inventory records using an LLM (CSV + JSON)."
    )
    parser.add_argument(
        "--input",
        default="output/inventory_content_analysis.json",
        help="Content analysis JSON to read (default: output/inventory_content_analysis.json)",
    )
    parser.add_argument(
        "--output-dir",
        default="output",
        help="Directory for output files (default: output)",
    )
    parser.add_argument(
        "--taxonomy",
        default=DEFAULT_TAXONOMY_PATH,
        help=f"Path to TAXONOMY.md (default: {DEFAULT_TAXONOMY_PATH})",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Build prompts only; do not call the LLM API",
    )
    parser.add_argument(
        "--max-files",
        type=int,
        default=0,
        help="Limit classification to the first N files (0 = unlimited)",
    )
    parser.add_argument(
        "--api-base",
        default=None,
        help="OpenAI-compatible API base URL (env: LLM_API_BASE)",
    )
    parser.add_argument(
        "--model",
        default=None,
        help="Model name (env: LLM_MODEL)",
    )
    parser.add_argument(
        "--request-timeout",
        type=int,
        default=DEFAULT_TIMEOUT,
        help=f"HTTP request timeout in seconds (default: {DEFAULT_TIMEOUT})",
    )
    parser.add_argument(
        "--delay",
        type=float,
        default=DEFAULT_DELAY,
        help=f"Seconds to sleep between API calls (default: {DEFAULT_DELAY})",
    )
    parser.add_argument(
        "--max-content-length",
        type=int,
        default=DEFAULT_MAX_CONTENT_LENGTH,
        help=f"Maximum content preview chars sent to the LLM (default: {DEFAULT_MAX_CONTENT_LENGTH})",
    )
    return parser.parse_args()


def parse_taxonomy(path: Path) -> Dict[str, List[str]]:
    """Parse domain/type/status/topic lists from the canonical TAXONOMY.md."""
    taxonomy = {
        "domains": list(DEFAULT_DOMAINS),
        "types": list(DEFAULT_TYPES),
        "statuses": list(DEFAULT_STATUSES),
        "topics": list(DEFAULT_TOPICS),
    }

    if not path.is_file():
        print(
            f"Warning: taxonomy file not found: {path}; using built-in defaults",
            file=sys.stderr,
        )
        return taxonomy

    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        print(
            f"Warning: cannot read taxonomy file {path}: {exc}; using defaults",
            file=sys.stderr,
        )
        return taxonomy

    current_section: Optional[str] = None
    for raw_line in text.splitlines():
        line = raw_line.rstrip()
        if line.startswith("## "):
            current_section = line[3:].strip().lower()
            continue

        if current_section in ("domain", "type", "status") and line.strip().startswith("- `"):
            value = line.strip().split("`")[1].strip()
            key = "statuses" if current_section == "status" else current_section + "s"
            if value and value not in taxonomy[key]:
                taxonomy[key].append(value)

        if current_section == "topic" and line.strip().startswith("- `"):
            value = line.strip().split("`")[1].strip()
            if value and value not in taxonomy["topics"]:
                taxonomy["topics"].append(value)

    return taxonomy


def load_inventory(input_path: Path) -> List[Dict[str, Any]]:
    with open(input_path, "r", encoding="utf-8") as fh:
        data = json.load(fh)

    if isinstance(data, list):
        return data
    if isinstance(data, dict) and "records" in data:
        return data["records"]

    raise ValueError("Input JSON must be a list of records or an object with a 'records' key.")


def build_title_duplicates(records: List[Dict[str, Any]]) -> Dict[str, List[str]]:
    """Group records by normalized frontmatter_title for duplicate candidate detection."""
    groups: Dict[str, List[str]] = {}
    for record in records:
        title = (record.get("frontmatter_title") or "").strip().lower()
        if not title:
            continue
        groups.setdefault(title, []).append(record.get("relative_path", ""))
    return {title: paths for title, paths in groups.items() if len(paths) > 1}


def build_prompt(
    record: Dict[str, Any],
    taxonomy: Dict[str, List[str]],
    duplicates: List[str],
    max_content_length: int = DEFAULT_MAX_CONTENT_LENGTH,
) -> str:
    title = record.get("frontmatter_title") or ""
    preview = (record.get("content_preview") or "")[:max_content_length]

    duplicate_text = "なし"
    if duplicates:
        duplicate_text = ", ".join(duplicates)

    return f"""あなたはKnowledge Migration分類器です。以下のTAXONOMYに厳密に従ってファイルを分類してください。

## domain（複数可）
{', '.join(taxonomy['domains'])}

## type（単一）
{', '.join(taxonomy['types'])}

## migration_status（単一）
{', '.join(taxonomy['statuses'])}

## 分類対象ファイル
- relative_path: {record.get('relative_path', '')}
- source_bucket: {record.get('source_bucket', '')}
- file_type: {record.get('file_type', '')}
- frontmatter_title: {title}
- frontmatter_status: {record.get('frontmatter_status', '')}
- frontmatter_tags: {record.get('frontmatter_tags', '')}
- 同一名称候補: {duplicate_text}

## content_preview（先頭{max_content_length}文字）
{preview}

---
上記に基づき、以下のJSONオブジェクトのみを返答してください。マークダウン装飾は不要です。
{{
  "domain": ["ドメインを1つ以上選択"],
  "type": "typeを1つ選択",
  "topics": ["topic候補を0個以上"],
  "duplicate_candidate_relative_paths": ["重複候補のrelative_pathを0個以上"],
  "migration_status": "statusを1つ選択",
  "confidence": "low|medium|high",
  "reasoning": "日本語で簡潔な理由"
}}
"""


def call_llm(
    prompt: str,
    api_base: str,
    api_key: str,
    model: str,
    timeout: int,
) -> Dict[str, Any]:
    url = f"{api_base.rstrip('/')}/chat/completions"
    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": "You classify knowledge migration records."},
            {"role": "user", "content": prompt},
        ],
        "temperature": 0.1,
    }
    data = json.dumps(payload).encode("utf-8")
    request = urllib.request.Request(
        url,
        data=data,
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}",
        },
        method="POST",
    )

    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            response_body = response.read().decode("utf-8")
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"HTTP {exc.code}: {body}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"Request failed: {exc.reason}") from exc

    try:
        response_json = json.loads(response_body)
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"Invalid JSON response: {exc}") from exc

    choices = response_json.get("choices", [])
    if not choices:
        raise RuntimeError("No choices returned by LLM")

    content = choices[0].get("message", {}).get("content", "")
    return parse_llm_json(content)


def parse_llm_json(content: str) -> Dict[str, Any]:
    """Best-effort JSON extraction from LLM output."""
    try:
        return json.loads(content)
    except json.JSONDecodeError:
        pass

    match = re.search(r"\{.*\}", content, re.DOTALL)
    if match:
        try:
            return json.loads(match.group(0))
        except json.JSONDecodeError as exc:
            raise RuntimeError(f"Extracted JSON is invalid: {exc}") from exc

    raise RuntimeError("No JSON object found in LLM response")


def normalize_list(value: Any) -> List[str]:
    if value is None:
        return []
    if isinstance(value, list):
        return [str(v).strip() for v in value if str(v).strip()]
    if isinstance(value, str):
        return [v.strip() for v in value.split(",") if v.strip()]
    return [str(value).strip()]


def classify_record(
    record: Dict[str, Any],
    taxonomy: Dict[str, List[str]],
    local_duplicates: List[str],
    api_base: str,
    api_key: str,
    model: str,
    timeout: int,
    max_content_length: int,
) -> Dict[str, Any]:
    prompt = build_prompt(record, taxonomy, local_duplicates, max_content_length)
    try:
        result = call_llm(prompt, api_base, api_key, model, timeout)
    except Exception as exc:  # noqa: BLE001
        return {
            "relative_path": record.get("relative_path", ""),
            "source_bucket": record.get("source_bucket", ""),
            "domain": [],
            "type": "",
            "topics": [],
            "duplicate_candidate_relative_paths": local_duplicates,
            "migration_status": "",
            "confidence": "low",
            "reasoning": f"LLM error: {exc}",
            "llm_model": model,
            "llm_error": str(exc),
        }

    # Merge deterministic title duplicates with LLM-suggested duplicates.
    llm_duplicates = normalize_list(result.get("duplicate_candidate_relative_paths"))
    merged_duplicates = sorted(set(local_duplicates + llm_duplicates))

    return {
        "relative_path": record.get("relative_path", ""),
        "source_bucket": record.get("source_bucket", ""),
        "domain": normalize_list(result.get("domain")),
        "type": str(result.get("type", "")).strip(),
        "topics": normalize_list(result.get("topics")),
        "duplicate_candidate_relative_paths": merged_duplicates,
        "migration_status": str(result.get("migration_status", "")).strip(),
        "confidence": str(result.get("confidence", "low")).strip().lower(),
        "reasoning": str(result.get("reasoning", "")).strip(),
        "llm_model": model,
        "llm_error": "",
    }


def output_paths(base_name: str, output_dir: Path):
    output_dir.mkdir(parents=True, exist_ok=True)
    csv_path = output_dir / f"{base_name}.csv"
    json_path = output_dir / f"{base_name}.json"

    if csv_path.exists() or json_path.exists():
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        csv_path = output_dir / f"{base_name}_{timestamp}.csv"
        json_path = output_dir / f"{base_name}_{timestamp}.json"

    return csv_path, json_path


def write_csv(path: Path, records):
    fieldnames = [
        "relative_path",
        "source_bucket",
        "domain",
        "type",
        "topics",
        "duplicate_candidate_relative_paths",
        "migration_status",
        "confidence",
        "reasoning",
        "llm_model",
        "llm_error",
    ]
    with open(path, "w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames)
        writer.writeheader()
        for record in records:
            row = dict(record)
            row["domain"] = "; ".join(row["domain"])
            row["topics"] = "; ".join(row["topics"])
            row["duplicate_candidate_relative_paths"] = "; ".join(
                row["duplicate_candidate_relative_paths"]
            )
            writer.writerow(row)


def write_json(path: Path, records):
    data = {
        "metadata": {
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "record_count": len(records),
        },
        "records": records,
    }
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=2)


def main():
    args = parse_args()
    input_path = Path(args.input)
    output_dir = Path(args.output_dir)
    taxonomy_path = Path(args.taxonomy)

    if not input_path.is_file():
        print(f"Error: input file not found: {input_path}", file=sys.stderr)
        return 1

    taxonomy = parse_taxonomy(taxonomy_path)

    try:
        records = load_inventory(input_path)
    except Exception as exc:  # noqa: BLE001
        print(f"Error reading inventory: {exc}", file=sys.stderr)
        return 1

    if args.max_files > 0:
        records = records[: args.max_files]

    title_duplicates = build_title_duplicates(records)

    api_key = os.environ.get("LLM_API_KEY") or os.environ.get("OPENAI_API_KEY")
    api_base = args.api_base or os.environ.get("LLM_API_BASE") or DEFAULT_API_BASE
    model = args.model or os.environ.get("LLM_MODEL") or DEFAULT_MODEL

    if not args.dry_run and not api_key:
        print(
            "Error: LLM_API_KEY (or OPENAI_API_KEY) environment variable is required.",
            file=sys.stderr,
        )
        return 1

    classified = []
    errors = 0
    for idx, record in enumerate(records, start=1):
        rel_path = record.get("relative_path", "")
        title = (record.get("frontmatter_title") or "").strip().lower()
        local_duplicates = [
            p for p in title_duplicates.get(title, []) if p and p != rel_path
        ]

        prompt = build_prompt(
            record, taxonomy, local_duplicates, args.max_content_length
        )

        if args.dry_run:
            print(f"\n[dry-run] record {idx}/{len(records)}: {rel_path}")
            print(prompt[:800] + "..." if len(prompt) > 800 else prompt)
            classified.append(
                {
                    "relative_path": rel_path,
                    "source_bucket": record.get("source_bucket", ""),
                    "domain": [],
                    "type": "",
                    "topics": [],
                    "duplicate_candidate_relative_paths": local_duplicates,
                    "migration_status": "",
                    "confidence": "low",
                    "reasoning": "[dry-run] no LLM call made",
                    "llm_model": model,
                    "llm_error": "",
                }
            )
            continue

        result = classify_record(
            record,
            taxonomy,
            local_duplicates,
            api_base,
            api_key,
            model,
            args.request_timeout,
            args.max_content_length,
        )
        classified.append(result)
        if result.get("llm_error"):
            errors += 1
            print(
                f"Warning: classification failed for {rel_path}: {result['llm_error']}",
                file=sys.stderr,
            )

        if args.delay > 0 and idx < len(records):
            time.sleep(args.delay)

    csv_path, json_path = output_paths("inventory_classification", output_dir)

    if args.dry_run:
        print(f"\n[dry-run] would write: {csv_path}")
        print(f"[dry-run] would write: {json_path}")
        return 0

    write_csv(csv_path, classified)
    write_json(json_path, classified)
    print(f"Classified {len(classified)} record(s); errors: {errors}")
    print(f"Wrote {csv_path}")
    print(f"Wrote {json_path}")

    return 1 if errors else 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        print("Interrupted", file=sys.stderr)
        sys.exit(130)
    except Exception as exc:  # noqa: BLE001
        print(f"Unexpected error: {exc}", file=sys.stderr)
        sys.exit(1)
