"""
Perspective Discovery Service

Discovers diverse research perspectives for comprehensive topic coverage.
Inspired by Stanford STORM's multi-perspective question asking.
"""

import logging
from typing import List, Optional, Dict, Any, Callable, Awaitable

from app.models.research import (
    Perspective, PerspectiveType, SourceType,
    ResearchPhase, ResearchEvent, ResearchEventType
)
from app.services.llm_service import LLMService
from app.services.firecrawl_service import FirecrawlService

logger = logging.getLogger(__name__)


# ============================================================================
# PERSPECTIVE TEMPLATES
# ============================================================================

PERSPECTIVE_TEMPLATES: Dict[PerspectiveType, Dict[str, Any]] = {
    PerspectiveType.ACADEMIC: {
        "name": "Academic & Research",
        "description": "Peer-reviewed research, academic papers, and scholarly analysis",
        "question_types": [
            "What does the research literature say about {topic}?",
            "What empirical studies have been conducted on {topic}?",
            "What theoretical frameworks explain {topic}?",
            "What are the methodological approaches to studying {topic}?"
        ],
        "suggested_sources": [SourceType.WEB, SourceType.ACADEMIC],
        "search_modifiers": ["research", "study", "paper", "academic", "peer-reviewed"]
    },
    PerspectiveType.INDUSTRY: {
        "name": "Industry & Practical",
        "description": "Real-world applications, company implementations, and practitioner insights",
        "question_types": [
            "Which companies are leading in {topic}?",
            "What are the practical challenges of implementing {topic}?",
            "What case studies demonstrate success with {topic}?",
            "What tools and technologies are used for {topic}?"
        ],
        "suggested_sources": [SourceType.WEB, SourceType.GITHUB],
        "search_modifiers": ["implementation", "case study", "enterprise", "production"]
    },
    PerspectiveType.HISTORICAL: {
        "name": "Historical & Context",
        "description": "Evolution of the topic, key milestones, and foundational concepts",
        "question_types": [
            "How has {topic} evolved over time?",
            "What were the key breakthroughs in {topic}?",
            "Who are the pioneers of {topic}?",
            "What earlier approaches led to current {topic}?"
        ],
        "suggested_sources": [SourceType.WEB],
        "search_modifiers": ["history", "evolution", "timeline", "origin", "development"]
    },
    PerspectiveType.CONTRARIAN: {
        "name": "Critical & Contrarian",
        "description": "Criticisms, limitations, alternative viewpoints, and potential drawbacks",
        "question_types": [
            "What are the main criticisms of {topic}?",
            "What are the limitations of {topic}?",
            "What alternative approaches exist to {topic}?",
            "What are the risks or downsides of {topic}?"
        ],
        "suggested_sources": [SourceType.WEB],
        "search_modifiers": ["criticism", "problems", "limitations", "alternatives", "risks"]
    },
    PerspectiveType.FUTURE: {
        "name": "Future & Trends",
        "description": "Emerging trends, predictions, and future directions",
        "question_types": [
            "What are the emerging trends in {topic}?",
            "What predictions exist for the future of {topic}?",
            "What innovations are expected in {topic}?",
            "How might {topic} evolve in the next 5 years?"
        ],
        "suggested_sources": [SourceType.WEB],
        "search_modifiers": ["trends", "future", "predictions", "emerging", "2025", "2026"]
    },
    PerspectiveType.TECHNICAL: {
        "name": "Technical & Implementation",
        "description": "Architecture, implementation details, and technical specifications",
        "question_types": [
            "What is the technical architecture of {topic}?",
            "How is {topic} implemented in practice?",
            "What are the technical requirements for {topic}?",
            "What APIs or interfaces does {topic} provide?"
        ],
        "suggested_sources": [SourceType.WEB, SourceType.GITHUB],
        "search_modifiers": ["technical", "architecture", "implementation", "API", "code"]
    },
    PerspectiveType.POLICY: {
        "name": "Policy & Regulation",
        "description": "Legal frameworks, regulations, ethical guidelines, and governance",
        "question_types": [
            "What regulations apply to {topic}?",
            "What ethical guidelines exist for {topic}?",
            "How do different countries regulate {topic}?",
            "What governance frameworks address {topic}?"
        ],
        "suggested_sources": [SourceType.WEB],
        "search_modifiers": ["regulation", "policy", "legal", "ethics", "governance"]
    },
    PerspectiveType.USER: {
        "name": "User Experience & Adoption",
        "description": "User perspectives, adoption patterns, and real-world experiences",
        "question_types": [
            "How do users experience {topic}?",
            "What is the adoption rate of {topic}?",
            "What are common user challenges with {topic}?",
            "What do reviews say about {topic}?"
        ],
        "suggested_sources": [SourceType.WEB],
        "search_modifiers": ["review", "user experience", "adoption", "feedback"]
    }
}


# ============================================================================
# PERSPECTIVE DISCOVERY SERVICE
# ============================================================================

class PerspectiveDiscoveryService:
    """
    Discovers diverse research perspectives for a given topic.

    Uses a two-step process:
    1. Initial search to understand the topic landscape
    2. LLM analysis to identify relevant perspectives and questions
    """

    def __init__(
        self,
        llm_service: LLMService,
        search_service: FirecrawlService,
        max_perspectives: int = 4
    ):
        self.llm = llm_service
        self.search = search_service
        self.max_perspectives = max_perspectives

    async def discover_perspectives(
        self,
        query: str,
        custom_perspectives: Optional[List[str]] = None,
        emit_event: Optional[Callable[[ResearchEvent], Awaitable[None]]] = None
    ) -> List[Perspective]:
        """
        Discover research perspectives for a query.

        Args:
            query: The research query
            custom_perspectives: User-specified perspectives to include
            emit_event: Callback to emit SSE events

        Returns:
            List of 3-5 Perspective objects with key questions
        """
        logger.info(f"[PERSPECTIVE] Discovering perspectives for: {query[:50]}...")

        # Step 1: Initial search to understand the landscape
        landscape = await self._explore_landscape(query)

        # Step 2: Identify relevant perspective types
        perspective_types = await self._identify_perspective_types(
            query,
            landscape,
            custom_perspectives
        )

        # Step 3: Generate specific questions for each perspective
        perspectives = []
        for i, ptype in enumerate(perspective_types[:self.max_perspectives]):
            perspective = await self._build_perspective(query, ptype, landscape)
            perspectives.append(perspective)

            # Emit event for UI
            if emit_event:
                await emit_event(ResearchEvent(
                    event_type=ResearchEventType.PERSPECTIVE_DISCOVERED,
                    research_id="",  # Will be set by caller
                    phase=ResearchPhase.DISCOVERING,
                    progress_percent=10 + (i * 5),
                    data={
                        "perspective": perspective.model_dump(),
                        "index": i,
                        "total": len(perspective_types)
                    }
                ))

        logger.info(f"[PERSPECTIVE] Discovered {len(perspectives)} perspectives")
        return perspectives

    async def _explore_landscape(self, query: str) -> Dict[str, Any]:
        """
        Perform initial search to understand the topic landscape.
        Returns key themes, entities, and context.
        """
        # Broad search to understand the topic
        search_response = await self.search.search_web(
            query=query,
            num_results=10
        )

        # Extract results from the response
        search_results = search_response.get("results", []) if search_response.get("success") else []

        # Extract landscape information using LLM
        landscape_prompt = f"""Analyze these search results about "{query}" and extract:

1. **Key Themes**: What are the main themes/subtopics that appear?
2. **Key Entities**: What companies, people, technologies, or concepts are mentioned?
3. **Topic Type**: Is this primarily technical, business, scientific, policy, or cultural?
4. **Controversy Level**: Is this topic controversial or settled?
5. **Recency**: Is this an emerging topic or well-established?

Search Results:
{self._format_search_results(search_results)}

Respond in JSON format:
{{
    "key_themes": ["theme1", "theme2", ...],
    "key_entities": ["entity1", "entity2", ...],
    "topic_type": "technical|business|scientific|policy|cultural",
    "controversy_level": "high|medium|low",
    "recency": "emerging|recent|established",
    "summary": "Brief 2-sentence summary of what this topic is about"
}}"""

        try:
            response = await self.llm.get_completion(
                messages=[{"role": "user", "content": landscape_prompt}],
                temperature=0.3,
                max_tokens=500
            )

            import json
            # Extract JSON from response
            content = response.get("content", "{}")
            # Handle potential markdown code blocks
            if "```json" in content:
                content = content.split("```json")[1].split("```")[0]
            elif "```" in content:
                content = content.split("```")[1].split("```")[0]

            return json.loads(content.strip())
        except Exception as e:
            logger.warning(f"[PERSPECTIVE] Failed to parse landscape: {e}")
            return {
                "key_themes": [],
                "key_entities": [],
                "topic_type": "general",
                "controversy_level": "medium",
                "recency": "recent",
                "summary": query
            }

    async def _identify_perspective_types(
        self,
        query: str,
        landscape: Dict[str, Any],
        custom_perspectives: Optional[List[str]] = None
    ) -> List[PerspectiveType]:
        """
        Identify which perspective types are most relevant for this query.
        """
        # Build prompt to select perspectives
        custom_note = f"User also requested these specific angles: {', '.join(custom_perspectives)}" if custom_perspectives else ""

        selection_prompt = f"""Given this research query and topic analysis, select the most valuable research perspectives.

Query: "{query}"

Topic Analysis:
- Type: {landscape.get('topic_type', 'general')}
- Themes: {', '.join(landscape.get('key_themes', [])[:5])}
- Controversy: {landscape.get('controversy_level', 'medium')}
- Recency: {landscape.get('recency', 'recent')}
- Summary: {landscape.get('summary', '')}

Available Perspectives:
1. ACADEMIC - Research papers, scholarly analysis
2. INDUSTRY - Company implementations, practitioner insights
3. HISTORICAL - Evolution, key milestones, context
4. CONTRARIAN - Criticisms, limitations, alternatives
5. FUTURE - Emerging trends, predictions
6. TECHNICAL - Architecture, implementation details
7. POLICY - Regulations, ethics, governance
8. USER - User experiences, adoption patterns

{custom_note}

Select 3-5 perspectives that would provide the most comprehensive understanding.
Consider:
- Topic type (technical topics need TECHNICAL, policy topics need POLICY)
- Controversy level (high controversy needs CONTRARIAN)
- Recency (emerging topics need FUTURE)
- Always include at least one of ACADEMIC or INDUSTRY for credibility

Respond with just the perspective names, one per line:"""

        try:
            response = await self.llm.get_completion(
                messages=[{"role": "user", "content": selection_prompt}],
                temperature=0.3,
                max_tokens=100
            )

            content = response.get("content", "")
            selected = []

            for line in content.strip().split("\n"):
                line = line.strip().upper().replace("-", "_")
                # Remove any numbering or bullets
                for char in [".", ")", "-", "*", "\u2022"]:
                    if char in line:
                        line = line.split(char)[-1].strip()

                try:
                    ptype = PerspectiveType(line.lower())
                    if ptype not in selected:
                        selected.append(ptype)
                except ValueError:
                    continue

            # Ensure we have at least 3 perspectives
            if len(selected) < 3:
                defaults = [PerspectiveType.INDUSTRY, PerspectiveType.ACADEMIC, PerspectiveType.FUTURE]
                for d in defaults:
                    if d not in selected and len(selected) < 3:
                        selected.append(d)

            return selected[:self.max_perspectives]

        except Exception as e:
            logger.warning(f"[PERSPECTIVE] Failed to identify types: {e}")
            # Return sensible defaults
            return [
                PerspectiveType.INDUSTRY,
                PerspectiveType.ACADEMIC,
                PerspectiveType.FUTURE,
                PerspectiveType.CONTRARIAN
            ][:self.max_perspectives]

    async def _build_perspective(
        self,
        query: str,
        ptype: PerspectiveType,
        landscape: Dict[str, Any]
    ) -> Perspective:
        """
        Build a complete perspective with specific questions for the query.
        """
        template = PERSPECTIVE_TEMPLATES.get(ptype, PERSPECTIVE_TEMPLATES[PerspectiveType.INDUSTRY])

        # Generate specific questions for this query and perspective
        questions_prompt = f"""Generate 3-5 specific research questions for this topic from this perspective.

Topic: "{query}"
Perspective: {template['name']} - {template['description']}
Topic Context: {landscape.get('summary', '')}
Key Entities: {', '.join(landscape.get('key_entities', [])[:5])}

Example question patterns for this perspective:
{chr(10).join('- ' + q for q in template['question_types'][:3])}

Generate questions that are:
1. Specific to "{query}" (not generic)
2. Answerable through research (not philosophical)
3. Valuable for understanding the topic
4. Distinct from each other

Respond with just the questions, one per line:"""

        try:
            response = await self.llm.get_completion(
                messages=[{"role": "user", "content": questions_prompt}],
                temperature=0.5,
                max_tokens=300
            )

            content = response.get("content", "")
            questions = []

            for line in content.strip().split("\n"):
                line = line.strip()
                # Remove numbering/bullets
                for prefix in ["- ", "\u2022 ", "* "]:
                    if line.startswith(prefix):
                        line = line[len(prefix):]
                if line and len(line) > 10:
                    # Remove number prefixes like "1. " or "1) "
                    if len(line) > 3 and line[0].isdigit() and line[1] in ".)" and line[2] == " ":
                        line = line[3:]
                    questions.append(line)

            # Fallback to template questions if generation failed
            if not questions:
                questions = [q.format(topic=query) for q in template['question_types'][:4]]

        except Exception as e:
            logger.warning(f"[PERSPECTIVE] Failed to generate questions: {e}")
            questions = [q.format(topic=query) for q in template['question_types'][:4]]

        return Perspective(
            type=ptype,
            name=template['name'],
            description=template['description'],
            key_questions=questions[:5],
            suggested_sources=template['suggested_sources'],
            priority=self._get_priority(ptype, landscape)
        )

    def _get_priority(self, ptype: PerspectiveType, landscape: Dict[str, Any]) -> int:
        """Determine priority based on topic type and perspective."""
        topic_type = landscape.get('topic_type', 'general')

        # Priority mapping based on topic type
        priority_map = {
            'technical': {PerspectiveType.TECHNICAL: 1, PerspectiveType.INDUSTRY: 2},
            'business': {PerspectiveType.INDUSTRY: 1, PerspectiveType.FUTURE: 2},
            'scientific': {PerspectiveType.ACADEMIC: 1, PerspectiveType.TECHNICAL: 2},
            'policy': {PerspectiveType.POLICY: 1, PerspectiveType.CONTRARIAN: 2},
            'cultural': {PerspectiveType.USER: 1, PerspectiveType.HISTORICAL: 2}
        }

        type_priorities = priority_map.get(topic_type, {})
        return type_priorities.get(ptype, 3)

    def _format_search_results(self, results: List[Dict]) -> str:
        """Format search results for LLM consumption."""
        formatted = []
        for i, r in enumerate(results[:10], 1):
            formatted.append(f"{i}. {r.get('title', 'No title')}")
            formatted.append(f"   URL: {r.get('url', 'No URL')}")
            snippet = r.get('snippet', r.get('description', 'No snippet'))
            formatted.append(f"   {snippet[:200] if snippet else 'No snippet'}")
            formatted.append("")
        return "\n".join(formatted)
