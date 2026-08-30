#!/usr/bin/env python3
"""Check the source code of call_llm in inventory_classification.py."""
import os, sys

# Add script dir to path
script_dir = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, script_dir)

# Read file directly to avoid import issues
script_path = os.path.join(script_dir, "inventory_classification.py")

print(f"Checking file: {script_path}")
print("-" * 40)

with open(script_path, "r", encoding="utf-8") as f:
    content = f.read()

# Check for specific strings
checks = {
    "ensure_ascii=False": "ensure_ascii=False" in content,
    "User-Agent": "User-Agent" in content,
    "[JSON PARSE ERROR]": "[JSON PARSE ERROR]" in content,
    "Empty response": "Empty response" in content,
    "flush=True": "flush=True" in content,
}

for check, present in checks.items():
    status = "FOUND" if present else "MISSING"
    print(f"{status}: {check}")

print("-" * 40)
if checks["ensure_ascii=False"] and not checks["[JSON PARSE ERROR]"]:
    print("DIAGNOSIS: The script has the payload fix but is missing the debug/error handling logic.")
    print("ACTION: Re-apply the edits to add the try/except block inside call_llm.")
elif not checks["ensure_ascii=False"]:
    print("DIAGNOSIS: The script is missing the payload fix (ensure_ascii=False).")
    print("ACTION: Re-apply the payload edit.")
elif checks["ensure_ascii=False"] and checks["[JSON PARSE ERROR]"]:
    print("DIAGNOSIS: The script seems up to date. The issue might be caching or a different copy of the file.")
    print("ACTION: Delete __pycache__ and run with PYTHONDONTWRITEBYTECODE=1.")
