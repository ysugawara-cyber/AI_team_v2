#!/usr/bin/env python3
"""Debug: Long prompt simulation."""
import os, json, urllib.request

url = os.environ.get("LLM_API_BASE", "https://api.openai.com/v1") + "/chat/completions"
model = os.environ.get("LLM_MODEL", "gpt-4o-mini")

# Simulate ~5000 char prompt (similar to 133 headings)
long_prompt = "## Document\n" + "- Item description here\n" * 500 + "\nClassify this."

payload = json.dumps({
    "model": model,
    "messages": [{"role": "user", "content": long_prompt}],
    "temperature": 0.1,
    "max_tokens": 4096,
}).encode("utf-8")

print(f"Prompt length: {len(long_prompt)} chars")

req = urllib.request.Request(
    url, data=payload,
    headers={
        "Content-Type": "application/json",
        "User-Agent": "AI-Team-Stage3-Classifier/0.1",
        "Authorization": f"Bearer {os.environ.get('LLM_API_KEY', '')}",
    },
    method="POST",
)

try:
    with urllib.request.urlopen(req, timeout=60) as resp:
        body = resp.read().decode("utf-8")
        print(f"Status: {resp.status}")
        print(f"Body length: {len(body)}")
        if len(body) == 0:
            print("Body is EMPTY (Confirmed length issue)")
        else:
            print(f"Body: {json.loads(body)['choices'][0]['message']['content'][:100]}...")
except Exception as e:
    print(f"Error: {e}")
