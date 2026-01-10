# BROWSER-005: Browser Skills Framework & LinkedIn MVP

**Status:** 🔴 Not Started  
**Priority:** P0 - Critical  
**Effort:** 1-2 days  
**Dependencies:** BROWSER-004 ✅
**Branch:** main

---

## Problem

Browser Agent can mechanically interact with pages but lacks **domain knowledge**:

1. **Site-specific patterns**: LinkedIn's search button must be clicked (Enter doesn't work)
2. **Multi-step workflows**: Easy Apply has 4+ pages with different fields
3. **Long-horizon tasks**: "Apply to 10 jobs" requires loops, state tracking, resume upload
4. **Context needs**: Cover letters require reading the job description + user's resume

**Current failure**: Agent typed search query but didn't know to click the Search button.

---

## Solution: Browser Skills Framework

Skills are markdown files that give the agent site-specific knowledge and workflows.

```
┌──────────────────────────────────────────────────────────────────────────┐
│                         BROWSER AGENT                                     │
│                                                                           │
│  Task: "Apply for AI engineer jobs on LinkedIn using my resume"          │
│                                                                           │
│  1. SKILL MATCH → linkedin_job_application.md                            │
│  2. LOAD SKILL → Inject site knowledge into prompts                      │
│  3. GET CONTEXT → Load resume from ~/Desktop/AI Docs/resume.pdf          │
│  4. EXECUTE WORKFLOW → Follow skill's multi-step process                 │
│  5. LOOP → Repeat for N jobs with state tracking                         │
└──────────────────────────────────────────────────────────────────────────┘
```

---

## Architecture

### File Structure

```
margot-backend/app/services/browser_control/
├── agent.py                    # Update: skill loading, increased iterations
├── skills/
│   ├── __init__.py
│   ├── loader.py               # Skill matching and loading
│   ├── linkedin_jobs.md        # MVP: LinkedIn job application
│   └── README.md               # How to write skills
├── prompts.py                  # Update: inject skill context
└── file_handler.py             # NEW: Get files from Desktop Commander
```

### Components

#### 1. Skill Loader (`skills/loader.py`)

```python
"""
Browser Skill Loader

Matches tasks to relevant skills and loads them for the agent.
"""

import os
import re
from pathlib import Path
from typing import Optional

SKILLS_DIR = Path(__file__).parent


class SkillLoader:
    """Load and match browser skills to tasks."""
    
    def __init__(self):
        self.skills = self._discover_skills()
    
    def _discover_skills(self) -> dict[str, dict]:
        """Find all .md skill files and parse their metadata."""
        skills = {}
        for file in SKILLS_DIR.glob("*.md"):
            if file.name == "README.md":
                continue
            content = file.read_text()
            skills[file.stem] = {
                "path": file,
                "content": content,
                "triggers": self._extract_triggers(content)
            }
        return skills
    
    def _extract_triggers(self, content: str) -> list[str]:
        """Extract trigger keywords from skill file."""
        # Look for ## Trigger section
        match = re.search(r'## Trigger\s*\n(.*?)(?=\n##|\Z)', content, re.DOTALL)
        if match:
            # Extract keywords/phrases
            triggers = re.findall(r'["\']([^"\']+)["\']', match.group(1))
            return [t.lower() for t in triggers]
        return []
    
    def match_skill(self, task: str) -> Optional[str]:
        """Find the best matching skill for a task."""
        task_lower = task.lower()
        
        for skill_name, skill_data in self.skills.items():
            for trigger in skill_data["triggers"]:
                if trigger in task_lower:
                    return skill_name
        
        return None
    
    def load_skill(self, skill_name: str) -> Optional[str]:
        """Load skill content by name."""
        if skill_name in self.skills:
            return self.skills[skill_name]["content"]
        return None
    
    def get_skill_for_task(self, task: str) -> Optional[str]:
        """Match and load skill content for a task."""
        skill_name = self.match_skill(task)
        if skill_name:
            return self.load_skill(skill_name)
        return None


# Singleton
_loader: Optional[SkillLoader] = None

def get_skill_loader() -> SkillLoader:
    global _loader
    if _loader is None:
        _loader = SkillLoader()
    return _loader
```

#### 2. File Handler (`file_handler.py`)

```python
"""
File Handler for Browser Agent

Uses Desktop Commander to access local files (resume, documents)
and prepare them for browser upload.
"""

import base64
import logging
from pathlib import Path
from typing import Optional

from app.mcp.desktop_commander_client import get_desktop_commander_client

logger = logging.getLogger(__name__)


class BrowserFileHandler:
    """Handle file operations for browser automation."""
    
    async def get_file_for_upload(self, file_path: str) -> Optional[dict]:
        """
        Get a file from the local filesystem for browser upload.
        
        Args:
            file_path: Path to file (can use ~ for home directory)
            
        Returns:
            {
                "path": "/absolute/path/to/file",
                "name": "resume.pdf",
                "content_base64": "...",  # For injection if needed
                "mime_type": "application/pdf"
            }
        """
        # Expand ~ to home directory
        if file_path.startswith("~"):
            file_path = str(Path.home() / file_path[2:])
        
        # Use Desktop Commander to read the file
        dc = await get_desktop_commander_client()
        
        try:
            # First check if file exists
            result = await dc.call_tool("get_file_info", {"path": file_path})
            if not result.get("success"):
                logger.error(f"File not found: {file_path}")
                return None
            
            file_info = result.get("result", {})
            
            # Read file content for potential base64 encoding
            read_result = await dc.call_tool("read_file", {"path": file_path})
            
            # Determine mime type
            ext = Path(file_path).suffix.lower()
            mime_types = {
                ".pdf": "application/pdf",
                ".doc": "application/msword",
                ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                ".txt": "text/plain",
            }
            
            return {
                "path": file_path,
                "name": Path(file_path).name,
                "size": file_info.get("size"),
                "mime_type": mime_types.get(ext, "application/octet-stream"),
                "exists": True
            }
            
        except Exception as e:
            logger.error(f"Failed to get file {file_path}: {e}")
            return None
    
    async def read_document_text(self, file_path: str) -> Optional[str]:
        """
        Read text content from a document (PDF, DOCX, TXT).
        
        For PDFs, uses Desktop Commander's PDF reading capability.
        """
        dc = await get_desktop_commander_client()
        
        try:
            result = await dc.call_tool("read_file", {"path": file_path})
            if result.get("success"):
                return result.get("content", "")
        except Exception as e:
            logger.error(f"Failed to read document {file_path}: {e}")
        
        return None
    
    async def find_resume(self, search_paths: list[str] = None) -> Optional[str]:
        """
        Find user's resume in common locations.
        
        Args:
            search_paths: Paths to search (defaults to common locations)
            
        Returns:
            Path to resume file if found
        """
        if search_paths is None:
            search_paths = [
                "~/Desktop/AI Docs",
                "~/Desktop",
                "~/Documents",
                "~/Downloads",
            ]
        
        dc = await get_desktop_commander_client()
        
        for search_path in search_paths:
            expanded = str(Path.home() / search_path[2:]) if search_path.startswith("~") else search_path
            
            try:
                result = await dc.call_tool("list_directory", {"path": expanded})
                if result.get("success"):
                    files = result.get("files", [])
                    for f in files:
                        name_lower = f.get("name", "").lower()
                        if "resume" in name_lower or "cv" in name_lower:
                            if name_lower.endswith((".pdf", ".docx", ".doc")):
                                return str(Path(expanded) / f["name"])
            except:
                continue
        
        return None


# Singleton
_handler: Optional[BrowserFileHandler] = None

async def get_file_handler() -> BrowserFileHandler:
    global _handler
    if _handler is None:
        _handler = BrowserFileHandler()
    return _handler
```

#### 3. LinkedIn Jobs Skill (`skills/linkedin_jobs.md`)

```markdown
# Skill: LinkedIn Job Application

## Trigger
Tasks containing: "linkedin job", "apply for jobs on linkedin", "linkedin application", 
"apply on linkedin", "job search linkedin", "linkedin easy apply"

## Overview
This skill handles searching for jobs on LinkedIn and submitting applications via Easy Apply.

---

## Site Knowledge

### URLs
- Jobs page: https://www.linkedin.com/jobs/
- Search results: https://www.linkedin.com/jobs/search/?keywords={query}

### Authentication
- Must be logged into LinkedIn first
- If login wall appears, look for "Sign in" button
- Google OAuth or email/password login

---

## Search Flow

### Step 1: Navigate to Jobs
- Go directly to: https://www.linkedin.com/jobs/
- This skips the homepage and saves time

### Step 2: Enter Search Query
- Search input selector: Look for textbox with "Search by title, skill, or company"
- Type the job title/keywords

### Step 3: Submit Search
⚠️ **CRITICAL**: LinkedIn's search requires CLICKING the search button!
- Look for button labeled "Search" near the search input
- Pressing Enter may not work reliably
- The search button may show as a magnifying glass icon

### Step 4: Verify Results
- Wait for results to load
- Look for text like "X jobs" or job listing cards
- Results appear in a scrollable list on the left

---

## Application Flow (Easy Apply)

### Identifying Easy Apply Jobs
- Jobs with "Easy Apply" have a blue "Easy Apply" button
- Jobs without it show "Apply" which redirects to external site
- For MVP: Skip external applications, focus on Easy Apply

### Easy Apply Modal Flow

**Page 1: Contact Info**
- Usually pre-filled from LinkedIn profile
- Fields: Email, Phone, Location
- Click "Next" to continue

**Page 2: Resume**
- Option A: Select previously uploaded resume (thumbnails shown)
- Option B: Upload new resume
  - Click "Upload resume" button
  - File input appears - use the resume file path
  - Supported formats: PDF, DOC, DOCX
- Click "Next" to continue

**Page 3: Additional Questions (varies by job)**
- May ask: Years of experience, Work authorization, etc.
- Text inputs, dropdowns, or radio buttons
- Answer based on user's profile/context
- Click "Next" to continue

**Page 4: Cover Letter (if required)**
- Some jobs require a cover letter
- Text area for cover letter content
- Generate based on:
  - Job description (extract from listing)
  - User's resume/skills
  - Company info
- Click "Next" or "Review" to continue

**Page 5: Review & Submit**
- Review application details
- Click "Submit application" button
- Wait for confirmation

### Success Indicators
- "Application submitted" message
- Confirmation modal/toast
- Job card shows "Applied" status

---

## Workflow: Apply to Multiple Jobs

```
INPUT: 
  - search_query: "junior AI engineer"
  - target_count: 10
  - resume_path: "~/Desktop/AI Docs/resume.pdf"

PROCESS:
  1. Navigate to LinkedIn Jobs
  2. Search for {search_query}
  3. Initialize: applied_count = 0, skipped_count = 0
  
  4. FOR EACH job in results WHILE applied_count < target_count:
     
     a. Click on job listing to view details
     
     b. CHECK: Is "Easy Apply" button present?
        - NO → Log as skipped, continue to next job
        - YES → Continue to step c
     
     c. Click "Easy Apply" button
     
     d. HANDLE MODAL PAGES:
        - Contact info: Verify/fill, click Next
        - Resume: Select existing or upload from {resume_path}
        - Questions: Answer based on context
        - Cover letter: Generate if required
        - Review: Click Submit
     
     e. VERIFY: Application submitted successfully?
        - YES → applied_count += 1, log success
        - NO → Log failure, continue
     
     f. Close modal, return to search results
     
     g. WAIT: 30-60 seconds (avoid rate limiting)
     
     h. SCROLL: If needed, scroll to load more jobs
  
  5. RETURN: {
       "applied": applied_count,
       "skipped": skipped_count,
       "jobs": [list of job details]
     }
```

---

## Cover Letter Generation

When a job requires a cover letter, generate one using:

### Inputs
1. **Job Description**: Extract from the job listing panel
2. **User's Resume**: Read from the provided resume file
3. **Company Name**: Extract from job listing
4. **Job Title**: Extract from job listing

### Template Structure
```
Dear Hiring Manager,

[Opening: Express interest in {job_title} at {company}]

[Body 1: Highlight relevant experience from resume that matches job requirements]

[Body 2: Specific skills/achievements that align with job description]

[Closing: Express enthusiasm, mention availability]

Sincerely,
{user_name}
```

### Guidelines
- Keep under 300 words
- Be specific to the job, not generic
- Reference 2-3 key requirements from the job description
- Include 1-2 quantifiable achievements if available

---

## Error Handling

### Login Required
- If redirected to login page, pause and notify user
- Or attempt login if credentials available

### Application Limit
- LinkedIn may limit applications per day
- If "You've reached your application limit" appears, stop and report

### Missing Required Fields
- If a required field can't be filled, skip the job
- Log which field was problematic

### Network/Loading Issues
- If page doesn't load within 10 seconds, retry once
- If still failing, skip and continue

### Captcha
- If captcha appears, pause and flag for human intervention
- Future: Use Claude vision for captcha solving

---

## Required Context

The agent needs these inputs:
- `resume_path`: Path to user's resume file
- `search_query`: Job search keywords
- `target_count`: Number of jobs to apply to (default: 10)
- `location`: Optional location filter
- `user_name`: For cover letter signature

---

## Iteration Limits

This workflow requires many steps per application:
- ~5-10 steps per job application
- 10 applications = 50-100 steps

**Recommended max_steps: 75** (enough for ~7-10 applications with buffer)

---

## Checkpoints

After each successful application, log:
```json
{
  "job_title": "Junior AI Engineer",
  "company": "TechCorp",
  "job_url": "https://linkedin.com/jobs/view/123456",
  "status": "applied",
  "timestamp": "2025-01-06T10:30:00Z",
  "cover_letter_generated": true
}
```

This allows resuming if interrupted.
```

---

## Agent Updates

### Update `agent.py`

```python
# Add to BrowserAgent.__init__
def __init__(
    self,
    max_steps: int = 75,  # Increased from 30 for long-horizon tasks
    max_retries_per_step: int = 3,
    model: str = "x-ai/grok-4.1-fast"
):
    # ... existing code ...
    
    # Skill system
    from .skills.loader import get_skill_loader
    self.skill_loader = get_skill_loader()
    self.active_skill = None
    
    # File handler for resume/document access
    from .file_handler import get_file_handler
    self.file_handler = None  # Lazy init


async def run(self, task: str, on_step: Optional[Callable] = None, context: dict = None) -> dict:
    """
    Execute a browser task.
    
    Args:
        task: What to accomplish
        on_step: Progress callback
        context: Additional context (resume_path, user_name, etc.)
    """
    # Load relevant skill
    self.active_skill = self.skill_loader.get_skill_for_task(task)
    if self.active_skill:
        logger.info(f"[BROWSER] Loaded skill for task")
    
    # Get file handler if we might need files
    if context and context.get("resume_path"):
        self.file_handler = await get_file_handler()
        # Verify resume exists
        resume_info = await self.file_handler.get_file_for_upload(context["resume_path"])
        if not resume_info:
            return {
                "success": False,
                "error": f"Resume not found: {context['resume_path']}"
            }
        context["resume_info"] = resume_info
        
        # Read resume text for cover letter generation
        resume_text = await self.file_handler.read_document_text(context["resume_path"])
        if resume_text:
            context["resume_text"] = resume_text
    
    # ... rest of existing run() method, but pass skill and context to prompts
```

### Update `prompts.py`

```python
def get_step_execution_prompt(skill_content: str = None, context: dict = None) -> str:
    """Get step execution prompt with optional skill knowledge."""
    
    base_prompt = STEP_EXECUTION_PROMPT
    
    if skill_content:
        base_prompt += f"""

---

## SKILL KNOWLEDGE

You have domain-specific knowledge for this task:

{skill_content}

Use this knowledge to make better decisions about selectors, workflows, and site-specific behaviors.
"""
    
    if context:
        if context.get("resume_path"):
            base_prompt += f"""

## USER CONTEXT

- Resume file: {context['resume_path']}
- Resume is available for upload when needed
"""
        if context.get("resume_text"):
            # Include truncated resume for cover letter generation
            resume_preview = context["resume_text"][:2000]
            base_prompt += f"""
- Resume content (for cover letter generation):
{resume_preview}
"""
    
    return base_prompt
```

---

## Tool Handler Updates

### Update `browser_control.py`

```python
BROWSER_CONTROL_TOOL = {
    "type": "function",
    "function": {
        "name": "browser_control",
        "description": """Control the web browser to complete a task.

USE THIS WHEN:
- User asks to do something on a website
- User says [BROWSER CONTROL MODE]
- Tasks involving web pages, forms, social media posts, job applications
- Multi-step web workflows that need observation between steps

The browser agent has SKILLS for specific sites:
- LinkedIn job search and Easy Apply
- (more skills can be added)

For job applications, you can provide:
- resume_path: Path to user's resume (e.g., "~/Desktop/AI Docs/resume.pdf")
- target_count: Number of jobs to apply to (default: 10)

EXAMPLES:
- "Apply for AI engineer jobs on LinkedIn using my resume from ~/Desktop/AI Docs/resume.pdf"
- "Search LinkedIn for junior developer jobs and apply to 5"
- "Go to linkedin.com and apply for data scientist positions"
""",
        "parameters": {
            "type": "object",
            "properties": {
                "task": {
                    "type": "string",
                    "description": "What to accomplish in the browser. Be specific about the goal."
                },
                "resume_path": {
                    "type": "string",
                    "description": "Path to resume file for job applications (e.g., ~/Desktop/AI Docs/resume.pdf)"
                },
                "target_count": {
                    "type": "integer",
                    "description": "Number of jobs to apply to (for job application tasks)",
                    "default": 10
                },
                "max_steps": {
                    "type": "integer",
                    "description": "Maximum iterations (default 75 for long tasks)",
                    "default": 75
                }
            },
            "required": ["task"]
        }
    }
}


async def handle_browser_control(
    task: str,
    resume_path: str = None,
    target_count: int = 10,
    max_steps: int = 75,
    on_step: Optional[Callable] = None
) -> dict:
    """Handle browser control with context."""
    
    context = {}
    if resume_path:
        context["resume_path"] = resume_path
        context["target_count"] = target_count
    
    agent = BrowserAgent(max_steps=max_steps)
    return await agent.run(task, on_step=on_step, context=context)
```

---

## Testing Plan

### Test 1: Skill Loading
```python
# Verify skill matches task
loader = get_skill_loader()
assert loader.match_skill("apply for jobs on linkedin") == "linkedin_jobs"
assert loader.match_skill("search google") is None  # No skill yet
```

### Test 2: Resume Access
```python
# Verify file handler can find resume
handler = await get_file_handler()
resume = await handler.find_resume()
assert resume is not None
assert resume.endswith(".pdf")
```

### Test 3: LinkedIn Search (with skill)
```
[BROWSER CONTROL MODE] Go to LinkedIn jobs and search for "junior AI engineer"

Expected:
- Skill loaded: linkedin_jobs
- Navigates to linkedin.com/jobs
- Types search query
- CLICKS search button (skill knowledge)
- Waits for results
```

### Test 4: Full Application Flow
```
[BROWSER CONTROL MODE] Apply for AI engineer jobs on LinkedIn using my resume from ~/Desktop/AI Docs/resume.pdf. Apply to 3 jobs.

Expected:
- Loads linkedin_jobs skill
- Loads resume from Desktop Commander
- Searches for jobs
- Completes 3 Easy Apply applications
- Generates cover letters if required
- Returns summary of applications
```

---

## Implementation Checklist

### Phase 1: Framework
- [ ] Create `skills/` directory structure
- [ ] Implement `skills/loader.py` - skill matching
- [ ] Implement `file_handler.py` - Desktop Commander integration
- [ ] Update `agent.py` - skill loading, increased max_steps (75)
- [ ] Update `prompts.py` - inject skill context
- [ ] Update tool handler with new parameters

### Phase 2: LinkedIn Skill
- [ ] Create `skills/linkedin_jobs.md`
- [ ] Test search flow (with click Search button fix)
- [ ] Test Easy Apply modal navigation
- [ ] Test resume upload via file input
- [ ] Test cover letter generation

### Phase 3: Integration Testing
- [ ] End-to-end: Search and apply to 1 job
- [ ] End-to-end: Apply to 3 jobs with resume
- [ ] Error handling: No Easy Apply available
- [ ] Error handling: Required fields missing

### Phase 4: Future Enhancements (separate tickets)
- [ ] Claude vision for captcha solving
- [ ] More skills: Twitter, Google, Amazon
- [ ] Skill editor in UI
- [ ] Application history/tracking

---

## Success Criteria

- [ ] Browser agent loads relevant skill based on task
- [ ] LinkedIn search clicks the Search button (not just Enter)
- [ ] Resume can be uploaded from local filesystem
- [ ] Cover letters are generated using job description + resume
- [ ] Agent can complete 3+ job applications in one run
- [ ] Progress is tracked and reported (applied: 3, skipped: 2)
- [ ] max_steps increased to 75 for long-horizon tasks

---

## Future: Captcha Handling

For captchas, we'll need a specialized subagent:

```python
# Future: captcha_handler.py
async def solve_captcha(screenshot: bytes) -> str:
    """
    Use Claude vision to solve captcha.
    
    1. Take screenshot of captcha
    2. Send to Claude Sonnet with vision
    3. Get solution (text or click coordinates)
    4. Return to browser agent
    """
    # This will be a separate ticket
    pass
```

---

## Files to Create/Modify

**New files:**
- `app/services/browser_control/skills/__init__.py`
- `app/services/browser_control/skills/loader.py`
- `app/services/browser_control/skills/linkedin_jobs.md`
- `app/services/browser_control/skills/README.md`
- `app/services/browser_control/file_handler.py`

**Modified files:**
- `app/services/browser_control/agent.py` - skill loading, max_steps=75
- `app/services/browser_control/prompts.py` - skill injection
- `app/mcp/tools/browser_control.py` - new parameters
- `computer-use/STATUS.md` - add this ticket

---

## Notes

- **Branch**: main (merged)
- **Dependencies**: Desktop Commander MCP must be running for file access
- **Resume location**: User specified `~/Desktop/AI Docs/` as default
- **Rate limiting**: 30-60s between applications to avoid LinkedIn detection
