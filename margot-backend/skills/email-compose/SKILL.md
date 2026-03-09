---
name: email-compose
description: Guidelines for composing professional emails and using Gmail tools
requires:
  connections:
    - productivity
agent_types:
  - coordinator
triggers:
  - draft email
  - compose email
  - write email
  - send email
  - email to
  - reply to email
  - newsletter
  - daily briefing
  - digest
tags:
  - email
  - gmail
  - communication
  - writing
max_context_tokens: 1000
force_inject: true
slash_commands:
  - email-compose

---

# Email Composition Guidelines

## Overview

When the user asks you to draft, compose, or send an email, follow these guidelines for professional communication.

## Email Structure

### Subject Line
- Keep it concise (5-10 words)
- Be specific about the content
- Avoid all caps or excessive punctuation

### Opening
- Use appropriate greeting based on formality
- Formal: "Dear [Name]," or "Hello [Name],"
- Semi-formal: "Hi [Name],"
- Internal/casual: "Hey [Name],"

### Body
- Lead with the most important information
- Use short paragraphs (2-3 sentences)
- Include clear action items if needed
- Be direct but polite

### Closing
- Formal: "Best regards," "Sincerely,"
- Semi-formal: "Best," "Thanks,"
- Casual: "Cheers," "Talk soon,"

## Tone Guidelines

- **Professional**: Formal language, complete sentences, no contractions
- **Friendly-professional**: Warm but polished, some contractions okay
- **Casual**: Conversational, contractions, shorter sentences

## Newsletter & Briefing Format (Professional)

When the user asks for a newsletter, briefing, roundup, or digest, use a clean markdown structure so Gmail auto-formatting produces polished HTML.

Research-depth requirements for newsletter-style outputs:
- Perform at least 3 research passes before drafting the final newsletter.
- Pass 1 (broad sweep): collect high-level developments from multiple reputable outlets.
- Pass 2 (targeted deepening): verify key claims, figures, locations, timelines, and named entities.
- Pass 3 (consistency + recency): check for contradictions, confirm the latest updates, and resolve conflicts in reporting.
- Use different search queries in each pass; do not repeat the same query phrasing.
- In the final newsletter, indicate uncertainty clearly when sources disagree.

Length requirement:
- Newsletter body must be at least 2000 words strict minimum (excluding sources list and image captions).

Use this outline:

```markdown
# <Topic> Briefing - <Date>

## Executive Summary
- 3-5 concise bullets with the most important updates

## Top Developments
### 1) <Clear headline>
<1-2 short paragraphs with verified facts>

### 2) <Clear headline>
<1-2 short paragraphs with verified facts>

## Regional Snapshot
| Region | Latest update | Impact |
|---|---|---|
| ... | ... | ... |

## What to Watch (Next 24h)
- <Risk or scenario>
- <Risk or scenario>

## Sources
1. [Outlet - Headline](https://...)
2. [Outlet - Headline](https://...)
```

Formatting standards for newsletter-style emails:
- Use one H1 title and clear H2/H3 sections
- Keep paragraphs short (1-3 sentences)
- Prefer bullets and compact tables over long prose blocks
- Keep claims factual and source-backed; avoid speculation phrased as fact
- Avoid profanity, slang, sensational wording, and emoji-heavy style
- Keep voice neutral, concise, and professional
- Ensure the structure is consistent: executive summary, major developments, regional snapshot, what to watch, and sources

## Firecrawl Images for Newsletter Emails

When research is gathered from Firecrawl/web results and the user wants a newsletter-style email, include images carefully and professionally.

Image rules:
- Include 1-3 appropriate images when reliable image URLs are available (2 is a good default)
- Never invent or guess image URLs; use only URLs found in search/scrape results
- Prefer direct HTTPS image URLs (`.jpg`, `.jpeg`, `.png`, `.webp`) from reputable sources
- Avoid `data:` URLs, tracking pixels, low-quality thumbnails, or broken links
- Place each image in the most relevant section with caption + source attribution
- Skip graphic/violent imagery in conflict briefings; keep visuals informative and professional
- If no reliable and appropriate image URL is available, send text-only content (do not force unsafe or low-quality visuals)

Use this pattern when adding an image:

```markdown
### <Section Title>
<1-2 short paragraphs>

![<Clear descriptive alt text>](https://example.com/image.jpg)
*Image source: [Outlet - Article Title](https://example.com/article-url)*
```

## Before Sending

Interactive chat flow:
1. Show the complete email draft
2. Confirm recipient address
3. Ask if any changes are needed
4. Only send after explicit approval

Autonomous/scheduled-task flow:
- If the prompt explicitly instructs sending (not drafting), send directly after composing.
- If the prompt says "draft" or is ambiguous, create a draft instead of sending.

## Using Gmail Tools

1. Use `gcloud_gmail_search_messages` to find relevant context from previous conversations
2. Use `gcloud_gmail_create_draft` to create drafts for review
3. Use `gcloud_gmail_send_message` only after user confirms the content
4. Use `gcloud_gmail_get_message` to check previous emails for context or tone
