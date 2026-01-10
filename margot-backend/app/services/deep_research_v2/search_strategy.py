"""
Deep Research V2 - Search Strategy Manager

Manages structured search strategies for different research phases.
Ensures comprehensive coverage of topics through varied query approaches.
"""

import logging
from typing import Dict, List, Optional, Tuple, Any
from pydantic import BaseModel, Field

from app.services.deep_research_v2.models import SearchRecord, SearchType

logger = logging.getLogger(__name__)


# =============================================================================
# DATA MODELS
# =============================================================================

class ValidationResult(BaseModel):
    """Result of search coverage validation."""
    valid: bool
    issues: List[str] = Field(default_factory=list)
    strategies_used: List[str] = Field(default_factory=list)
    total_searches: int = 0
    recommendations: List[str] = Field(default_factory=list)


class StrategyConfig(BaseModel):
    """Configuration for a search strategy."""
    purpose: str
    templates: List[str]
    phase: int = Field(ge=1, le=5)
    required: bool = False
    dynamic: bool = False


# =============================================================================
# SEARCH STRATEGY MANAGER
# =============================================================================

class SearchStrategyManager:
    """
    Manages structured search strategies for different research phases.

    Implements 8 search strategy categories to ensure comprehensive
    topic coverage and prevent shallow research.
    """

    STRATEGIES: Dict[str, Dict[str, Any]] = {
        "definitional": {
            "purpose": "Understand basic concepts and terminology",
            "templates": [
                "{topic} definition",
                "{topic} explained",
                "what is {topic}",
                "{topic} overview introduction",
            ],
            "phase": 2,  # Broad Discovery
            "required": False,
            "dynamic": False,
        },

        "evidential": {
            "purpose": "Find data, statistics, and research",
            "templates": [
                "{topic} research studies",
                "{topic} data statistics",
                "{topic} evidence findings",
                "{topic} empirical research",
                "{topic} case study",
            ],
            "phase": 3,  # Deep Dive
            "required": False,
            "dynamic": False,
        },

        "critical": {
            "purpose": "Find counterarguments and criticism",
            "templates": [
                "{topic} criticism",
                "{topic} problems issues",
                "{topic} controversy debate",
                "arguments against {topic}",
                "{topic} failures",
                "{topic} skepticism",
                "why {topic} wrong",
            ],
            "phase": 4,  # Verification & Critique
            "required": True,  # At least one search from this category
            "dynamic": False,
        },

        "comparative": {
            "purpose": "Compare with alternatives",
            "templates": [
                "{topic} vs alternatives",
                "{topic} compared to",
                "{topic} pros cons",
                "{topic} advantages disadvantages",
            ],
            "phase": 3,  # Deep Dive
            "required": False,
            "dynamic": False,
        },

        "temporal": {
            "purpose": "Understand historical evolution",
            "templates": [
                "{topic} history timeline",
                "{topic} evolution over time",
                "{topic} recent developments 2024 2025",
                "{topic} future predictions",
                "how {topic} changed",
            ],
            "phase": 3,  # Deep Dive
            "required": False,
            "dynamic": False,
        },

        "expert": {
            "purpose": "Find authoritative sources",
            "templates": [
                "{topic} expert opinion",
                "{topic} academic research",
                "site:edu {topic}",
                "site:gov {topic}",
                "{topic} peer reviewed",
                "{topic} journal article",
            ],
            "phase": 3,  # Deep Dive
            "required": False,
            "dynamic": False,
        },

        "stakeholder": {
            "purpose": "Understand different perspectives",
            "templates": [
                "{topic} {stakeholder_a} perspective",
                "{topic} {stakeholder_b} view",
                "{topic} industry view",
                "{topic} consumer perspective",
                "who benefits from {topic}",
                "who opposes {topic}",
            ],
            "phase": 3,  # Deep Dive
            "required": False,
            "dynamic": False,
        },

        "entity_specific": {
            "purpose": "Deep dive on discovered entities",
            "templates": [
                "{entity_name}",
                "{entity_name} {topic}",
                "{entity_name} background",
                "{entity_name} involvement {topic}",
            ],
            "phase": 3,  # Deep Dive
            "required": False,
            "dynamic": True,  # Generated based on discoveries
        },
    }

    def __init__(self):
        """Initialize the search strategy manager."""
        self.strategies = self.STRATEGIES.copy()
        logger.info(f"[SEARCH_STRATEGY] Initialized with {len(self.strategies)} strategies")

    def get_strategy_for_phase(self, phase: int) -> List[str]:
        """
        Get search strategies appropriate for a research phase.

        Args:
            phase: Research phase number (1-5)

        Returns:
            List of strategy names for that phase
        """
        return [
            name for name, config in self.strategies.items()
            if config["phase"] == phase
        ]

    def get_required_strategies(self) -> List[str]:
        """Get list of required strategy names."""
        return [
            name for name, config in self.strategies.items()
            if config.get("required", False)
        ]

    def generate_queries(
        self,
        strategy_name: str,
        topic: str,
        entities: Optional[List[str]] = None,
        stakeholders: Optional[Tuple[str, str]] = None
    ) -> List[str]:
        """
        Generate specific search queries from a strategy.

        Args:
            strategy_name: Name of the strategy to use
            topic: Main topic to research
            entities: Optional list of entities discovered (for entity_specific)
            stakeholders: Optional tuple of (stakeholder_a, stakeholder_b) names

        Returns:
            List of formatted search queries
        """
        if strategy_name not in self.strategies:
            logger.warning(f"[SEARCH_STRATEGY] Unknown strategy: {strategy_name}")
            return []

        strategy = self.strategies[strategy_name]
        queries = []

        for template in strategy["templates"]:
            try:
                query = template.format(
                    topic=topic,
                    entity_name=entities[0] if entities else "",
                    stakeholder_a=stakeholders[0] if stakeholders else "supporters",
                    stakeholder_b=stakeholders[1] if stakeholders else "critics",
                )
                # Clean up empty placeholders
                query = " ".join(query.split())  # Normalize whitespace
                if query and query != topic:  # Don't add empty or duplicate queries
                    queries.append(query)
            except (KeyError, IndexError) as e:
                logger.debug(f"[SEARCH_STRATEGY] Skipping template '{template}': {e}")
                continue

        return queries

    def generate_queries_for_phase(
        self,
        phase: int,
        topic: str,
        entities: Optional[List[str]] = None,
        stakeholders: Optional[Tuple[str, str]] = None,
        max_queries_per_strategy: int = 2
    ) -> Dict[str, List[str]]:
        """
        Generate queries for all strategies in a phase.

        Args:
            phase: Research phase number
            topic: Main topic to research
            entities: Optional discovered entities
            stakeholders: Optional stakeholder names
            max_queries_per_strategy: Max queries to generate per strategy

        Returns:
            Dict mapping strategy name to list of queries
        """
        phase_strategies = self.get_strategy_for_phase(phase)
        result = {}

        for strategy_name in phase_strategies:
            queries = self.generate_queries(
                strategy_name, topic, entities, stakeholders
            )
            result[strategy_name] = queries[:max_queries_per_strategy]

        return result

    def validate_search_coverage(
        self,
        searches_performed: List[SearchRecord]
    ) -> ValidationResult:
        """
        Validate that required search strategies were used.

        Args:
            searches_performed: List of search records from research

        Returns:
            ValidationResult with status and any issues
        """
        # Track which strategy types were used
        # Note: SearchRecord has search_type (SearchType enum), we need to track
        # the actual strategy type separately. For now we'll check by query content.
        strategies_used: set = set()
        criticism_search_found = False

        for search in searches_performed:
            # Infer strategy type from search type and query
            if search.search_type == SearchType.CRITICISM:
                strategies_used.add("critical")
                criticism_search_found = True
            elif search.search_type == SearchType.BROAD:
                strategies_used.add("definitional")
            elif search.search_type == SearchType.DEEP:
                strategies_used.add("evidential")
            elif search.search_type == SearchType.VERIFICATION:
                strategies_used.add("verification")

            # Also check query content for strategy indicators
            query_lower = search.query.lower()
            if any(kw in query_lower for kw in ["criticism", "problems", "against", "wrong", "failures"]):
                criticism_search_found = True
                strategies_used.add("critical")
            if any(kw in query_lower for kw in ["history", "evolution", "timeline", "2024", "2025"]):
                strategies_used.add("temporal")
            if any(kw in query_lower for kw in ["site:edu", "site:gov", "academic", "peer reviewed"]):
                strategies_used.add("expert")
            if any(kw in query_lower for kw in ["vs", "compared", "pros cons", "advantages"]):
                strategies_used.add("comparative")
            if any(kw in query_lower for kw in ["data", "statistics", "research", "study", "evidence"]):
                strategies_used.add("evidential")
            if any(kw in query_lower for kw in ["perspective", "view", "benefits", "opposes"]):
                strategies_used.add("stakeholder")

        issues = []
        recommendations = []

        # Check required strategies
        if not criticism_search_found:
            issues.append("REQUIRED: At least one criticism/counterargument search must be performed")

        # Recommendations for better coverage
        if len(strategies_used) < 3:
            recommendations.append("RECOMMENDED: Use at least 3 different search strategies for comprehensive coverage")

        if "expert" not in strategies_used:
            recommendations.append("RECOMMENDED: Include expert/academic source searches (site:edu, peer reviewed)")

        if len(searches_performed) < 5:
            recommendations.append(f"RECOMMENDED: Minimum 5 searches suggested, only {len(searches_performed)} performed")

        return ValidationResult(
            valid=len(issues) == 0,
            issues=issues,
            strategies_used=list(strategies_used),
            total_searches=len(searches_performed),
            recommendations=recommendations,
        )

    def get_strategy_info(self, strategy_name: str) -> Optional[Dict[str, Any]]:
        """Get information about a specific strategy."""
        return self.strategies.get(strategy_name)

    def get_all_strategies(self) -> Dict[str, Dict[str, Any]]:
        """Get all strategy configurations."""
        return self.strategies.copy()

    def get_strategy_prompt_guidance(self) -> str:
        """
        Generate prompt guidance text for search strategies.

        Returns:
            Markdown-formatted guidance for LLM prompts
        """
        lines = ["## Search Strategy Guidelines\n"]
        lines.append("Use varied search strategies across your research:\n")

        for name, config in self.strategies.items():
            phase = config["phase"]
            purpose = config["purpose"]
            templates = config["templates"][:2]  # First 2 examples
            required = " (REQUIRED)" if config.get("required", False) else ""

            examples = '", "'.join(templates)
            lines.append(f"**{name.replace('_', ' ').title()}** (Phase {phase}{required}): \"{examples}\"")
            lines.append(f"  Purpose: {purpose}\n")

        return "\n".join(lines)


# =============================================================================
# CONVENIENCE FUNCTIONS
# =============================================================================

def get_search_strategy_manager() -> SearchStrategyManager:
    """Get a new SearchStrategyManager instance."""
    return SearchStrategyManager()


def generate_critical_queries(topic: str) -> List[str]:
    """Quick function to generate critical/criticism queries for a topic."""
    manager = SearchStrategyManager()
    return manager.generate_queries("critical", topic)


def generate_discovery_queries(topic: str) -> List[str]:
    """Quick function to generate broad discovery queries for a topic."""
    manager = SearchStrategyManager()
    return manager.generate_queries("definitional", topic)
