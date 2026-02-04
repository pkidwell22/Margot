# BROWSER-010: LinkedIn Skill Pack

## Overview
Create a high-reliability LinkedIn skill with selectors, workflows, and verification rules for job search and Easy Apply.

## Priority
P1 - High

## Effort
3-4 hours

## Dependencies
- BROWSER-009

---

## Requirements
1. Skill must include:
   - Search flow
   - Job selection and Easy Apply detection
   - Modal navigation with required field handling
2. Provide selectors for:
   - Job list entries
   - Easy Apply button vs badge
   - Common form fields and Next/Submit buttons
3. Define success rules:
   - Application submitted
   - Job marked as Applied
4. Define failure rules:
   - Login required
   - External Apply only
   - Daily application limit
5. Add a selector churn strategy:
   - Multiple selector variants per critical element
   - Fallback to role+name and vision assist
   - Clear failure messages when selectors no longer match
6. Add login/2FA handling:
   - Detect login wall and stop with user action required
   - Do not attempt to bypass 2FA

## Implementation Notes
1. Include a section for “badge vs button” to avoid mis-clicking the Easy Apply label.
2. Prefer Enter key for search submission and document fallbacks.
3. Treat anti-bot or captcha screens as hard stops with explicit reporting.

## Success Criteria
1. Skill can guide a full Easy Apply flow in testing.
2. Skill avoids clicking non-clickable Easy Apply badges.
