# Soak Test Runbook

## Prerequisites

- Backend running: `./venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000`
- Baseline memory snapshot: `curl localhost:8000/api/admin/memory-stats | python3 -m json.tool`

## Workload

1. **50 standard chat completions** (via frontend or curl)
2. **10 light research runs** (start + wait for complete)
3. **5 deep research runs** (start + stream + report)
4. **30 file upload/list/get cycles**
5. **10 SSE connect/disconnect cycles** (connect, read a few events, disconnect)

## Measurement

After each phase and after 5-minute cool-down:

```bash
curl localhost:8000/api/admin/memory-stats | python3 -m json.tool
```

## Success Criteria

- All registry counts return near 0 after workload completes (only active sessions remain)
- RSS plateaus (does not continuously climb between phases)
- No orphaned event buffers (`deep_v2 event_buffer_sessions == 0` when no research active)
- Dropped events counter reflects backpressure working (not 0 if load was applied)
- Context token cache size < configured max (20,000)

## Before/After Template

| Metric | Before | After Phase 1 | After Phase 2 | After Phase 3 | After Phase 4 | After Phase 5 | After Cooldown |
|--------|--------|---------------|---------------|---------------|---------------|---------------|----------------|
| RSS MB | | | | | | | |
| Light research active | | | | | | | |
| Specialized research active | | | | | | | |
| Deep V2 sessions | | | | | | | |
| Deep V2 event buffers | | | | | | | |
| Deep V2 total buffered events | | | | | | | |
| Uploads | | | | | | | |
| Dropped SSE events | | | | | | | |
| Token cache size | | | | | | | |
| Token cache hits | | | | | | | |
| Token cache misses | | | | | | | |

## Quick Curl Commands

```bash
# Check memory stats
curl -s localhost:8000/api/admin/memory-stats | python3 -m json.tool

# Start a light research
curl -s -X POST localhost:8000/api/light-research/start \
  -H "Content-Type: application/json" \
  -d '{"query": "What is quantum computing?", "user_id": "soak-test"}' | python3 -m json.tool

# Start a deep research
curl -s -X POST localhost:8000/api/deep-research-v2/start \
  -H "Content-Type: application/json" \
  -d '{"query": "Impact of AI on healthcare", "user_id": "soak-test", "skip_clarification": true}' | python3 -m json.tool
```

## Rollback

If any issues are found, all config values can be set to high numbers to effectively disable bounding:

```env
DEEP_V2_REGISTRY_MAX_ENTRIES=999999
SSE_QUEUE_MAXSIZE=999999
CONTEXT_TOKEN_CACHE_MAXSIZE=999999
```

## Notes

- `resource.getrusage(RUSAGE_SELF).ru_maxrss` returns bytes on macOS and KB on Linux
- Periodic maintenance is off by default (`enable_periodic_maintenance=false`); enable after soak validation passes
- The SSE queue `maxsize=200` is generous; most research sessions emit ~50-100 events
