#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Stage 1: Mechanical inventory scanner for migration sources.

Deterministic, LLM-free file metadata collection.
"""
import argparse
import csv
import hashlib
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

CHUNK_SIZE = 65_536


def parse_args():
    parser = argparse.ArgumentParser(
        description="Scan a directory tree and produce a mechanical inventory (CSV + JSON)."
    )
    parser.add_argument(
        "--source-dir",
        default="migration_sources",
        help="Root directory to scan (default: migration_sources)",
    )
    parser.add_argument(
        "--output-dir",
        default="output",
        help="Directory for output files (default: output)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Scan only; do not write output files",
    )
    return parser.parse_args()


def sha256_file(path: Path) -> str:
    """Compute SHA-256 hash of a file without loading it entirely into memory."""
    hasher = hashlib.sha256()
    with open(path, "rb") as fh:
        while True:
            chunk = fh.read(CHUNK_SIZE)
            if not chunk:
                break
            hasher.update(chunk)
    return hasher.hexdigest()


def scan(source_dir: Path):
    """Walk source_dir and collect deterministic metadata for each regular file."""
    records = []
    warnings = []

    for root, dirs, files in os.walk(source_dir):
        # Avoid symlinked directories to prevent traversal outside the source tree.
        dirs[:] = [d for d in dirs if not (Path(root) / d).is_symlink()]

        for name in files:
            path = Path(root) / name

            if path.is_symlink():
                warnings.append(f"Skipping symlink: {path}")
                continue

            try:
                stat = path.stat()
            except OSError as exc:
                warnings.append(f"Cannot stat {path}: {exc}")
                continue

            try:
                digest = sha256_file(path)
            except OSError as exc:
                warnings.append(f"Cannot hash {path}: {exc}")
                continue

            rel = path.relative_to(source_dir).as_posix()
            parts = Path(rel).parts
            bucket = parts[0] if len(parts) >= 2 else "root"

            records.append(
                {
                    "relative_path": rel,
                    "filename": path.name,
                    "extension": path.suffix.lstrip(".").lower(),
                    "size_bytes": stat.st_size,
                    "mtime": datetime.fromtimestamp(
                        stat.st_mtime, tz=timezone.utc
                    ).isoformat(),
                    "sha256": digest,
                    "source_bucket": bucket,
                }
            )

    return records, warnings


def output_paths(base_name: str, output_dir: Path):
    """Return CSV and JSON output paths, appending a timestamp if either exists."""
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
        "filename",
        "extension",
        "size_bytes",
        "mtime",
        "sha256",
        "source_bucket",
    ]
    with open(path, "w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(records)


def write_json(path: Path, source_dir: Path, records):
    data = {
        "metadata": {
            "source_dir": str(source_dir),
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "record_count": len(records),
        },
        "records": records,
    }
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=2)


def main():
    args = parse_args()
    source_dir = Path(args.source_dir).resolve()

    if not source_dir.is_dir():
        print(f"Error: source directory not found: {source_dir}", file=sys.stderr)
        return 1

    records, warnings = scan(source_dir)
    for warning in warnings:
        print(warning, file=sys.stderr)

    print(f"Scanned {len(records)} file(s) from {source_dir}")

    csv_path, json_path = output_paths("inventory_mechanical", Path(args.output_dir))

    if args.dry_run:
        print(f"[dry-run] would write: {csv_path}")
        print(f"[dry-run] would write: {json_path}")
        return 0

    write_csv(csv_path, records)
    write_json(json_path, source_dir, records)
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
