---
name: "firecrawl-web"
description: "Use Firecrawl web_search and web_fetch for web discovery and page content"
archetype: "regular"
ui:
  summary: "Regular skill for use firecrawl web_search and web_fetch for web discovery and page content"
agent_types:
  - "coordinator"
triggers:
  - "firecrawl"
  - "latest news"
  - "web search"
  - "search the web"
  - "scrape"
  - "scrape url"
  - "web fetch"
  - "fetch url"
  - "read a webpage"
  - "website content"
tags:
  - "firecrawl"
  - "web"
  - "search"
  - "scrape"
allowed_tools:
  - "web_search"
  - "web_fetch"
max_context_tokens: 1000
---

# Firecrawl Web Access

## Overview

Use Firecrawl API tools to search the web and fetch full page content. Favor official sources and use targeted queries.

## Workflow

1. If the user provides a URL, go straight to `web_fetch`.
2. If you need sources, use `web_search` with a tight query (3-10 words).
3. From results, pick 1-5 strong sources and `web_fetch` each URL to verify claims.
4. Summarize with links to sources.

## Documentation Index (Firecrawl)

When the user asks about Firecrawl features, API, or CLI:

- Fetch the docs index: `https://docs.firecrawl.dev/llms.txt`
- Use the index to select relevant pages and `web_fetch` them
- If the index misses coverage, run a targeted `web_search`

## Tool Guidance

- `web_search`: discovery and current info. For simple queries, 1-2 searches; for research, up to 6.
- `web_fetch`: full content for a specific URL or the top search results.

## Limitations

- Only `web_search` and `web_fetch` are available in this runtime (no map/crawl).
- If the user asks to crawl a site, explain the limitation and offer to search or fetch key pages instead.

## Example

```
web_search query: "firecrawl llms.txt documentation index"
web_fetch url: "https://docs.firecrawl.dev/llms.txt"
```
