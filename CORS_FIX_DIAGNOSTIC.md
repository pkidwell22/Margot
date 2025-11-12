# 400 Bad Request Diagnostic - CORS Preflight Failure

## Problem
Server returns 400 Bad Request on OPTIONS request to `/api/chat/completions`

## Root Cause
The browser is sending a CORS preflight request (OPTIONS method) before the actual POST request. The test UI is being opened from `file://` protocol, which shows as `null` origin. The server's CORS middleware is configured to only allow specific origins:

```python
allow_origins=[
    "tauri://localhost",
    "https://tauri.localhost", 
    "http://localhost:1420",
    "http://127.0.0.1:1420",
]
```

The `null` origin from `file://` is being blocked.

## Solution Options

### Option 1: Add Wildcard for Development (Recommended for Now)
**File:** `/Users/patrickkidwell/Desktop/Margot/margot-backend/app/main.py`

**Change:**
```python
# Configure CORS for Tauri
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "tauri://localhost",
        "https://tauri.localhost",
        "http://localhost:1420",
        "http://127.0.0.1:1420",
        "null",  # Allow file:// protocol for test UI
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
```

### Option 2: Serve Test UI from Local Server (Better Security)
Create a simple HTTP server for the test UI:

```bash
cd /Users/patrickkidwell/Desktop/Margot
python3 -m http.server 3000
```

Then update CORS to:
```python
allow_origins=[
    "tauri://localhost",
    "https://tauri.localhost",
    "http://localhost:1420",
    "http://127.0.0.1:1420",
    "http://localhost:3000",  # Test UI server
]
```

Access test UI at: `http://localhost:3000/test-ui.html`

### Option 3: Development Mode Wildcard (Quick but Insecure)
```python
allow_origins=["*"]  # Allow all origins (DEV ONLY!)
```

## Recommended Fix for Claude Code

**Step 1:** Open `/Users/patrickkidwell/Desktop/Margot/margot-backend/app/main.py`

**Step 2:** Find the CORSMiddleware configuration (around line 26)

**Step 3:** Add `"null"` to the `allow_origins` list:
```python
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "tauri://localhost",
        "https://tauri.localhost",
        "http://localhost:1420",
        "http://127.0.0.1:1420",
        "null",  # Allow file:// protocol for test UI during development
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
```

**Step 4:** Save the file (uvicorn will auto-reload)

**Step 5:** Test by refreshing the test UI and sending a message

## Verification
After applying fix, you should see:
```
INFO: 127.0.0.1:53504 - "OPTIONS /api/chat/completions HTTP/1.1" 200 OK
INFO: 127.0.0.1:53504 - "POST /api/chat/completions HTTP/1.1" 200 OK
```

Instead of:
```
INFO: 127.0.0.1:53504 - "OPTIONS /api/chat/completions HTTP/1.1" 400 Bad Request
```

## Additional Context
- OPTIONS is a CORS preflight request the browser automatically sends before POST/PUT/DELETE
- The browser checks if the server allows cross-origin requests
- `file://` protocol URLs show as `null` origin in CORS headers
- Once Tauri UI is built, we can remove the `"null"` origin for better security
