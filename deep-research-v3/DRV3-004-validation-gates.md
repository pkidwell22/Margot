# DRV3-004: Validation Gates with Repair Passes

## Priority: P1
## Estimated Time: 2-3 hours
## Dependencies: DRV3-001 (Structured JSON Outputs), DRV3-002 (Source Capture - optional)

---

## Problem Statement

Currently, research quality requirements are **prompt-guided but not enforced**:

```python
# Config specifies requirements
"min_searches": 5,
"max_searches": 12,
"require_criticism_search": True,
"min_report_words": 500,
```

But enforcement is soft:
- If agent does 3 searches and stops, we log a warning and continue
- If criticism search is skipped, we note it in metadata but don't remediate
- If report is 200 words, it's accepted anyway

Real research systems (OpenAI, Perplexity) have **hard gates** that ensure quality minimums.

---

## Solution

Implement validation gates after agent reports with automatic repair passes:

1. **Validate** report against quality criteria
2. If failing, **trigger repair** with targeted instructions
3. Limit repair attempts to prevent infinite loops
4. If still failing after repairs, **flag but proceed** (graceful degradation)

---

## Implementation Steps

### 1. Define validation criteria

**File:** `validation.py` (new file)

```python
"""
Research Validation Gates

Validates agent reports against quality criteria and triggers repairs.
"""

from dataclasses import dataclass
from typing import List, Optional
from enum import Enum

from app.services.deep_research_v2.models import (
    ResearchReport,
    StructuredReport,
    SearchRecord,
    SearchType,
)
from app.services.deep_research_v2.source_registry import SourceRegistry
from app.services.deep_research_v2.config import DEEP_RESEARCH_V2_CONFIG


class ValidationStatus(Enum):
    PASS = "pass"
    FAIL = "fail"
    WARN = "warn"


@dataclass
class ValidationResult:
    """Result of validating an agent report."""
    status: ValidationStatus
    checks: List["ValidationCheck"]
    repair_instructions: Optional[str] = None
    
    @property
    def passed(self) -> bool:
        return self.status == ValidationStatus.PASS
    
    @property
    def needs_repair(self) -> bool:
        return self.status == ValidationStatus.FAIL
    
    def get_failures(self) -> List["ValidationCheck"]:
        return [c for c in self.checks if c.status == ValidationStatus.FAIL]
    
    def get_warnings(self) -> List["ValidationCheck"]:
        return [c for c in self.checks if c.status == ValidationStatus.WARN]


@dataclass
class ValidationCheck:
    """Individual validation check result."""
    name: str
    status: ValidationStatus
    expected: str
    actual: str
    message: str
    repair_hint: Optional[str] = None


class ReportValidator:
    """
    Validates research reports against quality criteria.
    """
    
    def __init__(self, config: dict = None):
        self.config = config or DEEP_RESEARCH_V2_CONFIG
    
    def validate(
        self,
        report: ResearchReport,
        searches: List[SearchRecord],
        source_registry: Optional[SourceRegistry] = None,
    ) -> ValidationResult:
        """
        Validate a research report.
        
        Args:
            report: The agent's report
            searches: Search records from the agent
            source_registry: Optional source registry (V3) for source validation
            
        Returns:
            ValidationResult with pass/fail and repair instructions
        """
        checks = []
        
        # Check 1: Minimum searches
        checks.append(self._check_min_searches(searches))
        
        # Check 2: Criticism search
        checks.append(self._check_criticism_search(searches))
        
        # Check 3: Minimum word count
        checks.append(self._check_word_count(report))
        
        # Check 4: Has findings
        checks.append(self._check_has_findings(report))
        
        # Check 5: Has sources (accepts registry for V3)
        checks.append(self._check_has_sources(report, source_registry))
        
        # Check 6: Source diversity (not all from same domain)
        checks.append(self._check_source_diversity(report, source_registry))
        
        # Determine overall status
        failures = [c for c in checks if c.status == ValidationStatus.FAIL]
        warnings = [c for c in checks if c.status == ValidationStatus.WARN]
        
        if failures:
            status = ValidationStatus.FAIL
            repair_instructions = self._build_repair_instructions(failures)
        elif warnings:
            status = ValidationStatus.WARN
            repair_instructions = None
        else:
            status = ValidationStatus.PASS
            repair_instructions = None
        
        return ValidationResult(
            status=status,
            checks=checks,
            repair_instructions=repair_instructions,
        )
    
    def _check_min_searches(self, searches: List[SearchRecord]) -> ValidationCheck:
        """Check minimum search count."""
        min_required = self.config.get("min_searches", 5)
        actual = len(searches)
        
        if actual >= min_required:
            return ValidationCheck(
                name="min_searches",
                status=ValidationStatus.PASS,
                expected=f">= {min_required}",
                actual=str(actual),
                message=f"Performed {actual} searches",
            )
        else:
            return ValidationCheck(
                name="min_searches",
                status=ValidationStatus.FAIL,
                expected=f">= {min_required}",
                actual=str(actual),
                message=f"Only {actual} searches, need at least {min_required}",
                repair_hint=f"Perform {min_required - actual} more searches to gather additional evidence.",
            )
    
    def _check_criticism_search(self, searches: List[SearchRecord]) -> ValidationCheck:
        """Check that at least one criticism/counterargument search was done."""
        if not self.config.get("require_criticism_search", True):
            return ValidationCheck(
                name="criticism_search",
                status=ValidationStatus.PASS,
                expected="N/A",
                actual="Disabled",
                message="Criticism search not required",
            )
        
        has_criticism = any(s.search_type == SearchType.CRITICISM for s in searches)
        
        if has_criticism:
            return ValidationCheck(
                name="criticism_search",
                status=ValidationStatus.PASS,
                expected="At least 1",
                actual="Found",
                message="Criticism/counterargument search completed",
            )
        else:
            return ValidationCheck(
                name="criticism_search",
                status=ValidationStatus.FAIL,
                expected="At least 1",
                actual="None",
                message="No criticism or counterargument search performed",
                repair_hint="Search for: 'criticism of [topic]', 'problems with [topic]', or 'arguments against [topic]'",
            )
    
    def _check_word_count(self, report: ResearchReport) -> ValidationCheck:
        """Check minimum word count."""
        min_words = self.config.get("min_report_words", 500)
        actual = report.word_count or 0
        
        if actual >= min_words:
            return ValidationCheck(
                name="word_count",
                status=ValidationStatus.PASS,
                expected=f">= {min_words}",
                actual=str(actual),
                message=f"Report has {actual} words",
            )
        elif actual >= min_words * 0.7:  # 70% is a warning, not failure
            return ValidationCheck(
                name="word_count",
                status=ValidationStatus.WARN,
                expected=f">= {min_words}",
                actual=str(actual),
                message=f"Report slightly short at {actual} words",
            )
        else:
            return ValidationCheck(
                name="word_count",
                status=ValidationStatus.FAIL,
                expected=f">= {min_words}",
                actual=str(actual),
                message=f"Report too short: {actual} words, need {min_words}",
                repair_hint="Expand your findings with more detail, evidence, and analysis.",
            )
    
    def _check_has_findings(self, report: ResearchReport) -> ValidationCheck:
        """Check that report has findings."""
        finding_count = len(report.findings) if report.findings else 0
        
        if finding_count >= 3:
            return ValidationCheck(
                name="has_findings",
                status=ValidationStatus.PASS,
                expected=">= 3",
                actual=str(finding_count),
                message=f"Report has {finding_count} findings",
            )
        elif finding_count >= 1:
            return ValidationCheck(
                name="has_findings",
                status=ValidationStatus.WARN,
                expected=">= 3",
                actual=str(finding_count),
                message=f"Report has only {finding_count} findings",
            )
        else:
            return ValidationCheck(
                name="has_findings",
                status=ValidationStatus.FAIL,
                expected=">= 3",
                actual="0",
                message="Report has no findings",
                repair_hint="Review your research and identify at least 3 key findings with supporting evidence.",
            )
    
    def _check_has_sources(
        self,
        report: ResearchReport,
        source_registry: Optional[SourceRegistry] = None,
    ) -> ValidationCheck:
        """
        Check that report cites sources.
        
        IMPORTANT: Accepts source_registry for V3 compatibility.
        
        In V3, the source registry is canonical - report.sources may be empty
        if sources are tracked via source_ids. We check both:
        1. Registry sources cited by this agent (V3)
        2. Legacy report.sources (V2)
        """
        source_count = 0
        
        # V3: Check source registry if available
        if source_registry and report.agent_id:
            # Count sources that were cited by this specific agent
            cited_sources = [
                s for s in source_registry.get_all_sources()
                if report.agent_id in s.cited_by_agents
            ]
            source_count = len(cited_sources)
        
        # V2 fallback: Check report.sources
        if source_count == 0 and report.sources:
            source_count = len(report.sources)
        
        # Also check if findings have source_ids (V3 structured output)
        if source_count == 0 and report.findings:
            all_source_ids = set()
            for finding in report.findings:
                if hasattr(finding, 'source_ids') and finding.source_ids:
                    all_source_ids.update(finding.source_ids)
            if all_source_ids:
                source_count = len(all_source_ids)
        
        if source_count >= 3:
            return ValidationCheck(
                name="has_sources",
                status=ValidationStatus.PASS,
                expected=">= 3",
                actual=str(source_count),
                message=f"Report cites {source_count} sources",
            )
        elif source_count >= 1:
            return ValidationCheck(
                name="has_sources",
                status=ValidationStatus.WARN,
                expected=">= 3",
                actual=str(source_count),
                message=f"Report only cites {source_count} sources",
            )
        else:
            return ValidationCheck(
                name="has_sources",
                status=ValidationStatus.FAIL,
                expected=">= 3",
                actual="0",
                message="Report cites no sources",
                repair_hint="Include source citations for your findings using the [ID] format.",
            )
    
    def _check_source_diversity(
        self,
        report: ResearchReport,
        source_registry: Optional[SourceRegistry] = None,
    ) -> ValidationCheck:
        """
        Check that sources aren't all from the same domain.
        
        Accepts source_registry for V3 compatibility.
        """
        domains = set()
        
        # V3: Get domains from registry
        if source_registry and report.agent_id:
            cited_sources = [
                s for s in source_registry.get_all_sources()
                if report.agent_id in s.cited_by_agents
            ]
            for source in cited_sources:
                if source.url:
                    from urllib.parse import urlparse
                    domain = urlparse(source.url).netloc
                    domains.add(domain)
        
        # V2 fallback: Get domains from report.sources
        if not domains and report.sources:
            for source in report.sources:
                if source.url:
                    from urllib.parse import urlparse
                    domain = urlparse(source.url).netloc
                    domains.add(domain)
        
        if len(domains) < 3:
            return ValidationCheck(
                name="source_diversity",
                status=ValidationStatus.PASS,
                expected="N/A",
                actual=f"{len(domains)} domains (< 3 total)",
                message="Skipped diversity check (< 3 sources)",
            )
        
        if len(domains) >= 2:
            return ValidationCheck(
                name="source_diversity",
                status=ValidationStatus.PASS,
                expected=">= 2 domains",
                actual=f"{len(domains)} domains",
                message=f"Sources from {len(domains)} different domains",
            )
        else:
            return ValidationCheck(
                name="source_diversity",
                status=ValidationStatus.WARN,
                expected=">= 2 domains",
                actual=f"{len(domains)} domain",
                message="All sources from same domain - consider diversifying",
            )
    
    def _build_repair_instructions(self, failures: List[ValidationCheck]) -> str:
        """Build repair instructions from failed checks."""
        instructions = ["Your report did not meet quality requirements. Please fix:\n"]
        
        for check in failures:
            instructions.append(f"- **{check.name}**: {check.message}")
            if check.repair_hint:
                instructions.append(f"  Action: {check.repair_hint}")
        
        instructions.append("\nPerform the necessary searches/updates and resubmit your report.")
        
        return "\n".join(instructions)
```

### 2. Integrate validation into agent research loop

**File:** `researcher_agent.py`

```python
from app.services.deep_research_v2.validation import ReportValidator, ValidationStatus

class ResearcherAgent:
    def __init__(self, ...):
        # ... existing
        self.validator = ReportValidator()
        self._repair_attempts = 0
        self._max_repair_attempts = 2
    
    async def research(self) -> ResearchReport:
        # ... existing ReAct loop
        
        # After report is generated, validate and repair if needed
        report = await self._generate_report(messages, start_time)
        
        # Validation gate (pass registry if available for V3)
        validation = self.validator.validate(
            report,
            self.searches_performed,
            source_registry=self.source_registry,  # V3 compatibility
        )
        
        if validation.needs_repair and self._repair_attempts < self._max_repair_attempts:
            logger.warning(
                f"[AGENT-{self.agent_id}] Report failed validation, "
                f"attempting repair ({self._repair_attempts + 1}/{self._max_repair_attempts})"
            )
            report = await self._repair_report(messages, validation)
            self._repair_attempts += 1
        
        elif validation.needs_repair:
            logger.error(
                f"[AGENT-{self.agent_id}] Report failed validation after "
                f"{self._max_repair_attempts} repair attempts"
            )
            # Proceed anyway but flag the report
            report.validation_failures = [c.name for c in validation.get_failures()]
        
        return report
    
    async def _repair_report(
        self,
        messages: List[dict],
        validation: ValidationResult,
    ) -> ResearchReport:
        """Attempt to repair a failed report."""
        # Add repair instructions to conversation
        messages.append({
            "role": "user",
            "content": validation.repair_instructions,
        })
        
        # Resume ReAct loop for repairs
        # ... similar to main research loop but with repair focus
        
        # Re-generate and return
        return await self._generate_report(messages, time.time())
```

### 3. Add validation events for observability

**File:** `researcher_agent.py`

```python
# Emit validation event
if self.emit_event:
    await self.emit_event({
        "type": "deep_v2_agent_validation",
        "agent_id": self.agent_id,
        "status": validation.status.value,
        "checks_passed": len([c for c in validation.checks if c.status == ValidationStatus.PASS]),
        "checks_failed": len(validation.get_failures()),
        "repair_triggered": validation.needs_repair,
    })
```

---

## Testing Strategy

```python
def test_validation_min_searches():
    """Report with too few searches should fail."""
    validator = ReportValidator({"min_searches": 5})
    report = create_mock_report(word_count=500, findings=3, sources=3)
    searches = [create_mock_search() for _ in range(3)]  # Only 3
    
    result = validator.validate(report, searches)
    assert not result.passed
    assert "min_searches" in [c.name for c in result.get_failures()]

def test_validation_criticism_required():
    """Report without criticism search should fail."""
    validator = ReportValidator({"require_criticism_search": True})
    searches = [create_mock_search(search_type=SearchType.BROAD) for _ in range(6)]
    
    result = validator.validate(create_mock_report(), searches)
    assert "criticism_search" in [c.name for c in result.get_failures()]

def test_validation_sources_from_registry():
    """Should use source registry for source count when available."""
    validator = ReportValidator()
    registry = SourceRegistry("test")
    
    # Register sources cited by agent 1
    sid1 = registry.register_source("https://a.com", "A", "web_search", "q")
    sid2 = registry.register_source("https://b.com", "B", "web_search", "q")
    sid3 = registry.register_source("https://c.com", "C", "web_search", "q")
    registry.mark_cited(sid1, agent_id=1)
    registry.mark_cited(sid2, agent_id=1)
    registry.mark_cited(sid3, agent_id=1)
    
    # Report has no sources in V2 format but agent cited in registry
    report = create_mock_report(agent_id=1, sources=[])
    searches = [create_mock_search() for _ in range(5)]
    
    result = validator.validate(report, searches, source_registry=registry)
    
    # Should pass because registry has 3 sources cited by this agent
    sources_check = next(c for c in result.checks if c.name == "has_sources")
    assert sources_check.status == ValidationStatus.PASS

def test_validation_sources_from_findings():
    """Should count source_ids in findings for V3."""
    validator = ReportValidator()
    
    report = create_mock_report(
        sources=[],  # Empty V2 sources
        findings=[
            create_mock_finding(source_ids=[1, 2]),
            create_mock_finding(source_ids=[2, 3]),  # Note: 2 is duplicate
        ],
    )
    searches = [create_mock_search() for _ in range(5)]
    
    result = validator.validate(report, searches)
    
    # Should count 3 unique source_ids
    sources_check = next(c for c in result.checks if c.name == "has_sources")
    assert sources_check.actual == "3"

def test_repair_pass_success():
    """Repair should fix validation failures."""
    # Create agent, trigger research with failing report
    # Verify repair is attempted
    # Verify second report passes validation

def test_repair_max_attempts():
    """Should stop after max repair attempts."""
    # Create agent that always fails validation
    # Verify stops after 2 attempts
    # Verify report is flagged with failures
```

---

## Success Criteria

- [ ] Reports validated against 6 quality criteria
- [ ] Validation works with both V2 (report.sources) and V3 (source_registry)
- [ ] Failed reports trigger automatic repair pass
- [ ] Repair limited to 2 attempts max
- [ ] Validation events emitted for observability
- [ ] Graceful degradation (proceed with flagged report if repairs fail)

---

## Files Modified

- `app/services/deep_research_v2/validation.py` (NEW)
- `app/services/deep_research_v2/researcher_agent.py`
- `app/services/deep_research_v2/models.py` (add validation_failures field)

---

## Revision History

| Date | Change | Rationale |
|------|--------|-----------|
| 2025-01-21 | Added `source_registry` parameter to `validate()` | Code review: if registry is canonical, `report.sources` may be empty |
| 2025-01-21 | Updated `_check_has_sources()` to check registry first | V3 compatibility - sources tracked via registry, not report |
| 2025-01-21 | Added fallback to `finding.source_ids` for source counting | Handles V3 structured output where sources are IDs only |
| 2025-01-21 | Updated `_check_source_diversity()` to accept registry | Consistent with source checking changes |
| 2025-01-21 | Added tests for registry-based validation | Verify V3 compatibility |
