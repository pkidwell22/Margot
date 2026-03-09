---
name: firecrawl-newsletter
description: Build professional newsletter-style outputs from Firecrawl-heavy research with artifact-first workflow and image handling rules
requires:
  connections:
    - productivity
agent_types:
  - coordinator
triggers:
  - firecrawl newsletter
  - fire crawl newsletter
  - newsletter briefing
  - daily briefing
  - news digest
tags:
  - firecrawl
  - newsletter
  - digest
  - briefing
max_context_tokens: 1400
force_inject: true
slash_commands:
  - firecrawl-newsletter

---

# Firecrawl Newsletter Workflow

Use this skill when a task requires Firecrawl/web-search-heavy research and delivery as a newsletter email or structured briefing.

## Execution Pattern (Artifact-First)

For large tool outputs, keep context compact by writing intermediate artifacts to `/tmp`.

1. **Pass 1 - Broad collection**
   - Run broad Firecrawl/web searches across reputable sources.
   - Write normalized findings to `/tmp/newsletter-pass1-<topic>-<date>.json`.

2. **Pass 2 - Verification/deepening**
   - Re-query key claims (numbers, timelines, named entities, locations).
   - Record confirmations/corrections in `/tmp/newsletter-pass2-<topic>-<date>.json`.

3. **Pass 3 - Recency/consistency**
   - Check the latest updates and resolve contradictions.
   - Save final merged dataset in `/tmp/newsletter-final-<topic>-<date>.json`.

4. **Compose from artifact**
   - Build the final newsletter using the final artifact as source-of-truth.
   - Avoid composing from memory-only for high-volume result sets.

## Newsletter Standards

- Minimum body length: 2000 words strict minimum (excluding source list and image captions).
- Clear structure: title, executive summary, major developments, regional/thematic sections, outlook, sources.
- Neutral, professional tone. No profanity, sensational language, or unverified claims.
- When sources disagree, state disagreement explicitly.

## Image Handling Rules

- Include 1-3 relevant images when reliable URLs are available.
- Use only URLs discovered in tool results; never fabricate image links.
- Prefer direct HTTPS image URLs (`.jpg`, `.jpeg`, `.png`, `.webp`).
- Avoid tracking pixels, tiny thumbnails, broken links, or graphic/violent imagery.
- Place images near the relevant section and provide source attribution.

Example pattern:

```markdown
### Regional Update
<short factual section>

![Descriptive alt text](https://example.com/image.jpg)
*Image source: [Outlet - Article Title](https://example.com/article-url)*
```

## Delivery

- For autonomous scheduled tasks that explicitly ask to send, send after composing.
- If prompt requests draft or is ambiguous, create a draft instead of sending.
- Include top sources in the final newsletter and keep links clickable.
