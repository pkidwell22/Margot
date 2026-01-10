# BROWSER-011a: AI-Powered Cover Letter Generation

**Status**: Planned  
**Priority**: High  
**Parent Ticket**: BROWSER-011 (LinkedIn Job Application Skill)  
**Depends On**: BROWSER-010 (Memory Architecture)  
**Estimated Effort**: 4-6 hours

---

## Summary

Enhance the LinkedIn job application workflow with Claude API-powered cover letter generation. The browser agent will make an API call to Claude with:
- User context (resume, experience, preferences)
- Job context (extracted from listing)
- Example cover letters (for tone/style calibration)

This produces high-quality, tailored cover letters that match Patrick's established voice and effectively connect experience to job requirements.

---

## Problem Statement

The current BROWSER-011 cover letter template is:
1. **Static** - Uses a fixed template with placeholders
2. **Generic** - Cannot adapt to different job types or company cultures
3. **No Voice Calibration** - Doesn't match existing writing style
4. **Limited Context** - Only uses job title/company, not full requirements

A Claude API call can dynamically generate cover letters that:
- Match the user's established professional voice
- Deeply analyze job requirements and connect to specific experience
- Adapt tone for different industries (startup vs. enterprise)
- Reference specific achievements and metrics

---

## Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                      Browser Agent                               │
│                                                                  │
│  1. Detect cover letter required                                │
│  2. Extract job context from page                               │
│  3. Load user context from memory/config                        │
│  4. Call Claude API with full context                           │
│  5. Insert generated cover letter into form                     │
└──────────────────────────────┬──────────────────────────────────┘
                               │
                               ▼
┌─────────────────────────────────────────────────────────────────┐
│                     Claude API Call                              │
│                                                                  │
│  Model: claude-sonnet-4-20250514 (fast, high quality)           │
│  Max Tokens: 1000                                                │
│  Temperature: 0.7 (creative but consistent)                     │
│                                                                  │
│  Context Provided:                                               │
│  ├─ System: Cover letter specialist persona                     │
│  ├─ User Context: Resume, achievements, preferences             │
│  ├─ Job Context: Title, company, requirements, culture          │
│  └─ Examples: 2-3 existing cover letters for voice calibration  │
└─────────────────────────────────────────────────────────────────┘
```

---

## Implementation

### Phase 1: Cover Letter Service Module

Create `/margot-backend/app/services/browser_control/cover_letter.py`:

```python
"""
Cover Letter Generation Service - Claude API integration for browser agent.

Uses Claude to generate tailored cover letters during job application workflow.
"""

import os
import logging
from typing import Dict, Any, Optional, List
from anthropic import AsyncAnthropic

logger = logging.getLogger(__name__)


class CoverLetterGenerator:
    """
    Generate tailored cover letters using Claude API.
    
    Integrates with browser agent to produce high-quality cover letters
    during LinkedIn Easy Apply workflow.
    """
    
    def __init__(self):
        self.client = AsyncAnthropic(
            api_key=os.getenv("ANTHROPIC_API_KEY")
        )
        self.model = "claude-sonnet-4-20250514"
        self.max_tokens = 1000
        self.temperature = 0.7
    
    async def generate(
        self,
        job_context: Dict[str, Any],
        user_context: Dict[str, Any],
        example_letters: Optional[List[str]] = None,
        max_words: int = 250
    ) -> str:
        """
        Generate a tailored cover letter.
        
        Args:
            job_context: Extracted job information
                - job_title: str
                - company_name: str
                - requirements: List[str] (key requirements/qualifications)
                - responsibilities: List[str] (key responsibilities)
                - company_description: str (about the company)
                - job_type: str (remote, hybrid, on-site)
                - industry: str (tech, finance, marketing, etc.)
                
            user_context: User's professional information
                - name: str
                - email: str
                - phone: str
                - resume_summary: str (key experience/skills)
                - achievements: List[str] (quantified achievements)
                - target_role: str (what they're looking for)
                - preferences: Dict (remote preference, salary, etc.)
                
            example_letters: List of existing cover letters for voice calibration
            
            max_words: Maximum word count (default 250)
            
        Returns:
            Generated cover letter text
        """
        
        system_prompt = self._build_system_prompt(max_words)
        user_prompt = self._build_user_prompt(
            job_context, 
            user_context, 
            example_letters
        )
        
        try:
            response = await self.client.messages.create(
                model=self.model,
                max_tokens=self.max_tokens,
                temperature=self.temperature,
                system=system_prompt,
                messages=[
                    {"role": "user", "content": user_prompt}
                ]
            )
            
            cover_letter = response.content[0].text.strip()
            
            logger.info(
                f"Generated cover letter for {job_context.get('job_title')} "
                f"at {job_context.get('company_name')} "
                f"({len(cover_letter.split())} words)"
            )
            
            return cover_letter
            
        except Exception as e:
            logger.error(f"Cover letter generation failed: {e}")
            # Fall back to template-based generation
            return self._fallback_template(job_context, user_context)
    
    def _build_system_prompt(self, max_words: int) -> str:
        """Build the system prompt for Claude."""
        return f"""You are an expert cover letter writer specializing in tech and AI roles.

Your task is to write compelling, authentic cover letters that:
1. Sound like a real person, not a template
2. Connect specific experience to job requirements
3. Include concrete achievements with metrics when available
4. Match the tone of any example letters provided
5. Are concise and impactful ({max_words} words maximum)

Writing style guidelines:
- Start with genuine enthusiasm, not generic phrases
- Be specific about WHY this company/role appeals
- Highlight 2-3 most relevant qualifications with evidence
- End with confidence, not desperation
- Avoid clichés like "hard worker", "team player", "passionate"
- Use active voice and strong verbs

Format:
- Professional greeting (Dear Hiring Team or specific name if known)
- 3-4 paragraphs maximum
- Professional sign-off with name only (no contact info in body)

Output ONLY the cover letter text, no explanations or meta-commentary."""

    def _build_user_prompt(
        self,
        job_context: Dict[str, Any],
        user_context: Dict[str, Any],
        example_letters: Optional[List[str]]
    ) -> str:
        """Build the user prompt with all context."""
        
        prompt_parts = []
        
        # Job context
        prompt_parts.append("## JOB INFORMATION")
        prompt_parts.append(f"**Position**: {job_context.get('job_title', 'Unknown')}")
        prompt_parts.append(f"**Company**: {job_context.get('company_name', 'Unknown')}")
        
        if job_context.get('company_description'):
            prompt_parts.append(f"**About Company**: {job_context['company_description']}")
        
        if job_context.get('job_type'):
            prompt_parts.append(f"**Work Type**: {job_context['job_type']}")
        
        if job_context.get('requirements'):
            prompt_parts.append("**Key Requirements**:")
            for req in job_context['requirements'][:5]:
                prompt_parts.append(f"- {req}")
        
        if job_context.get('responsibilities'):
            prompt_parts.append("**Key Responsibilities**:")
            for resp in job_context['responsibilities'][:5]:
                prompt_parts.append(f"- {resp}")
        
        prompt_parts.append("")
        
        # User context
        prompt_parts.append("## APPLICANT INFORMATION")
        prompt_parts.append(f"**Name**: {user_context.get('name', 'Unknown')}")
        
        if user_context.get('resume_summary'):
            prompt_parts.append(f"**Background**: {user_context['resume_summary']}")
        
        if user_context.get('achievements'):
            prompt_parts.append("**Key Achievements**:")
            for ach in user_context['achievements'][:5]:
                prompt_parts.append(f"- {ach}")
        
        if user_context.get('target_role'):
            prompt_parts.append(f"**Looking For**: {user_context['target_role']}")
        
        prompt_parts.append("")
        
        # Example letters for voice calibration
        if example_letters:
            prompt_parts.append("## EXAMPLE COVER LETTERS (for voice/style reference)")
            prompt_parts.append("Match the tone, structure, and writing style of these examples:")
            prompt_parts.append("")
            for i, letter in enumerate(example_letters[:2], 1):
                prompt_parts.append(f"### Example {i}")
                prompt_parts.append(letter)
                prompt_parts.append("")
        
        prompt_parts.append("## TASK")
        prompt_parts.append(
            "Write a cover letter for this position that connects the applicant's "
            "experience to the job requirements. Match the voice/style of the examples "
            "if provided. Be specific and authentic."
        )
        
        return "\n".join(prompt_parts)
    
    def _fallback_template(
        self,
        job_context: Dict[str, Any],
        user_context: Dict[str, Any]
    ) -> str:
        """Fallback template if API call fails."""
        return f"""Dear Hiring Team,

I am excited to apply for the {job_context.get('job_title', 'position')} at {job_context.get('company_name', 'your company')}.

{user_context.get('resume_summary', 'I bring relevant experience and skills to this role.')}

I would welcome the opportunity to discuss how I can contribute to your team.

Best regards,
{user_context.get('name', 'Applicant')}"""
```

### Phase 2: Job Context Extraction

Add to browser agent - extract job details before generating cover letter:

```python
async def _extract_job_context(self, snapshot: str) -> Dict[str, Any]:
    """
    Extract job context from current page snapshot for cover letter generation.
    
    Args:
        snapshot: Current page accessibility snapshot
        
    Returns:
        Dict with job_title, company_name, requirements, responsibilities, etc.
    """
    # Use LLM to extract structured data from job posting
    extraction_prompt = f"""Extract job information from this LinkedIn job posting:

{snapshot}

Return JSON with:
{{
    "job_title": "exact job title",
    "company_name": "company name",
    "company_description": "1-2 sentence about the company if available",
    "job_type": "remote/hybrid/on-site if mentioned",
    "requirements": ["requirement 1", "requirement 2", ...],
    "responsibilities": ["responsibility 1", "responsibility 2", ...],
    "nice_to_have": ["optional qualification 1", ...]
}}

Extract only what's explicitly stated. Return valid JSON only."""

    response = await self.client.chat.completions.create(
        model=self.model,
        messages=[
            {"role": "system", "content": "Extract structured job data. Return valid JSON only."},
            {"role": "user", "content": extraction_prompt}
        ],
        temperature=0.1,
        max_tokens=1500
    )
    
    # Parse and return
    content = response.choices[0].message.content
    # ... JSON parsing logic
    return parsed_context
```

### Phase 3: User Context from Memory

Load user context from semantic memory + configuration:

```python
async def _get_user_context_for_cover_letter(self) -> Dict[str, Any]:
    """
    Gather user context for cover letter generation.
    
    Combines:
    - Configuration (name, email, phone, resume path)
    - Semantic memory (preferences, target roles)
    - Resume content (achievements, skills)
    
    Returns:
        Dict with user professional context
    """
    context = {
        "name": self.user_config.get("name"),
        "email": self.user_config.get("email"),
        "phone": self.user_config.get("phone"),
    }
    
    # Load resume content if path provided
    if self.user_config.get("resume_path"):
        resume_content = await self._load_resume_content(
            self.user_config["resume_path"]
        )
        context["resume_summary"] = resume_content.get("summary")
        context["achievements"] = resume_content.get("achievements", [])
    
    # Query semantic memory for preferences
    if self.enable_memory and self.user_id:
        async with get_db_session() as db:
            memories = await self.semantic_memory.search(
                db=db,
                query="job preferences career goals target role",
                top_k=3
            )
            if memories:
                context["target_role"] = self._extract_career_preferences(memories)
    
    return context
```

### Phase 4: Example Letters Storage

Store example cover letters for voice calibration:

```python
# Configuration in user_config or dedicated storage
EXAMPLE_COVER_LETTERS = [
    {
        "name": "Avenue Z - AI Automation Specialist",
        "content": """Patrick Kidwell
[REDACTED_LOCATION] | [REDACTED_EMAIL] | [REDACTED_PHONE]

December 16, 2025

Avenue Z, Inc.
Hiring Team

RE: AI Automation Specialist

Dear Hiring Team,

I'm applying for the AI Automation Specialist role at Avenue Z because I genuinely enjoy the hands-on work of building automations, writing prompts, and making workflows run better. I've spent the past six months doing exactly this while building Margot, a multi-agent AI assistant that integrates 130+ tools across Google Cloud, GitHub, desktop operations, and web search.

What I Bring

Prompt Engineering: I've written and refined prompts for content generation, code assistance, research synthesis, and multi-step reasoning tasks. My work includes chain-of-thought prompting, few-shot patterns, and RAG-enhanced retrieval achieving >95% accuracy on tool-calling tasks through iterative testing and optimization.

Automation & Integrations: I've built integrations connecting 84 Google Cloud tools (Gmail, Drive, Sheets, Calendar, GA4), 26 GitHub operations, and desktop automation tools through API connections. I understand data flow between systems, OAuth authentication, and how to troubleshoot when things break.

Process Optimization: I track metrics like response times, accuracy rates, cost per operation. My parallel execution system reduced API calls by 30-50%. My context management cuts token costs by 80-95%. I find bottlenecks and fix them.

Marketing Operations Background: While focusing on AI development, I spent the past year managing $353k+ in Google Ads, building GA4/GSC reporting pipelines, and developing automation scripts for campaign optimization. I understand the creative and marketing workflows you're looking to automate.

Why Avenue Z

I'm drawn to this role because it's focused on implementation rather than strategy decks. You're building an AI-powered operating system and that's the kind of infrastructure work I find most satisfying. Working directly with the CTO on automation solutions, with room to learn new platforms and solve real problems, is exactly the environment where I do my best work.

I'm comfortable with ambiguity, I learn new tools quickly, and I don't wait for perfect information before moving forward. I'd welcome the chance to discuss how I can contribute to Avenue Z's automation initiatives.

Best regards,
Patrick Kidwell"""
    },
    {
        "name": "EIP - AI Product Specialist",
        "content": """Patrick Kidwell
[REDACTED_LOCATION] | [REDACTED_EMAIL] | [REDACTED_PHONE]

December 15, 2025

Elite Insurance Partners
Tampa, FL

RE: AI Product Specialist (Prompt Engineering Expertise)

Dear Hiring Team,

I'm excited to apply for the AI Product Specialist role at Elite Insurance Partners. As the creator of Margot—a production-grade multi-agent AI assistant featuring 132+ integrated tools, a four-layer cognitive memory system, and specialized subagents for research, coding, and media generation—I bring exactly the hands-on AI product development and prompt engineering expertise you're seeking.

Why I'm a Strong Fit

Your requirements map directly to what I've built and optimized over the past year:

Prompt Engineering & LLM Optimization: Margot's coordinator agent uses Grok 4.1 Fast with a 2M token context window, orchestrated through ReAct (Reasoning + Acting) loops supporting up to 25 sequential operations per request. I've implemented chain-of-thought reasoning, few-shot prompting patterns, and RAG-enhanced retrieval across 18 practice categories—achieving >95% tool calling accuracy through iterative prompt refinement and pattern-based detection improvements.

End-to-End Product Ownership: I've owned Margot's complete lifecycle from architecture design through deployment and optimization. This includes building the Tauri 2.0 desktop application, FastAPI backend, React/TypeScript frontend, and native iOS companion app with SwiftUI—shipping real features while continuously measuring and improving performance.

A/B Testing & Evaluation: I built model switching capabilities specifically to A/B test different LLMs against business requirements. My Deep Research V2 system includes a 4-tier source credibility assessment and cross-pollination analysis between independent researcher agents, demonstrating rigorous evaluation methodology.

Integration & Automation: I've integrated 84 Google Cloud tools (GA4, GSC, GMC, Gmail, Drive, Sheets, Calendar), 26 GitHub MCP tools, and 21 Desktop Commander tools through the Model Context Protocol. The multi-connection OAuth architecture I built automatically routes credentials based on tool type—exactly the kind of workflow automation that drives ROI in enterprise settings.

Measurable Impact: The Mem0-inspired memory system delivers a 26% accuracy improvement over baseline. Parallel tool execution achieves 60-70% performance gains. Worker compression reduces token costs by 70-85%. I track these metrics because AI products must demonstrate clear business value.

Being based in Lakewood Ranch, I'm well-positioned for on-site collaboration in Tampa and genuinely excited about the workplace culture you've built.

I'd welcome the opportunity to demonstrate Margot's capabilities and discuss how my experience building AI systems from the ground up can accelerate EIP's AI initiatives.

Best regards,
Patrick Kidwell"""
    }
]
```

### Phase 5: Integration with Browser Agent

Update the cover letter handling in the application flow:

```python
# In agent.py or linkedin_apply skill

async def _handle_cover_letter_page(
    self,
    snapshot: str,
    job_context: Dict[str, Any]
) -> Dict[str, Any]:
    """
    Handle the cover letter page in Easy Apply modal.
    
    Args:
        snapshot: Current page snapshot
        job_context: Previously extracted job information
        
    Returns:
        Action result
    """
    from app.services.browser_control.cover_letter import CoverLetterGenerator
    
    # Initialize generator
    generator = CoverLetterGenerator()
    
    # Get user context
    user_context = await self._get_user_context_for_cover_letter()
    
    # Load example letters (from config or memory)
    example_letters = await self._get_example_cover_letters()
    
    # Generate cover letter
    cover_letter = await generator.generate(
        job_context=job_context,
        user_context=user_context,
        example_letters=example_letters,
        max_words=250  # LinkedIn typically has limits
    )
    
    # Insert into form
    # 1. Find text area
    # 2. Click to focus
    # 3. Type cover letter content
    
    logger.info(
        f"[COVER-LETTER] Generated {len(cover_letter.split())} word letter "
        f"for {job_context.get('job_title')} at {job_context.get('company_name')}"
    )
    
    return {
        "action": "generated_cover_letter",
        "job_title": job_context.get("job_title"),
        "company": job_context.get("company_name"),
        "word_count": len(cover_letter.split())
    }
```

---

## User Context Configuration

Add to user configuration (or memory):

```python
USER_JOB_APPLICATION_CONFIG = {
    # Identity
    "name": "Patrick Kidwell",
    "email": "[REDACTED_EMAIL]",
    "phone": "[REDACTED_PHONE]",
    "location": "[REDACTED_LOCATION]",
    
    # Resume
    "resume_path": "/path/to/Patrick_Kidwell_Resume.pdf",
    "resume_summary": """
        AI/ML Engineer with 6+ months building Margot, a production-grade 
        multi-agent AI assistant with 132+ integrated tools. Background in 
        digital marketing ($353k+ Google Ads managed), analytics (GA4/GSC), 
        and full-stack development (Tauri, FastAPI, React, Swift).
    """,
    
    # Key achievements (for cover letter generation)
    "achievements": [
        "Built Margot: multi-agent AI assistant with 132+ tools, 4-layer memory system",
        ">95% tool calling accuracy through iterative prompt optimization",
        "26% accuracy improvement with Mem0-inspired memory architecture",
        "70-85% token cost reduction via worker compression",
        "60-70% performance gains from parallel tool execution",
        "Managed $353k+ in Google Ads with automated reporting pipelines",
        "84 Google Cloud integrations, 26 GitHub tools, 21 desktop automation tools"
    ],
    
    # Preferences
    "work_authorization": "Authorized to work in the US",
    "years_experience": "3",
    "willing_to_relocate": False,
    "remote_preference": "Remote or Hybrid",
    "target_roles": [
        "AI Engineer",
        "Prompt Engineer", 
        "AI Product Specialist",
        "Automation Engineer",
        "ML Engineer"
    ],
    
    # Example cover letters for voice calibration
    "example_cover_letters_path": "/path/to/cover_letters/"
}
```

---

## API Cost Estimation

| Component | Model | Tokens | Cost |
|-----------|-------|--------|------|
| Cover letter generation | claude-sonnet-4 | ~2000 input, ~500 output | ~$0.02 |
| Job context extraction | grok-4.1-fast | ~1500 input, ~500 output | ~$0.003 |

**Per Application**: ~$0.025
**100 Applications**: ~$2.50

Cost is negligible compared to time saved and quality improvement.

---

## Testing Plan

### Unit Tests
1. `CoverLetterGenerator.generate()` with mock API
2. `_extract_job_context()` with sample snapshots
3. `_get_user_context_for_cover_letter()` with mock memory

### Integration Tests
1. Full flow: job page → extraction → generation → insertion
2. Fallback when API fails
3. Voice calibration with/without examples

### Manual Testing
1. Apply to 3 different job types:
   - AI/ML Engineer (technical)
   - Product Manager (business)
   - Startup role (casual tone)
2. Compare generated letters to examples
3. Verify tone/voice consistency

---

## Success Criteria

1. **Quality**: Generated cover letters match voice/style of examples
2. **Relevance**: Letters reference specific job requirements + user achievements
3. **Speed**: Generation completes in <5 seconds
4. **Reliability**: Fallback works when API unavailable
5. **Cost**: <$0.03 per cover letter

---

## Future Enhancements

1. **Industry Adaptation**: Different tones for startup vs. enterprise
2. **Company Research**: Web search for additional company context
3. **A/B Testing**: Track which letter styles get responses
4. **Learning Loop**: Store successful applications to improve future letters
5. **Multi-language**: Support non-English applications

---

## Files to Create/Modify

| File | Action | Description |
|------|--------|-------------|
| `cover_letter.py` | CREATE | New service module |
| `agent.py` | MODIFY | Add cover letter integration |
| `linkedin_apply.md` skill | MODIFY | Reference cover letter service |
| `user_config.py` | MODIFY | Add job application config |
| `example_letters/` | CREATE | Store example cover letters |

---

## Dependencies

- `anthropic` Python package (already installed)
- `ANTHROPIC_API_KEY` environment variable
- BROWSER-011 LinkedIn skill implementation
- User configuration with resume/achievements
