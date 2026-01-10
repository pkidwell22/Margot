"""
Deep Research V2 - Orchestrator

Handles the orchestration phase of deep research:
1. Analyzing user queries
2. Deciding if clarifying questions are needed
3. Generating 4 distinct research angles
4. Assigning angles to agents
"""

import json
import logging
import re
from typing import Optional, Dict, Tuple, List
from datetime import datetime

from app.services.llm_service import get_llm_service
from app.services.deep_research_v2.config import (
    ORCHESTRATOR_MODEL,
    ORCHESTRATOR_CONFIG,
    RESEARCHER_CONFIGS,
)
from app.services.deep_research_v2.models import (
    AngleAssignment,
    ResearchAngles,
    ResearchComplexity,
)
from app.services.deep_research_v2.prompt_manager import (
    PromptManager,
    build_orchestrator_message,
)

logger = logging.getLogger(__name__)


class DeepResearchOrchestrator:
    """
    Orchestrates the deep research process.

    Responsibilities:
    - Analyze user queries for ambiguity
    - Generate clarifying questions when needed
    - Create 4 distinct research angles
    - Assign angles to agent models
    """

    def __init__(self):
        self.llm = get_llm_service()
        self.config = ORCHESTRATOR_CONFIG

    async def process_query(
        self,
        query: str,
        clarifications: Optional[Dict[str, str]] = None,
        user_context: Optional[str] = None,
        skip_clarification: bool = False,
    ) -> ResearchAngles:
        """
        Process a research query and return angles or clarifying questions.

        Args:
            query: The user's research query
            clarifications: Optional previous clarification responses
            user_context: Optional additional context
            skip_clarification: If True, skip clarifying questions

        Returns:
            ResearchAngles with either:
            - needs_clarification=True + questions
            - needs_clarification=False + angles
        """
        logger.info(f"[ORCHESTRATOR] Processing query: {query[:100]}...")

        # Build messages for orchestrator
        system_prompt = PromptManager.get_orchestrator_prompt()
        user_message = build_orchestrator_message(
            query=query,
            clarifications=clarifications,
            user_context=user_context,
        )

        # Add instruction to skip clarification if requested
        if skip_clarification:
            user_message += "\n\n**IMPORTANT: Skip clarifying questions and generate angles directly.**"

        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_message},
        ]

        try:
            # Call orchestrator model
            response = await self.llm.get_completion(
                messages=messages,
                model=ORCHESTRATOR_MODEL,
                temperature=self.config["temperature"],
                max_tokens=self.config["max_tokens"],
            )

            content = response.get("content", "")

            # Parse JSON response
            result = self._parse_orchestrator_response(content)

            # Assign agents to angles if we have angles
            if result.angles:
                result = self._assign_agents_to_angles(result)

            logger.info(
                f"[ORCHESTRATOR] Result: needs_clarification={result.needs_clarification}, "
                f"angles={len(result.angles or [])}"
            )

            return result

        except Exception as e:
            logger.error(f"[ORCHESTRATOR] Error processing query: {e}")
            raise

    def _parse_orchestrator_response(self, content: str) -> ResearchAngles:
        """
        Parse the orchestrator's JSON response.

        Handles both clean JSON and markdown-wrapped JSON.
        """
        # Try to extract JSON from markdown code blocks
        json_match = re.search(r"```(?:json)?\s*\n?([\s\S]*?)\n?```", content)
        if json_match:
            json_str = json_match.group(1).strip()
        else:
            # Try to find raw JSON
            json_str = content.strip()
            # Remove any leading/trailing non-JSON text
            if "{" in json_str:
                start = json_str.index("{")
                end = json_str.rindex("}") + 1
                json_str = json_str[start:end]

        try:
            data = json.loads(json_str)
            logger.info(f"[ORCHESTRATOR] Parsed JSON: needs_clarification={data.get('needs_clarification')}, has_angles={len(data.get('angles', []))}, has_questions={len(data.get('questions', []))}")
        except json.JSONDecodeError as e:
            logger.error(f"[ORCHESTRATOR] Failed to parse JSON: {e}")
            logger.debug(f"[ORCHESTRATOR] Raw content: {content}")
            # Return default asking for clarification
            return ResearchAngles(
                needs_clarification=True,
                questions=[
                    "Could you provide more details about what you'd like me to research?",
                    "What specific aspects are you most interested in?"
                ],
                reasoning="Unable to parse query - requesting clarification."
            )

        # Handle needs_clarification case
        if data.get("needs_clarification", False):
            questions = data.get("questions", [])
            # Ensure we always have questions if clarification is needed
            if not questions:
                questions = [
                    "Could you provide more details about what you'd like me to research?",
                    "What specific aspects are most important to you?"
                ]
            logger.info(f"[ORCHESTRATOR] Clarification needed with {len(questions)} questions")
            return ResearchAngles(
                needs_clarification=True,
                questions=questions,
                reasoning=data.get("reasoning", ""),
            )

        # Parse angles
        angles = []
        for angle_data in data.get("angles", []):
            angle = AngleAssignment(
                angle_id=angle_data.get("angle_id", len(angles) + 1),
                title=angle_data.get("title", f"Angle {len(angles) + 1}"),
                description=angle_data.get("description", ""),
                key_questions=angle_data.get("key_questions", []),
                suggested_search_types=angle_data.get("suggested_search_types", ["web"]),
            )
            angles.append(angle)

        # Parse complexity
        complexity_str = data.get("estimated_complexity", "moderate").lower()
        complexity = ResearchComplexity(complexity_str) if complexity_str in ["simple", "moderate", "complex"] else ResearchComplexity.MODERATE

        return ResearchAngles(
            needs_clarification=False,
            angles=angles,
            reasoning=data.get("reasoning", ""),
            estimated_complexity=complexity,
        )

    def _assign_agents_to_angles(self, result: ResearchAngles) -> ResearchAngles:
        """
        Assign agent models to each angle.

        Maps angle_id 1-4 to agent_1 through agent_4.
        """
        if not result.angles:
            return result

        agent_keys = list(RESEARCHER_CONFIGS.keys())  # agent_1, agent_2, agent_3, agent_4

        for i, angle in enumerate(result.angles):
            if i < len(agent_keys):
                agent_key = agent_keys[i]
                config = RESEARCHER_CONFIGS[agent_key]
                angle.assigned_agent = config.model

        return result

    def check_query_ambiguity(self, query: str) -> Tuple[bool, str]:
        """
        Quick heuristic check for query ambiguity.

        Returns:
            (is_ambiguous, reason)
        """
        query_lower = query.lower().strip()

        # Check for ambiguity keywords
        ambiguity_keywords = self.config.get("ambiguity_keywords", [])
        for keyword in ambiguity_keywords:
            if query_lower.startswith(keyword) or f" {keyword} " in query_lower:
                # But check if it's followed by specific details
                if len(query.split()) < 5:
                    return True, f"Query starts with '{keyword}' but lacks specifics"

        # Check for clear query patterns
        clear_patterns = self.config.get("clear_query_patterns", [])
        for pattern in clear_patterns:
            if re.search(pattern, query_lower):
                return False, "Query matches clear question pattern"

        # Very short queries are ambiguous
        if len(query.split()) < 4:
            return True, "Query is very short"

        return False, "Query appears specific enough"

    def format_angles_for_user(self, angles: ResearchAngles) -> str:
        """
        Format angles for display to the user before research begins.
        """
        if not angles.angles:
            return "No angles generated."

        lines = ["I'll research this from 4 angles:\n"]

        for angle in angles.angles:
            lines.append(f"**{angle.angle_id}. {angle.title}**")
            lines.append(angle.description)
            lines.append("Key questions:")
            for q in angle.key_questions:
                lines.append(f"  - {q}")
            lines.append("")

        lines.append(f"\n*Estimated complexity: {angles.estimated_complexity.value}*")
        lines.append("\nStarting research now. This will take approximately 2-3 minutes.")

        return "\n".join(lines)


# =============================================================================
# CONVENIENCE FUNCTIONS
# =============================================================================

async def generate_research_angles(
    query: str,
    clarifications: Optional[Dict[str, str]] = None,
    user_context: Optional[str] = None,
    skip_clarification: bool = False,
) -> ResearchAngles:
    """
    Convenience function to generate research angles.

    This is the main entry point for angle generation.
    """
    orchestrator = DeepResearchOrchestrator()
    return await orchestrator.process_query(
        query=query,
        clarifications=clarifications,
        user_context=user_context,
        skip_clarification=skip_clarification,
    )


def needs_clarification(query: str) -> Tuple[bool, str]:
    """
    Quick check if a query likely needs clarification.

    This is a heuristic check - the actual decision is made by the LLM.
    """
    orchestrator = DeepResearchOrchestrator()
    return orchestrator.check_query_ambiguity(query)
