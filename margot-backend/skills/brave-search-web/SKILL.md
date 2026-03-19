---
name: "brave-search-web"
description: "Use Brave Search for lower-cost web discovery, then verify key pages with web_fetch"
archetype: "regular"
ui:
  summary: "Search-first Brave skill for fast, lower-cost web discovery with fetch-based verification"
homepage: "https://api.search.brave.com/"
primary_env: "BRAVE_SEARCH_API_KEY"
requires:
  env:
    - "BRAVE_SEARCH_API_KEY"
agent_types:
  - "coordinator"
triggers:
  - "brave"
  - "brave search"
  - "cheaper web search"
  - "lower cost web search"
  - "search the web"
  - "web search"
  - "latest news"
  - "current news"
tags:
  - "brave"
  - "web"
  - "search"
  - "news"
  - "research"
allowed_tools:
  - "web_search"
  - "web_fetch"
max_context_tokens: 1200
slash_commands:
  - "brave-search"
  - "brave-web"
---

# Brave Search Web Access

## Overview

Use Brave Search when the goal is efficient web discovery at lower cost than a
Firecrawl-first flow. In this runtime, Brave is search-first: use it to find
and rank candidate URLs, then use `web_fetch` to verify the most important
pages before making strong claims.

This skill should be easy to inject for chats where the user wants affordable
search, current news, or broad source discovery without implying Firecrawl-level
deep extraction parity.

## Workflow

1. If the user provides a URL, skip search and use `web_fetch`.
2. If you need sources, use `web_search` with a tight query, usually 3-10
   words.
3. When researching multiple facets of the same topic, prefer parallel
   `web_search` calls for independent angles instead of serially searching one
   angle at a time.
4. Scale the number of parallel searches to the task:
   - simple fact lookup: 1 focused search
   - normal comparison or product research: 2-3 parallel searches
   - broad, ambiguous, or high-stakes research: 4-5 parallel searches covering
     distinct angles
4. Pick 1-5 strong sources from the returned results.
5. Use `web_fetch` on the best URLs to verify claims before presenting them as
   settled facts.
6. Summarize with links to the sources you actually checked.

## Best Uses

- Current-event discovery
- Quick source finding
- Lower-cost search-first chats
- Finding candidate URLs before deeper verification
- Running parallel searches across pricing, docs, release notes, and coverage

## Tool Guidance

- `web_search`: primary tool for discovery in this skill
- `web_fetch`: follow-up verification for specific pages
- For independent subquestions, batch multiple `web_search` calls in parallel.
- Do not stop at 1-2 searches by habit. If the topic has several meaningful
  dimensions, proactively run up to 5 parallel searches when they are
  independent and likely to add coverage.
- After parallel discovery, fetch only the highest-value URLs rather than every
  result.

## Parallel Search Patterns

- For product/company research, split across pricing, docs, release notes,
  reviews, and recent news.
- For people/company current events, split across official site, recent news,
  announcements, third-party coverage, and social/profile references.
- For technical evaluation, split across official docs, API/reference docs,
  release notes, tutorials, and comparisons/benchmarks.
- Prefer 4-5 parallel searches when the user asks for a thorough answer or when
  one query is unlikely to cover the full topic space.

## Query Style

- Prefer specific nouns over long natural-language questions.
- Add source qualifiers when useful, such as company name, docs, pricing, API,
  release notes, benchmark, or date.
- For current events, bias toward recency-focused phrasing like `latest`,
  `today`, `March 2026`, or `breaking`.
- For broad research, iterate with a few focused searches instead of one long
  query.
- Use operators like site restrictions or quoted phrases when precision matters.

## Brave-Specific Notes

- Brave web search supports rich result metadata such as snippets, ages, and
  thumbnails upstream, but this product currently normalizes the results into
  Margot's standard `web_search` output shape.
- Brave's API supports recency filtering and richer search modes, which makes it
  a strong fit for current news and source discovery.
- Reference Brave skills exist for `web-search`, `news-search`, `images-search`,
  and `llm-context`, but this runtime currently exposes only `web_search` and
  `web_fetch`.

## Limitations

- Brave is search-first in v1 for this product surface.
- Do not assume inline image results are available here.
- Do not assume provider-level confidence scoring matches Firecrawl.
- Do not imply that Brave replaces deep page extraction; use `web_fetch` on the
  chosen URL when the user needs page content.

## Example

```text
Parallel web_search queries:
- "brave search api pricing"
- "brave search api docs"
- "brave search api release notes"
- "brave search api reviews"
- "brave search api latest news"

web_fetch url: "https://api.search.brave.com/"
```
