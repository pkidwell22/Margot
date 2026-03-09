---
name: linkedin-apply
description: Complete LinkedIn Easy Apply workflows including resume handling, cover letters, and screening questions
agent_types: [browser]
triggers:
  - apply to jobs
  - job application
  - easy apply
  - submit application
  - apply for job
  - linkedin apply
  - apply on linkedin
domains:
  - linkedin.com
  - www.linkedin.com
url_patterns:
  - /jobs/*
  - /jobs/view/*
  - /jobs/search/*
allowed_tools:
  - browser_click
  - browser_type
  - browser_scroll
  - browser_navigate
  - browser_snapshot
  - browser_press_key
  - visual_click
  - generate_cover_letter
max_context_tokens: 1500
tags:
  - job-application
  - easy-apply
  - linkedin
  - cover-letter
success_criteria: Application submitted confirmation visible
browser:
  start_url: https://www.linkedin.com/jobs/
  selectors:
    job_list_item:
      role: listitem
      name_hint: "Job"
    easy_apply_button:
      role: button
      name: "Easy Apply"
      variants:
        - "Easy Apply"
        - "Easy Apply to apply"
    apply_button_external:
      role: button
      name: "Apply"
    job_title:
      role: heading
    search_box:
      role: textbox
      name_hint: "Search by title"
    next_button:
      role: button
      variants:
        - "Next"
        - "Review"
        - "Submit application"
  success_markers:
    - "Application submitted"
    - "Applied"
  failure_markers:
    - "You've reached the weekly limit"
    - "No longer accepting applications"
  anti_bot_markers:
    - "unusual activity"
    - "verify it's you"
    - "captcha"
  guardrails:
    - "Do not click Easy Apply badges in job cards"
    - "Stop if login wall or 2FA prompt appears"
    - "Skip external Apply-only roles"
  churn_strategy:
    - "Prefer role+name selectors when ref is unstable"
    - "Use visual_click if button not found after 2 attempts"
    - "If selectors fail, re-open job card and retry"
  login_handling:
    required: true
    action: "Stop and request user login"
slash_commands:
  - linkedin-apply

---

# Skill: LinkedIn Job Application (Full Workflow)

## Overview

Complete automation for LinkedIn job applications including search, Easy Apply, resume handling, cover letter generation, screening questions, and comprehensive edge case management.

**Use this skill for**: Multi-job application sessions, full Easy Apply workflows, jobs requiring cover letters or screening questions.

---

## Prerequisites

### User Context Required

Before starting applications, ensure you have:

```python
user_context = {
    "name": "User Name",
    "email": "user@example.com",
    "phone": "(555) 123-4567",
    "resume_path": "/path/to/resume.pdf",  # Or None if using LinkedIn resume
    "work_authorization": "US Citizen",     # Or "Visa holder", "Need sponsorship"
    "willing_to_relocate": True,
    "years_experience": 5,
    "education": "Bachelor's",              # "High School", "Bachelor's", "Master's", "PhD"
    "salary_expectation": None,             # Number or None for "Prefer not to say"
    "start_date": "2 weeks",                # "Immediately", "2 weeks", "1 month"
}
```

### Authentication

- **MUST** be logged into LinkedIn with active session
- If login wall appears: STOP and report to user immediately
- Cannot proceed without authentication

---

## Phase 1: Job Selection

### CRITICAL: Easy Apply Button Location

**The "Easy Apply" button is NOT visible in the job list/cards.**

```
LinkedIn Layout:
┌─────────────────────────────────────────────────────────────┐
│  LEFT SIDE: Job List          │  RIGHT SIDE: Details Panel  │
│  ┌─────────────────────────┐  │  ┌───────────────────────┐  │
│  │ Job Card 1              │  │  │ Job Title             │  │
│  │ (shows "Easy Apply"     │  │  │ Company Name          │  │
│  │  BADGE - NOT clickable) │  │  │                       │  │
│  ├─────────────────────────┤  │  │ [Easy Apply Button]   │  │
│  │ Job Card 2              │  │  │ ← CLICK THIS BUTTON!  │  │
│  │ (BADGE - NOT clickable) │  │  │                       │  │
│  ├─────────────────────────┤  │  │ Job Description...    │  │
│  │ Job Card 3              │  │  │                       │  │
│  └─────────────────────────┘  │  └───────────────────────┘  │
└─────────────────────────────────────────────────────────────┘
```

### CRITICAL: Badge vs Button in Accessibility Tree

**THERE ARE TWO DIFFERENT "Easy Apply" ELEMENTS - ONLY ONE IS CLICKABLE:**

| Location | Element Type | Clickable? | Example in Accessibility Tree |
|----------|--------------|------------|-------------------------------|
| Job Card (LEFT) | Badge/Label | **NO** | `StaticText "Easy Apply"` or `listitem "...Easy Apply..."` |
| Details Panel (RIGHT) | **Button** | **YES** | `button "Easy Apply"` |

**HOW TO IDENTIFY THE CORRECT ELEMENT:**

```
✗ WRONG (badge on job card - do NOT click):
  - StaticText "Easy Apply" [ref=xyz]
  - listitem "... Easy Apply ..." [ref=abc]
  - Any element in a job card/listitem containing "Easy Apply"

✓ CORRECT (button in details panel - click THIS):
  - button "Easy Apply" [ref=def]
  - button "Easy Apply to AI Engineer at Company" [ref=ghi]
```

**BEFORE CLICKING ANY "Easy Apply" ELEMENT:**
1. Check if it's a `button` element type (not StaticText, not listitem)
2. Verify it's in the details panel area (not the job list)
3. If you can't find a `button` type element, scroll down to load more of the details panel

YOU MUST:
1. FIRST click on a job card in the LEFT list
2. THEN look for `button "Easy Apply"` in the RIGHT details panel
3. The button appears AFTER clicking the job card
4. IGNORE any "Easy Apply" text on job cards - those are badges, not buttons

### Step-by-Step Job Selection

```
1. After search results load, look for job cards/listings in the LEFT panel
   - Job cards are usually listitem or article elements
   - They show job title, company, location

2. CLICK on a job card (any matching job title)
   - This loads the job details in the RIGHT panel
   - Wait for details panel to load

3. NOW look for "Easy Apply" button in the details panel:
   - Blue/highlighted button
   - Text contains "Easy Apply" (not just "Apply")
   - Usually near the top of the details panel

4. If button says only "Apply" (not "Easy Apply"):
   - This redirects externally
   - Go back to step 2, click NEXT job card
   - Log: "Skipped - External application"
```

### Pre-Application Checks

Before clicking Easy Apply, verify in the details panel:

| Check | What to Look For | Action if Found |
|-------|------------------|-----------------|
| Already Applied | "Applied" badge, "You applied on [date]" | Click next job card |
| Job Closed | "No longer accepting applications" | Click next job card |
| External Only | "Apply" button (not "Easy Apply") | Click next job card |

---

## Phase 2: Easy Apply Modal

### Modal Structure

Easy Apply modals have 1-7 pages depending on employer requirements. Progress indicator shows "Step X of Y".

### Page Detection

Identify current page by heading text:

| Heading Contains | Page Type |
|-----------------|-----------|
| "Contact info" | Contact page |
| "Resume" | Resume page |
| "Additional" or "Questions" | Screening questions |
| "Cover letter" | Cover letter page |
| "Review" | Final review page |
| "Work experience" | Experience details |
| "Education" | Education details |

### Page 1: Contact Info

Usually pre-filled from LinkedIn profile.

```
Fields to verify/fill:
- Email: Should show user's email (usually read-only)
- Phone: Enter if empty, format: (XXX) XXX-XXXX or +1XXXXXXXXXX
- Country code: Select from dropdown if phone field is split
- Location: May need to confirm city/state

Action: Click "Next" button (bottom right of modal)
```

### Page 2: Resume

**CRITICAL: Do NOT change the resume if one is already selected!**

LinkedIn remembers your default resume. If a resume is already selected, just proceed.

**A) Resume Already Selected (MOST COMMON):**
```
1. Look for resume thumbnails/cards
2. Check if one is ALREADY SELECTED:
   - Highlighted border (blue/green outline)
   - Checkmark icon visible
   - "Selected" text indicator
   - Different background color than other options
3. If a resume IS already selected:
   - DO NOT click any resume thumbnail
   - Just click "Next" button immediately
4. Proceed to next page
```

**B) No Resume Selected (RARE):**
```
1. Only if NO resume shows selection indicator
2. Click the FIRST/most recent resume thumbnail
3. Verify it becomes selected
4. Click "Next"
```

### Page 3: Screening Questions

Common question types and how to answer:

**Numeric Input:**
```
- "Years of experience with [skill]": Enter number from user_context
- "Expected salary": Enter number or leave blank
```

**Radio Buttons (Yes/No):**
```
- "Are you authorized to work in [country]?":
  - "US Citizen" or "Green Card" → Yes
  - "Need sponsorship" → Check if "No" or "Yes, but need sponsorship"

- "Will you now or in the future require sponsorship?":
  - "US Citizen" or "Green Card" → No
  - "Need sponsorship" → Yes

- "Willing to relocate?": Use user_context.willing_to_relocate
```

**Dropdown Selects:**
```
- Education level: Match to user_context.education
- Start date availability: Match to user_context.start_date
- Experience level: Match to user_context.years_experience bracket
```

After answering all questions: Click "Next"

### Page 4: Cover Letter

Detection: Look for "Cover letter" heading + large text area

**If Cover Letter is Optional:**
- Check if there's a "Skip" option
- If user hasn't provided preference, skip
- If user wants cover letters, generate one

**If Cover Letter is Required:**

```
1. Extract from visible job listing:
   - Job title (from modal header or job card)
   - Company name
   - Key requirements (if visible in description)

2. Generate cover letter using the generate_cover_letter tool

3. Enter in text area:
   - Click text area to focus
   - Type the generated cover letter
   - Keep under 300 words

4. Click "Next"
```

---

## Cover Letter Generation

### AI-Powered Generation (BROWSER-011a)

Use the internal tool `generate_cover_letter` to create tailored cover letters:

```
1. When you detect a cover letter field in the Easy Apply modal
2. Call: generate_cover_letter (no parameters needed)
3. The tool automatically:
   - Extracts job details from current page
   - Loads user context (resume, achievements)
   - Uses Claude API with example letters for voice matching
   - Returns cover letter text (250 words max)
4. Type the returned text into the cover letter field
```

The generated cover letter will:
- Match the user's established writing voice
- Reference specific job requirements
- Include quantified achievements
- Be tailored to the company and role

### Fallback Template

If AI generation fails, use this template:

```
Dear Hiring Manager,

I am excited to apply for the {job_title} position at {company_name}. {opening_hook}

{experience_paragraph}

Key qualifications I bring:
- {skill_1}
- {skill_2}
- {achievement}

{closing}

Best regards,
{user_name}
```

---

## Page 5: Review & Submit

```
1. Scan review page for any flagged/missing items:
   - Red highlights or warning icons
   - "Required" labels on empty fields

2. If issues found:
   - Click "Back" to fix them
   - Or note and proceed if minor

3. Final submission:
   - Click "Submit application" button
   - Button may also say "Submit" or "Send application"

4. Wait for confirmation:
   - "Application submitted" message
   - "Your application was sent to [Company]"
   - Checkmark icon or success animation
   - Modal may close automatically
```

---

## Edge Cases & Recovery

### Edge Case 1: Already Applied

**Detection:**
- "Applied" badge on job card
- "You applied on [date]" in job details
- "Application submitted" indicator

**Action:**
```
- Skip to next job immediately
- Log: "Already applied to {job_title} at {company}"
- Do NOT click Easy Apply
```

### Edge Case 2: Application Limit Reached

**Detection:**
- Modal shows "You've reached your Easy Apply limit"
- "Try again tomorrow" or similar message
- "Application limit" in any error text

**Action:**
```
- STOP all applications immediately
- Close any open modals
- Report to user: "LinkedIn daily application limit reached. Applied to X jobs successfully."
- Return partial results
```

### Edge Case 3: Login Required

**Detection:**
- Redirect to login page (URL contains "login" or "signin")
- "Sign in" prompt/modal appears
- Session expired message

**Action:**
```
- STOP immediately
- Report: "LinkedIn session expired. Please log in and try again."
- Cannot proceed - save progress for resume later
```

### Edge Case 4: Job No Longer Available

**Detection:**
- "This job is no longer available"
- "This position has been filled"
- 404 error or empty job details
- "Job not found" message

**Action:**
```
- Skip to next job
- Log: "Job no longer available: {job_title}"
```

### Edge Case 5: Required Field Cannot Be Answered

**Detection:**
- Required field (*) with no valid answer
- Question asks for certification user doesn't have
- Disqualifying question (e.g., "Must have 10+ years" when user has 5)

**Action:**
```
- If answer would be disqualifying, consider skipping
- Log: "Skipped - Cannot meet requirement: {question}"
- Press Escape or click X to close modal
- Move to next job
```

### Edge Case 6: CAPTCHA or Security Check

**Detection:**
- CAPTCHA image or puzzle appears
- "Verify you're human"
- "Unusual activity detected"
- reCAPTCHA widget

**Action:**
```
- STOP immediately
- Report: "Security verification required. Please complete the CAPTCHA manually."
- Cannot bypass - requires human intervention
- Save progress for resume after verification
```

### Edge Case 7: Modal Stuck

**Detection:**
- Same modal content for 3+ action attempts
- No "Next" or "Submit" button visible
- Loading spinner stuck

**Action:**
```
1. Try pressing Escape key
2. Try clicking outside modal (overlay area)
3. Try clicking X/close button in modal header
4. If all fail: Refresh page
5. Skip this job, move to next
6. Log: "Modal stuck on {job_title}, skipped"
```

---

## Rate Limiting Strategy

### Timing Between Applications

```
- Minimum delay: 30 seconds
- Recommended delay: 45-60 seconds
- After 5 applications: 2-minute pause
- After 10 applications: 5-minute pause
- After 15 applications: Consider stopping for session
```

### Rate Warning Response

If any rate/limit warning appears:
```
1. STOP immediately
2. Close any modals
3. Report to user with count of successful applications
4. Do NOT retry for at least 1 hour
```

---

## Multi-Job Workflow

### Complete Flow

```
1. SETUP
   - Verify user context is complete
   - Check resume file exists (if path provided)
   - Navigate to LinkedIn Jobs

2. SEARCH
   - Enter search query
   - Submit and wait for results
   - Apply filters if specified

3. APPLY LOOP (for each job up to max_applications)

   a. SELECT JOB
      - Click job card to view details
      - Wait for details panel to load

   b. VALIDATE
      - Already applied? → Skip, log
      - No Easy Apply? → Skip, log
      - Job closed? → Skip, log

   c. OPEN MODAL
      - Click "Easy Apply" button
      - Wait for modal to fully load

   d. COMPLETE PAGES
      - Contact info → Verify/fill
      - Resume → Select or upload
      - Questions → Answer from context
      - Cover letter → Generate if required
      - Review → Check and submit

   e. CONFIRM
      - Wait for success message
      - Log successful application

   f. RATE LIMIT
      - Wait 45-60 seconds
      - Longer pause every 5 applications

   g. CONTINUE
      - Close modal if still open
      - Return to search results
      - Scroll down if needed for more jobs

4. FINISH
   - Return complete session log
   - Report summary to user
```

---

## Element Reference Guide

### Common Selectors

| Element | How to Find |
|---------|-------------|
| Job cards | `listitem` or `article` elements in results list |
| Job title | Heading or link within job card |
| Easy Apply button | `button` containing exact text "Easy Apply" |
| Apply button (external) | `button` containing just "Apply" |
| Modal | Dialog/modal with "Easy Apply" in header |
| Next button | `button` with text "Next" in modal |
| Submit button | `button` with "Submit" in modal |
| Close button | `button` with "Dismiss", "X", or close icon |
| Resume cards | Clickable elements with file icon + filename |
| Text inputs | `textbox` elements with label nearby |
| Radio buttons | `radio` elements, usually in groups |
| Dropdowns | `combobox` or `listbox` elements |

---

## Success Indicators

| Action | Success Indicator |
|--------|-------------------|
| Click job card | Details panel shows job info |
| Click Easy Apply | Modal appears with form |
| Complete modal page | Page changes (different heading) |
| Upload resume | Filename appears, progress completes |
| Submit application | "Application submitted" message |

---

## Failure Recovery

| Failure | Recovery Action |
|---------|----------------|
| Modal won't advance | Press Escape, skip to next job |
| Page timeout | Refresh, retry current job once |
| Element not found | Try alternative selector, then skip |
| Network error | Wait 10s, retry once, then skip |
| Unexpected error | Log error details, skip job, continue |

---

## Safety & Compliance

- Only apply to jobs user has explicitly requested
- Respect LinkedIn's terms of service
- Use reasonable delays between actions
- Stop immediately if rate-limited
- Never submit false information
- Accurately represent user's qualifications

---

## Version

**Skill Version**: 2.0 (Unified Skills Framework)
**Last Updated**: 2026-01-29
