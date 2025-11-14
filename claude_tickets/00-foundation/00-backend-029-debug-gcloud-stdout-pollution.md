# Backend-029: Debug and Fix Google Cloud MCP stdout Pollution

**Status:** READY FOR DEBUGGING  
**Priority:** CRITICAL  
**Estimated Time:** 30-45 minutes  
**Type:** Bug Fix

## Problem

The Google Cloud MCP server is printing error messages to stdout, breaking the JSON-RPC protocol:

```
[MCP Server stdout]: An error occurred: module 'importlib.metadata' has no attribute 'packages_distributions'
ERROR - Invalid JSON from MCP server: Expecting value: line 1 column 1 (char 0)
```

## Timeline Analysis

Looking at the logs:

```
22:34:19,176 - Server ready with 6 tools  ✅
22:34:19,578 - [MCP Server stdout]: An error occurred...  ❌ (402ms later)
```

**The error happens AFTER initialization** when the client sends the first JSON-RPC request. This means:
- ❌ NOT during `load_credentials()` (already handled with stdout redirect)
- ❌ NOT during library imports (would happen earlier)
- ✅ Likely during `build('analyticsdata', 'v1beta')` call
- ✅ Error is caught by Google API library and printed to stdout

## Root Cause

The error `module 'importlib.metadata' has no attribute 'packages_distributions'` is a **Python 3.9 incompatibility**:
- `packages_distributions` was added in Python 3.10
- Google API libraries expect Python 3.10+
- The library catches this error and prints to stdout instead of raising

## Investigation Steps

### 1. Find the Source of the Error Message

Search for "An error occurred:" in the codebase:

```bash
# In venv, search for this message
grep -r "An error occurred:" venv/lib/python3.9/site-packages/google* 2>/dev/null
```

### 2. Identify Where stdout is Being Used

The Google API library is likely doing:

```python
try:
    from importlib.metadata import packages_distributions
except Exception as e:
    print(f"An error occurred: {e}")  # ❌ Prints to stdout!
```

### 3. Test Hypothesis

Run the server manually and send an initialize request:

```bash
cd /Users/patrickkidwell/Desktop/Margot/margot-backend

# Run server
python3 app/mcp/google_cloud_mcp_server.py &
PID=$!

# Send initialize
echo '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2024-11-05"}}' 

# Kill server
kill $PID
```

Expected: Error message appears on stdout after initialize request.

## Solution Options

### Option A: Monkey-Patch importlib.metadata (Recommended)

Add this to the top of `google_cloud_mcp_server.py` **before any Google imports**:

```python
# Fix Python 3.9 compatibility issue with importlib.metadata
import importlib.metadata
if not hasattr(importlib.metadata, 'packages_distributions'):
    # Provide a stub for Python 3.9
    def packages_distributions():
        return {}
    importlib.metadata.packages_distributions = packages_distributions
```

### Option B: Catch and Redirect All stdout During build()

Wrap every `build()` call:

```python
def safe_build(service_name, version, credentials):
    """Build Google API service with stdout suppression"""
    import io
    import contextlib
    
    # Redirect stdout to suppress error messages
    with contextlib.redirect_stdout(io.StringIO()):
        return build(service_name, version, credentials=credentials)
```

Then replace all `build()` calls:
```python
# Before:
analytics = build('analyticsdata', 'v1beta', credentials=credentials)

# After:
analytics = safe_build('analyticsdata', 'v1beta', credentials)
```

### Option C: Redirect stdout During All API Operations

Wrap the entire `main()` loop to redirect stdout during request processing:

```python
def main():
    # ... initialization ...
    
    for line in sys.stdin:
        try:
            request = json.loads(line)
            
            # Redirect stdout during request processing
            import io, contextlib
            with contextlib.redirect_stdout(io.StringIO()):
                response = process_request(request)
            
            if response:
                # Restore stdout for JSON response
                print(json.dumps(response), flush=True)
                
        except Exception as e:
            logger.error(f"Request processing error: {e}")
```

## Recommended Implementation: Option A

**Why:** 
- Fixes the root cause (missing Python 3.9 attribute)
- No performance overhead
- Simplest and most reliable

**Implementation:**

```python
#!/usr/bin/env python3
"""
Custom Google Cloud MCP Server (Python 3.9 compatible)
"""

import sys
import json
import logging
import warnings

# Suppress Python warnings
warnings.filterwarnings("ignore")

# CRITICAL: Fix Python 3.9 compatibility BEFORE importing Google libraries
import importlib.metadata
if not hasattr(importlib.metadata, 'packages_distributions'):
    # Stub for Python 3.9 - this attribute was added in Python 3.10
    def packages_distributions():
        return {}
    importlib.metadata.packages_distributions = packages_distributions

# Now safe to import Google libraries
from googleapiclient.discovery import build
from google.oauth2.credentials import Credentials
from google.auth.transport.requests import Request
import keyring

# ... rest of the code ...
```

## Testing Steps

### 1. Test Standalone Server

```bash
cd /Users/patrickkidwell/Desktop/Margot/margot-backend

# Run server in background
python3 app/mcp/google_cloud_mcp_server.py &
PID=$!

# Send initialize request
echo '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2024-11-05"}}' | tee /dev/tty

# Wait for response
sleep 1

# Send tools/list request
echo '{"jsonrpc":"2.0","id":2,"method":"tools/list","params":{}}' | tee /dev/tty

# Clean up
kill $PID
```

**Expected output:** Clean JSON responses, no error messages on stdout.

### 2. Test Integration

Restart backend and check logs:

```bash
python3 -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

**Expected logs:**
```
[MCP] Google Cloud initialized (6 tools) ✅
  - run_ga4_report
  - list_ga4_properties
  - get_ga4_top_pages
  - query_gsc_analytics
  - list_gsc_sites
  - get_gsc_top_queries
```

**NOT:**
```
ERROR - Invalid JSON from MCP server ❌
```

### 3. Test with Margot

Ask Margot:
```
"Show me revenue for GA4 property 341922028 from October 25 to November 12, 2025"
```

**Expected:** $89,787.16 (real data, not hallucinated)

## Success Criteria

- [ ] No "An error occurred" messages on stdout
- [ ] Clean JSON-RPC responses
- [ ] Google Cloud MCP initializes successfully
- [ ] 6 tools loaded
- [ ] Margot returns real GA4 data (not hallucinations)

## Files to Modify

1. `/app/mcp/google_cloud_mcp_server.py`
   - Add `importlib.metadata` monkey-patch at the top
   - Test that initialization completes cleanly

## Debugging Notes

If Option A doesn't work:
1. Check if the error message is coming from a different source
2. Try Option C (redirect stdout during all request processing)
3. Consider upgrading to Python 3.10+ (requires venv recreation)

## Related Issues

- Python 3.9 is past EOL (end of life)
- Google API libraries expect Python 3.10+
- This is a temporary workaround until Python upgrade

## Estimated Time

- Implementation: 15 minutes (Option A)
- Testing: 15 minutes
- Verification: 15 minutes
- **Total: 45 minutes**
