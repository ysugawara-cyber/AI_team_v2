#!/usr/bin/env python3
"""Display Stage 2 results in a readable format."""
import json
from pathlib import Path

base = Path(__file__).resolve().parent.parent
output = base / "output"

# Find latest content_analysis JSON
json_files = sorted(output.glob("content_analysis_*.json"))
if not json_files:
    print("No content analysis JSON found")
    exit(1)

with json_files[-1].open("r", encoding="utf-8") as f:
    data = json.load(f)

for r in data["files"]:
    print(f"\n{'='*60}")
    print(f"File: {r['filename']}")
    print(f"  Size: {r['size_bytes']} B | Lines: {r['line_count']} | Chars: {r.get('char_count','?')}")
    print(f"  Frontmatter: {'Yes' if r['has_frontmatter'] else 'No'}")
    print(f"  Title: {r['title']}")
    print(f"  Date: {r['document_date']}")
    print(f"  Aliases: {r['aliases']}")
    print(f"  Tags: {r['tags']}")
    print(f"  Headings ({r['heading_count']} total):")
    for h in r['headings']:
        print(f"    {h}")
    print(f"  Doc Type: {r['document_type_candidate']}")
    print(f"  Products/Systems: {r['referenced_products_systems']}")
    if r['parse_warnings']:
        print(f"  Warnings: {r['parse_warnings']}")
