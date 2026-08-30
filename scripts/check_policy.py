#!/usr/bin/env python3
"""Check KNOWLEDGE_POLICY.md for access isolation rule."""
from pathlib import Path

base = Path(__file__).resolve().parent.parent
policy_path = base / "control" / "KNOWLEDGE_POLICY.md"
with policy_path.open("r", encoding="utf-8") as f:
    text = f.read()

for i, line in enumerate(text.split('\n'), 1):
    if 'ACL' in line or '認可' in line or 'AgentGate' in line or '強制' in line:
        print(f'L{i}: {line}')
