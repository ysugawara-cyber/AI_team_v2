#!/usr/bin/env python3
"""Phase 4.2 Pilot: Generate Import Manifest for pre-placed files."""

import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(8192), b""):
            h.update(chunk)
    return h.hexdigest()


def main() -> int:
    base = Path(__file__).resolve().parent.parent
    source_dir = base / "migration_sources" / "opencode_legacy" / "03_reports"
    output_dir = base / "output"
    output_dir.mkdir(parents=True, exist_ok=True)

    batch_id = "pilot_03reports_20260826"
    import_datetime = datetime.now(timezone.utc).isoformat()

    files = []
    for f in sorted(source_dir.iterdir()):
        if not f.is_file():
            continue
        stat = f.stat()
        mtime = datetime.fromtimestamp(stat.st_mtime, tz=timezone.utc).isoformat()
        sha = sha256_file(f)
        # relative path from migration_sources/
        rel = f.relative_to(source_dir.parent.parent)
        files.append({
            "relative_path": str(rel).replace("\\", "/"),
            "filename": f.name,
            "extension": f.suffix,
            "size_bytes": stat.st_size,
            "mtime_iso": mtime,
            "sha256": sha,
            "source_bucket": "opencode_legacy",
            "import_datetime": import_datetime,
            "import_batch": batch_id,
            "import_method": "manual_copy",
            "source_verification": "unavailable",
            "source_verification_note": (
                "Original docs/03_reports/ contained only .gitkeep at time of "
                "verification. Files were already placed in migration_sources "
                "prior to this pilot. SHA-256 comparison with original was not possible."
            ),
        })

    manifest = {
        "batch_id": batch_id,
        "source_root": str(source_dir.resolve()).replace("\\", "/"),
        "destination_root": str(source_dir.resolve()).replace("\\", "/"),
        "import_datetime": import_datetime,
        "import_method": "manual_copy",
        "source_verification": "unavailable",
        "dry_run": False,
        "total_files": len(files),
        "copied_count": 0,
        "skipped_count": 0,
        "files": files,
    }

    manifest_path = output_dir / f"import_manifest_{batch_id}.json"
    with manifest_path.open("w", encoding="utf-8") as fh:
        json.dump(manifest, fh, ensure_ascii=False, indent=2)

    print(f"Wrote manifest: {manifest_path}")
    print(f"Total files: {len(files)}")
    for entry in files:
        print(f"  {entry['filename']} | {entry['size_bytes']} B | {entry['sha256'][:16]}...")

    return 0


if __name__ == "__main__":
    sys.exit(main())
