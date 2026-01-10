# BROWSER-011: LinkedIn Job Application Skill (Enhanced)

**Priority**: High  
**Branch**: `browser-skills`  
**Estimated Effort**: 6-8 hours  
**Dependencies**: BROWSER-008, BROWSER-010

---

## Summary

Enhance the existing `linkedin_jobs.md` skill to handle the full job application workflow including:
- Resume upload/selection
- Custom cover letter generation
- Multi-page Easy Apply forms
- Comprehensive edge case handling
- State tracking (already applied, rate limited, etc.)

---

## Current Skill Gaps

The existing skill covers basic search and simple Easy Apply. Missing:

| Gap | Impact |
|-----|--------|
| No resume file handling | Can't upload resumes |
| Generic cover letters | Low-quality applications |
| Missing edge cases | Fails on non-standard jobs |
| No state tracking | Reapplies to same jobs |
| No screening question handling | Fails on complex forms |

---

## Enhanced Skill Structure

### File: `skills/linkedin_apply.md`

```markdown
# Skill: LinkedIn Job Application (Full Workflow)

## Overview
Complete automation for LinkedIn job applications including search, 
Easy Apply, resume handling, cover letter generation, and edge case management.

---

## Prerequisites

### User Context Required
Before starting, the agent needs:
- User's resume (file path or content)
- User's name, email, phone
- Work authorization status (US citizen, visa holder, etc.)
- Salary expectations (if willing to share)
- Years of experience (can calculate from resume)

### Authentication
- Must be logged into LinkedIn with active session
- If login wall appears, report to user immediately

---

## Phase 1: Job Search

### Navigation
```
1. Navigate to https://www.linkedin.com/jobs/
2. Verify: URL contains "linkedin.com/jobs"
```

### Search Execution
```
1. Locate search input:
   - Primary: textbox with placeholder "Search by title, skill, or company"
   - Fallback: input[aria-label*="Search"]
   
2. Clear existing text (Ctrl+A, Delete)

3. Type search query

4. Submit search:
   - PRIMARY: Press Enter key (most reliable)
   - FALLBACK: Click search button if Enter fails
   
5. Verify: URL contains "keywords=" OR job cards visible
```

### Filtering (Optional)
```
After search results load:
- "Easy Apply" filter: Look for toggle/checkbox, click to filter
- Location filter: Enter location in location input
- Date posted: Click "Date posted" dropdown, select option
- Experience level: Click dropdown, select appropriate level
```

---

## Phase 2: Job Selection

### Identifying Easy Apply Jobs
```
For each job card:
1. Click to view details (right panel on desktop)
2. Look for "Easy Apply" button:
   - Blue/highlighted button
   - Contains text "Easy Apply"
   - NOT "Apply" alone (external redirect)
   
3. If no Easy Apply:
   - Log: "Skipped - External application required"
   - Move to next job
```

### Checking Application Status
```
Before applying, check for:
- "Applied" badge on job card → Already applied, skip
- "Application submitted" in details → Already applied, skip
- "No longer accepting applications" → Closed, skip
```

---

## Phase 3: Easy Apply Modal

### Modal Structure (Multi-Page)
Easy Apply modals have 1-7 pages depending on employer questions.

### Page Detection
```
Detect current page by looking for:
- "Contact info" heading → Contact page
- "Resume" heading → Resume page
- "Additional questions" → Questions page
- "Cover letter" → Cover letter page
- "Review your application" → Final review page
- Progress indicator (e.g., "Step 2 of 5")
```

### Page 1: Contact Info
```
Usually pre-filled from LinkedIn profile. Verify:
- Email: Should show user's email
- Phone: Enter if empty, format: (XXX) XXX-XXXX
- Location: May need to confirm or update

Action: Click "Next" button
```

### Page 2: Resume
```
Two scenarios:

A) Resume already on LinkedIn:
   - Look for resume thumbnails
   - Click most recent/relevant one
   - Verify selection (highlighted/checkmark)
   
B) Upload new resume:
   - Click "Upload resume" button
   - Handle file input:
     * Use browser_upload_file tool if available
     * Or locate file input element, set path
   - Supported formats: PDF, DOC, DOCX
   - Max size: 2MB
   - Wait for upload confirmation

Action: Click "Next" button
```

### Page 3: Additional Questions
```
Common question types:

1. Years of experience:
   - Input type: number or dropdown
   - Calculate from resume or use user-provided value
   
2. Work authorization:
   - Radio buttons or dropdown
   - Options: "Yes", "No", "Sponsorship needed"
   - Use user's authorization status
   
3. Education level:
   - Dropdown: High School, Bachelor's, Master's, PhD
   - Match to user's highest degree
   
4. Willing to relocate:
   - Radio: Yes/No
   - Default to user preference
   
5. Salary expectations:
   - Number input (annual)
   - If user hasn't specified, leave blank or select "Prefer not to say"
   
6. Start date:
   - Dropdown or date picker
   - Common: "Immediately", "2 weeks", "1 month"
   
7. Custom employer questions:
   - Read carefully
   - Answer honestly based on user info
   - If unsure, flag for user review

Action: Click "Next" button
```

### Page 4: Cover Letter (If Required)
```
Detection: Look for "Cover letter" heading + text area

Generation approach:
1. Extract from job listing:
   - Job title
   - Company name
   - Key requirements (first 3-5 bullet points)
   - Any specific asks ("must have X", "looking for Y")

2. Generate using template:
   See COVER_LETTER_TEMPLATE section below

3. Enter in text area:
   - Click text area to focus
   - Type or paste generated cover letter
   - Keep under 300 words

Action: Click "Next" button
```

### Page 5: Review & Submit
```
1. Scan review page for any missing/flagged items
2. If all looks good:
   - Click "Submit application" button
3. Wait for confirmation:
   - Look for: "Application submitted", "Success", checkmark icon
   - May show "Your application was sent to [Company]"
```

---

## Cover Letter Template

```
COVER_LETTER_TEMPLATE = """
Dear Hiring Manager,

I am excited to apply for the {job_title} position at {company_name}. 
{opening_hook_based_on_company_or_role}

{paragraph_connecting_experience_to_requirements}

Key qualifications I bring:
• {relevant_skill_1_from_resume_matching_job}
• {relevant_skill_2_from_resume_matching_job}
• {achievement_or_metric_from_resume}

{closing_expressing_enthusiasm}

Best regards,
{user_name}
{user_phone}
{user_email}
"""
```

### Cover Letter Generation Rules
1. **Specificity**: Reference company name and job title
2. **Relevance**: Match 2-3 skills from resume to job requirements
3. **Brevity**: 150-250 words maximum
4. **No fluff**: Avoid generic phrases like "I'm a hard worker"
5. **Call to action**: End with availability for interview

---

## Edge Cases & Solutions

### Edge Case 1: Already Applied
```
Detection:
- "Applied" badge on job card
- "You applied on [date]" in details

Action:
- Skip to next job
- Log: "Already applied to {job_title} at {company}"
```

### Edge Case 2: Application Limit Reached
```
Detection:
- "You've reached your application limit"
- "Try again tomorrow"

Action:
- STOP all applications immediately
- Report to user: "LinkedIn daily application limit reached"
- Return partial results
```

### Edge Case 3: Login Required Mid-Flow
```
Detection:
- Redirect to login page
- "Sign in" prompt appears

Action:
- STOP and report to user
- Cannot proceed without authentication
- Save progress for resume later
```

### Edge Case 4: Job No Longer Available
```
Detection:
- "This job is no longer available"
- "Position has been filled"
- 404 or error when clicking job

Action:
- Skip to next job
- Log: "Job no longer available"
```

### Edge Case 5: External Application Only
```
Detection:
- "Apply" button (not "Easy Apply")
- Button click opens new tab/window

Action:
- Log: "External application - {url}"
- Optionally: Navigate to external site (future enhancement)
- For now: Skip and move to next Easy Apply job
```

### Edge Case 6: Required Field Cannot Be Filled
```
Detection:
- Required field (*) without valid answer
- E.g., "Do you have [specific certification]?" - No

Action:
- Skip this job
- Log: "Skipped - cannot answer required question: {question}"
```

### Edge Case 7: Resume Upload Failed
```
Detection:
- Error message after upload attempt
- "File too large", "Invalid format"

Action:
- Try alternative format if available
- If all fail, skip job
- Log: "Resume upload failed: {error}"
```

### Edge Case 8: CAPTCHA or Security Check
```
Detection:
- CAPTCHA image appears
- "Verify you're human"
- Unusual activity warning

Action:
- STOP immediately
- Report to user: "Security check required - manual intervention needed"
- Cannot bypass CAPTCHAs automatically
```

### Edge Case 9: Modal Stuck / Won't Close
```
Detection:
- Same modal content for 3+ iterations
- No "Next" or "Submit" button visible

Action:
- Try pressing Escape key
- Try clicking outside modal
- Try clicking X/close button
- If all fail, refresh page and skip this job
```

### Edge Case 10: Duplicate Job Listings
```
Detection:
- Same job title + company in recent applications list

Action:
- Skip duplicate
- Log: "Skipped duplicate: {job_title} at {company}"
```

---

## Rate Limiting Strategy

```
Between applications:
- Minimum delay: 30 seconds
- Recommended delay: 45-60 seconds
- After 5 applications: 2-minute pause
- After 10 applications: 5-minute pause or stop

If rate warning appears:
- STOP immediately
- Report to user
- Do not retry for at least 1 hour
```

---

## State Tracking

### Application Log Structure
```json
{
  "session_id": "uuid",
  "started_at": "ISO timestamp",
  "search_query": "junior AI engineer",
  "applications": [
    {
      "job_id": "linkedin_job_id",
      "job_title": "AI Engineer",
      "company": "TechCorp",
      "status": "submitted",  // or "skipped", "failed"
      "skip_reason": null,    // if skipped
      "error": null,          // if failed
      "timestamp": "ISO timestamp",
      "cover_letter_generated": true
    }
  ],
  "total_applied": 5,
  "total_skipped": 3,
  "total_failed": 1,
  "stopped_reason": null  // "limit_reached", "user_stopped", "error"
}
```

### Persistence
- Store in browser localStorage for session recovery
- Or pass state back to Margot for database storage

---

## Multi-Job Workflow

```
1. Search for jobs with query
2. Apply "Easy Apply" filter if available
3. Initialize application log

4. FOR each job in results (up to max_applications):
   
   a. Check if already in log → skip if yes
   
   b. Click job card to view details
   
   c. Check application status:
      - Already applied? → log skip, continue
      - Not available? → log skip, continue
      - No Easy Apply? → log skip, continue
   
   d. Click "Easy Apply" button
   
   e. Complete modal pages:
      - Contact info → verify/fill
      - Resume → select/upload
      - Questions → answer from user context
      - Cover letter → generate if required
      - Review → verify and submit
   
   f. Verify submission success
   
   g. Log application result
   
   h. Wait (rate limiting delay)
   
   i. Return to search results
   
   j. Scroll if needed for more jobs

5. Return application log summary
```

---

## Success Indicators

| Action | Success Indicator |
|--------|-------------------|
| Job search | URL has "keywords=", job cards visible |
| Click job | Details panel shows job info |
| Easy Apply click | Modal appears |
| Page navigation | New page content loads |
| Resume selection | Resume shows checkmark/highlight |
| Application submit | "Application submitted" message |

---

## Failure Recovery

| Failure | Recovery |
|---------|----------|
| Modal won't advance | Press Escape, try next job |
| Page timeout | Refresh, retry once |
| Element not found | Try alternative selectors |
| Unexpected error | Log error, skip job, continue |

---

## Integration with Agent

### Required Context from User
```python
user_context = {
    "name": "Patrick Kidwell",
    "email": "patrick@example.com",
    "phone": "(555) 123-4567",
    "resume_path": "/path/to/resume.pdf",
    "work_authorization": "US Citizen",
    "willing_to_relocate": True,
    "years_experience": 5,
    "education": "Bachelor's",
    "salary_expectation": None,  # or specific number
}
```

### Agent Task Format
```
Task: Apply to 10 junior AI engineering jobs on LinkedIn

Context:
- Resume: [user_context.resume_path]
- Generate cover letters: Yes
- Skip external applications: Yes
- Max applications: 10
```
```
