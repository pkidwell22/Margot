"""
Cover Letter Generation Service - Claude API integration for browser agent.

BROWSER-011a: Uses Claude to generate tailored cover letters during job application workflow.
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
        api_key = os.getenv("ANTHROPIC_API_KEY")
        if not api_key:
            raise ValueError("ANTHROPIC_API_KEY not set in environment")

        self.client = AsyncAnthropic(api_key=api_key)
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
                f"[COVER-LETTER] Generated for {job_context.get('job_title')} "
                f"at {job_context.get('company_name')} "
                f"({len(cover_letter.split())} words)"
            )

            return cover_letter

        except Exception as e:
            logger.error(f"[COVER-LETTER] Generation failed: {e}")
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
        name = user_context.get('name', 'Applicant')
        job_title = job_context.get('job_title', 'position')
        company_name = job_context.get('company_name', 'your company')
        summary = user_context.get(
            'resume_summary',
            'I bring relevant experience and skills to this role.'
        )

        return f"""Dear Hiring Team,

I am excited to apply for the {job_title} at {company_name}.

{summary}

I would welcome the opportunity to discuss how I can contribute to your team.

Best regards,
{name}"""


# Singleton instance
_generator: Optional[CoverLetterGenerator] = None


def get_cover_letter_generator() -> CoverLetterGenerator:
    """Get the cover letter generator singleton."""
    global _generator
    if _generator is None:
        _generator = CoverLetterGenerator()
    return _generator
