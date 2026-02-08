"""
User Configuration for Browser Agent Job Applications.

BROWSER-011a: Stores user context for cover letter generation and job applications.
"""

from typing import Dict, Any, List


# =============================================================================
# USER PROFILE
# =============================================================================

USER_PROFILE = {
    # Identity
    "name": "Patrick Kidwell",
    "email": "[REDACTED_EMAIL]",
    "google_account_email": "[REDACTED_EMAIL]",
    "phone": "[REDACTED_PHONE]",
    "location": "Bradenton, Florida",
    # Resume
    "resume_path": "/Users/user/Desktop/Margot/margot/Final 2026 Resume copy.docx.pdf",
    "resume_summary": """
AI/ML Engineer with 6+ months building Margot, a production-grade multi-agent
AI assistant with 132+ integrated tools. Background in digital marketing
($353k+ Google Ads managed), analytics (GA4/GSC), and full-stack development
(Tauri, FastAPI, React, Swift). Strong hands-on experience with prompt engineering,
LLM optimization, and automation systems.
""".strip(),
    # Key achievements (for cover letter generation)
    "achievements": [
        "Built Margot: multi-agent AI assistant with 132+ tools, 4-layer memory system",
        ">95% tool calling accuracy through iterative prompt optimization",
        "26% accuracy improvement with Mem0-inspired memory architecture",
        "70-85% token cost reduction via worker compression",
        "60-70% performance gains from parallel tool execution",
        "Managed $353k+ in Google Ads with automated reporting pipelines",
        "84 Google Cloud integrations, 26 GitHub tools, 21 desktop automation tools",
    ],
    # Job preferences
    "work_authorization": "Authorized to work in the US",
    "years_experience": "3",
    "education": "Bachelor's",
    "willing_to_relocate": False,
    "remote_preference": "Remote or Hybrid",
    "salary_expectation": None,  # Prefer not to say
    "start_date": "2 weeks",
    "target_roles": [
        "AI Engineer",
        "Prompt Engineer",
        "AI Product Specialist",
        "Automation Engineer",
        "ML Engineer",
        "AI Developer",
    ],
}


# =============================================================================
# WORKFLOW DEFAULTS
# =============================================================================
# Short-term home for workflow context placeholders.
# Long-term these should move to skill metadata or per-task context.

WORKFLOW_DEFAULTS = {
    "sheet_name": "Gate Depot Reports",
    "sheet_tab": "February 2026",
    "sheet_url": "",
}


# =============================================================================
# EXAMPLE COVER LETTERS (for voice calibration)
# =============================================================================

EXAMPLE_COVER_LETTERS = [
    {
        "name": "Avenue Z - AI Automation Specialist",
        "content": """Dear Hiring Team,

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
Patrick Kidwell""",
    },
    {
        "name": "EIP - AI Product Specialist",
        "content": """Dear Hiring Team,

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
Patrick Kidwell""",
    },
]


# =============================================================================
# HELPER FUNCTIONS
# =============================================================================


def get_user_context() -> Dict[str, Any]:
    """
    Get user context for cover letter generation.

    Returns:
        Dict with user profile and achievements
    """
    return {
        "name": USER_PROFILE["name"],
        "email": USER_PROFILE["email"],
        "phone": USER_PROFILE["phone"],
        "location": USER_PROFILE["location"],
        "resume_summary": USER_PROFILE["resume_summary"],
        "achievements": USER_PROFILE["achievements"],
        "target_role": ", ".join(USER_PROFILE["target_roles"][:3]),
    }


def get_example_cover_letters() -> List[str]:
    """
    Get example cover letters for voice calibration.

    Returns:
        List of cover letter content strings
    """
    return [letter["content"] for letter in EXAMPLE_COVER_LETTERS]


def get_job_application_defaults() -> Dict[str, Any]:
    """
    Get default answers for job application questions.

    Returns:
        Dict with common application field values
    """
    return {
        "work_authorization": USER_PROFILE["work_authorization"],
        "years_experience": USER_PROFILE["years_experience"],
        "education": USER_PROFILE["education"],
        "willing_to_relocate": USER_PROFILE["willing_to_relocate"],
        "start_date": USER_PROFILE["start_date"],
        "salary_expectation": USER_PROFILE["salary_expectation"],
    }
