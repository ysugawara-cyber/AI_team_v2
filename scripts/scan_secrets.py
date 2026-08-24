#!/usr/bin/env python3
"""Migration source secret / sensitive indicator scanner.

Scans text files under a source directory using regex only.
Secrets are detected, reported and masked. Sensitive indicators are
reported without automatic redaction.
"""

import argparse
import csv
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

# ---------------------------------------------------------------------------
# Regex patterns
# ---------------------------------------------------------------------------

SECRET_PATTERNS = {
    "api_key_openai": re.compile(r"sk-[a-zA-Z0-9]{20,}"),
    "api_key_literal": re.compile(
        r"(?:APIKEY|api[_-]?key|apikey)\s*[:=]\s*['\"]?([a-zA-Z0-9_\-]{8,})['\"]?",
        re.IGNORECASE,
    ),
    "authorization_bearer": re.compile(
        r"Authorization:\s*Bearer\s+([a-zA-Z0-9_\-\.]{8,})",
        re.IGNORECASE,
    ),
    "aws_access_key": re.compile(r"AKIA[0-9A-Z]{16}"),
    "aws_secret_key": re.compile(
        r"aws[_-]?secret[_-]?access[_-]?key\s*[:=]\s*['\"]?([a-zA-Z0-9/+=]{20,})['\"]?",
        re.IGNORECASE,
    ),
    "private_key": re.compile(
        r"-----BEGIN\s+(RSA|OPENSSH|EC|DSA|PGP)\s+PRIVATE\s+KEY-----"
    ),
    "password": re.compile(
        r"password\s*[:=]\s*['\"]?([^'\"\s]{4,})['\"]?",
        re.IGNORECASE,
    ),
    "token": re.compile(
        r"(?:token|access[_-]?token)\s*[:=]\s*['\"]?([a-zA-Z0-9_\-\.]{8,})['\"]?",
        re.IGNORECASE,
    ),
    "secret": re.compile(
        r"(?:secret|client_secret)\s*[:=]\s*['\"]?([a-zA-Z0-9_\-\.]{8,})['\"]?",
        re.IGNORECASE,
    ),
}

SENSITIVE_PATTERNS = {
    "email": re.compile(r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}"),
    "ip_address": re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b"),
    "hostname": re.compile(
        r"\b(?:[a-zA-Z0-9](?:[a-zA-Z0-9\-]{0,61}[a-zA-Z0-9])?\.)+(?:[a-zA-Z]{2,}|local|lan|internal|corp|home)\b"
    ),
    "internal_url": re.compile(
        r"https?://(?:[\w\-\.]+)(?::\d+)?(?:/[\w\-\./%~?&+=]*)?",
        re.IGNORECASE,
    ),
}

# Extensions that are unlikely to contain relevant text.
SKIP_EXTENSIONS = {
    ".jpg",
    ".jpeg",
    ".png",
    ".gif",
    ".bmp",
    ".ico",
    ".svg",
    ".mp3",
    ".mp4",
    ".avi",
    ".mov",
    ".zip",
    ".tar",
    ".gz",
    ".bz2",
    ".7z",
    ".rar",
    ".exe",
    ".dll",
    ".bin",
    ".dat",
    ".db",
    ".sqlite",
    ".sqlite3",
    ".pdf",
    ".doc",
    ".docx",
    ".xls",
    ".xlsx",
    ".ppt",
    ".pptx",
}

REDACTED = "[REDACTED]"


def is_text_file(path: Path, sample_bytes: int = 8192) -> bool:
    """Return True if the file appears to be a text file."""
    try:
        with path.open("rb") as fh:
            chunk = fh.read(sample_bytes)
        if not chunk:
            return True
        chunk.decode("utf-8", errors="strict")
        return True
    except (UnicodeDecodeError, OSError, PermissionError):
        return False


def is_private_ip(value: str) -> bool:
    """Return True if the IPv4 address is in a private range."""
    parts = value.split(".")
    if len(parts) != 4:
        return False
    try:
        octets = [int(p) for p in parts]
    except ValueError:
        return False
    if not all(0 <= o <= 255 for o in octets):
        return False
    first, second = octets[0], octets[1]
    if first == 10:
        return True
    if first == 172 and 16 <= second <= 31:
        return True
    if first == 192 and second == 168:
        return True
    if first == 127:
        return True
    return False


def mask_line_preview(line: str, spans: list[tuple[int, int]]) -> str:
    """Replace the given character spans in a line with REDACTED."""
    if not spans:
        return line
    spans = sorted(set(spans))
    # Merge overlapping spans.
    merged: list[tuple[int, int]] = []
    for start, end in spans:
        if merged and start <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
        else:
            merged.append((start, end))
    out = []
    cursor = 0
    for start, end in merged:
        out.append(line[cursor:start])
        out.append(REDACTED)
        cursor = end
    out.append(line[cursor:])
    return "".join(out)


def scan_file(
    file_path: Path, base_dir: Path
) -> tuple[list[dict], list[dict]]:
    """Scan a single text file and return secret/sensitive findings."""
    secrets: list[dict] = []
    sensitive: list[dict] = []
    rel_path = str(file_path.relative_to(base_dir))

    try:
        with file_path.open("r", encoding="utf-8", errors="replace") as fh:
            lines = fh.readlines()
    except (OSError, PermissionError) as exc:
        return [], []

    for line_no, line in enumerate(lines, start=1):
        raw_line = line.rstrip("\n").rstrip("\r")
        if not raw_line:
            continue

        secret_spans: list[tuple[int, int]] = []
        for pattern_name, pattern in SECRET_PATTERNS.items():
            for match in pattern.finditer(raw_line):
                secret_spans.append((match.start(), match.end()))
                secrets.append(
                    {
                        "file_path": rel_path,
                        "line_number": line_no,
                        "category": "secret",
                        "type": pattern_name,
                        "matched_value": REDACTED,
                        "line_preview": raw_line,  # will be masked later
                    }
                )

        sensitive_spans: list[tuple[int, int]] = []
        for pattern_name, pattern in SENSITIVE_PATTERNS.items():
            for match in pattern.finditer(raw_line):
                value = match.group(0)
                # Skip hostname matches that are part of an email address.
                if pattern_name == "hostname":
                    email_hit = any(
                        em.start() <= match.start() < em.end()
                        for em in SENSITIVE_PATTERNS["email"].finditer(raw_line)
                    )
                    if email_hit:
                        continue
                # Validate IP address octets.
                if pattern_name == "ip_address":
                    if not all(0 <= int(o) <= 255 for o in value.split(".") if o.isdigit()):
                        continue
                sensitive_spans.append((match.start(), match.end()))
                finding = {
                    "file_path": rel_path,
                    "line_number": line_no,
                    "category": "sensitive",
                    "type": pattern_name,
                    "matched_value": value,
                    "line_preview": raw_line,
                }
                if pattern_name == "ip_address":
                    finding["is_private_ip"] = is_private_ip(value)
                sensitive.append(finding)

        if secret_spans:
            masked_preview = mask_line_preview(raw_line, secret_spans)
            for finding in secrets[-len(secret_spans) :]:
                finding["line_preview"] = masked_preview

    return secrets, sensitive


def scan_directory(base_dir: Path) -> tuple[list[dict], list[dict], dict]:
    """Scan all candidate files under base_dir."""
    secrets: list[dict] = []
    sensitive: list[dict] = []
    files_scanned = 0
    files_skipped = 0

    for path in base_dir.rglob("*"):
        if not path.is_file():
            continue
        if path.suffix.lower() in SKIP_EXTENSIONS:
            files_skipped += 1
            continue
        if not is_text_file(path):
            files_skipped += 1
            continue
        files_scanned += 1
        s, sen = scan_file(path, base_dir)
        secrets.extend(s)
        sensitive.extend(sen)

    summary = {
        "scanned_at": datetime.now(timezone.utc).isoformat(),
        "base_dir": str(base_dir),
        "files_scanned": files_scanned,
        "files_skipped": files_skipped,
        "secret_findings": len(secrets),
        "sensitive_findings": len(sensitive),
    }
    return secrets, sensitive, summary


def write_csv(path: Path, rows: list[dict], fieldnames: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def write_json(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=2)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Scan migration source files for secrets and sensitive indicators."
    )
    parser.add_argument(
        "--source-dir",
        type=Path,
        default=Path("migration_sources"),
        help="Directory to scan (default: migration_sources).",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Scan only; do not write output files.",
    )
    args = parser.parse_args()

    base_dir = args.source_dir.resolve()
    if not base_dir.exists():
        print(f"ERROR: source directory does not exist: {base_dir}", file=sys.stderr)
        return 1

    secrets, sensitive, summary = scan_directory(base_dir)
    findings = secrets + sensitive

    fieldnames = [
        "file_path",
        "line_number",
        "category",
        "type",
        "matched_value",
        "line_preview",
        "is_private_ip",
    ]

    if not args.dry_run:
        out_dir = Path("output")
        write_csv(out_dir / "secrets_scan_raw.csv", findings, fieldnames)
        write_json(
            out_dir / "secrets_scan_raw.json",
            {
                "summary": summary,
                "findings": findings,
            },
        )
        print(f"Wrote {out_dir / 'secrets_scan_raw.csv'}")
        print(f"Wrote {out_dir / 'secrets_scan_raw.json'}")

    print("\n=== Secrets Scan Summary ===")
    print(f"Base directory     : {summary['base_dir']}")
    print(f"Files scanned      : {summary['files_scanned']}")
    print(f"Files skipped      : {summary['files_skipped']}")
    print(f"Secret findings    : {summary['secret_findings']}")
    print(f"Sensitive findings : {summary['sensitive_findings']}")

    if summary["secret_findings"]:
        print("\nWARNING: secrets detected. Review before migration.")

    return 0


if __name__ == "__main__":
    sys.exit(main())
