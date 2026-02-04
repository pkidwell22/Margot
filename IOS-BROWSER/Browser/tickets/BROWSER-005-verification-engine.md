# BROWSER-005: Verification Engine

## Overview
Implement a verification layer that checks whether an action had the intended effect and whether step success criteria are met.

## Priority
P0 - Critical

## Effort
2-3 hours

## Dependencies
- BROWSER-001
- BROWSER-002

---

## Requirements
1. Verify action outcomes using:
   - URL changes
   - DOM/snapshot hash changes
   - presence of stable success markers in snapshot text
   - modal state changes and element presence checks
2. Provide a `verify_step_success()` method that evaluates each step’s `success_criteria`.
3. Return structured verification results with `verified`, `assumed`, `details`, and `recommendation` fields.

## Implementation Notes
1. Do not trust raw tool success alone.
2. Use conservative assumptions for click actions only when no measurable change occurs but the element is a focus/input field.
3. Provide failure taxonomy mapping to guide executor retries and fallbacks.
4. Add tolerance rules for dynamic pages (small DOM diffs should not count as progress).
5. Allow per-skill success marker overrides when standard checks are unreliable.

## Success Criteria
1. Verification can detect successful navigation and form submissions.
2. Verification can distinguish “no visible change” failures from true success.
