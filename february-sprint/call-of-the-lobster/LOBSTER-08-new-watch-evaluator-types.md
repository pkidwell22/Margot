# LOBSTER-08: New Watch Evaluator Types

**Feature:** Proactive Behavior  
**Priority:** P2  
**Est. Time:** 3-4 hours  
**Dependencies:** LOBSTER-07 (schema updates + VALID_WATCH_TYPES extension)  
**Replaces:** Old LOBSTER-09 (built-in monitors)

---

## Problem

The existing evaluator registry has 4 types: `price_below`, `price_above`, `metric_drop_pct`, and `custom`. The `custom` type is flexible (supports `numeric_lt`, `numeric_gt`, `text_contains`, and `llm_judge` comparisons), but common monitoring patterns require dedicated evaluators that are simpler to configure and more reliable than routing everything through `custom`.

When Patrick says "alert me if my website goes down" or "let me know if the Gate Depot homepage content changes," the coordinator shouldn't have to figure out how to shoehorn that into a `custom` watch with the right `tool_name`, `tool_args`, `comparison`, and `extract_pattern`. It should just create an `uptime_check` watch with a URL.

## Goal

Add 3 new evaluator types to `watch_evaluators.py` and register them in the `EVALUATOR_REGISTRY`. Each follows the existing `WatchEvaluator` abstract class contract — `evaluate()` returns an `EvalResult`.

---

## Current Architecture (Extend, Don't Replace)

**File:** `app/services/watch_evaluators.py`

Existing pattern:
- Each evaluator extends `WatchEvaluator` (abstract base with `evaluate()` method)
- `evaluate()` receives: `watch_id`, `target` (JSONB dict), `threshold_numeric`, `threshold_text`, `execute_tool` (async callable), `user_id`, `prompt_override`
- Returns `EvalResult(watch_id, status, observed_numeric, observed_text, reason, error_transient)`
- `status` is one of: `"ok"`, `"triggered"`, `"error"`
- Evaluators use `execute_tool(tool_name, tool_args, user_id)` to call coordinator tools — this respects the `WATCH_ALLOWED_TOOLS` allowlist
- All evaluators are registered in `EVALUATOR_REGISTRY` dict at module level

**Tool allowlist** (from `watch_evaluators.py`):
```python
WATCH_ALLOWED_TOOLS = {
    "search_web",
    "gcloud_gmail_search_messages",
    "gcloud_calendar_list_events",
    "gcloud_run_ga4_report",
    "gcloud_search_console_query",
    "github_list_pull_requests",
}
```

New evaluators that need tools outside this set will require the allowlist to be extended.

---

## Implementation

### Evaluator 1: UptimeCheckEvaluator

Direct HTTP check — no coordinator tools needed. Pure `httpx` call, like the existing price evaluators use `search_web`.

**File:** `app/services/watch_evaluators.py` (add to existing file)

```python
class UptimeCheckEvaluator(WatchEvaluator):
    """Triggers when a URL returns non-200 or times out.
    
    target config:
        url: str — URL to check (required)
        timeout_seconds: int — request timeout (default: 10)
        expected_status: int — expected HTTP status code (default: 200)
        follow_redirects: bool — follow 3xx redirects (default: True)
    """

    async def evaluate(self, watch_id, target, threshold_numeric, threshold_text,
                       execute_tool, user_id, prompt_override=None) -> EvalResult:
        import httpx
        import time

        url = target.get("url")
        if not url:
            return EvalResult(
                watch_id=watch_id, status="error",
                reason="Missing 'url' in target for uptime_check watch",
                error_transient=False,
            )

        timeout = target.get("timeout_seconds", 10)
        expected_status = target.get("expected_status", 200)
        follow_redirects = target.get("follow_redirects", True)

        try:
            start = time.monotonic()
            async with httpx.AsyncClient(
                timeout=timeout,
                follow_redirects=follow_redirects,
            ) as client:
                response = await client.get(url)
            elapsed_ms = int((time.monotonic() - start) * 1000)

            if response.status_code != expected_status:
                return EvalResult(
                    watch_id=watch_id,
                    status="triggered",
                    observed_numeric=Decimal(str(response.status_code)),
                    observed_text=f"HTTP {response.status_code} ({elapsed_ms}ms)",
                    reason=(
                        f"{url} returned {response.status_code} "
                        f"(expected {expected_status}, {elapsed_ms}ms)"
                    ),
                )

            return EvalResult(
                watch_id=watch_id,
                status="ok",
                observed_numeric=Decimal(str(response.status_code)),
                observed_text=f"HTTP {response.status_code} ({elapsed_ms}ms)",
                reason=f"{url} is up — {response.status_code} in {elapsed_ms}ms",
            )

        except httpx.TimeoutException:
            return EvalResult(
                watch_id=watch_id,
                status="triggered",
                observed_text="Timeout",
                reason=f"{url} timed out after {timeout}s",
                error_transient=True,
            )
        except httpx.ConnectError as e:
            return EvalResult(
                watch_id=watch_id,
                status="triggered",
                observed_text="Connection failed",
                reason=f"{url} connection failed: {e}",
                error_transient=True,
            )
        except Exception as e:
            return EvalResult(
                watch_id=watch_id,
                status="error",
                reason=f"Uptime check failed: {e}",
                error_transient=True,
            )
```

### Evaluator 2: ContentChangeEvaluator

Fetches a URL and hashes the content. Triggers when the hash differs from the last observed hash. Useful for "let me know if this page changes."

```python
class ContentChangeEvaluator(WatchEvaluator):
    """Triggers when page content changes from last observed state.
    
    target config:
        url: str — URL to monitor (required)
        selector: str — Optional CSS selector to narrow content (future: use with browser)
        ignore_whitespace: bool — Normalize whitespace before hashing (default: True)
    
    Uses threshold_text to store the previous content hash.
    First evaluation always returns 'ok' and stores the baseline hash.
    """

    async def evaluate(self, watch_id, target, threshold_numeric, threshold_text,
                       execute_tool, user_id, prompt_override=None) -> EvalResult:
        import hashlib
        import httpx

        url = target.get("url")
        if not url:
            return EvalResult(
                watch_id=watch_id, status="error",
                reason="Missing 'url' in target for content_change watch",
                error_transient=False,
            )

        ignore_whitespace = target.get("ignore_whitespace", True)

        try:
            async with httpx.AsyncClient(timeout=15, follow_redirects=True) as client:
                response = await client.get(url)
                response.raise_for_status()

            content = response.text
            if ignore_whitespace:
                import re
                content = re.sub(r'\s+', ' ', content).strip()

            current_hash = hashlib.sha256(content.encode()).hexdigest()[:32]

            # threshold_text stores the previous hash (set by watch_registry state persistence)
            # On first run, last_observed_text in state will be None
            previous_hash = threshold_text  # This is the watch's threshold_text field

            if previous_hash is None or previous_hash == "":
                # First run — establish baseline
                return EvalResult(
                    watch_id=watch_id,
                    status="ok",
                    observed_text=current_hash,
                    reason=f"Baseline established for {url} (hash: {current_hash[:12]}...)",
                )

            if current_hash != previous_hash:
                return EvalResult(
                    watch_id=watch_id,
                    status="triggered",
                    observed_text=current_hash,
                    reason=(
                        f"Content changed at {url} — "
                        f"hash was {previous_hash[:12]}..., now {current_hash[:12]}..."
                    ),
                )

            return EvalResult(
                watch_id=watch_id,
                status="ok",
                observed_text=current_hash,
                reason=f"No change at {url} (hash: {current_hash[:12]}...)",
            )

        except httpx.HTTPStatusError as e:
            return EvalResult(
                watch_id=watch_id, status="error",
                observed_text=f"HTTP {e.response.status_code}",
                reason=f"Content fetch failed: {url} returned {e.response.status_code}",
                error_transient=True,
            )
        except Exception as e:
            return EvalResult(
                watch_id=watch_id, status="error",
                reason=f"Content change check failed: {e}",
                error_transient=True,
            )
```

**Important design note:** The `content_change` evaluator has a bootstrapping challenge. On first evaluation, there's no previous hash to compare against. The evaluator returns `ok` with the current hash as `observed_text`. The watch registry's `_persist_state_and_event()` stores this in `heartbeat_watch_state.last_observed_text`. On the *next* evaluation, `_load_prior_state()` provides the previous hash.

However, the current evaluator interface passes `threshold_text` from the *watch definition*, not from the *watch state*. For content_change to work correctly, we need to compare against the *last observed* hash, not the watch's static threshold.

**Fix:** Update `_evaluate_single_watch()` in `watch_registry.py` to pass `prior_state` through to the evaluator for types that need it:

```python
# In _evaluate_single_watch(), after loading prior_state:
# For content_change, override threshold_text with last observed hash
effective_threshold_text = threshold_text
if watch_type == "content_change" and prior_state.get("last_observed_text"):
    effective_threshold_text = prior_state["last_observed_text"]

# Then pass effective_threshold_text to evaluator.evaluate()
```

### Evaluator 3: GitHubPRStaleEvaluator

Checks for stale open PRs using the existing `github_list_pull_requests` tool (already in `WATCH_ALLOWED_TOOLS`).

```python
class GitHubPRStaleEvaluator(WatchEvaluator):
    """Triggers when open PRs exceed a staleness threshold.
    
    target config:
        owner: str — Repository owner (required)
        repo: str — Repository name (required)
        stale_days: int — Days before a PR is considered stale (default: 3)
    
    Uses threshold_numeric as an override for stale_days if set.
    """

    async def evaluate(self, watch_id, target, threshold_numeric, threshold_text,
                       execute_tool, user_id, prompt_override=None) -> EvalResult:
        owner = target.get("owner")
        repo = target.get("repo")
        if not owner or not repo:
            return EvalResult(
                watch_id=watch_id, status="error",
                reason="Missing 'owner' or 'repo' in target for github_pr_stale watch",
                error_transient=False,
            )

        stale_days = int(threshold_numeric) if threshold_numeric else target.get("stale_days", 3)

        try:
            result = await execute_tool(
                "github_list_pull_requests",
                {"owner": owner, "repo": repo, "state": "open"},
                user_id,
            )
        except Exception as e:
            return EvalResult(
                watch_id=watch_id, status="error",
                reason=f"GitHub API failed: {e}",
                error_transient=True,
            )

        result_text = _extract_text(result)
        if not result_text:
            return EvalResult(
                watch_id=watch_id, status="ok",
                observed_numeric=Decimal("0"),
                observed_text="No PRs found",
                reason=f"No open PRs in {owner}/{repo}",
            )

        # Parse PR data
        try:
            data = json.loads(result_text) if isinstance(result_text, str) else result_text
            prs = data if isinstance(data, list) else data.get("items", data.get("pull_requests", []))
        except (json.JSONDecodeError, TypeError):
            prs = []

        if not prs:
            return EvalResult(
                watch_id=watch_id, status="ok",
                observed_numeric=Decimal("0"),
                observed_text="No open PRs",
                reason=f"No open PRs in {owner}/{repo}",
            )

        from datetime import datetime, timezone, timedelta
        now = datetime.now(timezone.utc)
        cutoff = now - timedelta(days=stale_days)
        stale_prs = []

        for pr in prs:
            created_str = pr.get("created_at", "")
            if not created_str:
                continue
            try:
                created = datetime.fromisoformat(created_str.replace("Z", "+00:00"))
                if created < cutoff:
                    age_days = (now - created).days
                    title = pr.get("title", "Untitled")[:60]
                    number = pr.get("number", "?")
                    stale_prs.append(f"#{number} '{title}' ({age_days}d old)")
            except (ValueError, TypeError):
                continue

        stale_count = len(stale_prs)
        total_count = len(prs)

        if stale_count > 0:
            summary = "; ".join(stale_prs[:5])  # Cap at 5 for notification brevity
            if stale_count > 5:
                summary += f" (+{stale_count - 5} more)"
            return EvalResult(
                watch_id=watch_id,
                status="triggered",
                observed_numeric=Decimal(str(stale_count)),
                observed_text=summary,
                reason=(
                    f"{stale_count} stale PR{'s' if stale_count > 1 else ''} "
                    f"in {owner}/{repo} (>{stale_days}d): {summary}"
                ),
            )

        return EvalResult(
            watch_id=watch_id,
            status="ok",
            observed_numeric=Decimal(str(total_count)),
            observed_text=f"{total_count} open, none stale",
            reason=f"{total_count} open PRs in {owner}/{repo}, none older than {stale_days} days",
        )
```

### Step 4: Register New Evaluators

**File:** `app/services/watch_evaluators.py`

Add to the existing `EVALUATOR_REGISTRY` at the bottom of the file:

```python
EVALUATOR_REGISTRY: Dict[str, WatchEvaluator] = {
    "price_below": PriceBelowEvaluator(),
    "price_above": PriceAboveEvaluator(),
    "metric_drop_pct": MetricDropPctEvaluator(),
    "custom": CustomEvaluator(),
    # LOBSTER-08 additions:
    "uptime_check": UptimeCheckEvaluator(),
    "content_change": ContentChangeEvaluator(),
    "github_pr_stale": GitHubPRStaleEvaluator(),
}
```

### Step 5: Add `httpx` Import Guard

The uptime and content change evaluators use `httpx` directly (not via tool calls). Verify `httpx` is already in `requirements.txt` — it should be since `apns_service.py` already uses it. If not, add it.

### Step 6: Extend Admin API Validation

**File:** `app/routers/admin.py`

Update `_validate_target_for_type()`:

```python
def _validate_target_for_type(watch_type: str, target: dict):
    if watch_type in ("price_below", "price_above") and "query" not in target:
        raise HTTPException(status_code=422, detail="target must contain 'query' for price watch types")
    if watch_type == "metric_drop_pct" and "metric" not in target:
        raise HTTPException(status_code=422, detail="target must contain 'metric' for metric_drop_pct watch type")
    if watch_type == "custom" and "tool_name" not in target:
        raise HTTPException(status_code=422, detail="target must contain 'tool_name' for custom watch type")
    # LOBSTER-08 additions:
    if watch_type == "uptime_check" and "url" not in target:
        raise HTTPException(status_code=422, detail="target must contain 'url' for uptime_check watch type")
    if watch_type == "content_change" and "url" not in target:
        raise HTTPException(status_code=422, detail="target must contain 'url' for content_change watch type")
    if watch_type == "github_pr_stale" and ("owner" not in target or "repo" not in target):
        raise HTTPException(status_code=422, detail="target must contain 'owner' and 'repo' for github_pr_stale watch type")
```

---

## Files Modified

| File | Change |
|------|--------|
| `app/services/watch_evaluators.py` | Add `UptimeCheckEvaluator`, `ContentChangeEvaluator`, `GitHubPRStaleEvaluator`. Register in `EVALUATOR_REGISTRY`. |
| `app/services/watch_registry.py` | Pass `prior_state["last_observed_text"]` as `threshold_text` for `content_change` type in `_evaluate_single_watch()` |
| `app/routers/admin.py` | Extend `_validate_target_for_type()` for new watch types |

## Testing

| Scenario | Expected Behavior |
|----------|-------------------|
| `uptime_check` against `https://httpstat.us/200` | Returns `ok`, status 200 |
| `uptime_check` against `https://httpstat.us/500` | Returns `triggered`, "returned 500" |
| `uptime_check` against `https://nonexistent.example.invalid` | Returns `triggered`, "connection failed" |
| `uptime_check` with `timeout_seconds: 1` against slow endpoint | Returns `triggered`, "timed out" |
| `content_change` first run | Returns `ok`, stores baseline hash |
| `content_change` second run, same content | Returns `ok`, "No change" |
| `content_change` after content actually changes | Returns `triggered`, "Content changed" |
| `github_pr_stale` against a repo with old PRs | Returns `triggered`, lists stale PRs |
| `github_pr_stale` against a repo with no PRs | Returns `ok` |
| Dry-run via `POST /admin/heartbeat/watches/{id}/test` | All evaluators work in dry-run mode |

### Manual Test Sequence

```bash
# Create an uptime watch via admin API
curl -X POST http://localhost:8000/admin/heartbeat/watches \
  -H "Authorization: Bearer $ADMIN_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "name": "MMS Uptime",
    "watch_type": "uptime_check",
    "target": {"url": "https://www.mountainmeadowsystems.com"},
    "cooldown_minutes": 60
  }'

# Dry-run test it
curl -X POST http://localhost:8000/admin/heartbeat/watches/{watch_id}/test \
  -H "Authorization: Bearer $ADMIN_KEY"
```

## Rollback

Remove the 3 new evaluator classes and their registry entries. Existing watches of the old 4 types are unaffected. Any watches created with the new types will fail evaluation with "Unknown watch type" — they can be deleted via the admin API.

## Architecture Review Addendum (February 16, 2026)

### SSL Certificate Evaluator (Recommended Addition)

The cross-feature demo in LOBSTER-12 involves SSL checking, and this is a natural built-in evaluator type. Consider adding `SSLCertExpiryEvaluator` as a 4th evaluator in this ticket:

```python
class SSLCertExpiryEvaluator(WatchEvaluator):
    """Triggers when SSL certificate expires within N days.
    
    target config:
        domain: str — Domain to check (required)
        port: int — Port (default: 443)
    
    threshold_numeric: Days before expiry to trigger (default: 14)
    """
    async def evaluate(self, watch_id, target, threshold_numeric, ...):
        import ssl, socket
        from datetime import datetime, timezone
        
        domain = target.get("domain")
        port = target.get("port", 443)
        days_threshold = int(threshold_numeric) if threshold_numeric else 14
        
        ctx = ssl.create_default_context()
        with socket.create_connection((domain, port), timeout=10) as sock:
            with ctx.wrap_socket(sock, server_hostname=domain) as ssock:
                cert = ssock.getpeercert()
                
        not_after = datetime.strptime(cert['notAfter'], '%b %d %H:%M:%S %Y %Z')
        days_remaining = (not_after - datetime.now()).days
        
        if days_remaining <= days_threshold:
            return EvalResult(status="triggered", 
                reason=f"SSL cert for {domain} expires in {days_remaining} days")
        return EvalResult(status="ok", 
            reason=f"SSL cert for {domain} valid for {days_remaining} more days")
```

This is optional — if it adds too much scope, it can be a follow-up. But it demonstrates the cross-feature integration well (generated skill creates an SSL check → built-in evaluator runs it on a schedule).

### First-Run Bootstrapping Confirmation

The content_change evaluator's first-run behavior is already well-documented in the ticket. Just confirming the architecture review agrees with the approach: first evaluation stores the baseline hash, returns `ok`, no trigger. The fix to pass `prior_state["last_observed_text"]` as `effective_threshold_text` in `_evaluate_single_watch()` is the right solution.

## Success Criteria

- [ ] All 3 new evaluators registered and functional (4 if SSL cert is included)
- [ ] `uptime_check` correctly detects down/slow/error sites
- [ ] `content_change` establishes baseline on first run, detects changes on subsequent runs
- [ ] `github_pr_stale` finds stale PRs using existing GitHub tool
- [ ] All evaluators follow the existing contract (never raise, always return `EvalResult`)
- [ ] Dry-run works for all new types
- [ ] Admin API validates `target` fields for new types
- [ ] Existing 4 evaluator types are completely unaffected
