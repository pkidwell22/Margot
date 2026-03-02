#!/usr/bin/env python3
import re
from pathlib import Path

# Files to clean (workspace-relative)
files = ["agents.md", "claude.md"]

# Emoji regex covering common emoji blocks + variation selector
emoji_re = re.compile(
    "[\U0001F300-\U0001F5FF"  # symbols & pictographs
    "\U0001F600-\U0001F64F"  # emoticons
    "\U0001F680-\U0001F6FF"  # transport & map
    "\U0001F700-\U0001F77F"  # alchemical
    "\U0001F780-\U0001F7FF"  # Geometric Shapes Extended
    "\U0001F800-\U0001F8FF"  # Supplemental Arrows-C
    "\U0001F900-\U0001F9FF"  # Supplemental Symbols and Pictographs
    "\U0001FA00-\U0001FA6F"  # Chess, Symbols
    "\U0001FA70-\U0001FAFF"  # Symbols and Pictographs Extended-A
    "\u2600-\u26FF"  # Misc symbols
    "\u2700-\u27BF"  # Dingbats
    "]+",
    flags=re.UNICODE,
)

# Variation selector
vs_re = re.compile("\uFE0F")

root = Path(__file__).resolve().parent

changed_files = []
for fname in files:
    path = root / fname
    if not path.exists():
        print(f"Skipping missing file: {path}")
        continue
    text = path.read_text(encoding='utf-8')
    new = emoji_re.sub('', text)
    new = vs_re.sub('', new)
    if new != text:
        backup = path.with_suffix(path.suffix + '.bak')
        backup.write_text(text, encoding='utf-8')
        path.write_text(new, encoding='utf-8')
        changed_files.append(str(path))
        print(f"Cleaned emojis from: {path} (backup: {backup.name})")
    else:
        print(f"No emojis found in: {path}")

if not changed_files:
    print("No files changed.")
else:
    print("Done. Files changed:")
    for p in changed_files:
        print(" -", p)
