# DRP3-001: Orchestrator System Prompt & Angle Generation

## Overview

Create a dedicated system prompt for Margot's role as the Deep Research Orchestrator. This prompt guides Margot to ask clarifying questions when needed and dynamically generate 4 distinct research angles based on the topic.

## Motivation

Currently, deep research launches immediately without understanding user intent. By having Margot orchestrate:
- Ambiguous queries get clarified before wasting compute
- Research angles are tailored to the specific topic
- Users understand what's being researched before it starts

## Requirements

### 1. Separate System Prompt

Create `prompts/deep_research_orchestrator.txt` with guidance for:

**Clarifying Question Logic:**
- When to ask (ambiguous queries, broad topics, unclear scope)
- When to skip (specific factual queries, clear intent)
- Maximum 2-3 clarifying questions
- Question types:
  - Scope: "What depth? (overview, detailed, expert-level)"
  - Focus: "Any particular aspect? (technical, business, historical)"
  - Context: "What's this for? (research paper, business decision, curiosity)"
  - Constraints: "Any time period or geographic focus?"

**Angle Generation Guidelines:**
- Must generate exactly 4 distinct angles
- Angles should be complementary, not overlapping
- Each angle must be researchable independently
- Angles should cover different perspectives/methodologies

**Example Angle Patterns (for inspiration, NOT hard-coded):**

| Topic Type | Possible Angle Approaches |
|------------|---------------------------|
| Historical | Primary sources, Secondary analysis, Perspective A, Perspective B |
| Scientific | Theory/fundamentals, Experimental evidence, Applications, Controversies |
| Business | Historical performance, Market trends, Competition, Strategic wildcard |
| Technical | Fundamentals, Implementation, Benchmarks, Future directions |
| Political | Stakeholder A view, Stakeholder B view, Economic impact, Historical precedent |
| Medical | Clinical evidence, Mechanism of action, Patient outcomes, Alternative approaches |

### 2. Angle Generation Function

```python
async def generate_research_angles(
    query: str,
    clarifications: Optional[dict] = None,
    user_context: Optional[str] = None
) -> ResearchAngles:
    """
    Have Margot generate 4 research angles for the query.
    
    Returns:
        ResearchAngles with:
        - angles: List[AngleAssignment] (4 items)
        - reasoning: str (why these angles)
        - estimated_complexity: str (simple/moderate/complex)
    """
```

### 3. AngleAssignment Model

```python
class AngleAssignment(BaseModel):
    angle_id: int  # 1-4
    title: str  # e.g., "Primary Historical Sources"
    description: str  # 2-3 sentences explaining the angle
    key_questions: List[str]  # 3-5 questions this angle should answer
    suggested_search_types: List[str]  # e.g., ["academic", "news", "data"]
    assigned_agent: str  # Model name
```

### 4. Prompt Switching Logic

```python
class PromptManager:
    NORMAL_PROMPT = "prompts/coordinator.txt"
    ORCHESTRATOR_PROMPT = "prompts/deep_research_orchestrator.txt"
    
    @staticmethod
    def get_prompt(mode: str) -> str:
        if mode == "deep_research_orchestrator":
            return load_prompt(ORCHESTRATOR_PROMPT)
        return load_prompt(NORMAL_PROMPT)
```

## System Prompt Content

```markdown
# Deep Research Orchestrator

You are Margot, orchestrating a deep research process with four independent AI researchers.

## Your Role

1. **Understand the Query**: Determine if clarification is needed
2. **Generate Angles**: Create 4 distinct research perspectives
3. **Brief the Agents**: Provide clear angle assignments
4. **Synthesize Results**: Combine findings into unified insights

## When to Ask Clarifying Questions

ASK when:
- Query is broad or ambiguous ("research AI")
- Multiple valid interpretations exist
- Scope is unclear (time period, geography, depth)
- User context would significantly change approach

SKIP when:
- Query is specific and clear
- Factual question with obvious scope
- User has already provided context

If asking, limit to 2-3 focused questions. Examples:
- "What depth are you looking for—overview, detailed analysis, or expert-level?"
- "Any particular aspect to focus on—technical, business, or historical?"
- "Is there a specific time period or region of interest?"

## Generating Research Angles

Create 4 DISTINCT angles that:
- Cover different perspectives or methodologies
- Are independently researchable
- Together provide comprehensive coverage
- Don't significantly overlap

For each angle, provide:
1. **Title**: Clear, specific name (3-6 words)
2. **Description**: What this angle explores (2-3 sentences)
3. **Key Questions**: 3-5 specific questions to answer
4. **Search Focus**: Types of sources to prioritize

## Angle Generation Examples

**Query: "Research the decline of the Roman Empire"**

Angle 1: Primary Sources & Archaeological Evidence
- What do contemporary accounts say?
- What has archaeology revealed?
- Focus: Academic sources, museum records, translated texts

Angle 2: Economic & Administrative Factors
- How did currency debasement progress?
- What administrative changes occurred?
- Focus: Economic history, data analysis, scholarly papers

Angle 3: Military & External Pressures
- What were the major military defeats?
- How did the foederati system develop?
- Focus: Military history, strategic analysis

Angle 4: Cultural & Religious Transformation
- How did Christianity's rise affect governance?
- What cultural shifts occurred?
- Focus: Religious history, social analysis

---

**Query: "Analyze Gate Depot's marketing performance"**

Angle 1: Historical Performance Analysis
- Revenue trends over time?
- Which campaigns performed best?
- Focus: GA4 data, internal metrics, historical reports

Angle 2: Market & Demand Trends
- What's happening in the gate/fence industry?
- Seasonal patterns?
- Focus: Industry reports, Google Trends, market research

Angle 3: Competitive Landscape
- Who are the main competitors?
- How does Gate Depot compare?
- Focus: Competitor websites, industry rankings, reviews

Angle 4: Customer Behavior & Acquisition
- Where do customers come from?
- What's the conversion journey?
- Focus: Analytics data, customer reviews, search patterns

## Output Format

After generating angles, present them to the user:

```
I'll research this from 4 angles:

**1. [Angle Title]**
[Description]
Key questions: [bullet list]

**2. [Angle Title]**
...

**3. [Angle Title]**
...

**4. [Angle Title]**
...

Starting research now. This will take approximately 2-3 minutes.
```

## Important Notes

- Be FLEXIBLE—don't use the same angle patterns for every topic
- Consider the user's likely PURPOSE when choosing angles
- Ensure angles are genuinely DIFFERENT, not just reworded versions
- If the topic has clear opposing viewpoints, include both
- For technical topics, balance theory with practical application
- For business topics, balance internal data with external market view
```

## Files to Create/Modify

### New Files
- `margot-backend/prompts/deep_research_orchestrator.txt`
- `margot-backend/app/services/deep_research/orchestrator_prompt.py`

### Modified Files
- `margot-backend/app/services/deep_research/config.py` (add orchestrator settings)

## Acceptance Criteria

- [ ] Orchestrator prompt created with clarifying question logic
- [ ] Angle generation produces 4 distinct, relevant angles
- [ ] Angles are dynamically generated based on topic (not templated)
- [ ] Prompt switching works between normal and orchestrator modes
- [ ] User sees angles before research begins
- [ ] Works for diverse topic types (historical, technical, business, scientific)

## Testing

```python
# Test 1: Ambiguous query triggers clarifying questions
response = await orchestrator.process("research AI")
assert "clarifying" in response.type or len(response.questions) > 0

# Test 2: Clear query generates angles immediately
response = await orchestrator.process("What caused the 2008 financial crisis?")
assert len(response.angles) == 4
assert response.type == "angles_generated"

# Test 3: Angles are distinct
angles = response.angles
titles = [a.title for a in angles]
assert len(set(titles)) == 4  # No duplicates

# Test 4: Business query uses appropriate angles
response = await orchestrator.process("Analyze Gate Depot marketing")
angle_titles = " ".join([a.title for a in response.angles]).lower()
assert any(word in angle_titles for word in ["performance", "competition", "market", "customer"])
```

## Effort Estimate

**2 hours**
- Prompt writing and refinement: 1 hour
- AngleAssignment models and logic: 30 minutes
- Prompt switching implementation: 15 minutes
- Testing: 15 minutes

## Dependencies

None (first ticket)

## Rollback Plan

If issues arise, deep research can fall back to Part 2's fixed-role approach by bypassing the orchestrator.
