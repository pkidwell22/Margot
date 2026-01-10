"""
Deep Research V2 - Insight Generator

Techniques for generating novel insights beyond simple summarization.
Pushes agents to analyze, synthesize, and generate original analytical contributions.
"""

import logging
from typing import Dict, List, Any
from pydantic import BaseModel, Field

logger = logging.getLogger(__name__)


# =============================================================================
# DATA MODELS
# =============================================================================

class InsightTechnique(BaseModel):
    """Configuration for an insight generation technique."""
    name: str
    description: str
    prompt: str
    category: str = "analysis"  # analysis, verification, synthesis


# =============================================================================
# INSIGHT GENERATOR
# =============================================================================

class InsightGenerator:
    """
    Techniques for generating novel insights beyond simple summarization.

    Implements 7 research techniques used by professional researchers
    to ensure depth and originality in research reports.
    """

    TECHNIQUES: Dict[str, Dict[str, Any]] = {
        "triangulation": {
            "description": "Verify claims from 3+ independent sources",
            "category": "verification",
            "prompt": """
### Triangulation
For each major claim, verify it appears in at least 3 independent sources.
If a claim only appears in one source, note it as "unverified" and search for confirmation.
If sources disagree, document the disagreement explicitly.
Ask yourself:
- How many independent sources support this claim?
- Are there any single-source claims I'm treating as fact?
- Where do sources converge or diverge?
            """.strip(),
        },

        "contradiction_mining": {
            "description": "Actively look for disagreements",
            "category": "verification",
            "prompt": """
### Contradiction Mining
Actively search for evidence that CONTRADICTS your initial findings.
Ask: "What would make this claim false?"
Search for: "{topic} criticism", "arguments against {topic}", "{topic} wrong"
Document any contradictions found, even if you ultimately disagree with them.
Questions to ask:
- What's the strongest counterargument to my main findings?
- Who disagrees with the consensus view and why?
- What evidence would disprove my conclusions?
            """.strip(),
        },

        "gap_analysis": {
            "description": "Identify what's NOT being said",
            "category": "analysis",
            "prompt": """
### Gap Analysis
After gathering information, ask:
- What questions remain unanswered?
- What data would be needed to fully answer this?
- What perspectives are missing from the sources?
- What assumptions are sources making without evidence?
Document these gaps explicitly in your report.
These gaps are valuable insights - they show where further research is needed.
            """.strip(),
        },

        "implication_chains": {
            "description": "Follow logical consequences",
            "category": "analysis",
            "prompt": """
### Implication Chains
For each major finding, trace its implications:
- If X is true, what does that mean for Y?
- What would have to also be true if this is correct?
- What predictions follow from this?
- What actions or decisions would be different if people accepted this?
These "second-order" insights are often more valuable than the facts themselves.
            """.strip(),
        },

        "temporal_analysis": {
            "description": "Track how things changed over time",
            "category": "analysis",
            "prompt": """
### Temporal Analysis
Examine how the situation has evolved:
- What changed and when?
- What triggered the changes?
- What patterns emerge over time?
- Is the current state stable or changing?
- What does the trajectory suggest about the future?
Understanding change over time often reveals causal relationships.
            """.strip(),
        },

        "stakeholder_mapping": {
            "description": "Identify who benefits and who loses",
            "category": "analysis",
            "prompt": """
### Stakeholder Mapping
Map the stakeholders involved:
- Who benefits if this is true/continues?
- Who loses or opposes it?
- What incentives might bias each source?
- Are there hidden stakeholders not being discussed?
- Whose voice is loudest and whose is missing?
Following the incentives often reveals hidden dynamics.
            """.strip(),
        },

        "synthesis_beyond_sources": {
            "description": "Generate insights not explicitly stated",
            "category": "synthesis",
            "prompt": """
### Synthesis Beyond Sources
After gathering all information, generate insights that:
- Connect dots between disparate sources
- Identify patterns the sources didn't explicitly note
- Draw conclusions from the combination of evidence
- Suggest hypotheses that would explain the findings
- Note surprising absences or unexpected presences
These are YOUR analytical contributions, not just summaries.
This is where you add unique value - what can you see by combining these sources that no single source could see?
            """.strip(),
        },
    }

    def __init__(self):
        """Initialize the insight generator."""
        self.techniques = self.TECHNIQUES.copy()
        logger.info(f"[INSIGHT_GEN] Initialized with {len(self.techniques)} techniques")

    def get_technique(self, technique_name: str) -> InsightTechnique:
        """
        Get a specific insight technique.

        Args:
            technique_name: Name of the technique

        Returns:
            InsightTechnique with full details
        """
        if technique_name not in self.techniques:
            raise ValueError(f"Unknown technique: {technique_name}")

        config = self.techniques[technique_name]
        return InsightTechnique(
            name=technique_name,
            description=config["description"],
            prompt=config["prompt"],
            category=config["category"],
        )

    def get_technique_prompts(self, techniques: List[str]) -> str:
        """
        Get combined prompt guidance for specified techniques.

        Args:
            techniques: List of technique names to include

        Returns:
            Combined markdown prompt text
        """
        prompts = []
        for technique in techniques:
            if technique in self.techniques:
                prompts.append(self.techniques[technique]["prompt"])
            else:
                logger.warning(f"[INSIGHT_GEN] Unknown technique: {technique}")

        return "\n\n".join(prompts)

    def get_all_technique_prompts(self) -> str:
        """
        Get prompt guidance for all techniques.

        Returns:
            Combined markdown prompt text for all techniques
        """
        return self.get_technique_prompts(list(self.techniques.keys()))

    def get_techniques_by_category(self, category: str) -> List[str]:
        """
        Get technique names for a specific category.

        Args:
            category: One of "analysis", "verification", "synthesis"

        Returns:
            List of technique names in that category
        """
        return [
            name for name, config in self.techniques.items()
            if config["category"] == category
        ]

    def get_verification_techniques(self) -> List[str]:
        """Get techniques focused on verification."""
        return self.get_techniques_by_category("verification")

    def get_analysis_techniques(self) -> List[str]:
        """Get techniques focused on analysis."""
        return self.get_techniques_by_category("analysis")

    def get_synthesis_techniques(self) -> List[str]:
        """Get techniques focused on synthesis."""
        return self.get_techniques_by_category("synthesis")

    def get_prompt_for_phase(self, phase: int) -> str:
        """
        Get appropriate insight techniques for a research phase.

        Args:
            phase: Research phase (1-5)

        Returns:
            Combined prompt text for relevant techniques
        """
        phase_techniques = {
            1: [],  # Scope definition - no insights yet
            2: [],  # Broad discovery - gathering, not analyzing
            3: ["implication_chains", "temporal_analysis", "stakeholder_mapping"],  # Deep dive
            4: ["triangulation", "contradiction_mining"],  # Verification
            5: ["gap_analysis", "synthesis_beyond_sources"],  # Synthesis
        }

        techniques = phase_techniques.get(phase, [])
        return self.get_technique_prompts(techniques)

    def generate_insight_checklist(self) -> str:
        """
        Generate a checklist for ensuring insight quality.

        Returns:
            Markdown checklist for report validation
        """
        return """
## Insight Quality Checklist

Before finalizing your report, ensure you have:

**Verification**
- [ ] Major claims verified from 3+ independent sources
- [ ] At least one criticism/counterargument search performed
- [ ] Contradictions between sources documented

**Analysis**
- [ ] Information gaps explicitly identified
- [ ] Implications of findings explored
- [ ] Stakeholder incentives considered
- [ ] Temporal changes/trends noted (if applicable)

**Synthesis**
- [ ] Novel insights generated (not just summaries)
- [ ] Patterns across sources identified
- [ ] Your analytical contributions clearly marked
- [ ] "Novel Insights" section has original analysis
        """.strip()

    def format_technique_summary(self) -> str:
        """
        Generate a brief summary of all techniques.

        Returns:
            Markdown-formatted technique summary
        """
        lines = ["## Insight Generation Techniques\n"]
        lines.append("Don't just summarize - generate insights:\n")

        for i, (name, config) in enumerate(self.techniques.items(), 1):
            formatted_name = name.replace('_', ' ').title()
            description = config["description"]
            lines.append(f"{i}. **{formatted_name}**: {description}")

        lines.append("\nYour \"Novel Insights\" section should contain YOUR analytical contributions, not just what sources said.")

        return "\n".join(lines)


# =============================================================================
# CONVENIENCE FUNCTIONS
# =============================================================================

def get_insight_generator() -> InsightGenerator:
    """Get a new InsightGenerator instance."""
    return InsightGenerator()


def get_all_insight_prompts() -> str:
    """Quick function to get all insight technique prompts."""
    generator = InsightGenerator()
    return generator.get_all_technique_prompts()


def get_verification_prompts() -> str:
    """Quick function to get verification-focused prompts."""
    generator = InsightGenerator()
    techniques = generator.get_verification_techniques()
    return generator.get_technique_prompts(techniques)


def get_synthesis_prompts() -> str:
    """Quick function to get synthesis-focused prompts."""
    generator = InsightGenerator()
    techniques = generator.get_synthesis_techniques()
    return generator.get_technique_prompts(techniques)
