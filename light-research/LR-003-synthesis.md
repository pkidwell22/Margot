# LR-003: Fix Citation Bug in synthesis.py

## Problem
Naive string replacement corrupts citations. When replacing `[1]` before `[10]`, the string `[10]` becomes `[global_idx0]`.

## Location
`synthesis.py` line ~239 in `_format_findings()`

## Current Code
```python
# Map local source numbers to global
source_map = {
    i + 1: url_to_index.get(s.url, i + 1)
    for i, s in enumerate(finding.sources)
}

# Update citations in text
for local, global_idx in source_map.items():
    summary = summary.replace(f"[{local}]", f"[{global_idx}]")
    analysis = analysis.replace(f"[{local}]", f"[{global_idx}]")
    facts = [f.replace(f"[{local}]", f"[{global_idx}]") for f in facts]
```

## Required Code
```python
# Map local source numbers to global
source_map = {
    i + 1: url_to_index.get(s.url, i + 1)
    for i, s in enumerate(finding.sources)
}

# Update citations in text - REVERSE ORDER to avoid [10] corruption when replacing [1]
for local, global_idx in sorted(source_map.items(), key=lambda x: x[0], reverse=True):
    summary = summary.replace(f"[{local}]", f"[{global_idx}]")
    analysis = analysis.replace(f"[{local}]", f"[{global_idx}]")
    facts = [f.replace(f"[{local}]", f"[{global_idx}]") for f in facts]
```

## Test
```python
text = "See [1] and [10] for details"
source_map = {1: 5, 10: 15}

# Wrong (current): replaces [1] first, corrupts [10]
# "[1]" -> "[5]" then "[10]" is now "[50]" WRONG

# Correct (fixed): replaces [10] first, then [1]
# "[10]" -> "[15]" then "[1]" -> "[5]" CORRECT

for local, global_idx in sorted(source_map.items(), reverse=True):
    text = text.replace(f"[{local}]", f"[{global_idx}]")
    
assert text == "See [5] and [15] for details"
```
