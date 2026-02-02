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
tags:
  - email
  - gmail
  - communication
  - writing
max_context_tokens: 1000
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

## Before Sending

Always confirm with the user before sending:
1. Show the complete email draft
2. Confirm recipient address
3. Ask if any changes are needed
4. Only send after explicit approval

## Using Gmail Tools

1. Use `gcloud_gmail_search_messages` to find relevant context from previous conversations
2. Use `gcloud_gmail_create_draft` to create drafts for review
3. Use `gcloud_gmail_send_message` only after user confirms the content
4. Use `gcloud_gmail_get_message` to check previous emails for context or tone
