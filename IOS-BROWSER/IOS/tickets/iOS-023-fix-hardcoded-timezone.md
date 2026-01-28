# iOS-023: Fix Hardcoded Timezone in API Date Decoder

## Priority: Low
## Estimate: 5 minutes
## Status: Open

## Problem

The `APIClient` date decoder uses hardcoded "America/New_York" timezone, which could cause date parsing issues if the backend sends UTC timestamps.

## Current Code

```swift
// APIClient.swift
formatter.timeZone = TimeZone(identifier: "America/New_York")
```

## Analysis

Looking at the backend, conversation timestamps are stored without explicit timezone info:
```python
created_at: datetime = Field(default_factory=datetime.now)
```

This means timestamps are in server local time (your Mac, which is America/New_York). So the current code actually works correctly for your setup.

However, for correctness and portability:
- API dates should ideally be UTC
- Client should parse as UTC, then display in local timezone

## Solution

Change to UTC for parsing (assuming backend sends UTC or local-without-timezone):

```swift
formatter.timeZone = TimeZone(identifier: "UTC")
```

Or use the device's current timezone:

```swift
formatter.timeZone = .current
```

## Impact

Low - only affects relative time display in conversation list ("2 hours ago" vs "3 hours ago"). Since your backend and iOS device are in the same timezone, this is currently a non-issue.

## Files to Modify

- `Margot/Services/APIClient.swift`

## Acceptance Criteria

- [ ] Conversation timestamps display correctly
- [ ] No timezone-related bugs when traveling

## Testing

1. Create a conversation
2. Check sidebar shows correct relative time
3. (Optional) Change device timezone, verify still reasonable
