#!/usr/bin/env python3
"""Fix YAML formatting in Pilot Candidates after review update."""

import re
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
CANDIDATES_DIR = BASE / "knowledge" / "candidates"

files = [
    "pilot-architecture-20260701153000.md",
    "pilot-procedure-20260701170000.md",
    "pilot-explanation-20260703180500.md"
]

# Patterns to fix: key:'value' -> key:\n  basis...
# We want to restore the structure where key has no value on the same line
# in classification_basis.

# The broken lines look like:
#   owner_role:'infrastructure-engineer'
#     basis: 'inferred'
# We want to remove the 'value' part.

# Keys that were affected
keys = ["owner_role", "visibility", "data_classification"]

for filename in files:
    filepath = CANDIDATES_DIR / filename
    if not filepath.exists():
        continue
    
    content = filepath.read_text(encoding="utf-8")
    
    # Fix classification_basis keys that have values incorrectly appended
    # Pattern: ^  (key):'value'\n    basis
    # We want to remove :'value'
    
    for key in keys:
        # Match lines like:   owner_role:'infrastructure-engineer'
        # Followed by indented content (basis/policy)
        # We use lookahead to ensure we are in classification_basis (followed by indented key)
        # Or simply remove any value if it violates the expected structure.
        
        # More robust: Look for key: 'value' where value is NOT preceded by proper indentation for a subkey?
        # Actually, in classification_basis, these keys should have NO value.
        # In access/ownership, they SHOULD have values.
        
        # Strategy:
        # If the line is followed by a line starting with more whitespace + a key (like basis, policy, confidence),
        # then it is a parent key in classification_basis and should NOT have a value.
        
        pattern = rf"(^  {re.escape(key)}:)'[^']*'"
        # Check if next line starts with spaces + word
        # We can do this with a function
        
        def remove_value_if_parent(m):
            # Check context? Hard with regex alone.
            # But we know the broken lines look like `  key:'value'`
            # And valid lines look like `  key: 'value'` (with space) or just exist in access block.
            
            # The broken lines lack the space after colon?
            # My previous regex `(^ *key: *)'.*?'` consumed the space.
            # So it became `  key:'value'`.
            # Valid lines usually have a space `  key: 'value'`.
            
            # If there is no space after colon and before quote, it's likely my regex artifact.
            # Let's fix `key:'value'` back to `key:` if it's followed by a subkey.
            
            full_match = m.group(0)
            # Check if next char is quote and no space
            if re.match(rf"^\s*{re.escape(key)}:'", full_match):
                # Check if next line has subkeys
                # We need multiline context, but re.sub doesn't give next line easily.
                # However, we can assume `key:'value'` (no space) is the error.
                return full_match.split(":'")[0] + ":"
            return full_match

        # Simple fix: Replace `  key:'value'` with `  key:`
        # Because valid YAML usually puts space: `  key: 'value'`
        # And my regex removed the space if it was captured in group 1?
        # My regex: `(^ *key: *)'.*?'` -> group 1 includes space.
        # Replacement: `\1'new'` -> preserves space.
        # So if it was `  key: 'old'`, it became `  key: 'new'`.
        # Why did `classification_basis` break?
        # Because `classification_basis` had `  key:\n`
        # My regex `(^ *key: *)'.*?'` did NOT match `  key:\n`.
        # So it shouldn't have touched it.
        
        # Wait, did it match `  key: 'inferred'`? No, `basis` was on next line.
        # BUT, maybe `basis` line was `  basis: 'inferred'` and my regex matched `key:` from previous line?
        # No.
        
        # Let's look at the actual broken file content again.
        #   owner_role:'infrastructure-engineer'
        #     basis: 'inferred'
        #
        # It seems `owner_role` line has a value appended.
        # Maybe my regex `(^ *owner_role: *)'.*?'` matched `owner_role:` (with no space) and then looked for `'...'`.
        # If it didn't find it, it wouldn't replace.
        
        # UNLESS, the regex `.*?` matched across newlines? No, DOTALL not set.
        
        # Hypothesis: The file ALREADY had `owner_role: 'system_administrator'` in classification_basis?
        # No, Stage 3 output doesn't do that.
        
        # Let's just fix the specific broken pattern manually.
        # Pattern: `  key:'value'\n    subkey`
        
        pattern = rf"(^  {re.escape(key)}:)'[^']*'"
        content = re.sub(pattern, r"\1", content, flags=re.MULTILINE)
        
    filepath.write_text(content, encoding="utf-8")
    print(f"Fixed: {filename}")
