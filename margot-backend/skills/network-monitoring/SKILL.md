---
name: network-monitoring
description: Observing XHR/fetch requests, API calls, network errors, and response data to understand page behavior and verify backend interactions
homepage:
primary_env:
requires:
  env: []
  bins: []
  any_bins: []
  os: []
  connections: []
install: []
agent_types: [browser]
triggers:
  - check network requests
  - api call failed
  - what request was made
  - network error
  - server response
  - backend call
  - xhr
  - fetch request
domains: []
url_patterns: []
tags:
  - network
  - api
  - xhr
  - fetch
  - requests
  - debugging
max_context_tokens: 1200
allowed_tools:
  - browser_snapshot
  - browser_take_screenshot
  - browser_navigate
  - browser_wait_for
  - browser_console_read
force_inject: false
available_only: false
slash_commands:
  - network-monitoring

---

# Network Monitoring

## When Network Monitoring Helps

The DOM and accessibility tree show what the user sees. Network monitoring shows what the app is actually doing behind the scenes. This is valuable for:

- **Debugging invisible failures**: The UI shows "Loading..." but the API call returned an error
- **Verifying data submission**: Confirming a form actually sent data to the server, not just updated the UI optimistically
- **Understanding SPA behavior**: Single-page apps make API calls instead of full page navigations — network requests reveal the actual data flow
- **Detecting silent errors**: 4xx/5xx responses that the UI swallows without showing error messages
- **Extracting data**: Sometimes API responses contain structured data that's easier to parse than scraping the DOM

## Request Types

### Document Requests
- Full page loads and navigations
- HTML documents fetched when you navigate to a URL
- Typically the first request in any page load sequence

### XHR / Fetch (API Calls)
- Background requests made by JavaScript
- Carry the actual data for SPAs: search results, user data, form submissions
- Usually return JSON
- These are the most interesting requests for automation monitoring

### Resources (CSS, JS, Images, Fonts)
- Static assets that build the page's appearance and functionality
- Generally not relevant for automation monitoring
- Can be useful for diagnosing slow page loads

### WebSocket
- Persistent bidirectional connections (chat apps, live updates, notifications)
- Used by real-time applications (Slack, Google Docs, live dashboards)

## What to Look For

### After Form Submission
- A POST or PUT request to an API endpoint
- Request body containing the form data
- Response status: 200/201 = success, 400 = validation error, 500 = server error
- Response body may contain confirmation details, error messages, or the created/updated resource

### After Search/Filter
- A GET request with query parameters (e.g., `/api/search?q=term&page=1`)
- Response body containing the search results as structured data
- Pagination info in the response (total count, next page token)

### After Navigation in SPAs
- XHR/Fetch requests for the new view's data (not a full page load)
- The URL in the browser may change (via History API) without a document request
- The data arrives via API calls, then JavaScript renders it into the DOM

### After Login
- A POST request to the auth endpoint with credentials
- Response containing a token or session cookie
- Subsequent requests should include the auth token/cookie in headers

## Reading Network Activity

### Console-Based Approach
If the browser exposes console/network logs:
- Look for request entries with URL, method, status code, and timing
- Filter by request type (XHR/Fetch) to focus on API calls
- Check for red/error status entries (4xx, 5xx)

### Snapshot-Based Inference
When direct network access isn't available:
- Take snapshots before and after an action — if the DOM changed, requests were likely made
- Look for loading indicators appearing/disappearing — signals active network activity
- Check for error messages that reference server issues ("Something went wrong", "Please try again")
- If an action appears to do nothing, it may be a failed network request with no UI feedback

## Common Network Patterns

### REST API
- GET for reading data, POST for creating, PUT/PATCH for updating, DELETE for removing
- URLs follow patterns: `/api/v1/users`, `/api/v1/posts/123`
- Responses typically JSON with clear structure

### GraphQL
- Single endpoint (usually `/graphql`)
- All requests are POST with a JSON body containing the query
- Response structure mirrors the query structure

### Polling
- Repeated GET requests at regular intervals (every 5-30 seconds)
- Used for: notifications, live updates, chat messages
- Creates constant network activity even when the user isn't interacting

### Streaming / SSE
- Long-lived connections that receive data pushes from the server
- Used for: real-time feeds, live notifications, streaming responses
- Appears as a single long-running request

## Debugging with Network Data

### Silent Form Failures
1. Fill and submit a form — UI shows no success or error
2. Check network: was a POST request made?
   - No request → form submission was blocked by JavaScript validation
   - Request with 4xx response → server rejected the data; check response body for reason
   - Request with 5xx response → server error; not the automation's fault
   - Request with 200 but UI unchanged → success, but UI didn't update (try refreshing)

### Stale or Missing Data
1. Page shows old or no data
2. Check network: did the data-fetching request succeed?
   - No request → data endpoint wasn't called; navigation may be incomplete
   - Request timed out → slow server or network issue
   - Request returned empty results → data legitimately empty, or wrong query parameters

### Infinite Loading
1. Page shows loading spinner indefinitely
2. Check network: are requests still pending?
   - Pending request → server hasn't responded; wait longer or check for server issues
   - Failed request → error occurred but spinner wasn't dismissed; look for retry logic
   - No pending requests → JavaScript bug; the loading state is stuck

## Gotchas

- **CORS errors**: API calls may fail due to cross-origin restrictions — visible in the console but not always in the UI
- **Cached responses**: The browser may serve cached data instead of making a fresh request — look for 304 (Not Modified) status codes
- **Preflight requests**: Cross-origin API calls may include OPTIONS preflight requests — these are normal and can be ignored
- **Rate limit headers**: Some APIs return rate limit info in response headers (X-RateLimit-Remaining) — useful for pacing automation
- **Opaque responses**: Some third-party resources return opaque responses that can't be inspected due to CORS policies
- **Service worker intercepts**: Service workers can intercept and modify network requests — the actual request may differ from what the page code initiated

## Tips

- When an action seems to do nothing, network monitoring is the first place to look — was a request made? Did it succeed?
- API response data is often more structured and reliable than scraping the DOM — use it when available
- Watch for 401/403 responses after authentication — these indicate the session isn't properly established
- If you notice repeated failed requests, the server may be down or the endpoint may have changed — report to the user rather than retrying endlessly
- Network timing data can reveal performance issues — if a request takes 10+ seconds, the task may need a longer wait strategy
