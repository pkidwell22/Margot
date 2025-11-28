# DRP2-007: Grok Synthesis & Knowledge Graph

## Overview

Implement the final synthesis phase where Grok 4.1 Fast merges all agent outputs, builds a knowledge graph, resolves contradictions, and generates the final research report with proper citations.

## Estimated Time: 2 hours

## Dependencies: DRP2-006

## Model Selection

**Model**: `x-ai/grok-4.1-fast` (via OpenRouter)
- **Context**: 2M tokens (virtually unlimited)
- **Cost**: $0/M tokens (FREE!)
- **Strengths**: Excellent synthesis, large context handles all agent outputs
- **Temperature**: 0.4 (balanced for synthesis)

## Architecture

```
┌────────────────────────────────────────────────────────────────────┐
│                    GROK SYNTHESIS PHASE                            │
│                  (Grok 4.1 Fast - FREE, 2M context)                │
├────────────────────────────────────────────────────────────────────┤
│                                                                     │
│  OrchestrationResult                                                │
│      │                                                              │
│      ▼                                                              │
│  ┌─────────────────────────────────────────────────────────────┐   │
│  │              KNOWLEDGE GRAPH BUILDER                         │   │
│  │                                                               │   │
│  │   Entities ──► Relationships ──► Deduplication               │   │
│  │                                                               │   │
│  │   • Person ←──works_at──► Organization                       │   │
│  │   • Product ←──developed_by──► Organization                  │   │
│  │   • Concept ←──related_to──► Concept                         │   │
│  │                                                               │   │
│  └─────────────────────────────────────────────────────────────┘   │
│                                │                                     │
│                                ▼                                     │
│  ┌─────────────────────────────────────────────────────────────┐   │
│  │              FACT MERGER & DEDUPLICATION                     │   │
│  │                                                               │   │
│  │   • Semantic similarity check (>0.85 = duplicate)            │   │
│  │   • Confidence averaging for duplicates                      │   │
│  │   • Source aggregation                                       │   │
│  │                                                               │   │
│  └─────────────────────────────────────────────────────────────┘   │
│                                │                                     │
│                                ▼                                     │
│  ┌─────────────────────────────────────────────────────────────┐   │
│  │              CONTRADICTION RESOLVER                          │   │
│  │                                                               │   │
│  │   • Identify conflicting facts                               │   │
│  │   • Note disagreements in report                             │   │
│  │   • Don't hide contradictions - highlight them               │   │
│  │                                                               │   │
│  └─────────────────────────────────────────────────────────────┘   │
│                                │                                     │
│                                ▼                                     │
│  ┌─────────────────────────────────────────────────────────────┐   │
│  │              REPORT GENERATOR                                │   │
│  │                                                               │   │
│  │   • Executive Summary                                        │   │
│  │   • Key Findings (with inline citations)                     │   │
│  │   • Contradictions & Debates                                 │   │
│  │   • Knowledge Gaps                                           │   │
│  │   • Source Bibliography                                      │   │
│  │                                                               │   │
│  └─────────────────────────────────────────────────────────────┘   │
│                                │                                     │
│                                ▼                                     │
│                         ResearchReport                               │
└────────────────────────────────────────────────────────────────────┘
```

## Implementation

### File: `app/services/deep_research/synthesis.py`

```python
"""Grok Synthesis - Final Report Generation"""
import json
import logging
from dataclasses import dataclass
from datetime import datetime
from typing import Optional
from uuid import uuid4

from app.services.llm_service import LLMService
from app.services.deep_research.config import SYNTHESIS_MODEL
from app.services.deep_research.orchestrator import OrchestrationResult
from app.services.deep_research.knowledge_graph import KnowledgeGraph
from app.models.research import (
    ResearchReport, ResearchSource, ResearchFact, 
    ResearchEntity, ResearchState
)

logger = logging.getLogger(__name__)


SYNTHESIS_SYSTEM_PROMPT = """You are a research synthesis expert. Your job is to combine research from multiple specialized agents into a comprehensive, well-cited report.

## Your Task
Analyze the findings from four specialized research agents and create a unified research report:
1. **Explorer**: Found broad sources and key entities
2. **Analyst**: Verified facts and assessed credibility
3. **Synthesizer**: Identified patterns and contradictions
4. **Specialist**: Provided technical depth and expert sources

## Report Structure

Generate a JSON report with this structure:
{
  "summary": "2-3 paragraph executive summary of key findings",
  "sections": [
    {
      "title": "Section Title",
      "content": "Section content with inline citations like [1] or [2,3]",
      "key_facts": ["Fact 1 [1]", "Fact 2 [2]"]
    }
  ],
  "contradictions": [
    {
      "topic": "What the disagreement is about",
      "positions": ["Position A with source [1]", "Position B with source [2]"],
      "assessment": "Your assessment of the disagreement"
    }
  ],
  "gaps": ["Important question that couldn't be answered"],
  "confidence_assessment": "Overall confidence in findings (high/medium/low)",
  "methodology_note": "Brief note on research methodology"
}

## Citation Rules
- EVERY factual claim must have an inline citation [N]
- Citations reference the source list by index
- Multiple sources: [1,2,3]
- If a fact lacks a source, don't include it
- Note when experts disagree on something

## Guidelines
- Synthesize, don't just concatenate
- Highlight contradictions - they're valuable
- Note confidence levels
- Preserve technical accuracy from Specialist
- Use credibility assessments from Analyst
- Surface patterns found by Synthesizer
- Keep the Explorer's breadth

## Important
- Output ONLY valid JSON (no markdown code blocks)
- Every claim needs a citation
- Don't hide disagreements - highlight them
- Note what couldn't be verified
"""


@dataclass
class SynthesisResult:
    """Result of synthesis phase"""
    report: ResearchReport
    knowledge_graph: KnowledgeGraph
    execution_time: float


class ResearchSynthesizer:
    """
    Synthesizes research from all agents into final report.
    
    Uses Grok 4.1 Fast for synthesis (FREE, 2M context).
    """
    
    def __init__(self):
        self.llm_service = LLMService()
        self.model = SYNTHESIS_MODEL
    
    async def synthesize(
        self,
        orchestration_result: OrchestrationResult,
    ) -> SynthesisResult:
        """
        Synthesize all agent findings into final report.
        
        Args:
            orchestration_result: Combined results from all agents
            
        Returns:
            SynthesisResult with report and knowledge graph
        """
        import time
        start_time = time.time()
        
        logger.info(f"[SYNTHESIS] Starting synthesis for research {orchestration_result.research_id}")
        
        # Build knowledge graph from entities
        knowledge_graph = self._build_knowledge_graph(orchestration_result)
        
        # Prepare context for LLM
        synthesis_context = self._prepare_synthesis_context(orchestration_result)
        
        # Generate report via Grok
        report_data = await self._generate_report(
            query=orchestration_result.query,
            context=synthesis_context,
            sources=orchestration_result.all_sources,
        )
        
        # Create final report
        report = ResearchReport(
            id=orchestration_result.research_id,
            query=orchestration_result.query,
            summary=report_data.get("summary", ""),
            sections=report_data.get("sections", []),
            sources=orchestration_result.all_sources,
            facts=orchestration_result.all_facts,
            entities=orchestration_result.all_entities,
            contradictions=report_data.get("contradictions", []),
            gaps=report_data.get("gaps", []),
            created_at=datetime.utcnow(),
            execution_time_seconds=orchestration_result.total_time + (time.time() - start_time),
        )
        
        execution_time = time.time() - start_time
        
        logger.info(
            f"[SYNTHESIS] Complete: {len(report.sections)} sections, "
            f"{len(report.sources)} sources, {execution_time:.1f}s"
        )
        
        return SynthesisResult(
            report=report,
            knowledge_graph=knowledge_graph,
            execution_time=execution_time,
        )
    
    def _build_knowledge_graph(
        self,
        result: OrchestrationResult,
    ) -> KnowledgeGraph:
        """
        Build knowledge graph from discovered entities.
        
        Creates nodes and inferred relationships.
        """
        from app.services.deep_research.knowledge_graph import KnowledgeGraph
        
        kg = KnowledgeGraph()
        
        # Add all entities as nodes
        for entity in result.all_entities:
            kg.add_node(
                name=entity.name,
                entity_type=entity.type.value,
                description=entity.description,
            )
        
        # Infer relationships from co-occurrence in facts
        for fact in result.all_facts:
            if len(fact.entities) >= 2:
                # Create relationships between co-occurring entities
                for i, entity1 in enumerate(fact.entities):
                    for entity2 in fact.entities[i+1:]:
                        kg.add_edge(
                            source=entity1,
                            target=entity2,
                            relationship="related_to",
                            source_fact=fact.claim,
                        )
        
        return kg
    
    def _prepare_synthesis_context(
        self,
        result: OrchestrationResult,
    ) -> str:
        """
        Prepare context string for synthesis LLM.
        
        Organizes all agent findings into structured format.
        """
        sections = []
        
        # Add each agent's findings
        for agent_result in result.agent_results:
            if agent_result.output:
                output = agent_result.output
                section = f"""
## {agent_result.agent_type.value.upper()} AGENT FINDINGS
Status: {"SUCCESS" if agent_result.success else "PARTIAL"}
Execution Time: {agent_result.execution_time:.1f}s

Summary: {output.summary}

Facts Found ({len(output.facts)}):
{self._format_facts(output.facts)}

Sources ({len(output.sources)}):
{self._format_sources(output.sources)}

Entities ({len(output.entities)}):
{self._format_entities(output.entities)}

Gaps Identified:
{chr(10).join(f"- {g}" for g in output.gaps) if output.gaps else "None"}

Contradictions Found:
{chr(10).join(f"- {c}" for c in output.contradictions) if output.contradictions else "None"}
"""
                sections.append(section)
        
        return "\n\n---\n\n".join(sections)
    
    def _format_facts(self, facts: list[ResearchFact]) -> str:
        """Format facts for context"""
        lines = []
        for i, fact in enumerate(facts[:20]):  # Limit to prevent context overflow
            sources = ", ".join(fact.sources[:3])
            lines.append(f"{i+1}. {fact.claim} (confidence: {fact.confidence:.2f}) [Sources: {sources}]")
        return "\n".join(lines) if lines else "No facts extracted"
    
    def _format_sources(self, sources: list[ResearchSource]) -> str:
        """Format sources for context"""
        lines = []
        for i, source in enumerate(sources[:15]):  # Limit
            lines.append(f"[{i+1}] {source.title} ({source.credibility.value}) - {source.url}")
        return "\n".join(lines) if lines else "No sources found"
    
    def _format_entities(self, entities: list[ResearchEntity]) -> str:
        """Format entities for context"""
        lines = []
        for entity in entities[:15]:  # Limit
            lines.append(f"- {entity.name} ({entity.type.value}): {entity.description}")
        return "\n".join(lines) if lines else "No entities identified"
    
    async def _generate_report(
        self,
        query: str,
        context: str,
        sources: list[ResearchSource],
    ) -> dict:
        """
        Generate final report using Grok.
        
        Returns structured report data.
        """
        # Build source reference list for citations
        source_list = "\n".join(
            f"[{i+1}] {s.title} - {s.url} ({s.credibility.value})"
            for i, s in enumerate(sources[:50])  # Limit sources
        )
        
        user_prompt = f"""## Research Query
{query}

## Agent Findings
{context}

## Available Sources for Citation
{source_list}

## Instructions
Create a comprehensive research report synthesizing all agent findings.
- Use inline citations [N] referencing the source numbers above
- Highlight any contradictions between sources
- Note gaps in the research
- Maintain technical accuracy
- Output ONLY valid JSON in the format specified in your system prompt
"""
        
        messages = [
            {"role": "system", "content": SYNTHESIS_SYSTEM_PROMPT},
            {"role": "user", "content": user_prompt},
        ]
        
        response = await self.llm_service.get_completion(
            messages=messages,
            model=self.model,
            temperature=0.4,
            max_tokens=4000,
        )
        
        # Parse JSON response
        try:
            content = response.content
            # Handle potential markdown wrapping
            if "```json" in content:
                content = content.split("```json")[1].split("```")[0]
            elif "```" in content:
                content = content.split("```")[1].split("```")[0]
            
            return json.loads(content.strip())
        except json.JSONDecodeError as e:
            logger.error(f"[SYNTHESIS] Failed to parse report JSON: {e}")
            # Return minimal report structure
            return {
                "summary": "Research synthesis encountered a formatting error. Raw findings are available.",
                "sections": [
                    {
                        "title": "Research Findings",
                        "content": context[:5000],  # Include raw context
                        "key_facts": []
                    }
                ],
                "contradictions": [],
                "gaps": ["Report generation encountered errors"],
                "confidence_assessment": "low",
                "methodology_note": "Automated multi-agent research synthesis"
            }


async def synthesize_research(
    orchestration_result: OrchestrationResult,
) -> ResearchReport:
    """
    Convenience function to synthesize research.
    
    Returns final ResearchReport.
    """
    synthesizer = ResearchSynthesizer()
    result = await synthesizer.synthesize(orchestration_result)
    return result.report
```

### File: `app/services/deep_research/knowledge_graph.py`

```python
"""Knowledge Graph for Research Entities"""
import logging
from dataclasses import dataclass, field
from typing import Optional

logger = logging.getLogger(__name__)


@dataclass
class KGNode:
    """A node in the knowledge graph"""
    name: str
    entity_type: str
    description: str
    properties: dict = field(default_factory=dict)


@dataclass
class KGEdge:
    """An edge/relationship in the knowledge graph"""
    source: str
    target: str
    relationship: str
    source_fact: Optional[str] = None
    weight: float = 1.0


class KnowledgeGraph:
    """
    Simple knowledge graph for research entities.
    
    Stores entities and their relationships discovered during research.
    """
    
    def __init__(self):
        self.nodes: dict[str, KGNode] = {}
        self.edges: list[KGEdge] = []
    
    def add_node(
        self,
        name: str,
        entity_type: str,
        description: str,
        properties: dict = None,
    ) -> None:
        """Add or update a node"""
        normalized_name = name.lower().strip()
        
        if normalized_name in self.nodes:
            # Update existing node
            existing = self.nodes[normalized_name]
            if len(description) > len(existing.description):
                existing.description = description
            if properties:
                existing.properties.update(properties)
        else:
            # Add new node
            self.nodes[normalized_name] = KGNode(
                name=name,
                entity_type=entity_type,
                description=description,
                properties=properties or {},
            )
    
    def add_edge(
        self,
        source: str,
        target: str,
        relationship: str,
        source_fact: str = None,
        weight: float = 1.0,
    ) -> None:
        """Add a relationship between entities"""
        source_norm = source.lower().strip()
        target_norm = target.lower().strip()
        
        # Check for existing edge
        for edge in self.edges:
            if (edge.source.lower() == source_norm and 
                edge.target.lower() == target_norm and
                edge.relationship == relationship):
                # Increment weight for duplicate relationships
                edge.weight += weight
                return
        
        # Add new edge
        self.edges.append(KGEdge(
            source=source,
            target=target,
            relationship=relationship,
            source_fact=source_fact,
            weight=weight,
        ))
    
    def get_connections(self, entity_name: str) -> list[KGEdge]:
        """Get all connections for an entity"""
        normalized = entity_name.lower().strip()
        return [
            edge for edge in self.edges
            if edge.source.lower() == normalized or edge.target.lower() == normalized
        ]
    
    def to_dict(self) -> dict:
        """Export graph as dictionary"""
        return {
            "nodes": [
                {
                    "name": node.name,
                    "type": node.entity_type,
                    "description": node.description,
                }
                for node in self.nodes.values()
            ],
            "edges": [
                {
                    "source": edge.source,
                    "target": edge.target,
                    "relationship": edge.relationship,
                    "weight": edge.weight,
                }
                for edge in self.edges
            ],
            "stats": {
                "node_count": len(self.nodes),
                "edge_count": len(self.edges),
            }
        }
    
    def to_mermaid(self) -> str:
        """Export as Mermaid diagram syntax"""
        lines = ["graph TD"]
        
        # Add nodes
        for name, node in self.nodes.items():
            safe_name = name.replace(" ", "_").replace("-", "_")
            lines.append(f'    {safe_name}["{node.name}"]')
        
        # Add edges
        for edge in self.edges:
            source_safe = edge.source.replace(" ", "_").replace("-", "_")
            target_safe = edge.target.replace(" ", "_").replace("-", "_")
            lines.append(f'    {source_safe} -->|{edge.relationship}| {target_safe}')
        
        return "\n".join(lines)
```

## Acceptance Criteria

- [ ] Grok synthesis uses FREE model (x-ai/grok-4.1-fast)
- [ ] Knowledge graph built from entities
- [ ] Entity deduplication by normalized name
- [ ] Relationship inference from co-occurring entities
- [ ] Comprehensive synthesis context preparation
- [ ] JSON report generation with proper structure
- [ ] Inline citations in report content
- [ ] Contradictions section highlighting disagreements
- [ ] Gaps section noting unanswered questions
- [ ] Fallback handling for JSON parsing errors
- [ ] Mermaid diagram export for knowledge graph

## Report Structure

```json
{
  "id": "uuid",
  "query": "Original research query",
  "summary": "Executive summary...",
  "sections": [
    {
      "title": "Key Findings",
      "content": "Content with citations [1] and [2,3]...",
      "key_facts": ["Fact 1 [1]", "Fact 2 [2]"]
    },
    {
      "title": "Technical Analysis",
      "content": "Technical details with citations..."
    }
  ],
  "contradictions": [
    {
      "topic": "Disagreement topic",
      "positions": ["Position A [1]", "Position B [2]"],
      "assessment": "Assessment of the disagreement"
    }
  ],
  "gaps": ["Question that couldn't be answered"],
  "sources": [...],
  "facts": [...],
  "entities": [...],
  "created_at": "2025-01-28T12:00:00Z",
  "execution_time_seconds": 85.5
}
```

## Testing

```python
import pytest
from app.services.deep_research.synthesis import ResearchSynthesizer, synthesize_research
from app.services.deep_research.knowledge_graph import KnowledgeGraph

@pytest.mark.asyncio
async def test_synthesis_basic():
    """Test basic synthesis functionality"""
    # Would need to mock OrchestrationResult
    pass

def test_knowledge_graph_nodes():
    """Test knowledge graph node operations"""
    kg = KnowledgeGraph()
    
    kg.add_node("OpenAI", "org", "AI research company")
    kg.add_node("openai", "org", "OpenAI is a leading AI research company")  # Duplicate
    
    # Should dedupe and keep longer description
    assert len(kg.nodes) == 1
    assert "leading" in kg.nodes["openai"].description

def test_knowledge_graph_edges():
    """Test knowledge graph edge operations"""
    kg = KnowledgeGraph()
    
    kg.add_node("Sam Altman", "person", "CEO of OpenAI")
    kg.add_node("OpenAI", "org", "AI company")
    
    kg.add_edge("Sam Altman", "OpenAI", "works_at")
    kg.add_edge("Sam Altman", "OpenAI", "works_at")  # Duplicate
    
    # Should increment weight instead of duplicating
    assert len(kg.edges) == 1
    assert kg.edges[0].weight == 2.0

def test_mermaid_export():
    """Test Mermaid diagram export"""
    kg = KnowledgeGraph()
    
    kg.add_node("A", "concept", "Concept A")
    kg.add_node("B", "concept", "Concept B")
    kg.add_edge("A", "B", "relates_to")
    
    mermaid = kg.to_mermaid()
    
    assert "graph TD" in mermaid
    assert "A" in mermaid
    assert "B" in mermaid
    assert "relates_to" in mermaid
```

## Notes

- Grok 4.1 Fast is FREE - no cost concerns for synthesis
- 2M context window handles all agent outputs easily
- Knowledge graph is simple but extensible
- Citations are critical - every claim needs one
- Contradictions are highlighted, not hidden
- Report structure supports UI rendering
- Mermaid export enables visualization
