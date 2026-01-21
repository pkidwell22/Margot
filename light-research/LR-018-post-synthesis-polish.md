# LR-018: Post-Synthesis Polish Step

## Overview

Add an optional "polish" step after synthesis that uses Grok to enhance the report with better transitions, expanded context, and improved narrative flow. This addresses the observation that synthesized sections can be brief and disconnected.

## Problem Statement

From the sample output:
```
## Event Overview
Mark Carney's visit marks a pivotal moment in Canada-China relations, 
described as 'consequential and historic.' It responds to strained ties 
since 2017, exacerbated by trade disputes and geopolitical issues, while 
addressing US trade uncertainties.
```

This is factually accurate but reads like compressed bullet points converted to prose. A polish step would expand this with context, smooth transitions, and better narrative structure.

## Proposed Solution

Add an optional `ReportPolisher` class that takes the synthesized report and enhances it using Grok's natural language capabilities.

## Implementation

### File: `margot-backend/app/services/light_research/polish_v2.py` (NEW)

```python
"""Light Research V2 - Report Polishing"""
import json
import logging
import re
from dataclasses import dataclass
from typing import Optional

from app.services.light_research.models_v2 import FinalReport

logger = logging.getLogger(__name__)


@dataclass
class PolishConfig:
    polish_model: str = "x-ai/grok-4.1-fast"
    max_tokens: int = 6000
    temperature: float = 0.5  # Slightly higher for more natural prose


class ReportPolisher:
    """Enhances synthesized reports with better prose and transitions."""
    
    POLISH_PROMPT = """You are enhancing a research report for readability and depth.

ORIGINAL REPORT:
{report_markdown}

ENHANCEMENT INSTRUCTIONS:
1. **Expand brief sections** - Add context and explanation where sections are under 100 words
2. **Improve transitions** - Add smooth transitions between sections
3. **Enhance executive summary** - Make it more actionable with clear takeaways
4. **Add recommendations** - If applicable, add a brief "Implications" or "What This Means" section
5. **Maintain citations** - Keep all [N] citation references exactly as they appear
6. **Preserve facts** - Do not add new facts, only expand on existing ones
7. **Keep structure** - Maintain the same section headers and order

Return the enhanced report in markdown format. Do not add any preamble or explanation - just the enhanced report."""

    def __init__(self, llm_service, config: Optional[PolishConfig] = None):
        self.llm = llm_service
        self.config = config or PolishConfig()

    async def polish(self, report: FinalReport) -> FinalReport:
        """
        Enhance a FinalReport with better prose and transitions.
        
        Args:
            report: The synthesized FinalReport to enhance
            
        Returns:
            Enhanced FinalReport with improved content
        """
        if not report or not report.executive_summary:
            return report
            
        try:
            # Convert report to markdown for polishing
            original_md = report.to_markdown()
            
            # Call LLM for enhancement
            response = await self.llm.get_completion(
                messages=[{"role": "user", "content": self.POLISH_PROMPT.format(
                    report_markdown=original_md
                )}],
                model=self.config.polish_model,
                temperature=self.config.temperature,
                max_tokens=self.config.max_tokens,
            )
            
            enhanced_md = response.get("content", "")
            
            if not enhanced_md or len(enhanced_md) < len(original_md) * 0.5:
                # Polish failed or output is suspiciously short
                logger.warning("Polish step produced inadequate output, using original")
                return report
            
            # Parse enhanced markdown back into FinalReport structure
            enhanced_report = self._parse_enhanced_markdown(enhanced_md, report)
            
            logger.info(f"[POLISH] Enhanced report: {len(original_md)} -> {len(enhanced_md)} chars")
            return enhanced_report
            
        except Exception as e:
            logger.error(f"[POLISH] Enhancement failed: {e}")
            return report  # Return original on failure

    def _parse_enhanced_markdown(self, markdown: str, original: FinalReport) -> FinalReport:
        """
        Parse enhanced markdown back into FinalReport structure.
        
        Falls back to original values if parsing fails for any section.
        """
        # Extract executive summary
        exec_match = re.search(
            r'## Executive Summary\s*\n(.*?)(?=\n## |\Z)', 
            markdown, 
            re.DOTALL
        )
        executive_summary = exec_match.group(1).strip() if exec_match else original.executive_summary
        
        # Extract key findings
        findings_match = re.search(
            r'## Key Findings\s*\n(.*?)(?=\n## |\Z)', 
            markdown, 
            re.DOTALL
        )
        if findings_match:
            findings_text = findings_match.group(1)
            key_findings = [
                line.lstrip('- ').strip() 
                for line in findings_text.split('\n') 
                if line.strip().startswith('-')
            ]
        else:
            key_findings = original.key_findings
        
        # Extract sections (excluding known headers)
        known_headers = {
            'Executive Summary', 'Key Findings', 'Methodology', 
            'Limitations', 'Sources', 'Research Report'
        }
        sections = []
        section_pattern = r'## ([^\n]+)\s*\n(.*?)(?=\n## |\Z)'
        for match in re.finditer(section_pattern, markdown, re.DOTALL):
            title = match.group(1).strip()
            content = match.group(2).strip()
            if title not in known_headers and not title.startswith('Research Report'):
                sections.append({"title": title, "content": content})
        
        # Fallback to original sections if parsing failed
        if not sections:
            sections = original.sections
        
        # Extract methodology
        method_match = re.search(
            r'## Methodology\s*\n(.*?)(?=\n## |\Z)', 
            markdown, 
            re.DOTALL
        )
        methodology = method_match.group(1).strip() if method_match else original.methodology
        
        # Extract limitations
        limit_match = re.search(
            r'## Limitations\s*\n(.*?)(?=\n## |\Z)', 
            markdown, 
            re.DOTALL
        )
        limitations = limit_match.group(1).strip() if limit_match else original.limitations
        
        return FinalReport(
            query=original.query,
            executive_summary=executive_summary,
            sections=sections,
            key_findings=key_findings,
            citations=original.citations,  # Preserve original citations
            methodology=methodology,
            limitations=limitations,
            created_at=original.created_at,
        )


def create_polisher(llm_service, config: Optional[PolishConfig] = None) -> ReportPolisher:
    """Factory function to create a ReportPolisher."""
    return ReportPolisher(llm_service, config)
```

### File: `margot-backend/app/services/light_research/orchestrator_v2.py`

Add polish configuration and integration:

```python
@dataclass
class LightResearchConfig:
    # ... existing fields ...
    
    # Polish step (optional)
    enable_polish: bool = True  # Toggle polish step
    polish_model: str = "x-ai/grok-4.1-fast"
    polish_temperature: float = 0.5


class LightResearchOrchestrator:
    def __init__(self, ...):
        # ... existing init ...
        
        # Initialize polisher if enabled
        if self.config.enable_polish:
            from app.services.light_research.polish_v2 import (
                create_polisher, PolishConfig
            )
            self.polisher = create_polisher(
                self.llm,
                PolishConfig(
                    polish_model=self.config.polish_model,
                    temperature=self.config.polish_temperature,
                )
            )
        else:
            self.polisher = None

    async def run_parallel(self, query: str) -> OrchestrationResult:
        # ... existing code through synthesis ...
        
        report = await self.synthesizer.synthesize(
            findings=findings, 
            query=query, 
            state=state, 
            emit_event=emit_and_track
        )
        
        # NEW: Polish step
        if self.polisher and report:
            # Emit polish started event
            if self.emit_event:
                await self.emit_event({
                    "type": "research_progress",
                    "data": {
                        "state": "polishing",
                        "progress_percent": 95,
                        "message": "Enhancing report quality...",
                        "sources_found": cumulative_sources,
                        "facts_extracted": cumulative_facts,
                    }
                })
            
            report = await self.polisher.polish(report)
        
        state.complete(report)
        return OrchestrationResult(findings=findings, report=report, state=state)
```

### File: `margot-backend/app/services/light_research/models_v2.py`

Add polish event factory:

```python
def create_polish_started_event(
    total_sources: int,
    total_facts: int,
) -> ResearchEvent:
    """Create event for polish phase start"""
    return ResearchEvent(
        event_type="polish_started",
        phase=ResearchPhase.SYNTHESIZING,  # Still part of synthesis phase
        progress_percent=95,
        data={
            "message": "Enhancing report quality...",
            "sources_found": total_sources,
            "facts_extracted": total_facts,
        },
    )
```

## Cost Analysis

The polish step adds one additional LLM call:
- Input: ~2000-4000 tokens (the synthesized report)
- Output: ~3000-5000 tokens (enhanced report)
- Cost: ~$0.003 per research (Grok pricing)

Total research cost increase: ~30% ($0.01 → $0.013)

## Configuration Options

```python
# Disable polish for faster/cheaper research
config = LightResearchConfig(enable_polish=False)

# Use cheaper model for polish
config = LightResearchConfig(
    enable_polish=True,
    polish_model="openai/gpt-4o-mini"  # ~$0.0005 instead of $0.003
)
```

## Testing

1. **Quality Comparison**
   - Run same query with polish enabled/disabled
   - Compare section lengths and readability
   - Verify citations are preserved

2. **Timing Test**
   - Polish step should add 5-10 seconds
   - Total research: ~50-55 seconds (from ~45s)

3. **Failure Handling**
   - Test with malformed LLM response
   - Verify original report is returned on failure

## Rollback

Set `enable_polish: bool = False` in LightResearchConfig.

## Acceptance Criteria

- [ ] ReportPolisher class implemented
- [ ] Polish step integrated into orchestrator
- [ ] Toggle via config flag
- [ ] Citations preserved through polish
- [ ] Graceful fallback on failure
- [ ] Progress event shows "Enhancing report quality..."

## Estimated Time

3 hours

## Priority

Medium - Quality enhancement, not critical path

## Dependencies

- LR-016 (more sources = more material to polish)
