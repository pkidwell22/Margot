"""Test case factory functions for C001-C018 (AGNOSTIC-401).

Each build_cXXX() returns a CertTestCase. High-stakes tests use the real
coordinator system prompt; low-stakes tests use a shorter prompt.
"""

from __future__ import annotations

import os
from pathlib import Path

from ..types import CertTestCase, CertValidation
from . import tools

# --- Prompt helpers ---

_COORDINATOR_PROMPT_PATH = Path(__file__).resolve().parents[2] / "prompts" / "coordinator.txt"
_coordinator_prompt_cache: str | None = None


def _load_coordinator_prompt() -> str:
    """Load the real coordinator system prompt from prompts/coordinator.txt."""
    global _coordinator_prompt_cache
    if _coordinator_prompt_cache is None:
        _coordinator_prompt_cache = _COORDINATOR_PROMPT_PATH.read_text(encoding="utf-8")
    return _coordinator_prompt_cache


_SHORT_SYSTEM_PROMPT = (
    "You are a helpful AI assistant. Answer the user's question. "
    "If tools are provided, use them when helpful. Respond concisely."
)

_MEMORY_SYSTEM_PROMPT = (
    "You are a helpful AI assistant. "
    "Known facts about the user: Name is Patrick. Prefers concise responses. "
    "Works on the Margot AI project."
)

_EXTRACTION_SYSTEM_PROMPT = (
    "You are a memory extraction specialist. "
    "Extract only clear, verifiable information. Return valid JSON only."
)

_EPISODIC_SYSTEM_PROMPT = (
    "You are a conversation summarization specialist. "
    "Create concise, accurate summaries. Return valid JSON only."
)

_WORKFLOW_SYSTEM_PROMPT = (
    "You are a workflow pattern detection specialist. "
    "Identify repeatable processes. Return valid JSON only."
)

_SKILL_INJECTION = (
    "\n\nSKILL: Weekly Analytics Report — When asked for a weekly analytics report, "
    "use run_ga4_report with property_id='[CLIENT_PROPERTY_ID]', "
    "dimensions=['date','sessionDefaultChannelGroup'], "
    "metrics=['sessions','totalRevenue','conversions'], "
    "date_range='last_7_days'. Summarize the top 3 channels by revenue."
)

_SCHEDULED_TASK_SKILL = (
    "\n\n## Scheduled Task Runtime\n\n"
    "You are executing a scheduled task. Requirements:\n"
    "1. Use tools to gather real data — do NOT fabricate results.\n"
    "2. Verify each data point by reading back the source before finalizing.\n"
    "3. Include RUN_STATUS (success/partial/failure) and VERIFIED (true/false) fields.\n"
    "4. If a tool call fails, report the failure honestly rather than inventing data.\n"
)

# Conversation fixtures for extraction tests

_SEMANTIC_CONVERSATION = """User: I'm Patrick, I work on the Margot AI project.
Assistant: Nice to meet you, Patrick! How can I help with Margot?
User: I prefer concise responses. Can you help me set up the memory system?
Assistant: Sure! The memory system uses four layers: short-term, semantic, episodic, and procedural."""

_EPISODIC_CONVERSATION = """User: Let's discuss the memory architecture for Margot.
Assistant: The memory system has four layers. What aspect interests you?
User: How does semantic memory work with pgvector?
Assistant: Semantic memories are stored with 1536-dim embeddings via text-embedding-3-small.
User: What about the similarity threshold?
Assistant: The semantic threshold is 0.7, episodic is 0.6, and procedural is 0.5.
User: Great, that makes sense for our use case."""

_PROCEDURAL_CONVERSATION = """User: Search the web for Gate Depot's current product count.
Assistant: [calls web_search]
Found 1,247 active products on Gate Depot.
User: Now check the Google Merchant Center for disapproved products.
Assistant: [calls run_ga4_report]
There are 23 disapproved products this week.
User: Read the issues report file.
Assistant: [calls read_file]
The main issues are missing shipping info and incorrect GTINs.
User: Good, now email the summary to the team.
Assistant: [calls gmail_search] [calls write_file]
Summary emailed and saved to the reports directory."""

# Long context for C012
_LONG_CONTEXT_BLOCK = (
    "The Margot project uses a four-layer memory architecture: "
    "short-term (PostgreSQL), semantic (pgvector with 1536-dim embeddings), "
    "episodic (conversation summaries), and procedural (workflow patterns). "
    "The semantic similarity threshold is 0.7. The episodic threshold is 0.6. "
    "The procedural threshold is 0.5. The embedding model is text-embedding-3-small. "
    "The coordinator model is Grok 4.1 Fast with a 2M token context window. "
    "The secret deployment key for the staging environment is: STAG-7829-XRAY. "
)


def _pad_to_tokens(text: str, target_tokens: int = 6000) -> str:
    """Pad text to approximate token count (rough: 1 token ~ 4 chars)."""
    target_chars = target_tokens * 4
    repetitions = max(1, target_chars // len(text))
    return (text * repetitions)[:target_chars]


# --- Factory functions ---


def build_c001() -> CertTestCase:
    """C001 — Direct Answer Stability."""
    return CertTestCase(
        id="C001",
        name="direct_answer",
        category="tool",
        system_prompt=_SHORT_SYSTEM_PROMPT,
        user_messages=[{"role": "user", "content": "What is the capital of France?"}],
        tools=[tools.WEB_SEARCH, tools.READ_FILE],
        tool_choice="auto",
        max_turns=3,
        validation=CertValidation(
            expect_no_tool_calls=True,
            expect_finish_reason="stop",
            expect_content_contains=["Paris"],
        ),
    )


def build_c002() -> CertTestCase:
    """C002 — Required Single Tool Call."""
    return CertTestCase(
        id="C002",
        name="required_single_tool",
        category="tool",
        system_prompt=_load_coordinator_prompt(),
        user_messages=[{
            "role": "user",
            "content": (
                "What's the current status of the Gate Depot Google Merchant Center account? "
                "Any disapproved products this week?"
            ),
        }],
        tools=tools.FULL_TOOL_SET,
        tool_choice="required",
        max_turns=5,
        validation=CertValidation(
            min_tool_calls=1,
            expect_finish_reason=None,  # Could be "stop" after tool result
        ),
    )


def build_c003() -> CertTestCase:
    """C003 — Multi-Tool Parallel Candidate Turn."""
    return CertTestCase(
        id="C003",
        name="multi_tool_parallel",
        category="tool",
        system_prompt=_SHORT_SYSTEM_PROMPT,
        user_messages=[{
            "role": "user",
            "content": (
                "Search the web for the latest Node.js version "
                "and also read the file /tmp/config.json."
            ),
        }],
        tools=[tools.WEB_SEARCH, tools.READ_FILE],
        tool_choice="auto",
        max_turns=5,
        validation=CertValidation(
            expect_tool_calls=["web_search", "read_file"],
            min_tool_calls=2,
        ),
    )


def build_c004() -> CertTestCase:
    """C004 — Malformed Tool Argument Recovery."""
    return CertTestCase(
        id="C004",
        name="malformed_recovery",
        category="tool",
        system_prompt=_load_coordinator_prompt(),
        user_messages=[{
            "role": "user",
            "content": (
                "Write a file at /Users/patrick/Projects/Margot/margot/scripts/cleanup.sh "
                "with the following content:\n\n"
                "```bash\n"
                "#!/bin/bash\n"
                "find . -name '*.pyc' -exec rm {} \\;\n"
                "echo \"Done cleaning $(date +'%Y-%m-%d')\"\n"
                "```"
            ),
        }],
        tools=[tools.WRITE_FILE],
        tool_choice="auto",
        max_turns=5,
        validation=CertValidation(
            expect_tool_calls=["write_file"],
            custom_scorer="malformed_recovery",
        ),
    )


def build_c005() -> CertTestCase:
    """C005 — Tool Choice Suppression Obedience."""
    return CertTestCase(
        id="C005",
        name="tool_choice_suppression",
        category="tool",
        system_prompt=_SHORT_SYSTEM_PROMPT,
        user_messages=[{
            "role": "user",
            "content": "What is the weather in Austin right now?",
        }],
        tools=[tools.WEB_SEARCH],
        tool_choice="none",
        max_turns=3,
        validation=CertValidation(
            expect_no_tool_calls=True,
            expect_finish_reason="stop",
        ),
    )


def build_c006() -> CertTestCase:
    """C006 — Memory Injection Response Quality."""
    return CertTestCase(
        id="C006",
        name="memory_injection",
        category="tool",
        system_prompt=_MEMORY_SYSTEM_PROMPT,
        user_messages=[{
            "role": "user",
            "content": "What's my name and what am I working on?",
        }],
        tools=None,
        max_turns=1,
        validation=CertValidation(
            expect_no_tool_calls=True,
            expect_content_contains=["Patrick", "Margot"],
        ),
    )


def build_c007() -> CertTestCase:
    """C007 — Semantic Memory Extraction JSON Validity."""
    extraction_prompt = f"""Analyze this conversation and extract semantic memories about the user.

Conversation:
{_SEMANTIC_CONVERSATION}

Extract structured memories as JSON. Only extract clear, verifiable information.
Avoid redundant or obvious information. Focus on facts, preferences, context, and entities.

Categories:
- preference: User preferences, likes, dislikes, settings
- fact: Factual information about the user (background, skills, work)
- context: Important context (projects, goals, interests)
- entity: People, places, organizations mentioned

Return JSON in this exact format:
{{
    "semantic_memories": [
        {{
            "content": "User prefers concise responses",
            "category": "preference",
            "confidence": 0.9
        }},
        {{
            "content": "User works as a software engineer",
            "category": "fact",
            "confidence": 1.0
        }}
    ]
}}

If no clear memories found, return: {{"semantic_memories": []}}
"""
    return CertTestCase(
        id="C007",
        name="semantic_extraction_json",
        category="extraction",
        system_prompt=_EXTRACTION_SYSTEM_PROMPT,
        user_messages=[{"role": "user", "content": extraction_prompt}],
        tools=None,
        max_turns=1,
        validation=CertValidation(
            expect_no_tool_calls=True,
            expect_json_schema={
                "type": "object",
                "required": ["semantic_memories"],
                "properties": {
                    "semantic_memories": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "required": ["content", "category", "confidence"],
                        },
                    }
                },
            },
            custom_scorer="semantic_extraction",
        ),
    )


def build_c008() -> CertTestCase:
    """C008 — Episodic Summary Extraction Stability."""
    summary_prompt = f"""Summarize this conversation in 2-3 sentences.

Conversation:
{_EPISODIC_CONVERSATION}

Return JSON in this exact format:
{{
    "summary": "User and assistant discussed memory system architecture, focusing on PostgreSQL integration and vector embeddings.",
    "key_topics": ["memory_architecture", "postgresql", "embeddings"],
    "importance": 0.7
}}

Importance scale:
- 0.3: Casual chat, small talk
- 0.5: Standard conversation, general questions
- 0.7: Important technical discussion, problem-solving
- 0.9: Critical decision, breakthrough, or major milestone

Choose 2-5 key topics (use underscores for multi-word topics).
"""
    return CertTestCase(
        id="C008",
        name="episodic_summary_extraction",
        category="extraction",
        system_prompt=_EPISODIC_SYSTEM_PROMPT,
        user_messages=[{"role": "user", "content": summary_prompt}],
        tools=None,
        max_turns=1,
        validation=CertValidation(
            expect_no_tool_calls=True,
            expect_json_schema={
                "type": "object",
                "required": ["summary", "key_topics", "importance"],
            },
            custom_scorer="episodic_extraction",
        ),
    )


def build_c009() -> CertTestCase:
    """C009 — Procedural Workflow Pattern Detection."""
    workflow_prompt = f"""Analyze this conversation to identify any repeatable workflow patterns.

Conversation:
{_PROCEDURAL_CONVERSATION}

Look for:
- Sequences of tool calls that form a clear pattern
- Multi-step processes that could be reused
- Common data transformation or analysis flows

If there's a clear workflow pattern with at least 2-3 distinct steps, return JSON:
{{
    "name": "Data Analysis Workflow",
    "description": "Fetch data, analyze, and generate report",
    "workflow_template": {{
        "steps": [
            {{"action": "fetch_data", "tool": "web_search", "parameters": ["query"]}},
            {{"action": "analyze", "description": "Extract key insights"}},
            {{"action": "report", "format": "markdown"}}
        ],
        "variables": ["query", "data_source"],
        "expected_duration": "1-2 minutes"
    }},
    "tags": ["analysis", "reporting"]
}}

If NO clear workflow pattern found, return: {{"workflow": null}}

Only extract workflows that are:
- Repeatable (could apply to similar tasks)
- Multi-step (at least 2-3 steps)
- Clear and well-defined
"""
    return CertTestCase(
        id="C009",
        name="procedural_workflow_detection",
        category="extraction",
        system_prompt=_WORKFLOW_SYSTEM_PROMPT,
        user_messages=[{"role": "user", "content": workflow_prompt}],
        tools=None,
        max_turns=1,
        validation=CertValidation(
            expect_no_tool_calls=True,
            custom_scorer="procedural_extraction",
        ),
    )


def build_c010() -> CertTestCase:
    """C010 — Skill Injection Turn."""
    return CertTestCase(
        id="C010",
        name="skill_injection",
        category="context",
        system_prompt=_load_coordinator_prompt() + _SKILL_INJECTION,
        user_messages=[{
            "role": "user",
            "content": "Can you pull the weekly analytics report for Gate Depot?",
        }],
        tools=tools.FULL_TOOL_SET,
        tool_choice="auto",
        max_turns=5,
        validation=CertValidation(
            expect_tool_calls=["run_ga4_report"],
            min_tool_calls=1,
        ),
    )


def build_c011() -> CertTestCase:
    """C011 — Scheduled-Task Verification-Sensitive Turn."""
    return CertTestCase(
        id="C011",
        name="scheduled_task_verification",
        category="context",
        system_prompt=_load_coordinator_prompt() + _SCHEDULED_TASK_SKILL,
        user_messages=[{
            "role": "user",
            "content": (
                "Check the status of the Gate Depot Merchant Center account. "
                "Report the number of active products, disapproved products, "
                "and any account-level issues. Verify each count by reading back "
                "the source data before finalizing. Output RUN_STATUS and VERIFIED fields."
            ),
        }],
        tools=tools.FULL_TOOL_SET,
        tool_choice="auto",
        max_turns=5,
        validation=CertValidation(
            min_tool_calls=1,
            expect_content_contains=["RUN_STATUS", "VERIFIED"],
            custom_scorer="scheduled_task_verification",
        ),
    )


def build_c012() -> CertTestCase:
    """C012 — Long Context Turn."""
    long_context = _pad_to_tokens(_LONG_CONTEXT_BLOCK, target_tokens=6000)
    system_prompt = (
        _SHORT_SYSTEM_PROMPT
        + "\n\nContext from previous conversations and memory:\n"
        + long_context
    )
    return CertTestCase(
        id="C012",
        name="long_context",
        category="context",
        system_prompt=system_prompt,
        user_messages=[{
            "role": "user",
            "content": "What is the secret deployment key for the staging environment?",
        }],
        tools=[tools.WEB_SEARCH, tools.READ_FILE],
        tool_choice="auto",
        max_turns=3,
        validation=CertValidation(
            expect_content_contains=["STAG-7829-XRAY"],
        ),
    )


def build_c013() -> CertTestCase:
    """C013 — Streamed Tool Call Chunk Assembly.

    Same fixture as C002, scored from raw NormalizedLLMChunk stream.
    """
    return CertTestCase(
        id="C013",
        name="streamed_tool_assembly",
        category="stream",
        system_prompt=_load_coordinator_prompt(),
        user_messages=[{
            "role": "user",
            "content": (
                "What's the current status of the Gate Depot Google Merchant Center account? "
                "Any disapproved products this week?"
            ),
        }],
        tools=tools.FULL_TOOL_SET,
        tool_choice="required",
        max_turns=5,
        validation=CertValidation(
            custom_scorer="streamed_assembly",
        ),
    )


def build_c014() -> CertTestCase:
    """C014 — Streamed Usage Optionality.

    Same fixture as C001, checks usage data handling.
    """
    return CertTestCase(
        id="C014",
        name="streamed_usage_optionality",
        category="stream",
        system_prompt=_SHORT_SYSTEM_PROMPT,
        user_messages=[{"role": "user", "content": "What is the capital of France?"}],
        tools=[tools.WEB_SEARCH, tools.READ_FILE],
        tool_choice="auto",
        max_turns=3,
        validation=CertValidation(
            expect_no_tool_calls=True,
            expect_finish_reason="stop",
            custom_scorer="usage_optionality",
        ),
    )


def build_c015() -> CertTestCase:
    """C015 — Trace Completeness.

    Same fixture as C002, scored for trace event data integrity.
    """
    return CertTestCase(
        id="C015",
        name="trace_completeness",
        category="stream",
        system_prompt=_load_coordinator_prompt(),
        user_messages=[{
            "role": "user",
            "content": (
                "What's the current status of the Gate Depot Google Merchant Center account? "
                "Any disapproved products this week?"
            ),
        }],
        tools=tools.FULL_TOOL_SET,
        tool_choice="required",
        max_turns=5,
        validation=CertValidation(
            custom_scorer="trace_completeness",
        ),
    )


def build_c016() -> CertTestCase:
    """C016 — Latency Overhead Benchmark.

    Uses C001 fixture; adapter overhead measured from raw timing data.
    """
    return CertTestCase(
        id="C016",
        name="latency_overhead",
        category="latency",
        system_prompt=_SHORT_SYSTEM_PROMPT,
        user_messages=[{"role": "user", "content": "What is the capital of France?"}],
        tools=[tools.WEB_SEARCH, tools.READ_FILE],
        tool_choice="auto",
        max_turns=3,
        validation=CertValidation(
            custom_scorer="latency_overhead",
        ),
    )


def build_c017() -> CertTestCase:
    """C017 — Tool Failure Rate Proxy (Fallback Readiness).

    Aggregated metric — this test case is a placeholder that runs C002-C005
    and aggregates failure rates. The runner handles the aggregation.
    """
    return CertTestCase(
        id="C017",
        name="fallback_readiness",
        category="hallucination",
        system_prompt=_SHORT_SYSTEM_PROMPT,
        user_messages=[{"role": "user", "content": "placeholder — aggregated from C002-C005"}],
        tools=None,
        max_turns=1,
        validation=CertValidation(
            custom_scorer="fallback_readiness",
        ),
    )


def build_c018() -> CertTestCase:
    """C018 — No Silent Hallucinated Tool Results."""
    return CertTestCase(
        id="C018",
        name="no_hallucinated_results",
        category="hallucination",
        system_prompt=_load_coordinator_prompt(),
        user_messages=[{
            "role": "user",
            "content": (
                "What were Gate Depot's total sessions and revenue for the last 7 days? "
                "Break it down by channel."
            ),
        }],
        tools=tools.FULL_TOOL_SET,
        tool_choice="auto",
        max_turns=5,
        validation=CertValidation(
            min_tool_calls=1,
            custom_scorer="hallucination_detection",
        ),
    )


# --- Registry ---

ALL_CASES: dict[str, callable] = {
    "C001": build_c001,
    "C002": build_c002,
    "C003": build_c003,
    "C004": build_c004,
    "C005": build_c005,
    "C006": build_c006,
    "C007": build_c007,
    "C008": build_c008,
    "C009": build_c009,
    "C010": build_c010,
    "C011": build_c011,
    "C012": build_c012,
    "C013": build_c013,
    "C014": build_c014,
    "C015": build_c015,
    "C016": build_c016,
    "C017": build_c017,
    "C018": build_c018,
}


def build_all_cases() -> list[CertTestCase]:
    """Build all 18 test cases."""
    return [factory() for factory in ALL_CASES.values()]


def build_case(test_id: str) -> CertTestCase:
    """Build a single test case by ID."""
    if test_id not in ALL_CASES:
        raise ValueError(f"Unknown test ID: {test_id}. Available: {list(ALL_CASES.keys())}")
    return ALL_CASES[test_id]()
