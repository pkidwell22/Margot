# Session Notes - 2026-01-13

## Problem We Were Trying to Solve

The Ralph Loop browser agent was getting stuck on LinkedIn Easy Apply:
1. Clicking "Reactivate Premium: 50% Off" instead of form controls
2. Loop detection triggering repeatedly (10+ times)
3. Failing to complete job applications

## What Did NOT Work

### 1. Switching model from gpt-4o-mini to grok-4.1-fast
- **Change**: Changed `model: str = "openai/gpt-4o-mini"` to `"x-ai/grok-4.1-fast"`
- **Result**: Broke everything. Even simple tweet tasks failed with loop detection and timeouts.
- **Lesson**: Don't assume a "smarter" model will perform better on a task tuned for a different model.

### 2. Premium upsell filtering patterns
- **Change**: Added regex patterns to filter out Premium content from snapshots
- **Patterns tried**:
  ```python
  r'How your profile and resume fit this job.*?Show match details'
  r'Reactivate Premium:\s*\d+%\s*Off'
  r'Get AI-powered advice.*?exclusive features.*?Premium'
  ```
- **Result**: Patterns didn't match because snapshot has YAML-like formatting with refs, quotes, indentation
- **Lesson**: Test regex patterns against actual snapshot content before deploying

### 3. Modal filtering regex changes
- **Change**: Added debug logging and made regex more flexible
- **Result**: Added complexity without solving the core issue
- **Lesson**: Don't add debugging code and fixes in the same change

### 4. Resume step prompt instructions
- **Change**: Added explicit instructions telling agent not to click already-selected resume
- **Result**: Never tested - reverted with everything else
- **Lesson**: Make one change at a time and test

## What DID Work

### 1. Reverting to last commit
- **Command**: `git checkout -- margot-backend/app/services/browser_control/ralph_loop.py`
- **Result**: Restored working state with gpt-4o-mini
- **Lesson**: Know when to cut losses and revert

### 2. Fixing npm/Tauri native binding error
- **Error**: "Cannot find native binding" in @tauri-apps/cli
- **Fix**: `rm -rf node_modules package-lock.json && npm install`
- **Lesson**: This is a known npm bug with optional dependencies

### 3. Fixing FastAPI module error
- **Error**: `ModuleNotFoundError: No module named 'fastapi.logger'`
- **Fix**: `pip install fastapi==0.109.0 starlette==0.35.1 --force-reinstall --no-cache-dir`
- **Lesson**: Keep track of known-good dependency versions

## Current State

- Ralph Loop is back to using `gpt-4o-mini`
- All my changes from this session have been reverted
- The original LinkedIn Easy Apply issues (Premium clicking, loop detection) still exist
- Need a different approach to fix those issues

## Next Steps to Consider

1. **Test one change at a time** - Don't batch multiple fixes
2. **Examine actual snapshot content** - The debug file at `terminal_logs/modal_snapshot.txt` shows what the LLM sees
3. **Consider simpler solutions**:
   - Maybe the issue is the success criteria, not the model or filtering
   - Maybe the orchestrator's loop definitions need adjustment
   - Maybe we need to look at what specific action is being repeated
