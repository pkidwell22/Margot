# Browser Skills Framework

Skills are markdown files that provide domain-specific knowledge for browser automation.
They help the Browser Agent understand site-specific patterns, workflows, and context needs.

## Why Skills?

The Browser Agent can mechanically interact with pages but lacks domain knowledge:

1. **Site-specific patterns**: LinkedIn's search button must be clicked (Enter doesn't work)
2. **Multi-step workflows**: Easy Apply has 4+ pages with different fields
3. **Long-horizon tasks**: "Apply to 10 jobs" requires loops, state tracking, resume upload
4. **Context needs**: Cover letters require reading the job description + user's resume

## Skill Structure

Each skill file is a markdown document with these sections:

```markdown
# Skill: [Name]

## Trigger
Tasks containing: "keyword1", "keyword2", "phrase to match"

## Overview
Brief description of what this skill handles.

## Site Knowledge
URLs, authentication requirements, important selectors.

## Workflows
Step-by-step processes with decision points.

## Error Handling
Common failures and how to recover.

## Required Context
What inputs the agent needs (resume_path, credentials, etc.)
```

## How Skills Work

1. **Matching**: When a task comes in, the `SkillLoader` checks triggers against the task
2. **Loading**: Matched skill content is injected into the agent's prompts
3. **Execution**: Agent uses skill knowledge to make better decisions

```python
from app.services.browser_control.skills import get_skill_loader

loader = get_skill_loader()

# Check if a skill matches
skill_name = loader.match_skill("apply for jobs on linkedin")
# Returns: "linkedin_jobs"

# Load skill content
content = loader.load_skill("linkedin_jobs")
# Returns: Full markdown content

# Or do both at once
content = loader.get_skill_for_task("search linkedin for AI jobs")
# Returns: linkedin_jobs.md content
```

## Writing New Skills

### 1. Create the file

Create `skills/your_skill_name.md` (use snake_case, no spaces).

### 2. Define triggers

The `## Trigger` section contains quoted phrases that match tasks:

```markdown
## Trigger
Tasks containing: "twitter post", "tweet", "post on x", "schedule tweet"
```

- Use lowercase for triggers
- Multiple triggers increase match chances
- Be specific to avoid false matches

### 3. Document site knowledge

Include URLs, selectors, and quirks:

```markdown
## Site Knowledge

### URLs
- Home: https://twitter.com/home
- Compose: https://twitter.com/compose/tweet

### Authentication
- Must be logged in
- If prompted, look for "Log in" or "Sign in"

### Key Elements
- Tweet button: Look for "Post" button
- Character count: Shows remaining characters
```

### 4. Define workflows

Break down multi-step processes:

```markdown
## Workflow: Post a Tweet

1. Navigate to Twitter home
2. Find "What is happening?!" text area
3. Click to focus
4. Type the tweet content
5. Click "Post" button
6. Verify: Look for "Your post was sent" confirmation
```

### 5. Handle errors

Document what can go wrong:

```markdown
## Error Handling

### Rate Limited
- Message: "You've reached your daily limit"
- Action: Stop and report to user

### Login Required
- Detection: Redirect to login page
- Action: Pause, notify user
```

## Available Skills

| Skill | Triggers | Description |
|-------|----------|-------------|
| `linkedin_jobs` | linkedin job, apply on linkedin, easy apply | Job search and Easy Apply workflow |
| `upwork_proposals` | upwork proposal, apply on upwork, submit upwork proposal | Direct Upwork proposal workflows and templates |

## Testing Skills

```python
# Verify triggers work
loader = get_skill_loader()
skills = loader.list_skills()
print(skills)
# [{"name": "linkedin_jobs", "triggers": ["linkedin job", ...], "path": "..."}]

# Test matching
assert loader.match_skill("apply for jobs on linkedin") == "linkedin_jobs"
assert loader.match_skill("google something") is None
```

## Best Practices

1. **Be specific**: Include exact button names, selector hints
2. **Document quirks**: Things that break normal assumptions
3. **Include timing**: Wait times, rate limits
4. **Provide context needs**: What inputs are required
5. **Error recovery**: What to do when things fail
6. **Checkpoints**: For long tasks, define progress markers

## Future Skills (Ideas)

- `twitter_posts.md` - Posting, scheduling, thread creation
- `amazon_shopping.md` - Product search, price comparison
- `google_workspace.md` - Gmail, Drive, Docs automation
- `github_issues.md` - Issue management, PR reviews
