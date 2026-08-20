#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Stage 2: Content analysis for mechanical inventory records.

Parser-based, LLM-free text property extraction.
"""
import argparse
import csv
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

MAX_READ_SIZE = 50 * 1024 * 1024  # 50 MiB; larger files are treated as oversized/binary.
PREVIEW_LENGTH = 2_000
FRONTMATTER_KEYS = ("title", "id", "date", "status", "tags")


def parse_args():
    parser = argparse.ArgumentParser(
        description="Read a mechanical inventory and analyse file contents (CSV + JSON)."
    )
    parser.add_argument(
        "--input",
        default="output/inventory_mechanical.json",
        help="Mechanical inventory JSON to read (default: output/inventory_mechanical.json)",
    )
    parser.add_argument(
        "--source-dir",
        default="migration_sources",
        help="Root directory used by the mechanical inventory (default: migration_sources)",
    )
    parser.add_argument(
        "--output-dir",
        default="output",
        help="Directory for output files (default: output)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Analyse only; do not write output files",
    )
    return parser.parse_args()


def read_text(path: Path):
    """Return (text_or_None, encoding_label). encoding_label may be utf-8/cp932/binary/oversized."""
    try:
        size = path.stat().st_size
    except OSError as exc:
        return None, f"unreadable: {exc}"

    if size > MAX_READ_SIZE:
        return None, "oversized"

    try:
        raw = path.read_bytes()
    except OSError as exc:
        return None, f"unreadable: {exc}"

    try:
        return raw.decode("utf-8"), "utf-8"
    except UnicodeDecodeError:
        try:
            return raw.decode("cp932"), "cp932"
        except UnicodeDecodeError:
            return None, "binary"


def extract_frontmatter(text: str):
    """Detect YAML frontmatter and extract known keys."""
    result = {key: "" for key in FRONTMATTER_KEYS}
    has_frontmatter = False

    if not text.startswith("---"):
        return has_frontmatter, result

    lines = text.splitlines(keepends=True)
    if not lines or lines[0].strip() != "---":
        return has_frontmatter, result

    end_index = -1
    for idx in range(1, len(lines)):
        if lines[idx].strip() == "---":
            end_index = idx
            break

    if end_index == -1:
        return has_frontmatter, result

    has_frontmatter = True
    fm_text = "".join(lines[1:end_index])

    for line in fm_text.splitlines():
        if ":" not in line:
            continue
        key, value = line.split(":", 1)
        key = key.strip().lower()
        value = value.strip().strip('"').strip("'")
        if key not in result:
            continue

        if key == "tags":
            if value.startswith("[") and value.endswith("]"):
                inner = value[1:-1]
                items = [
                    x.strip().strip('"').strip("'")
                    for x in inner.split(",")
                    if x.strip()
                ]
            else:
                items = [x.strip() for x in value.split(",") if x.strip()]
            result[key] = ", ".join(items)
        else:
            result[key] = value

    return has_frontmatter, result


def detect_file_type(extension: str, encoding: str) -> str:
    if encoding in ("binary", "oversized"):
        return "binary"

    ext = extension.lower()
    if ext in ("md", "markdown"):
        return "markdown"
    if ext == "csv":
        return "csv"
    if ext == "json":
        return "json"
    if ext in ("yaml", "yml"):
        return "yaml"
    return "text"


def analyse_record(record: dict, source_dir: Path):
    rel_path = record.get("relative_path", "")
    path = source_dir / rel_path if rel_path else Path()

    file_type = "unknown"
    encoding = "missing"
    line_count = None
    char_count = None
    has_frontmatter = False
    fm_values = {key: "" for key in FRONTMATTER_KEYS}
    preview = ""

    if path.is_file() and not path.is_symlink():
        text, encoding = read_text(path)
        file_type = detect_file_type(record.get("extension", ""), encoding)

        if text is not None:
            line_count = len(text.splitlines())
            char_count = len(text)
            has_frontmatter, fm_values = extract_frontmatter(text)
            preview = text[:PREVIEW_LENGTH]

    return {
        "relative_path": rel_path,
        "source_bucket": record.get("source_bucket", ""),
        "sha256": record.get("sha256", ""),
        "file_type": file_type,
        "encoding": encoding,
        "line_count": line_count,
        "char_count": char_count,
        "has_frontmatter": has_frontmatter,
        "frontmatter_title": fm_values["title"],
        "frontmatter_id": fm_values["id"],
        "frontmatter_date": fm_values["date"],
        "frontmatter_status": fm_values["status"],
        "frontmatter_tags": fm_values["tags"],
        "content_preview": preview,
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


def load_inventory(input_path: Path):
    with open(input_path, "r", encoding="utf-8") as fh:
        data = json.load(fh)

    if isinstance(data, list):
        return data
    if isinstance(data, dict) and "records" in data:
        return data["records"]

    raise ValueError("Input JSON must be a list of records or an object with a 'records' key.")


def write_csv(path: Path, records):
    fieldnames = [
        "relative_path",
        "source_bucket",
        "sha256",
        "file_type",
        "encoding",
        "line_count",
        "char_count",
        "has_frontmatter",
        "frontmatter_title",
        "frontmatter_id",
        "frontmatter_date",
        "frontmatter_status",
        "frontmatter_tags",
        "content_preview",
    ]
    with open(path, "w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(records)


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
    source_dir = Path(args.source_dir).resolve()

    if not input_path.is_file():
        print(f"Error: input file not found: {input_path}", file=sys.stderr)
        return 1
    if not source_dir.is_dir():
        print(f"Error: source directory not found: {source_dir}", file=sys.stderr)
        return 1

    try:
        records = load_inventory(input_path)
    except Exception as exc:  # noqa: BLE001
        print(f"Error reading inventory: {exc}", file=sys.stderr)
        return 1

    analysed = []
    for record in records:
        if not isinstance(record, dict) or "relative_path" not in record:
            print(f"Warning: skipping malformed record: {record}", file=sys.stderr)
            continue
        analysed.append(analyse_record(record, source_dir))

    print(f"Analysed {len(analysed)} record(s)")

    csv_path, json_path = output_paths("inventory_content_analysis", Path(args.output_dir))

    if args.dry_run:
        print(f"[dry-run] would write: {csv_path}")
        print(f"[dry-run] would write: {json_path}")
        return 0

    write_csv(csv_path, analysed)
    write_json(json_path, analysed)
    print(f"Wrote {csv_path}")
    print(f"Wrote {json_path}")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        print("Interrupted", file=sys.stderr)
        sys.exit(130)
    except Exception as exc:  # noqa: BLE001
        print(f"Unexpected error: {exc}", file=sys.stderr)
        sys.exit(1)
