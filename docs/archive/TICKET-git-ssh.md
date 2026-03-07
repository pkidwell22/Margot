# Fix Git Remote to Use SSH

## Problem
Git commands hang because the repo uses HTTPS and can't authenticate in non-interactive shells.

## Solution
Run this single command:

```bash
cd /Users/user/Desktop/Margot/margot && git remote set-url origin git@github.com:pkidwell22/margot.git
```

## Verify
```bash
git remote -v
# Should show: git@github.com:pkidwell22/margot.git (not https://)
```

## Done
Delete this ticket file after completing.
