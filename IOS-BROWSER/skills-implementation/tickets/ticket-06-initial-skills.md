# Ticket 06: Initial Coordinator Skills (REVISED v3)

**Status**: 🟡 Not Started  
**Priority**: P1 - Important  
**Effort**: 2-3 hours  
**Dependencies**: Ticket 04  
**Updated**: 2025-01-30 (v3 - line anchors)

---

## Objective

Create 6 starter SKILL.md files for the coordinator. These validate the integration and cover common use cases.

---

## Code Anchors

| What | File | Lines |
|------|------|-------|
| Discovery path | `app/services/skills_manager.py` | 501-515 |
| `discover_skills()` | `skills_manager.py` | uses `skills_dir` |
| Skills directory | `margot-backend/skills/` | (folder) |

**No chat.py changes in this ticket.**

---

## Skills to Create

| Skill | Triggers | Special Flags |
|-------|----------|---------------|
| `ga4-reporting` | GA4, analytics, traffic | `force_inject: true` |
| `email-compose` | draft email, write email | (none) |
| `research-synthesis` | research, analyze | (none) |
| `tool-routing` | (specific phrases) | `available_only: true` |
| `client-gate-depot` | Gate Depot GA4, Gate Depot analytics | (none) |
| `client-light-exports` | Light Exports traffic | (none) |

---

## Implementation

### Skill 1: ga4-reporting

**File**: `margot-backend/skills/ga4-reporting/SKILL.md`

```yaml
---
name: ga4-reporting
description: Guidelines for GA4 data queries, metric calculations, and analytics reporting
agent_types: [coordinator]
triggers:
  - GA4
  - analytics
  - traffic
  - sessions
  - conversions
  - pageviews
  - bounce rate
  - engagement
  - Google Analytics
  - web analytics
force_inject: true
available_only: false
domains: []
url_patterns: []
max_context_tokens: 1500
tags: [analytics, reporting, google]
---

## GA4 Reporting Guidelines

### Query Best Practices

1. **Always specify date ranges explicitly**
   - Default to last 30 days if user doesn't specify
   - Use ISO format: YYYY-MM-DD
   - For comparisons, use "previous period" or "same period last year"

2. **Pre-calculate aggregates server-side**
   - LLMs make arithmetic errors when summing rows
   - Request totals from the API, don't sum in response
   - For averages, request the average metric directly

3. **Common Dimension/Metric Combinations**
   - Traffic overview: date, sessions, totalUsers, screenPageViews
   - Acquisition: source, medium, sessions, conversions
   - Engagement: pagePath, averageSessionDuration, bounceRate
   - E-commerce: transactionId, purchaseRevenue, itemName

### Response Formatting

- Lead with the key finding/answer
- Include time period in response
- Format large numbers with commas (1,234,567)
- Use percentages for rates (45.2% not 0.452)
- Compare to benchmarks when available

### Common Requests

| Request Type | Approach |
|-------------|----------|
| "How's traffic doing?" | Sessions + users, last 30 days, with trend |
| "Where's traffic coming from?" | Source/medium breakdown |
| "Best performing pages" | Top pages by pageviews or engagement |
| "Conversion rate" | Key events / sessions, specify which event |

### Error Handling

- If property not found: ask user to verify GA4 property ID
- If metrics unavailable: explain what data requires e-commerce setup
- If date range too long: warn about sampling, suggest shorter range
```

### Skill 2: email-compose

**File**: `margot-backend/skills/email-compose/SKILL.md`

```yaml
---
name: email-compose
description: Guidelines for drafting professional emails with appropriate tone and formatting
agent_types: [coordinator]
triggers:
  - draft email
  - write email
  - compose email
  - reply to email
  - email to
  - send email
  - follow up email
  - email response
force_inject: false
available_only: false
domains: []
url_patterns: []
max_context_tokens: 1200
tags: [email, communication, writing]
---

## Email Composition Guidelines

### Tone Calibration

| Context | Tone | Example Opening |
|---------|------|-----------------|
| Client communication | Professional, warm | "Hi [Name], I hope this finds you well." |
| Internal/team | Casual, direct | "Hey [Name]," |
| Cold outreach | Professional, concise | "Hi [Name], I'm reaching out because..." |
| Follow-up | Friendly, purposeful | "Hi [Name], Just following up on..." |

### Structure

1. **Subject Line**
   - Be specific: "GA4 Report for January 2025" not "Report"
   - Include action if needed: "[Action Required] Review by Friday"
   - Keep under 50 characters when possible

2. **Opening**
   - One line of context or greeting
   - Get to the point quickly

3. **Body**
   - One idea per paragraph
   - Use bullet points for lists of 3+ items
   - Bold key dates, numbers, or action items

4. **Closing**
   - Clear next steps or call to action
   - Appropriate sign-off for relationship

### Sign-offs by Context

- **Formal**: "Best regards," / "Sincerely,"
- **Professional**: "Best," / "Thanks,"
- **Casual**: "Cheers," / "Talk soon,"

### Don'ts

- Don't apologize excessively
- Don't use "Just checking in" without context
- Don't write walls of text
- Don't use ALL CAPS for emphasis
```

### Skill 3: research-synthesis

**File**: `margot-backend/skills/research-synthesis/SKILL.md`

```yaml
---
name: research-synthesis
description: Guidelines for structuring research findings and synthesizing information
agent_types: [coordinator, research]
triggers:
  - research this
  - deep dive
  - investigate
  - analyze this topic
  - summarize findings
  - synthesis
  - compare options
  - market research
  - competitive analysis
force_inject: false
available_only: false
domains: []
url_patterns: []
max_context_tokens: 1400
tags: [research, analysis, writing]
---

## Research Synthesis Guidelines

### Report Structure

1. **Executive Summary** (2-3 sentences)
   - Key finding/recommendation
   - Why it matters
   - Confidence level

2. **Key Findings** (3-5 points)
   - Lead with most important
   - Each finding = claim + evidence + implication

3. **Detailed Analysis** (as needed)
   - Organize by theme, not by source
   - Compare/contrast different perspectives
   - Note agreements and disagreements

4. **Limitations & Gaps**
   - What couldn't be determined
   - Conflicting information
   - Areas needing further research

5. **Recommendations** (if applicable)
   - Actionable next steps
   - Prioritized by impact/effort

### Source Handling

- Always cite sources with links
- Note recency of information
- Distinguish primary vs secondary sources
- Flag when sources disagree

### Confidence Indicators

| Level | Use When |
|-------|----------|
| **High confidence** | Multiple reliable sources agree |
| **Moderate confidence** | Limited sources or some disagreement |
| **Low confidence** | Single source or conflicting information |
| **Speculative** | Inference beyond available data |
```

### Skill 4: tool-routing (available_only)

**File**: `margot-backend/skills/tool-routing/SKILL.md`

```yaml
---
name: tool-routing
description: Guidelines for when to delegate tasks to specialized subagents
agent_types: [coordinator]
triggers:
  # SPECIFIC phrases only - NOT broad phrases like "help me"
  - use browser agent
  - use desktop agent
  - delegate to
  - which agent should
  - browser automation
  - web scraping task
  - local file operation
  - run applescript
force_inject: false
available_only: true
domains: []
url_patterns: []
max_context_tokens: 1000
tags: [routing, orchestration, tools]
---

## Task Routing Guidelines

### Handle Directly (No Delegation)

- Simple questions answerable from context/memory
- Conversational responses
- Planning and strategizing
- Clarifying questions before action
- Synthesizing results from previous tool calls
- Google Cloud API calls (GA4, Gmail, Drive, GSC)

### Delegate to Browser Agent

Use for tasks requiring web interaction:
- Web navigation and clicking
- Form filling on websites
- Multi-step web workflows
- Screenshot capture of web pages
- Web-based research requiring interaction

### Delegate to Desktop Agent (mac_control)

Use for local system tasks:
- Local file operations
- AppleScript execution
- System automation
- Application control

### Use Deep Research Agent

Use for complex research:
- Multi-source research (5+ sources)
- Competitive analysis
- Market research
- Technical deep dives

### Decision Flow

```
User Request
    │
    ├─ Simple question? → Answer directly
    │
    ├─ Needs web interaction? → Browser agent
    │
    ├─ Needs local system? → Desktop agent
    │
    ├─ Needs Google data? → Use gcloud tools directly
    │
    ├─ Needs deep research? → Research agent
    │
    └─ Complex multi-step? → Plan, then orchestrate
```
```

### Skill 5: client-gate-depot

**File**: `margot-backend/skills/client-gate-depot/SKILL.md`

```yaml
---
name: client-gate-depot
description: Context and preferences for Gate Depot client work
agent_types: [coordinator]
triggers:
  # Disambiguating triggers - specific to this client
  - Gate Depot
  - gatedepot.com
  - Gate Depot analytics
  - Gate Depot GA4
  - Gate Depot traffic
  - Gate Depot report
  - Gate Depot revenue
force_inject: false
available_only: false
domains:
  - gatedepot.com
  - www.gatedepot.com
url_patterns: []
max_context_tokens: 800
tags: [client, gate-depot, e-commerce]
---

## Gate Depot Client Context

### Business Overview

- **Industry**: E-commerce - Gates and fencing products
- **Website**: gatedepot.com
- **Focus**: Direct-to-consumer gate sales

### Analytics Setup

- **GA4 Property**: [Add property ID]
- **Key Conversions**: purchase, add_to_cart, begin_checkout
- **Important Segments**: Organic vs Paid, Mobile vs Desktop

### Reporting Preferences

- Monthly traffic and revenue summaries
- Product category performance
- Source/medium breakdown
- Comparison to previous period

### Common Requests

| Request | Approach |
|---------|----------|
| "How's Gate Depot doing?" | Revenue + traffic, last 30 days |
| "Best selling products" | Top products by revenue |
| "Traffic sources" | Source/medium with conversion rates |

### Notes

- E-commerce enhanced measurement enabled
- PageSpeed audits performed regularly
- Primary contact: [Add contact]
```

### Skill 6: client-light-exports

**File**: `margot-backend/skills/client-light-exports/SKILL.md`

```yaml
---
name: client-light-exports
description: Context and preferences for Light Exports client work
agent_types: [coordinator]
triggers:
  # Disambiguating triggers - specific to this client
  - Light Exports
  - lightexports.com
  - Light Exports analytics
  - Light Exports traffic
  - Light Exports report
  - Light Exports SEO
  - Light Exports revenue
force_inject: false
available_only: false
domains:
  - lightexports.com
  - www.lightexports.com
url_patterns: []
max_context_tokens: 800
tags: [client, light-exports, e-commerce]
---

## Light Exports Client Context

### Business Overview

- **Industry**: E-commerce - Lighting products
- **Website**: lightexports.com
- **Focus**: Lighting fixtures and accessories

### Analytics Setup

- **GA4 Property**: [Add property ID]
- **Key Conversions**: purchase, add_to_cart, contact_form
- **Important Segments**: By product category, traffic source

### Reporting Preferences

- Weekly performance snapshots
- Category-level analysis
- SEO performance tracking
- Organic traffic trends

### Common Requests

| Request | Approach |
|---------|----------|
| "Light Exports traffic" | Sessions + users, trend |
| "Best categories" | Revenue by product category |
| "SEO performance" | Organic traffic + top landing pages |

### Notes

- Focus on organic growth
- Regular PageSpeed monitoring
- Primary contact: [Add contact]
```

---

## Directory Structure

```
margot-backend/skills/
├── ga4-reporting/
│   └── SKILL.md          # force_inject: true
├── email-compose/
│   └── SKILL.md
├── research-synthesis/
│   └── SKILL.md
├── tool-routing/
│   └── SKILL.md          # available_only: true
├── client-gate-depot/
│   └── SKILL.md
└── client-light-exports/
    └── SKILL.md
```

---

## Testing

```bash
# Verify skills load
curl http://localhost:8000/api/skills/list

# Test ga4-reporting (force_inject when matched)
curl -X POST http://localhost:8000/api/skills/debug-select \
  -H "Content-Type: application/json" \
  -d '{"task": "how is traffic doing", "agent_type": "coordinator"}'
# Expected: ga4-reporting in "inject"

# Test ga4-reporting on UNRELATED query
curl -X POST http://localhost:8000/api/skills/debug-select \
  -H "Content-Type: application/json" \
  -d '{"task": "write a poem about cats", "agent_type": "coordinator"}'
# Expected: ga4-reporting NOT in inject (score = 0)

# Test tool-routing (available_only)
curl -X POST http://localhost:8000/api/skills/debug-select \
  -H "Content-Type: application/json" \
  -d '{"task": "use browser agent to fill out form", "agent_type": "coordinator"}'
# Expected: tool-routing in "available" only, NOT "inject"

# Test tool-routing doesn't match generic
curl -X POST http://localhost:8000/api/skills/debug-select \
  -H "Content-Type: application/json" \
  -d '{"task": "help me with something", "agent_type": "coordinator"}'
# Expected: tool-routing NOT in results
```

---

## Success Criteria

- [ ] All 6 skills created in `margot-backend/skills/`
- [ ] `ga4-reporting` has `force_inject: true`
- [ ] `tool-routing` has `available_only: true`
- [ ] Client skills have disambiguating triggers
- [ ] Skills load via `discover_skills()` at `skills_manager.py:501-515`
- [ ] Debug endpoint shows expected matches
- [ ] `force_inject` only applies when `score > 0`
- [ ] `available_only` skills always in available tier

---

## Future Skills

- `code-review` - Code review guidelines
- `seo-audit` - SEO analysis patterns
- `meeting-notes` - Meeting summary formatting
- `project-status` - Status update templates
