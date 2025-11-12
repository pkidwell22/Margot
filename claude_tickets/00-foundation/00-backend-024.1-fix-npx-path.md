# Backend-024.1: Fix npx PATH for GitHub MCP Client

**Status**: Ready for Implementation  
**Priority**: High (Blocker for GitHub integration)
**Estimated Time**: 5 minutes  
**Dependencies**: Backend-024 (GitHub MCP client created)

## Problem

GitHub MCP client fails to start because Python subprocess can't find `npx`:
```
FileNotFoundError: [Errno 2] No such file or directory: 'npx'
```

**Root cause**: 
- Node.js IS installed at `/opt/homebrew/bin/npx` (Apple Silicon Homebrew location)
- Python subprocess doesn't inherit terminal's PATH
- Subprocess can't find `npx` command

## Solution

Use the **full path to npx** instead of relying on PATH.

## Implementation

**File**: `/app/mcp/github_client.py`

**Find** (around line 38):
```python
# Start GitHub MCP server process
self.process = await asyncio.create_subprocess_exec(
    'npx',
    '-y',
    '@modelcontextprotocol/server-github',
    stdin=asyncio.subprocess.PIPE,
    stdout=asyncio.subprocess.PIPE,
    stderr=asyncio.subprocess.PIPE,
    env={
        **os.environ,
        'GITHUB_PERSONAL_ACCESS_TOKEN': github_token
    }
)
```

**Replace with**:
```python
# Find npx - check common Homebrew locations
npx_path = None
if os.path.exists('/opt/homebrew/bin/npx'):
    npx_path = '/opt/homebrew/bin/npx'  # Apple Silicon
elif os.path.exists('/usr/local/bin/npx'):
    npx_path = '/usr/local/bin/npx'  # Intel Mac
else:
    # Fall back to PATH (might work in some environments)
    npx_path = 'npx'

logger.info(f"Using npx at: {npx_path}")

# Start GitHub MCP server process
self.process = await asyncio.create_subprocess_exec(
    npx_path,
    '-y',
    '@modelcontextprotocol/server-github',
    stdin=asyncio.subprocess.PIPE,
    stdout=asyncio.subprocess.PIPE,
    stderr=asyncio.subprocess.PIPE,
    env={
        **os.environ,
        'GITHUB_PERSONAL_ACCESS_TOKEN': github_token
    }
)
```

## Testing

After the fix:
```bash
cd /Users/patrickkidwell/Desktop/Margot/margot-backend
export GITHUB_TOKEN=your_github_token_here
python3 test_github_simple.py
```

**Expected output**:
```
🔍 Testing GitHub MCP connection...
Using npx at: /opt/homebrew/bin/npx
✅ GitHub MCP initialized successfully!
✅ Found 12 tools
Available tools:
  - create_or_update_file
  - search_repositories
  - create_repository
  - get_file_contents
  - push_files
  - search_code
  - search_issues
  - search_users
  - list_commits
  - create_issue
  - create_pull_request
  - fork_repository
🎉 Test passed! GitHub MCP is working!
```

## Success Criteria

- ✅ npx found at `/opt/homebrew/bin/npx` (or `/usr/local/bin/npx` on Intel)
- ✅ GitHub MCP server starts successfully
- ✅ Test script passes
- ✅ Backend logs show "Loaded N GitHub tools"

## Why This Works

**The issue**: Python's `subprocess` doesn't inherit your terminal's PATH by default.

**The fix**: Use absolute path to `npx` instead of relying on PATH lookup.

**Benefits**:
- Works on Apple Silicon (M1/M2/M3) - `/opt/homebrew/bin/npx`
- Works on Intel Macs - `/usr/local/bin/npx`
- Falls back to PATH as last resort
- No need to modify system PATH or shell configuration

## Notes

- This is a common issue with Homebrew-installed tools on macOS
- The subprocess environment is minimal by default for security
- Using full paths is the standard solution
- Similar issue affects other Node.js tools (node, npm, etc.)
