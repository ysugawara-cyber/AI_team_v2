#!/usr/bin/env python3
"""Debug: Exact reproduction of inventory_classification.py request."""
import json, os, urllib.request, sys
from pathlib import Path

script_dir = Path(__file__).parent
sys.path.insert(0, str(script_dir))

# Import the prompt builder to ensure we use the EXACT same prompt
try:
    from inventory_classification import build_classification_prompt
    print("Imported build_classification_prompt successfully.")
except Exception as e:
    print(f"Import failed: {e}")
    sys.exit(1)

base = script_dir.parent
pilot_path = base / "output" / "pilot_stage3_input_20260826.json"

if not pilot_path.exists():
    print(f"ERROR: Pilot input not found at {pilot_path}")
    sys.exit(1)

with open(pilot_path, encoding="utf-8") as f:
    data = json.load(f)

if not data.get("files"):
    print("ERROR: No files in pilot input")
    sys.exit(1)

entry = data["files"][0]
print(f"Target: {entry['filename']}")

# Build the prompt exactly as the script does
prompt = build_classification_prompt(entry)
print(f"Prompt length: {len(prompt)} chars")

# Reproduce exact payload
model = os.environ.get("LLM_MODEL", "gpt-4o-mini")

# TEST: ensure_ascii=False (Raw UTF-8) vs ensure_ascii=True (Escaped)
# The original script uses ensure_ascii=True (default).
# Let's test with ensure_ascii=False first.
payload = {
    "model": model,
    "messages": [{"role": "user", "content": prompt}],
    "temperature": 0.1,
    "max_tokens": 4096,
}

# Use ensure_ascii=False
payload_bytes = json.dumps(payload, ensure_ascii=False).encode("utf-8")
print(f"Payload size: {len(payload_bytes)} bytes (ensure_ascii=False)")
print(f"Model: {model}")

# API Endpoint
api_base = os.environ.get("LLM_API_BASE", "https://api.openai.com/v1")
url = f"{api_base.rstrip('/')}/chat/completions"
print(f"URL: {url}")

req = urllib.request.Request(
    url, data=payload_bytes,
    headers={
        "Content-Type": "application/json",
        "User-Agent": "AI-Team-Stage3-Classifier/0.1",
        "Authorization": f"Bearer {os.environ.get('LLM_API_KEY', '')}",
    },
    method="POST",
)

print("Sending request...")
try:
    with urllib.request.urlopen(req, timeout=60) as resp:
        body = resp.read().decode("utf-8")
        print(f"Status: {resp.status}")
        print(f"Body length: {len(body)}")
        if len(body) == 0:
            print("RESULT: Body is EMPTY")
            print("-> The API returned 200 OK with empty body.")
            print("-> Possible causes: Content filter, model error, or encoding issue.")
        else:
            try:
                parsed = json.loads(body)
                content = parsed.get("choices", [{}])[0].get("message", {}).get("content", "")
                print(f"Content preview: {content[:100]}...")
                print("RESULT: Success!")
            except json.JSONDecodeError as e:
                print(f"RESULT: JSON Parse Error: {e}")
                print(f"Raw body: {body[:500]}")
except Exception as e:
    print(f"Exception: {type(e).__name__}: {e}")
    if hasattr(e, "read"):
        print(f"Error body: {e.read().decode('utf-8')}")
