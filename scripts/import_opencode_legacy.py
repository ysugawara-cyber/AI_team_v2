#!/usr/bin/env python3
"""Import legacy OpenCode source files into migration_sources/opencode_legacy/.

COPY ONLY. Uses shutil.copy2 to preserve mtime. Never overwrites existing
files in the destination. Generates an import manifest for verification.
"""

import argparse
import hashlib
import json
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path


def sha256_file(path: Path) -> str:
    """Return the SHA-256 hex digest of a file."""
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(8192), b""):
            h.update(chunk)
    return h.hexdigest()


def generate_batch_id() -> str:
    """Generate a batch id based on the current UTC time."""
    return datetime.now(timezone.utc).strftime("batch_%Y%m%d_%H%M%S")


def import_legacy(
    source_root: Path,
    destination_root: Path,
    batch_id: str,
    dry_run: bool,
) -> dict:
    """Copy files from source_root to destination_root and build a manifest."""
    if not dry_run:
        destination_root.mkdir(parents=True, exist_ok=True)

    files: list[dict] = []
    skipped: list[Path] = []
    copied_count = 0
    import_datetime = datetime.now(timezone.utc).isoformat()

    for src_path in sorted(source_root.rglob("*")):
        if not src_path.is_file():
            continue

        rel_path = src_path.relative_to(source_root)
        dst_path = destination_root / rel_path
        filename = src_path.name

        if dst_path.exists() and not dry_run:
            skipped.append(dst_path)
            print(f"SKIP (exists): {rel_path}")
            continue

        if not dry_run:
            dst_path.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src_path, dst_path)
            copied_count += 1
            print(f"COPY: {rel_path}")
        else:
            print(f"[DRY-RUN] COPY: {rel_path}")

        try:
            stat = src_path.stat()
            mtime = datetime.fromtimestamp(stat.st_mtime, tz=timezone.utc).isoformat()
            size = stat.st_size
            checksum = sha256_file(src_path)
        except (OSError, PermissionError) as exc:
            print(f"WARNING: could not stat/hash {rel_path}: {exc}", file=sys.stderr)
            continue

        files.append(
            {
                "relative_path": str(rel_path).replace("\\", "/"),
                "filename": filename,
                "size": size,
                "mtime": mtime,
                "sha256": checksum,
                "source_path": str(src_path.resolve()).replace("\\", "/"),
                "import_datetime": import_datetime,
                "batch_id": batch_id,
            }
        )

    manifest = {
        "batch_id": batch_id,
        "source_root": str(source_root.resolve()).replace("\\", "/"),
        "destination_root": str(destination_root.resolve()).replace("\\", "/"),
        "import_datetime": import_datetime,
        "dry_run": dry_run,
        "total_files": len(files),
        "copied_count": copied_count,
        "skipped_count": len(skipped),
        "files": files,
    }
    return manifest


def write_manifest(manifest: dict, output_dir: Path, batch_id: str) -> Path:
    """Write the import manifest to output/import_manifest_<batch_id>.json."""
    output_dir.mkdir(parents=True, exist_ok=True)
    manifest_path = output_dir / f"import_manifest_{batch_id}.json"
    with manifest_path.open("w", encoding="utf-8") as fh:
        json.dump(manifest, fh, ensure_ascii=False, indent=2)
    return manifest_path


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Import legacy OpenCode source files into migration_sources/opencode_legacy/."
    )
    parser.add_argument(
        "--source-root",
        type=Path,
        required=True,
        help="Absolute or relative path to the legacy OpenCode source root.",
    )
    parser.add_argument(
        "--batch-id",
        type=str,
        default=None,
        help="Import batch id (default: batch_YYYYMMDD_HHMMSS).",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Simulate the import without copying files or writing a manifest.",
    )
    args = parser.parse_args()

    source_root = args.source_root.resolve()
    if not source_root.exists():
        print(f"ERROR: source root does not exist: {source_root}", file=sys.stderr)
        return 1
    if not source_root.is_dir():
        print(f"ERROR: source root is not a directory: {source_root}", file=sys.stderr)
        return 1

    batch_id = args.batch_id or generate_batch_id()
    destination_root = Path("migration_sources/opencode_legacy").resolve()

    print(f"Source root      : {source_root}")
    print(f"Destination root : {destination_root}")
    print(f"Batch id         : {batch_id}")
    print(f"Dry run          : {args.dry_run}")
    print()

    manifest = import_legacy(
        source_root=source_root,
        destination_root=destination_root,
        batch_id=batch_id,
        dry_run=args.dry_run,
    )

    if args.dry_run:
        print("\n[DRY-RUN] No files copied and no manifest written.")
    else:
        manifest_path = write_manifest(manifest, Path("output"), batch_id)
        print(f"\nWrote manifest: {manifest_path}")

    print("\n=== Import Summary ===")
    print(f"Total files in manifest : {manifest['total_files']}")
    print(f"Copied                  : {manifest['copied_count']}")
    print(f"Skipped (exists)        : {manifest['skipped_count']}")

    return 0


if __name__ == "__main__":
    sys.exit(main())
