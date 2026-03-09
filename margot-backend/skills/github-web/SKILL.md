---
name: github-web
description: GitHub web UI automation for repositories, issues, PRs, and code browsing
homepage: https://github.com
primary_env:
requires:
  env: []
  bins: []
  any_bins: []
  os: []
  connections: []
install: []
agent_types: [browser]
triggers:
  - open github
  - github repository
  - create issue
  - pull request
  - github code
  - browse repo
  - star repository
domains:
  - github.com
url_patterns:
  - /*/issues**
  - /*/pull**
  - /*/tree/**
  - /*/blob/**
tags:
  - github
  - code
  - development
  - issues
max_context_tokens: 1400
allowed_tools:
  - browser_navigate
  - browser_click
  - browser_type
  - browser_press_key
  - browser_snapshot
  - browser_select_option
force_inject: false
available_only: false
slash_commands:
  - github-web

---

# GitHub Web Automation

## Repository Navigation

**URL patterns**:
- Repo home: `https://github.com/{owner}/{repo}`
- Code tab: `/{owner}/{repo}/tree/{branch}/{path}`
- File view: `/{owner}/{repo}/blob/{branch}/{path}`
- Issues: `/{owner}/{repo}/issues`
- Pull Requests: `/{owner}/{repo}/pulls`
- Actions: `/{owner}/{repo}/actions`
- Settings: `/{owner}/{repo}/settings`

**Navigation tabs**: Code, Issues, Pull Requests, Discussions, Actions, Projects, Wiki, Security, Insights, Settings — appear as tab links near the top of every repo page.

## Issues

**Creating an issue**:
1. Navigate to `/{owner}/{repo}/issues`
2. Click "New issue" button (green button, top-right area)
3. If issue templates exist, you'll see a template selection page — pick one or click "Open a blank issue"
4. Fill in Title field (text input at top)
5. Fill in Body/Description (large textarea with markdown support)
6. Optionally set: Assignees, Labels, Projects, Milestone (sidebar on right)
7. Click "Submit new issue" button

**Commenting on an issue**:
1. Scroll to bottom of issue page
2. Find the comment textarea (markdown editor)
3. Type comment text
4. Click "Comment" button

**Gotchas**:
- The markdown editor has a "Write" and "Preview" tab — make sure "Write" is selected before typing
- Label and assignee selectors are dropdown search boxes — type to filter, then click to select
- GitHub may show a "Sign in" prompt if not authenticated

## Pull Requests

**Creating a PR**:
1. Navigate to `/{owner}/{repo}/compare/{base}...{head}` or click "New pull request"
2. Select base and compare branches from dropdowns
3. Click "Create pull request"
4. Fill in title and description
5. Click "Create pull request" button (green)

**Reviewing a PR**:
- Files changed tab shows diffs
- Click the "+" icon on a diff line to add a line comment
- Use "Review changes" button (top-right of files tab) to approve, request changes, or comment
- "Merge pull request" button at bottom of conversation tab (if mergeable)

## Code Browsing

- File tree on the left sidebar (if enabled) allows folder navigation
- Click file names to view contents
- "Raw" button shows raw file content
- Use the branch/tag selector dropdown (top-left, shows current branch name) to switch branches
- Press `.` (period key) on any repo page to open github.dev web editor

## Search

- Global search: use the search bar at very top of the page
- Repo-scoped search: navigate to repo first, then search — results scope to that repo
- Advanced search operators: `is:issue`, `is:pr`, `is:open`, `is:closed`, `label:bug`, `author:username`

## Tips

- GitHub uses Turbo/Hotwire for navigation — page transitions may be partial updates rather than full reloads
- Wait for the page content to stabilize after navigation before interacting
- Keyboard shortcuts: `?` shows all shortcuts, `t` opens file finder, `/` focuses search
- For large repos, the file tree may use lazy loading — expand folders by clicking them
