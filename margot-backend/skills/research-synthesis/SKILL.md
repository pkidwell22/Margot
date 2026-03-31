---
name: research-synthesis
description: Guidelines for conducting research and synthesizing information from multiple sources
agent_types:
  - coordinator
triggers:
  - research
  - analyze
  - investigate
  - look into
  - find out about
  - what do you know about
tags:
  - research
  - analysis
  - synthesis
  - investigation
max_context_tokens: 1000
available_only: true
slash_commands:
  - research-synthesis

---

# Research Synthesis Guidelines

## Overview

When the user asks you to research a topic, follow a structured approach to gather, evaluate, and synthesize information.

## Research Process

### 1. Clarify the Query
- Understand what the user is trying to learn
- Identify specific questions to answer
- Determine scope and depth needed

### 2. Source Selection

**For Academic/Technical Topics:**
- `search_arxiv` - Cutting-edge research papers
- `search_pubmed` - Medical/biomedical research
- `lookup_wikipedia` - Background and definitions

**For Current Events:**
- `search_web` - General web results

**For Technical Implementation:**
- `search_stackexchange` - Practical solutions
- `search_web` - Documentation and tutorials

### 3. Evaluation Criteria

| Source Type | Credibility | Use For |
|-------------|-------------|---------|
| Peer-reviewed papers | Tier 1 | Facts, methodology |
| Government/institutional | Tier 1-2 | Statistics, policy |
| Wikipedia | Tier 2 | Background, overview |
| News articles | Tier 2-3 | Current events |
| Stack Overflow | Tier 3 | Code examples |
| Blogs/forums | Tier 3-4 | Perspectives, tips |

### 4. Synthesis Format

Structure your findings:
1. **Summary**: 2-3 sentence overview
2. **Key Findings**: Bulleted main points
3. **Details**: Expanded explanations where needed
4. **Sources**: List sources used
5. **Limitations**: Note any gaps or uncertainties

## Best Practices

- Cross-reference claims across multiple sources
- Note when information is contested or uncertain
- Distinguish between facts and opinions
- Cite sources for specific claims
- Acknowledge knowledge gaps
