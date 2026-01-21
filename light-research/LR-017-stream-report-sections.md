# LR-017: Stream Report Sections Progressively

## Overview

Currently the final research report is sent as a single large `content` event after synthesis completes. This creates a perceived delay where users see progress stop at 90% while Margot generates the full report. This ticket implements progressive streaming of report sections for better UX.

## Current Behavior

```
[Progress events: 0% → 90%] → [Long pause] → [Single content event with full report] → [Done]
```

User sees: Progress bar freezes at 90% for 5-10 seconds while synthesis runs, then suddenly the entire report appears.

## Proposed Behavior

```
[Progress events: 0% → 90%] → [Executive Summary streams] → [Key Findings stream] → 
[Section 1 streams] → [Section 2 streams] → [...] → [Sources stream] → [Done]
```

User sees: Report sections appear progressively as they're ready, creating a sense of continued progress.

## Implementation

### File: `margot-backend/app/routers/chat.py`

Replace the single content yield (lines 2959-2992) with progressive streaming:

```python
# Get orchestration result
orchestration_result = await research_task

# V2 includes synthesis - stream sections progressively
report = orchestration_result.report
if report:
    # Stream title and executive summary first
    title_content = f"# Research Report: {report.query}\n\n"
    yield f"data: {json.dumps({'type': 'content', 'content': title_content})}\n\n"
    await asyncio.sleep(0.05)  # Small delay for smooth rendering
    
    exec_summary = f"## Executive Summary\n{report.executive_summary}\n\n"
    yield f"data: {json.dumps({'type': 'content', 'content': exec_summary})}\n\n"
    await asyncio.sleep(0.05)
    
    # Stream key findings
    if report.key_findings:
        findings_header = "## Key Findings\n"
        yield f"data: {json.dumps({'type': 'content', 'content': findings_header})}\n\n"
        for finding in report.key_findings:
            finding_line = f"- {finding}\n"
            yield f"data: {json.dumps({'type': 'content', 'content': finding_line})}\n\n"
            await asyncio.sleep(0.02)  # Tiny delay between bullets
        yield f"data: {json.dumps({'type': 'content', 'content': '\\n'})}\n\n"
    
    # Stream each section
    for section in report.sections:
        section_md = f"## {section['title']}\n{section['content']}\n\n"
        yield f"data: {json.dumps({'type': 'content', 'content': section_md})}\n\n"
        await asyncio.sleep(0.05)
    
    # Stream methodology and limitations if present
    if report.methodology:
        methodology_md = f"## Methodology\n{report.methodology}\n\n"
        yield f"data: {json.dumps({'type': 'content', 'content': methodology_md})}\n\n"
        await asyncio.sleep(0.05)
    
    if report.limitations:
        limitations_md = f"## Limitations\n{report.limitations}\n\n"
        yield f"data: {json.dumps({'type': 'content', 'content': limitations_md})}\n\n"
        await asyncio.sleep(0.05)
    
    # Stream sources
    if report.citations:
        sources_header = "## Sources\n"
        yield f"data: {json.dumps({'type': 'content', 'content': sources_header})}\n\n"
        for citation in report.citations:
            citation_line = f"{citation.to_markdown()}\n"
            yield f"data: {json.dumps({'type': 'content', 'content': citation_line})}\n\n"
            await asyncio.sleep(0.01)  # Very brief delay between sources
        yield f"data: {json.dumps({'type': 'content', 'content': '\\n'})}\n\n"
    
    # Stream timing footer
    duration = orchestration_result.state.duration_seconds if orchestration_result.state else 0
    footer = f"---\n*Research completed in {duration:.1f} seconds*\n"
    yield f"data: {json.dumps({'type': 'content', 'content': footer})}\n\n"
    
    # Build full report for memory storage
    report_content = report.to_markdown()
    report_content += f"---\n*Research completed in {duration:.1f} seconds*"
    
else:
    # Handle case where report generation failed
    report_content = "# Research Failed\n\nUnable to generate research report. Please try again."
    yield f"data: {json.dumps({'type': 'content', 'content': report_content})}\n\n"

# Save assistant message to conversation (unchanged - uses full report_content)
if lr_memory_manager and lr_conv_id:
    # ... existing memory save logic ...
```

## Alternative: Chunk-Based Streaming

If the delays feel too artificial, use chunk-based streaming instead:

```python
# Stream report in ~500 char chunks
report_content = report.to_markdown()
chunk_size = 500
for i in range(0, len(report_content), chunk_size):
    chunk = report_content[i:i + chunk_size]
    yield f"data: {json.dumps({'type': 'content', 'content': chunk})}\n\n"
    await asyncio.sleep(0.03)
```

## Frontend Considerations

The frontend already handles incremental `content` events correctly - it appends to the message. No frontend changes should be needed.

Verify in `useChat.ts`:
```typescript
case 'content':
  // Should append, not replace
  setMessages(prev => {
    const last = prev[prev.length - 1];
    return [...prev.slice(0, -1), { ...last, content: last.content + data.content }];
  });
```

## Testing

1. **Visual Test**
   - Run a research query
   - Observe report appearing section by section
   - Verify no content is lost or duplicated

2. **Timing Test**
   - Compare perceived responsiveness before/after
   - User should see content starting within 1s of synthesis phase

3. **Memory Storage Test**
   - Verify complete report is stored in conversation
   - Check metadata includes full source/fact counts

## Rollback

Replace progressive streaming with single yield:
```python
report_content = report.to_markdown()
duration = orchestration_result.state.duration_seconds if orchestration_result.state else 0
report_content += f"---\n*Research completed in {duration:.1f} seconds*"
yield f"data: {json.dumps({'type': 'content', 'content': report_content})}\n\n"
```

## Acceptance Criteria

- [ ] Report sections stream progressively
- [ ] No content duplication or loss
- [ ] Full report stored in conversation memory
- [ ] Frontend renders correctly without changes
- [ ] Timing footer appears at end

## Estimated Time

2 hours

## Priority

Medium - UX improvement, not functional change

## Dependencies

None - can be implemented independently
