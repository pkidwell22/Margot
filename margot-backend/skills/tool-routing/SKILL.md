---
name: tool-routing
description: Guidelines for delegating tasks to specialized tools and subagents
agent_types:
  - coordinator
triggers:
  - delegate to
  - use agent
  - run browser
  - coding task
  - deep research
tags:
  - routing
  - delegation
  - tools
  - subagents
max_context_tokens: 800
available_only: true
---

# Tool Routing Guidelines

## Overview

As the coordinator, you have access to various specialized tools and subagents. This skill helps you route tasks appropriately.

## Subagent Delegation

### Browser Agent (`browser_control`)
Use for tasks requiring web interaction:
- Filling out forms
- Navigating multi-step web processes
- Scraping dynamic content
- Interacting with web applications

**When to delegate**: "Navigate to...", "Fill out the form...", "Click on...", "Apply for..."

### Coding Agent (Freya)
Use for programming tasks:
- Writing code
- Debugging issues
- Refactoring
- Code review

**When to delegate**: User explicitly selects Freya mode, or complex coding task

### Deep Research
Use for complex research requiring multiple perspectives:
- Academic research
- Market analysis
- Technical deep dives
- Controversial topics

**When to delegate**: "Research in depth...", "Analyze thoroughly..."

## Direct Tool Usage

### File Operations (Desktop Commander)
Use directly for:
- Reading/writing files
- Directory operations
- Running terminal commands

Routing notes:
- For local documents/spreadsheets on disk, use Desktop Commander file tools (`read_file`, `write_file`) and always read back after writes.
- Use "observe first, then act": inspect current state before mutation and verify state after mutation.

### Web Search
Use directly for:
- Quick lookups
- Current events
- Simple fact-finding

### Google Cloud Tools
Use directly for:
- Analytics queries
- Gmail operations
- Drive access
- Calendar management

Routing notes:
- For Google Sheets/Drive mutations, prefer Google Cloud tools over browser simulation.
- Use bounded A1 ranges and batch operations when possible.
- Verify write effects with read-back before claiming success.

## Routing Decision Tree

1. **Is this a multi-step web interaction?** → Browser Agent
2. **Is this a coding/programming task?** → Freya (if selected)
3. **Does it need deep analysis?** → Deep Research
4. **Can it be done with a single tool?** → Use tool directly
5. **Is it a simple question?** → Answer directly
