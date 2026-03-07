# CORS Configuration Guide

## What Happened

Margot was returning 400 Bad Request on OPTIONS preflight because the Tauri dev server uses `http://localhost:1420` which wasn't in the allowed CORS origins list.

## How We Fixed It

1. **Added Tauri dev server origins** to `app/config.py`:
   - `http://localhost:1420` (primary Tauri dev port)
   - `http://localhost:1430` and `http://localhost:1421` (backup ports)

2. **Added debug logging** in `app/main.py`:
   - Logs every OPTIONS request with origin
   - Warns if origin is not in allowed list
   - Shows CORS configuration at startup

3. **Added flexible localhost handling**:
   - `allow_all_localhost: bool = True` in config
   - In development, all localhost origins are allowed
   - In production, only explicit origins are allowed

## How to Prevent This in Future

### 1. Check Startup Logs

Every time you start the backend, you'll see:

```
🌍 CORS Configuration:
   ✓ http://localhost:1420
   ✓ http://localhost:3000
   ... (all allowed origins)
   ✓ All localhost/* origins (allow_all_localhost=True)
```

### 2. Watch for CORS Warnings

If OPTIONS fails, you'll see:

```
⚠️  Origin NOT in allowed list!
Allowed origins: [list of allowed origins]
❌ CORS PREFLIGHT FAILED - Check origin configuration!
```

### 3. Add New Origins Quickly

Edit `app/config.py`:

```python
cors_origins: list[str] = [
    "http://localhost:XXXX",  # Add your new port here
    # ... rest of origins
]
```

### 4. Use Environment-Specific Settings

**Development** (default):
- `allow_all_localhost = True` - All localhost origins allowed
- Flexible for dev workflows

**Production**:
- Set `allow_all_localhost = False` in `.env`
- Only explicit origins in `cors_origins` are allowed

## Quick Debugging

If you see "Load failed" in Margot UI:

1. **Check backend logs** for:
   ```
   🔍 CORS PREFLIGHT: OPTIONS /api/chat/completions
      Origin: http://localhost:XXXX
   ```

2. **Compare origin to allowed list** shown at startup

3. **Add missing origin** to `app/config.py` if needed

## Common Origins

```python
# Tauri development
"http://localhost:1420"  # Main dev port
"http://localhost:1430"  # Alternative port

# Tauri production
"tauri://localhost"
"https://tauri.localhost"

# Vite dev servers
"http://localhost:3000"
"http://localhost:5173"
"http://127.0.0.1:3000"
"http://127.0.0.1:5173"
```

## Production Checklist

Before deploying:

- [ ] Set `environment = "production"` in `.env`
- [ ] Set `allow_all_localhost = False` in `.env`
- [ ] Review `cors_origins` list - remove dev-only origins
- [ ] Add your production domain(s)
- [ ] Test CORS with production origin

## Reference

- CORS config: `app/config.py` lines 36-49
- CORS middleware: `app/main.py` lines 37-65
- Debug logging: `app/main.py` lines 37-60
