# Manual Test Checklist - Freya Coding Subagent

Complete this checklist before marking Ticket 006 as done.

**Date**: ___________
**Tester**: ___________
**Environment**: Development / Staging / Production

---

## Pre-Test Setup

- [ ] Backend server running (`uvicorn app.main:app --reload`)
- [ ] Frontend server running (`npm run dev`)
- [ ] Database migrations applied (`alembic upgrade head`)
- [ ] RAG corpus ingested (`python scripts/ingest_practices.py`)
- [ ] Desktop Commander MCP running
- [ ] Test user account created
- [ ] Browser DevTools open (Console + Network tabs)

---

## Scenario 1: Direct Coding Mode - Simple Component

### Steps:
1. [ ] Open Margot UI in browser
2. [ ] Switch to Coding Mode (💻 icon)
3. [ ] Enter: "Create a React button component with hover effects"
4. [ ] Press Send

### Validation:
- [ ] Reasoning blocks appear (expandable/collapsible)
- [ ] Code blocks have syntax highlighting
- [ ] Copy button works on code blocks
- [ ] Status shows "Coding Specialist (Freya)"
- [ ] Response completes in <15 seconds
- [ ] Conversation appears in history with coding icon

**Notes**: ___________________________________

**Time**: _____s
**Pass/Fail**: ⬜

---

## Scenario 2: Coordinator Delegation

### Steps:
1. [ ] Switch to Main Chat (💬 icon)
2. [ ] Enter: "Create a FastAPI endpoint to get user profile by ID"
3. [ ] Press Send

### Validation:
- [ ] Status shows "Routing to coding specialist..."
- [ ] Delegation happens automatically (no manual mode switch)
- [ ] Grok synthesizes results in user-friendly format
- [ ] Files listed: created, modified, tests
- [ ] Response completes in <20 seconds
- [ ] Response includes what was built

**Notes**: ___________________________________

**Time**: _____s
**Pass/Fail**: ⬜

---

## Scenario 3: Multi-File Modification

### Steps:
1. [ ] In Coding Mode
2. [ ] Enter: "Add email verification to user registration"
3. [ ] Press Send

### Validation:
- [ ] Multiple files mentioned (auth.py, email_service.py, etc.)
- [ ] Reasoning shows planning across files
- [ ] Changes are cohesive
- [ ] Tests included
- [ ] No breaking changes mentioned
- [ ] Response completes in <30 seconds

**Notes**: ___________________________________

**Time**: _____s
**Pass/Fail**: ⬜

---

## Scenario 4: Bug Fix

### Steps:
1. [ ] Create a file with a bug (e.g., duplicate email allowed)
2. [ ] In Coding Mode
3. [ ] Enter: "Fix the bug in user_service.py where duplicate emails are allowed"
4. [ ] Press Send

### Validation:
- [ ] Bug identified in reasoning
- [ ] Fix explained clearly
- [ ] Minimal code change (surgical)
- [ ] Regression test added
- [ ] Original functionality preserved
- [ ] Response completes in <10 seconds

**Notes**: ___________________________________

**Time**: _____s
**Pass/Fail**: ⬜

---

## Scenario 5: Test Generation

### Steps:
1. [ ] In Coding Mode
2. [ ] Enter: "Write comprehensive tests for app/services/auth_service.py"
3. [ ] Press Send

### Validation:
- [ ] All functions tested
- [ ] Edge cases covered
- [ ] Mocks used appropriately
- [ ] Test file structure correct
- [ ] Assertions present
- [ ] Response completes in <15 seconds

**Notes**: ___________________________________

**Time**: _____s
**Pass/Fail**: ⬜

---

## UI/UX Tests

### Reasoning Blocks:
- [ ] Click to expand/collapse works
- [ ] Icon indicates reasoning (🧠)
- [ ] Text is readable (not cut off)
- [ ] Scrolling works inside expanded blocks

### Code Blocks:
- [ ] Syntax highlighting present
- [ ] Language detected correctly
- [ ] Copy button appears on hover
- [ ] Copying works (paste to verify)
- [ ] Line numbers (if shown) are correct

### Status Updates:
- [ ] "Delegating to Freya..." shows for coordinator
- [ ] "Coding Specialist (Freya)" shows in direct mode
- [ ] "Processing..." shows during work
- [ ] "Completed" shows on finish
- [ ] Error messages (if any) are clear

### Chat History:
- [ ] Coding chats have different icon
- [ ] Timestamps correct
- [ ] Messages load on click
- [ ] Reasoning blocks preserved when reloading
- [ ] Search works

### Mode Toggle:
- [ ] Switching modes is instant
- [ ] Current mode clearly indicated
- [ ] Mode persists on refresh (if applicable)
- [ ] Tooltips show on hover

**Notes**: ___________________________________

**Pass/Fail**: ⬜

---

## Performance Tests

### Simple Task (200 LOC):
- Task: "Create a TypeScript interface for User"
- **Time**: _____s (target: <15s)
- **Pass/Fail**: ⬜

### API Endpoint (100 LOC):
- Task: "Create FastAPI health check endpoint"
- **Time**: _____s (target: <10s)
- **Pass/Fail**: ⬜

### Multi-File (500 LOC):
- Task: "Add authentication middleware"
- **Time**: _____s (target: <30s)
- **Pass/Fail**: ⬜

### Bug Fix (20 LOC):
- Task: "Fix validation error"
- **Time**: _____s (target: <8s)
- **Pass/Fail**: ⬜

**Notes**: ___________________________________

---

## Error Handling

### Network Error:
1. [ ] Disconnect network mid-request
2. [ ] Error message shows: ⬜
3. [ ] Retry button available: ⬜
4. [ ] No data corruption: ⬜

### Invalid Request:
1. [ ] Enter empty message
2. [ ] Validation prevents send: ⬜
3. [ ] Error message clear: ⬜

### Backend Error:
1. [ ] Stop backend server mid-request
2. [ ] Error message shows: ⬜
3. [ ] User can recover: ⬜

**Notes**: ___________________________________

**Pass/Fail**: ⬜

---

## Cross-Browser Testing

### Chrome:
- [ ] All features work
- [ ] UI renders correctly
- [ ] No console errors

### Firefox:
- [ ] All features work
- [ ] UI renders correctly
- [ ] No console errors

### Safari (if applicable):
- [ ] All features work
- [ ] UI renders correctly
- [ ] No console errors

**Notes**: ___________________________________

**Pass/Fail**: ⬜

---

## Accessibility

### Keyboard Navigation:
- [ ] Tab through elements works
- [ ] Enter sends message
- [ ] Escape closes modals
- [ ] Focus indicators visible

### Screen Reader:
- [ ] Messages announced
- [ ] Status updates announced
- [ ] Button labels clear

**Notes**: ___________________________________

**Pass/Fail**: ⬜

---

## Summary

**Total Tests**: _____
**Passed**: _____
**Failed**: _____
**Pass Rate**: _____%

**Critical Issues**:
1. ___________________________________
2. ___________________________________
3. ___________________________________

**Minor Issues**:
1. ___________________________________
2. ___________________________________

**Recommendations**:
___________________________________
___________________________________
___________________________________

**Overall Assessment**: PASS / FAIL / CONDITIONAL PASS

**Sign-Off**:
- Tester: _________________ Date: _______
- Reviewer: _________________ Date: _______
- Approved for Production: YES / NO / WITH FIXES
