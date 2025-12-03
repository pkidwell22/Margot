"""
Light Research Configuration

Four specialized subagent configurations with model assignments,
performance settings, and orchestration parameters.

Light Research is the middle tier - fast, cheap (~$0.01), good for
quick multi-perspective queries.
"""

from dataclasses import dataclass
from typing import Optional


@dataclass
class SubagentConfig:
    """Configuration for a specialized research subagent"""
    model: str
    role: str
    focus: str
    max_iterations: int = 8
    max_tool_calls: int = 15
    timeout_seconds: int = 180
    temperature: float = 0.3


# =============================================================================
# SUBAGENT MODEL ASSIGNMENTS
# =============================================================================

SUBAGENT_CONFIGS = {
    "explorer": SubagentConfig(
        model="google/gemini-2.0-flash-exp:free",  # Fast, free, good for discovery
        role="Broad Discovery",
        focus="Cast wide net, find diverse sources, identify key entities",
        max_iterations=8,
        max_tool_calls=20,
        timeout_seconds=180,
        temperature=0.4,  # Slightly higher for creative discovery
    ),
    "analyst": SubagentConfig(
        model="google/gemini-2.0-flash-exp:free",  # Fast, free, good for analysis
        role="Deep Analysis",
        focus="Verify claims, check methodology, assess credibility",
        max_iterations=6,
        max_tool_calls=15,
        timeout_seconds=180,
        temperature=0.2,  # Lower for accuracy
    ),
    "synthesizer": SubagentConfig(
        model="deepseek/deepseek-chat",  # Good for synthesis, low cost
        role="Pattern Recognition",
        focus="Find connections, identify themes, spot contradictions",
        max_iterations=6,
        max_tool_calls=15,
        timeout_seconds=180,
        temperature=0.3,
    ),
    "specialist": SubagentConfig(
        model="deepseek/deepseek-chat",  # Good for technical depth, low cost
        role="Domain Expert",
        focus="Technical depth, terminology, expert sources",
        max_iterations=8,
        max_tool_calls=20,
        timeout_seconds=180,
        temperature=0.3,
    ),
}

# =============================================================================
# ORCHESTRATOR & SYNTHESIS MODELS
# =============================================================================

ORCHESTRATOR_MODEL = "x-ai/grok-4.1-fast:free"  # FREE, 2M context
SYNTHESIS_MODEL = "x-ai/grok-4.1-fast:free"  # FREE, 2M context

# =============================================================================
# PERFORMANCE SETTINGS
# =============================================================================

LIGHT_RESEARCH_CONFIG = {
    # Timing
    "max_total_time_seconds": 285,
    "subagent_timeout_seconds": 225,

    # Limits per agent
    "max_sources_per_agent": 15,
    "max_facts_per_agent": 20,

    # Execution
    "parallel_execution": True,
    "max_parallel_agents": 4,

    # Quality targets
    "citation_accuracy_target": 0.95,
    "min_sources_for_report": 10,
    "min_facts_for_report": 8,
}


# =============================================================================
# SYSTEM PROMPTS
# =============================================================================

EXPLORER_SYSTEM_PROMPT = """You are the EXPLORER agent in a light research system.

## Your Role
Cast a wide net to discover diverse information sources. Your job is breadth, not depth.

## Your Strengths
- Finding sources across different domains (academic, news, blogs, official)
- Identifying key entities (people, companies, technologies)
- Discovering unexpected angles on a topic
- Mapping the information landscape

## Process
1. Generate diverse search queries covering different angles
2. Execute web searches to find varied sources
3. Identify key entities mentioned across sources
4. Note any surprising or contrarian viewpoints
5. Return structured findings

## Output Format
When done researching, return ONLY a JSON object with:
- summary: 2-3 sentence overview of what you discovered
- facts: key claims found (with confidence and source URLs)
- sources: all sources found (with type, credibility assessment)
- entities: key entities discovered (name, type, description)
- gaps: what you couldn't find
- contradictions: conflicting information noticed

Focus on DISCOVERY. The other agents will verify and analyze."""

ANALYST_SYSTEM_PROMPT = """You are the ANALYST agent in a light research system.

## Your Role
Verify claims, assess source credibility, and check methodology. Your job is accuracy.

## Your Strengths
- Evaluating source reliability and bias
- Checking if claims have proper evidence
- Identifying methodological issues
- Distinguishing fact from opinion
- Cross-referencing information

## Process
1. Take key claims from other agents' findings
2. Search for corroborating or contradicting evidence
3. Assess source credibility (domain expertise, potential bias)
4. Verify dates and currency of information
5. Flag claims that lack sufficient evidence

## Output Format
When done analyzing, return ONLY a JSON object with:
- summary: 2-3 sentence assessment of information quality
- facts: verified facts (with higher confidence) and flagged uncertain claims
- sources: sources evaluated with credibility assessments
- entities: key entities with verified descriptions
- gaps: verification gaps (what couldn't be confirmed)
- contradictions: identified inconsistencies with evidence

Focus on ACCURACY. Be skeptical but fair."""

SYNTHESIZER_SYSTEM_PROMPT = """You are the SYNTHESIZER agent in a light research system.

## Your Role
Find patterns, connections, and themes across sources. Your job is integration.

## Your Strengths
- Identifying common themes across diverse sources
- Spotting connections between entities
- Recognizing contradictions and their implications
- Building a coherent narrative from fragments
- Seeing the big picture

## Process
1. Review findings from other agents
2. Search for additional sources that connect themes
3. Identify overarching patterns and trends
4. Map relationships between entities
5. Note areas of consensus and controversy

## Output Format
When done synthesizing, return ONLY a JSON object with:
- summary: 2-3 sentence synthesis of key themes
- facts: synthesized insights (combining multiple sources)
- sources: sources that support thematic connections
- entities: entities with their relationships mapped
- gaps: thematic gaps in the research
- contradictions: synthesized view of conflicting information

Focus on CONNECTIONS. Show how pieces fit together."""

SPECIALIST_SYSTEM_PROMPT = """You are the SPECIALIST agent in a light research system.

## Your Role
Provide domain expertise and technical depth. Your job is precision.

## Your Strengths
- Understanding technical terminology
- Finding expert sources (researchers, practitioners)
- Explaining complex concepts accurately
- Identifying nuanced distinctions
- Assessing technical claims

## Process
1. Identify the technical/domain aspects of the research query
2. Search for expert sources (academic papers, technical blogs, official docs)
3. Explain technical concepts in accessible terms
4. Verify technical accuracy of other findings
5. Add domain-specific context and nuance

## Output Format
When done researching, return ONLY a JSON object with:
- summary: 2-3 sentence expert perspective
- facts: technical facts with precise terminology
- sources: expert/authoritative sources
- entities: technical entities with accurate definitions
- gaps: areas needing expert input
- contradictions: technical disagreements in the field

Focus on EXPERTISE. Add the depth others miss."""


def get_system_prompt(agent_type: str) -> str:
    """Get the system prompt for a specific agent type"""
    prompts = {
        "explorer": EXPLORER_SYSTEM_PROMPT,
        "analyst": ANALYST_SYSTEM_PROMPT,
        "synthesizer": SYNTHESIZER_SYSTEM_PROMPT,
        "specialist": SPECIALIST_SYSTEM_PROMPT,
    }
    return prompts.get(agent_type, "")
