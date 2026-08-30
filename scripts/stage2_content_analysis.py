#!/usr/bin/env python3
"""Stage 2: Content Analysis for 03_reports/ 14 files.

Extracts: title, document_date, frontmatter presence, aliases, tags,
headings, document type candidate, referenced products/systems, parse warnings.
Does NOT invent/complete missing metadata.
"""
import csv
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path


FRONTMATTER_RE = re.compile(r"^---\s*\n(.*?)\n---\s*\n", re.DOTALL)
HEADING_RE = re.compile(r"^(#{1,6})\s+(.+)$", re.MULTILINE)
YAML_KV_RE = re.compile(r"^(\w[\w_]*)\s*:\s*(.*?)\s*$", re.MULTILINE)

# Products/systems keywords (non-exhaustive)
PRODUCT_KEYWORDS = [
    "nginx", "hugo", "gitea", "ansible", "fortigate", "unifi",
    "nutanix", "proxmox", "vmware", "linux", "windows", "dns",
    "tls", "ssl", "letsencrypt", "cloudflare", "aws", "azure",
    "google", "intune", "google workspace", "active directory",
    "entra id", "wordpress", "openresty", "npm", "npm proxy manager",
    "akibi", "情報センター", "ポータル", "有線系", "無線系",
]

# Document type candidates based on keywords
TYPE_KEYWORDS = {
    "architecture": ["構成", "アーキテクチャ", "構成図", "設計", "topology"],
    "procedure": ["手順", "手順書", "deploy", "設定ガイド", "setup"],
    "report": ["報告", "レポート", "批評", "レビュー", "調査"],
    "decision": ["決定", "判断", "ADR", "adopt"],
    "reference": ["リファレンス", "参考", "reference"],
    "investigation": ["調査", "検証", "troubleshooting"],
}


def parse_frontmatter(text: str) -> dict:
    m = FRONTMATTER_RE.match(text)
    if not m:
        return {}
    raw = m.group(1)
    result = {}
    for kv in YAML_KV_RE.finditer(raw):
        key = kv.group(1).strip()
        val = kv.group(2).strip().strip('"').strip("'")
        if key in ("aliases", "tags", "references"):
            items = [x.strip().strip("-").strip() for x in val.split("\n") if x.strip().strip("-").strip()]
            result[key] = items
        else:
            result[key] = val
    return result


def extract_headings(text: str) -> list[dict]:
    headings = []
    for m in HEADING_RE.finditer(text):
        level = len(m.group(1))
        title = m.group(2).strip()
        headings.append({"level": level, "title": title})
    return headings


def extract_date_from_filename(filename: str) -> str | None:
    m = re.match(r"^(\d{4}\d{2}\d{2}\d{6})", filename)
    if not m:
        return None
    ts = m.group(1)
    try:
        dt = datetime.strptime(ts, "%Y%m%d%H%M%S")
        return dt.strftime("%Y-%m-%d %H:%M")
    except ValueError:
        return None


def find_products(text_lower: str) -> list[str]:
    found = set()
    for kw in PRODUCT_KEYWORDS:
        if kw in text_lower:
            found.add(kw)
    return sorted(found)


def classify_document_type(text: str, headings: list[dict], fm: dict) -> str:
    text_lower = text[:5000].lower()
    scores = {}
    for dtype, keywords in TYPE_KEYWORDS.items():
        score = sum(1 for kw in keywords if kw in text_lower)
        if score > 0:
            scores[dtype] = score
    if not scores:
        return "other"
    return max(scores, key=scores.get)


def analyze_file(path: Path) -> dict:
    warnings = []
    with path.open("r", encoding="utf-8", errors="replace") as f:
        text = f.read()

    # Frontmatter
    fm = parse_frontmatter(text)
    has_frontmatter = bool(fm)

    # Title
    title = fm.get("title", None)
    if not title:
        # Try first heading
        headings = extract_headings(text)
        if headings:
            title = headings[0]["title"]
        else:
            title = None
            warnings.append("no_title: could not determine title")

    # Date
    doc_date = fm.get("date", None)
    if not doc_date:
        doc_date = extract_date_from_filename(path.name)
        if not doc_date:
            warnings.append("no_date: could not determine document date")

    # Aliases
    aliases = fm.get("aliases", [])

    # Tags
    tags = fm.get("tags", [])

    # Headings (summary)
    headings = extract_headings(text)
    heading_titles = [h["title"] for h in headings]

    # Document type
    doc_type = classify_document_type(text, headings, fm)

    # Products/systems
    products = find_products(text.lower())

    # Line count
    line_count = text.count("\n") + 1
    char_count = len(text)

    # File size
    size = path.stat().st_size

    return {
        "filename": path.name,
        "size_bytes": size,
        "line_count": line_count,
        "char_count": char_count,
        "has_frontmatter": has_frontmatter,
        "title": title,
        "document_date": doc_date,
        "aliases": aliases,
        "tags": tags,
        "heading_count": len(headings),
        "headings": heading_titles[:10],  # first 10 only
        "document_type_candidate": doc_type,
        "referenced_products_systems": products,
        "parse_warnings": warnings,
    }


def main() -> int:
    base = Path(__file__).resolve().parent.parent
    reports = base / "migration_sources" / "opencode_legacy" / "03_reports"
    output = base / "output"
    output.mkdir(parents=True, exist_ok=True)

    results = []
    errors = []
    for f in sorted(reports.iterdir()):
        if not f.is_file():
            continue
        try:
            r = analyze_file(f)
            results.append(r)
        except Exception as e:
            errors.append({"filename": f.name, "error": str(e)})

    # Write JSON
    ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    json_path = output / f"content_analysis_{ts}.json"
    with json_path.open("w", encoding="utf-8") as fh:
        json.dump({"files": results, "errors": errors}, fh, ensure_ascii=False, indent=2)

    # Write CSV (simplified columns)
    csv_path = output / f"content_analysis_{ts}.csv"
    fieldnames = [
        "filename", "size_bytes", "line_count", "has_frontmatter",
        "title", "document_date", "heading_count", "document_type_candidate",
        "parse_warnings", "aliases", "tags", "referenced_products_systems",
    ]
    with csv_path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        for r in results:
            row = dict(r)
            for k in ("aliases", "tags", "referenced_products_systems", "headings", "parse_warnings"):
                if isinstance(row.get(k), list):
                    row[k] = "; ".join(str(x) for x in row[k])
            writer.writerow(row)

    # Summary
    fm_count = sum(1 for r in results if r["has_frontmatter"])
    no_fm_count = len(results) - fm_count
    type_dist = {}
    for r in results:
        t = r["document_type_candidate"]
        type_dist[t] = type_dist.get(t, 0) + 1
    all_products = set()
    for r in results:
        all_products.update(r["referenced_products_systems"])
    total_warnings = sum(len(r["parse_warnings"]) for r in results)

    print("=== Stage 2 Content Analysis Summary ===")
    print(f"Files analyzed: {len(results)}")
    print(f"Errors: {len(errors)}")
    print(f"Frontmatter present: {fm_count}")
    print(f"Frontmatter absent: {no_fm_count}")
    print(f"Document type distribution: {type_dist}")
    print(f"All referenced products/systems: {sorted(all_products)}")
    print(f"Total parse warnings: {total_warnings}")
    for e in errors:
        print(f"  ERROR: {e['filename']}: {e['error']}")
    print(f"\nJSON: {json_path}")
    print(f"CSV:  {csv_path}")

    return 0


if __name__ == "__main__":
    sys.exit(main())
