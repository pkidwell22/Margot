# Skill: LinkedIn Job Application

## Overview
This skill provides detailed knowledge for searching jobs on LinkedIn and submitting applications via Easy Apply.

---

## Site Knowledge

### URLs
- Jobs home: https://www.linkedin.com/jobs/
- Direct search: https://www.linkedin.com/jobs/search/?keywords={query}

### Authentication
- Must be logged into LinkedIn
- If you see "Sign in" or login form, the user needs to authenticate first

---

## Search Flow

### Step 1: Navigate
Go directly to `https://www.linkedin.com/jobs/` - this skips the homepage.

### Step 2: Enter Search Query
- Look for textbox with placeholder like "Search by title, skill, or company"
- May also say "Describe the job you want"
- Type the job keywords

### Step 3: Submit Search
**CRITICAL**: Try these methods IN ORDER:
1. **First**: Press Enter key after typing (usually works)
2. **If Enter fails**: Click the Search button (magnifying glass icon)
3. **If click fails**: Tab to button, then press Enter

The search is successful when:
- URL changes to include "keywords=" parameter
- Job results appear in the list

### Step 4: Verify Results
- Wait for results to load
- Look for job cards or "X jobs" count
- Results appear in a scrollable list

---

## Application Flow (Easy Apply)

### Identifying Easy Apply Jobs
- Look for the **Easy Apply button** in the job details pane (usually blue/highlighted)
- Easy Apply appears as a **button** with nested text "Easy Apply" inside it
- Click the **button ref** that wraps the Easy Apply text (not the nested generic text itself)
- Ignore generic "Easy Apply" badges in the job list (not actionable)
- Jobs without Easy Apply show just "Apply" - these redirect externally
- For automated applications, focus on Easy Apply jobs

### Easy Apply Modal Pages

**Page 1: Contact Info**
- Usually pre-filled from LinkedIn profile
- Fields: Email, Phone, Location
- Click "Next" button to continue

**Page 2: Resume**
**IMPORTANT**: Do NOT change the resume selection if one is already selected!

1. Check if a resume is already selected (highlighted border, checkmark, or "Selected" indicator)
2. If already selected: Just click "Next" - do NOT click any resume thumbnails
3. Only if NO resume is selected: Click the first/most recent resume thumbnail
4. Only use "Upload resume" if specifically instructed by user
- Supported: PDF, DOC, DOCX
- After verifying selection, click "Next"

**Page 3: Additional Questions (varies)**
- May include: Years of experience, work authorization, salary expectations
- Answer based on user context
- Click "Next"

**Page 4: Cover Letter (if required)**
- Some jobs require a cover letter
- Text area for entering cover letter content
- Generate based on job description + user resume
- Click "Next" or "Review"

**Page 5: Review & Submit**
- Final review screen
- Click "Submit application" button
- Wait for confirmation message

### Success Indicators
- "Application submitted" or similar message
- Confirmation toast/modal
- Job card may show "Applied" badge

---

## Common Issues & Solutions

### Search Button Not Working
- Don't rely on Enter key
- Find and click the actual Search button
- May be icon-only (magnifying glass)

### Login Wall
- If redirected to login, the user isn't authenticated
- Cannot proceed without login
- Report that login is required

### "You've reached your application limit"
- LinkedIn limits daily applications
- Stop and report this to user

### Easy Apply Not Available
- Some jobs only have external "Apply" button
- Skip these for automated applications
- Log as "skipped - external application"

### Required Fields Missing
- If a required field can't be filled, skip the job
- Common blockers: work authorization questions, specific certifications

---

## Cover Letter Generation

When a job requires a cover letter:

### Extract from job listing:
- Job title
- Company name
- Key requirements/skills mentioned
- Any specific asks

### Template structure:
```
Dear Hiring Manager,

[Express interest in {job_title} at {company}]

[2-3 sentences connecting user's experience to job requirements]

[1-2 specific achievements or skills that match the role]

[Closing with enthusiasm and availability]

Best regards,
{user_name}
```

Keep under 250 words. Be specific to the job, not generic.

---

## Multi-Job Application Workflow

When applying to multiple jobs:
```
1. Search for jobs
2. For each job listing:
   a. Click to view details
   b. Check for "Easy Apply" button
   c. If Easy Apply exists:
      - Click Easy Apply
      - Complete all modal pages
      - Submit application
      - Log success
   d. If no Easy Apply:
      - Log as skipped
   e. Wait 30-60 seconds (rate limiting)
   f. Return to search results
   g. Scroll if needed to load more jobs
3. Continue until target count reached or no more jobs
```

---

## Rate Limiting

- Wait 30-60 seconds between applications
- LinkedIn may flag rapid applications
- If you see any warnings about unusual activity, stop immediately

---

## Element Reference Hints

Common element patterns on LinkedIn Jobs:

- Search input: `textbox` with "Search" or "Describe" in name
- Search button: `button` with "Search" text or near search input
- Job cards: `listitem` elements in results
- Easy Apply button: `button` containing "Easy Apply"
- Modal navigation: `button` with "Next" or "Submit"
- Close modal: `button` with "Dismiss" or X icon

---

## Reliability Notes (BROWSER-007)

### Verification Checkpoints

After each major action, verify it worked:

| Action | How to Verify |
|--------|---------------|
| Navigate to /jobs/ | URL contains "linkedin.com/jobs" |
| Type search query | Query text appears in search input |
| Submit search | URL changes to include "keywords=" OR results appear |
| Click job listing | Job details panel appears on right |
| Click Easy Apply | Modal appears with application form |

### Common Failure Patterns

1. **Navigation loop**: Agent keeps navigating to /jobs/ even when already there
   - FIX: Check URL before navigating, if already on /jobs/ mark step complete

2. **Click has no effect**: Search button click succeeds but nothing happens
   - FIX: Try Enter key in search field instead

3. **Wrong element ref**: Element refs change between page loads
   - FIX: Use semantic selectors like "textbox with placeholder 'Search'" not just ref numbers

### Loop Prevention

If you find yourself doing the same action 3+ times:
- STOP and reassess
- Check if the step goal is already achieved
- Try an alternative approach
- Mark step complete if goal is met, even if action didn't "feel" successful
