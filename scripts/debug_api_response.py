#!/usr/bin/env python3
"""Debug script to capture raw API response."""
import os
import json
import urllib.request

url = os.environ.get("LLM_API_BASE", "https://api.openai.com/v1") + "/chat/completions"
model = os.environ.get("LLM_MODEL", "gpt-4o-mini")

print(f"URL: {url}")
print(f"Model: {model}")

payload = json.dumps({
    "model": model,
    "messages": [{"role": "user", "content": "Reply with 'ok' only."}],
    "temperature": 0.1,
}).encode("utf-8")

req = urllib.request.Request(
    url,
    data=payload,
    headers={
        "Content-Type": "application/json",
        "User-Agent": "AI-Team-Stage3-Classifier/0.1",
        "Authorization": f"Bearer {os.environ.get('LLM_API_KEY', '')}",
    },
    method="POST",
)

try:
    with urllib.request.urlopen(req, timeout=30) as resp:
        body = resp.read().decode("utf-8")
        print(f"Status: {resp.status}")
        print(f"Headers: {dict(resp.headers)}")
        print(f"Body length: {len(body)}")
        print(f"Body: {body}")
except Exception as e:
    print(f"Exception: {type(e).__name__}: {e}")
    if hasattr(e, "read"):
        body = e.read().decode("utf-8", errors="replace")
        print(f"Error Body: {body}")
