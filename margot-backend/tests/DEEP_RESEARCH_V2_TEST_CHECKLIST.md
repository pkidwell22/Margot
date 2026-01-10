# Deep Research V2 - Manual Test Checklist

## Overview
This checklist covers manual testing scenarios for the Deep Research V2 system.
Use this during QA testing and before releases.

## Prerequisites
- [ ] Backend server running on port 8000
- [ ] Frontend running on port 5173
- [ ] All API keys configured (OpenRouter, web search, etc.)
- [ ] Test user account available

---

## 1. Query Input & Clarification Flow

### 1.1 Clear Query (No Clarification Needed)
- [ ] Enter a clear, specific query like "What caused the 2008 financial crisis?"
- [ ] Verify research starts immediately without clarification questions
- [ ] Verify 4 research angles are displayed
- [ ] Verify reasoning for angle selection is shown

### 1.2 Ambiguous Query (Clarification Needed)
- [ ] Enter a vague query like "tell me about AI"
- [ ] Verify clarification questions are displayed
- [ ] Answer the clarification questions
- [ ] Verify research continues with refined focus
- [ ] Verify angles reflect the clarified intent

### 1.3 Skip Clarification Option
- [ ] If available, test "Skip Clarification" button/option
- [ ] Verify research proceeds directly to angle generation

---

## 2. Research Phases

### 2.1 Angle Generation Phase
- [ ] Verify 4 distinct research angles are generated
- [ ] Verify each angle has:
  - [ ] Clear title
  - [ ] 2-3 sentence description
  - [ ] 3-5 key questions
  - [ ] Assigned model name

### 2.2 Round 1 - Independent Research
- [ ] Verify all 4 agents start researching in parallel
- [ ] Verify progress indicators show for each agent:
  - [ ] Searches completed count
  - [ ] Sources found count
  - [ ] Findings/facts extracted count
- [ ] Verify agents complete within reasonable time (60-120s each)
- [ ] Verify at least one criticism/counterargument search per agent

### 2.3 Summary Extraction Phase
- [ ] Verify transition message appears
- [ ] Verify phase indicator updates

### 2.4 Round 2 - Cross-Pollination
- [ ] Verify agents receive summaries from other agents
- [ ] Verify additional searches are performed (1-3 per agent)
- [ ] Verify cross-references are generated
- [ ] Verify connection types are identified (supports/contradicts/extends/questions)

### 2.5 Synthesis Phase
- [ ] Verify synthesis generation starts
- [ ] Verify synthesis completes within reasonable time

### 2.6 Complete Phase
- [ ] Verify final report is displayed
- [ ] Verify all metrics are shown (total sources, findings, time)

---

## 3. Agent Reports

### 3.1 Individual Agent Reports
For each of the 4 agents, verify:
- [ ] Executive summary is present
- [ ] Findings include claims with confidence levels
- [ ] Sources are listed with credibility tiers
- [ ] Information gaps are identified
- [ ] Novel insights are highlighted

### 3.2 Cross-References
- [ ] Verify connections to other agents' findings
- [ ] Verify connection types are displayed
- [ ] Verify supporting evidence is shown where applicable

---

## 4. Final Synthesis

### 4.1 Synthesis Content
- [ ] Verify comprehensive synthesis is generated
- [ ] Verify all 4 perspectives are integrated
- [ ] Verify consensus points are highlighted
- [ ] Verify disagreements/tensions are identified
- [ ] Verify cross-cutting insights are present
- [ ] Verify remaining questions are listed

### 4.2 Synthesis Display
- [ ] Verify markdown renders correctly
- [ ] Verify headers and formatting are proper
- [ ] Verify meta badges show counts (consensus, disagreements, insights)

---

## 5. SSE Streaming & Progress

### 5.1 Real-time Updates
- [ ] Verify SSE connection establishes
- [ ] Verify progress updates in real-time
- [ ] Verify agent status cards update dynamically
- [ ] Verify metrics update as research progresses

### 5.2 Connection Handling
- [ ] Test page refresh during research (should reconnect or show status)
- [ ] Test network interruption handling
- [ ] Verify error messages display appropriately

---

## 6. Error Handling

### 6.1 API Errors
- [ ] Test with invalid research ID - verify error message
- [ ] Test with missing required fields - verify validation error
- [ ] Test continue without prior start - verify error

### 6.2 Research Failures
- [ ] If an agent times out, verify graceful handling
- [ ] Verify partial results are preserved if some agents fail
- [ ] Verify user-friendly error messages

### 6.3 Network Errors
- [ ] Test behavior when API is unreachable
- [ ] Verify timeout handling in frontend

---

## 7. Tool Access (Read-Only)

### 7.1 Allowed Operations
- [ ] Verify agents can perform web searches
- [ ] Verify agents can fetch web pages
- [ ] Verify agents can read Google Cloud data (if connected)

### 7.2 Blocked Operations
- [ ] Verify agents CANNOT write files
- [ ] Verify agents CANNOT send emails
- [ ] Verify agents CANNOT create calendar events
- [ ] Verify agents CANNOT execute commands
- [ ] Verify blocked tool attempts are logged

---

## 8. UI/UX

### 8.1 Dashboard Layout
- [ ] Verify responsive design on different screen sizes
- [ ] Verify phase progress bar displays correctly
- [ ] Verify agent grid layout is clear

### 8.2 Interactions
- [ ] Test expand/collapse on agent report cards
- [ ] Test cancel research button
- [ ] Test new research button
- [ ] Verify close button works correctly

### 8.3 Loading States
- [ ] Verify loading indicators display during API calls
- [ ] Verify skeleton states or placeholders while loading

---

## 9. Performance

### 9.1 Timing
- [ ] Complete research should finish within 3-5 minutes
- [ ] Round 1 should complete within 2 minutes
- [ ] Round 2 should complete within 1 minute
- [ ] Synthesis should complete within 30 seconds

### 9.2 Resource Usage
- [ ] Monitor memory usage during research
- [ ] Verify no memory leaks on repeated research

---

## 10. Edge Cases

### 10.1 Concurrent Research
- [ ] Test starting multiple research sessions
- [ ] Verify sessions don't interfere with each other

### 10.2 Long Queries
- [ ] Test with very long query text (1000+ characters)
- [ ] Verify handling of special characters in query

### 10.3 Rapid Actions
- [ ] Test rapidly starting/canceling research
- [ ] Test rapidly clicking buttons

---

## Test Results

| Test Area | Passed | Failed | Notes |
|-----------|--------|--------|-------|
| Query Input | | | |
| Research Phases | | | |
| Agent Reports | | | |
| Final Synthesis | | | |
| SSE Streaming | | | |
| Error Handling | | | |
| Tool Access | | | |
| UI/UX | | | |
| Performance | | | |
| Edge Cases | | | |

**Tested By:** ________________
**Date:** ________________
**Version:** ________________
