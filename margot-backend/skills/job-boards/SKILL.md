---
name: job-boards
description: Job board automation for Indeed, Glassdoor, Monster, and general job search sites (excluding LinkedIn)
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
  - search jobs on indeed
  - find jobs
  - job search
  - apply for job
  - browse jobs
  - job listing
  - career page
domains:
  - indeed.com
  - glassdoor.com
  - monster.com
  - dice.com
  - ziprecruiter.com
url_patterns:
  - /jobs**
  - /job/**
  - /viewjob**
  - /careers**
tags:
  - jobs
  - employment
  - career
  - job-search
  - application
max_context_tokens: 1400
allowed_tools:
  - browser_navigate
  - browser_click
  - browser_type
  - browser_press_key
  - browser_select_option
  - browser_snapshot
  - browser_wait_for
force_inject: false
available_only: false
slash_commands:
  - job-boards

---

# Job Board Automation (Non-LinkedIn)

## Indeed

**URL**: `https://www.indeed.com`

### Searching
1. "What" field: job title, keywords, or company name
2. "Where" field: city, state, or "Remote"
3. Click "Find Jobs" or press Enter
4. Results page: job cards with title, company, location, salary (if listed), snippet

### Filtering
- Date posted: Last 24 hours, Last 3 days, Last 7 days, Last 14 days
- Job type: Full-time, Part-time, Contract, Temporary, Internship
- Salary estimate: range filters
- Experience level: Entry, Mid, Senior
- Remote: remote-only toggle
- Company: filter by specific company

### Applying
- Click job title to view full description
- "Apply Now" button: may redirect to company's ATS (Applicant Tracking System)
- "Indeed Apply" (Easy Apply): fill out within Indeed's interface
- External applications redirect to the company's career page

### Gotchas
- Indeed shows sponsored/promoted listings at the top — these are paid ads
- "Easy Apply" vs external: Easy Apply stays on Indeed; external links go to company sites
- Some job listings are aggregated from other sites and may be outdated
- Pop-up asking to create/upload resume on first application
- Salary estimates shown by Indeed may not match the actual posting

## Glassdoor

**URL**: `https://www.glassdoor.com`

### Searching
- Similar to Indeed: job title/keyword + location
- Results show company ratings alongside job listings
- "Easy Apply" available for some listings

### Special Features
- Company reviews and ratings integrated with job listings
- Salary estimates and reported salaries
- Interview experience reports

### Gotchas
- Glassdoor has a paywall for some content — may require creating a free account
- "Contribute to see" prompts ask you to leave a review to view content
- Login wall is aggressive — may interrupt browsing

## General Job Board Patterns

### Job Search Flow
1. Navigate to the job board
2. Enter job title/keywords in the search field
3. Enter location or select "Remote"
4. Click search
5. Apply filters (date posted, job type, salary, experience level)
6. Browse results — click job titles to view full descriptions
7. Save interesting jobs or apply directly

### Application Forms (ATS Systems)
Common ATS platforms (Greenhouse, Lever, Workday, iCIMS, Taleo):
- Multi-page application forms
- Resume upload (usually required — PDF or Word format)
- Cover letter (optional or required text area)
- Personal info: name, email, phone, address
- Work authorization questions
- Voluntary demographic questions (EEO — optional)
- Custom screening questions (yes/no, multiple choice, or free text)

### Gotchas
- **External ATS redirects**: Clicking "Apply" often leaves the job board entirely
- **Account required**: Most ATS systems require creating an account to apply
- **Resume parsing**: Uploaded resumes are auto-parsed into form fields — verify the parsed data is correct
- **Session timeouts**: Long application forms may time out — complete forms promptly
- **Duplicate detection**: Some ATS systems warn if you've already applied to the same company
- **Required fields**: Forms have many required fields — look for asterisks (*) or red indicators
- **Application confirmation**: Look for "Application submitted" or confirmation email as success indicator

## Tips

- Use job board search URLs with parameters for direct navigation: `indeed.com/jobs?q=python+developer&l=remote`
- Sort by "Date posted" to see the newest listings first
- Save job URLs or IDs for tracking applications
- Check company career pages directly — some positions are only posted there
- For remote job searches, also try: We Work Remotely, Remote.co, FlexJobs
- If the application process is multi-step with complex forms, notify the user that manual intervention may be needed for certain fields
