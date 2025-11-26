# Mountain Meadow Harness: Freya Professional Upgrade Roadmap

## Executive Summary

This document outlines the transformation of Freya from a chat-bot with file access to an **autonomous software engineer** with professional-grade capabilities.

**Current State**: Solid MVP with MiniMax-M2, RAG best practices, basic file operations
**Target State**: Containerized, self-healing, version-controlled coding harness

## Gap Analysis

| Capability | Current Freya | Target Harness | Gap |
|------------|---------------|----------------|-----|
| **Environment** | MacBook filesystem (sandbox path validation) | Docker containers | HIGH |
| **Editing** | Full file rewrites | AST-aware diffs, search-replace | MEDIUM |
| **Feedback** | User reports errors | Auto-linting, test runners | HIGH |
| **Code Understanding** | Vector search (semantic) | LSP + Tree-sitter | MEDIUM |
| **Safety** | Path validation only | Network isolation + snapshots | MEDIUM |
| **Version Control** | None | Git branches, auto-commits | HIGH |
| **Test Execution** | Manual | Integrated pytest/jest runners | HIGH |

## Architecture Vision

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                         Mountain Meadow Harness                              │
│                                                                              │
│  ┌───────────────────┐    ┌───────────────────┐    ┌───────────────────┐   │
│  │   Grok 4.1 Fast   │───▶│  Freya Controller │◀───│   RAG System      │   │
│  │   (Coordinator)   │    │  (Orchestrator)    │    │  (Best Practices) │   │
│  └───────────────────┘    └─────────┬─────────┘    └───────────────────┘   │
│                                     │                                        │
│                    ┌────────────────┼────────────────┐                      │
│                    │                │                │                       │
│                    ▼                ▼                ▼                       │
│  ┌─────────────────────────────────────────────────────────────────────┐   │
│  │                        Tool Layer                                    │   │
│  │  ┌──────────┐  ┌──────────┐  ┌──────────┐  ┌──────────┐            │   │
│  │  │ File Ops │  │  Linter  │  │   Git    │  │  Tests   │            │   │
│  │  └──────────┘  └──────────┘  └──────────┘  └──────────┘            │   │
│  └─────────────────────────────────┬───────────────────────────────────┘   │
│                                    │                                        │
│  ┌─────────────────────────────────▼───────────────────────────────────┐   │
│  │                    Execution Environment                             │   │
│  │                                                                      │   │
│  │   Phase 1-4: Sandbox (/Users/patrick/Desktop/Freya)                 │   │
│  │   Phase 5+:  Docker Container (isolated, ephemeral)                 │   │
│  │                                                                      │   │
│  │   ┌──────────┐  ┌──────────┐  ┌──────────┐  ┌──────────┐           │   │
│  │   │ Project  │  │  LSP     │  │ ripgrep  │  │ Tree-    │           │   │
│  │   │ Codebase │  │  Server  │  │  Search  │  │ sitter   │           │   │
│  │   └──────────┘  └──────────┘  └──────────┘  └──────────┘           │   │
│  └─────────────────────────────────────────────────────────────────────┘   │
│                                                                              │
└──────────────────────────────────────────────────────────────────────────────┘
```

## Implementation Phases

### Phase 1: Lint-on-Save Middleware ✳️ START HERE

**Status**: Ready to implement
**Effort**: 4-6 hours
**ROI**: HIGHEST (immediate feedback loop, no infrastructure changes)

**Deliverables**:
- `LintMiddleware` class with flake8, tsc, eslint, yamllint support
- Async execution with timeout protection
- Integration with `write_file` tool
- Freya system prompt update
- Unit tests (6+ cases)

**Ticket**: `freya-harness-001`

---

### Phase 2: Git Integration

**Status**: Next up
**Effort**: 2-3 days
**ROI**: HIGH (rollback capability, professional workflow)

**Deliverables**:
- `GitService` class with branch, commit, diff operations
- Automatic branch creation on task start
- Auto-commit after successful lint
- `undo_last_change` tool for rollback
- Diff-based editing (search-replace blocks)
- Unit tests (10+ cases)

**Features**:
```python
# New tools
git_create_branch(name: str) -> str
git_commit(message: str) -> str
git_diff(ref: str = "HEAD") -> str
git_undo_last_change() -> str
git_status() -> Dict[str, Any]

# Enhanced write_file with diff application
write_file_diff(path: str, search: str, replace: str) -> Dict[str, Any]
```

**Ticket**: `freya-harness-002`

---

### Phase 3: Test Runner Integration

**Status**: Planned
**Effort**: 1-2 days
**ROI**: HIGH (self-validation capability)

**Deliverables**:
- `TestRunner` class with pytest, jest support
- Parsed output (pass/fail + stack traces)
- `run_tests` tool for Freya
- Test result interpretation in system prompt
- Integration with lint-on-save flow

**Features**:
```python
# New tools
run_tests(
    test_path: str,           # File or directory
    pattern: Optional[str],   # Test name pattern
    verbose: bool = False
) -> TestResult

# TestResult includes:
# - passed: int
# - failed: int
# - errors: int
# - failures: List[TestFailure]  # With stack traces
# - duration_seconds: float
```

**Ticket**: `freya-harness-003`

---

### Phase 4: Code Intelligence (LSP + Tree-sitter)

**Status**: Planned
**Effort**: 3-5 days
**ROI**: MEDIUM (token efficiency, better navigation)

**Deliverables**:
- ripgrep integration (replace Python file search)
- Tree-sitter skeleton extraction
- LSP integration for go-to-definition
- Smart symbol search

**Features**:
```python
# New tools
search_code(
    pattern: str,
    path: str,
    file_types: List[str] = None
) -> List[SearchResult]  # Uses ripgrep

read_file_skeleton(
    path: str
) -> str  # Classes, functions, docstrings only

get_definition(
    symbol: str,
    path: str
) -> Location  # Uses LSP

get_references(
    symbol: str,
    path: str
) -> List[Location]  # Uses LSP
```

**Ticket**: `freya-harness-004`

---

### Phase 5: Containerization (Docker)

**Status**: Future
**Effort**: 5-7 days
**ROI**: MEDIUM (full isolation, but infrastructure heavy)

**Deliverables**:
- Docker executor service
- Standard Freya container image (Python + Node.js + Git)
- Volume mounting for project directories
- Command timeout enforcement
- Output truncation for context management
- Network isolation options

**Features**:
```python
# Container lifecycle
container_start(project_path: str) -> str  # Returns container ID
container_stop(container_id: str) -> None
container_exec(container_id: str, command: str) -> ExecResult

# Automatic management
# - Container created on task start
# - Project mounted as volume
# - Container destroyed on task complete
# - Snapshot/restore for rollback
```

**Ticket**: `freya-harness-005`

---

## Implementation Timeline

```
Week 1:
├── Day 1-2: Phase 1 (Lint-on-Save) ← START HERE
├── Day 3-5: Phase 2 (Git Integration)
└── Day 6-7: Phase 3 (Test Runner)

Week 2:
├── Day 1-4: Phase 4 (Code Intelligence)
└── Day 5-7: Testing & Polish

Week 3+:
└── Phase 5 (Containerization) - When needed
```

## Success Metrics

### Phase 1 Complete
- [ ] Freya auto-fixes lint errors without user intervention
- [ ] Lint feedback in <5 seconds after write
- [ ] 90%+ of Python/TS files pass lint on second attempt

### Phase 2 Complete
- [ ] Every coding task operates on a branch
- [ ] User can say "undo that" and Freya rollbacks
- [ ] Git history shows meaningful commits

### Phase 3 Complete
- [ ] Freya runs tests before declaring "done"
- [ ] Test failures trigger automatic fix attempts
- [ ] User sees test pass/fail count in responses

### Phase 4 Complete
- [ ] Freya navigates 10K+ line codebases efficiently
- [ ] Token usage reduced 50%+ for large file reads
- [ ] Go-to-definition works for user's codebases

### Phase 5 Complete
- [ ] Freya can `pip install` without affecting host
- [ ] Crashed processes don't affect MacBook
- [ ] Network-isolated mode available

## Risk Mitigation

| Risk | Mitigation |
|------|------------|
| Linter not installed | Graceful skip with install instructions |
| Git conflicts | Auto-stash before operations |
| Test timeouts | Hard 60s limit with output capture |
| Docker unavailable | Fallback to sandbox mode |
| LSP server crash | Restart with exponential backoff |

## Dependencies

### Phase 1 (Lint-on-Save)
```bash
pip install flake8 yamllint
npm install -g typescript eslint  # Optional
```

### Phase 2 (Git)
```bash
# Git already installed on macOS
```

### Phase 3 (Tests)
```bash
pip install pytest pytest-json-report
npm install -g jest  # If testing JS/TS
```

### Phase 4 (Code Intelligence)
```bash
brew install ripgrep
pip install tree-sitter
# LSP servers installed per-project
```

### Phase 5 (Docker)
```bash
brew install --cask docker
# Docker Desktop required
```

## File Structure

```
margot-backend/
├── app/
│   └── services/
│       └── coding_agent/
│           ├── __init__.py
│           ├── coding_agent.py      # Existing
│           ├── lint_middleware.py   # Phase 1 ← NEW
│           ├── git_service.py       # Phase 2 ← NEW
│           ├── test_runner.py       # Phase 3 ← NEW
│           ├── code_intelligence.py # Phase 4 ← NEW
│           └── docker_executor.py   # Phase 5 ← NEW
├── prompts/
│   └── freya_coding.txt             # Updated each phase
└── tests/
    ├── test_lint_middleware.py      # Phase 1
    ├── test_git_service.py          # Phase 2
    ├── test_test_runner.py          # Phase 3
    ├── test_code_intelligence.py    # Phase 4
    └── test_docker_executor.py      # Phase 5
```

## Next Steps

1. **Today**: Review and approve Phase 1 ticket
2. **This Week**: Implement Phase 1 (Lint-on-Save)
3. **Next Week**: Phases 2-3 (Git + Tests)
4. **Following Weeks**: Phases 4-5 as needed

---

**Document Version**: 1.0
**Created**: 2025-11-25
**Author**: Claude (for Patrick Kidwell / Mountain Meadow Systems)