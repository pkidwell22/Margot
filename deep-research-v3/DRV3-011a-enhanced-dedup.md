# DRV3-011a: Enhanced Duplicate Report Detection

## Priority: P2 (Defensive Fix)

## Problem Statement

When the `submit_report` function is NOT called (fallback path), Grok 4.1 Fast generates multiple iterations of the research report in a single LLM completion. The current deduplication logic (DRV3-010) fails to catch these duplicates reliably.

**Evidence from logs:**
- Report 1: Word count: 1028
- Report 2 (duplicate): Word count: 912  
- Report 3 (duplicate): Word count: 912

## Current Implementation Analysis

The existing `_deduplicate_report` method has three strategies:

### Strategy 1: Duplicate H1 Titles (Partial Success)
```python
if match.group(0) == first_title:
```
**Issue**: Requires EXACT match. Grok may generate slightly different titles.

### Strategy 2: Multiple Executive Summaries (Works)
```python
exec_matches = list(re.finditer(exec_pattern, raw_report, re.MULTILINE))
if len(exec_matches) > 1:
```
**Issue**: Works IF the header format matches. May fail with variations like "**Executive Summary**".

### Strategy 3: Content After Word Count (Bug)
```python
word_count_match = re.search(
    r'Word count:\s*\d+\s*\n+(#{1,2}\s+.+)',
    raw_report,
    re.MULTILINE
)
if word_count_match:
    return raw_report[:word_count_match.start(1)].strip()  # BUG: Truncates AFTER finding match
```
**Issue**: This finds the FIRST occurrence which is correct, but the issue is that it only matches if there's content AFTER the word count line AND a header follows immediately. The actual Grok output may have different whitespace patterns.

## Solution: Multi-Layer Detection

### Layer 1: Find Multiple "Word count:" Markers (Primary)

The simplest and most reliable check - if there are 2+ "Word count:" lines, keep only content up to and including the first one.

```python
def _deduplicate_report(self, raw_report: str) -> str:
    """Remove duplicate report copies from LLM output (DRV3-011a)."""
    if not raw_report:
        return raw_report
    
    # LAYER 1: Multiple "Word count:" markers (most reliable)
    # Case-insensitive to handle "word count", "Word Count", etc.
    word_count_pattern = r'[\(\[]?\s*[Ww]ord\s*[Cc]ount[:\s]*\d+\s*[\)\]]?'
    word_count_matches = list(re.finditer(word_count_pattern, raw_report))
    
    if len(word_count_matches) > 1:
        # Multiple word count markers = multiple reports
        # Keep everything up to and including the first word count
        first_wc_end = word_count_matches[0].end()
        logger.warning(
            f"[AGENT-{self.agent_id}] Detected {len(word_count_matches)} 'Word count:' markers, "
            f"truncating after first at position {first_wc_end}"
        )
        return raw_report[:first_wc_end].strip()
    
    # LAYER 2: Multiple Executive Summary headers (case-insensitive)
    exec_pattern = r'^(?:#{1,3}\s+|\*\*)?\s*Executive\s+Summary\s*(?:\*\*)?\s*$'
    exec_matches = list(re.finditer(exec_pattern, raw_report, re.MULTILINE | re.IGNORECASE))
    
    if len(exec_matches) > 1:
        logger.warning(
            f"[AGENT-{self.agent_id}] Detected {len(exec_matches)} Executive Summary headers, "
            f"keeping only first report"
        )
        return raw_report[:exec_matches[1].start()].strip()
    
    # LAYER 3: Repeated report title patterns (fuzzy match)
    # Find all H1 headers (# Title)
    h1_pattern = r'^#\s+([^\n]+)$'
    h1_matches = list(re.finditer(h1_pattern, raw_report, re.MULTILINE))
    
    if len(h1_matches) > 1:
        first_title = h1_matches[0].group(1).strip()
        for match in h1_matches[1:]:
            other_title = match.group(1).strip()
            # Fuzzy match: same first 20 chars or >70% similarity
            if (first_title[:20].lower() == other_title[:20].lower() or
                _similarity_ratio(first_title, other_title) > 0.7):
                logger.warning(
                    f"[AGENT-{self.agent_id}] Detected similar H1 title '{other_title[:30]}...' "
                    f"at position {match.start()}, truncating"
                )
                return raw_report[:match.start()].strip()
    
    # LAYER 4: Content after word count + header (legacy check)
    if word_count_matches:
        # Check if there's a header pattern after the word count
        wc_end = word_count_matches[0].end()
        remaining = raw_report[wc_end:]
        header_after = re.search(r'^\s*(#{1,3}\s+|\*\*)[A-Z]', remaining, re.MULTILINE)
        if header_after:
            logger.warning(
                f"[AGENT-{self.agent_id}] Detected header after word count, truncating"
            )
            return raw_report[:wc_end].strip()
    
    return raw_report

def _similarity_ratio(s1: str, s2: str) -> float:
    """Calculate similarity ratio between two strings."""
    from difflib import SequenceMatcher
    return SequenceMatcher(None, s1.lower(), s2.lower()).ratio()
```

### In-Stream Detection Enhancement

Update the in-stream detection in `_generate_report` to use the same multi-marker approach:

```python
# In _generate_report streaming loop, replace existing check:

# DRV3-011a: Check for multiple word count markers
word_count_matches = list(re.finditer(
    r'[\(\[]?\s*[Ww]ord\s*[Cc]ount[:\s]*\d+\s*[\)\]]?',
    raw_report
))
if len(word_count_matches) > 1:
    # Multiple word counts = stop streaming and truncate
    first_wc_end = word_count_matches[0].end()
    raw_report = raw_report[:first_wc_end].strip()
    logger.info(
        f"[AGENT-{self.agent_id}] Detected duplicate in stream "
        f"({len(word_count_matches)} word counts), truncating at {first_wc_end}"
    )
    break
```

## Implementation

### Files to Modify

1. `margot-backend/app/services/deep_research_v2/researcher_agent.py`
   - Replace `_deduplicate_report` method with enhanced version
   - Update in-stream detection in `_generate_report`
   - Add `_similarity_ratio` helper function

### Code Changes

```python
# At top of file, add import
from difflib import SequenceMatcher

# Helper function (add near other helper functions)
def _similarity_ratio(s1: str, s2: str) -> float:
    """Calculate similarity ratio between two strings."""
    return SequenceMatcher(None, s1.lower(), s2.lower()).ratio()

# Replace _deduplicate_report method (around line 1979)
def _deduplicate_report(self, raw_report: str) -> str:
    """
    DRV3-011a: Remove duplicate report copies from LLM output.
    
    Multi-layer detection strategy:
    1. Multiple "Word count:" markers (most reliable)
    2. Multiple Executive Summary headers
    3. Repeated H1 title patterns (fuzzy match)
    4. Content after word count + header pattern
    """
    if not raw_report:
        return raw_report
    
    # LAYER 1: Multiple "Word count:" markers
    word_count_pattern = r'[\(\[]?\s*[Ww]ord\s*[Cc]ount[:\s]*\d+\s*[\)\]]?'
    word_count_matches = list(re.finditer(word_count_pattern, raw_report))
    
    if len(word_count_matches) > 1:
        first_wc_end = word_count_matches[0].end()
        logger.warning(
            f"[AGENT-{self.agent_id}] Detected {len(word_count_matches)} 'Word count:' markers, "
            f"truncating after first at position {first_wc_end}"
        )
        return raw_report[:first_wc_end].strip()
    
    # LAYER 2: Multiple Executive Summary headers (flexible format)
    exec_pattern = r'^(?:#{1,3}\s+|\*\*)?\s*Executive\s+Summary\s*(?:\*\*)?\s*$'
    exec_matches = list(re.finditer(exec_pattern, raw_report, re.MULTILINE | re.IGNORECASE))
    
    if len(exec_matches) > 1:
        logger.warning(
            f"[AGENT-{self.agent_id}] Detected {len(exec_matches)} Executive Summary headers"
        )
        return raw_report[:exec_matches[1].start()].strip()
    
    # LAYER 3: Repeated H1 title patterns (fuzzy match)
    h1_pattern = r'^#\s+([^\n]+)$'
    h1_matches = list(re.finditer(h1_pattern, raw_report, re.MULTILINE))
    
    if len(h1_matches) > 1:
        first_title = h1_matches[0].group(1).strip()
        for match in h1_matches[1:]:
            other_title = match.group(1).strip()
            if (first_title[:20].lower() == other_title[:20].lower() or
                _similarity_ratio(first_title, other_title) > 0.7):
                logger.warning(
                    f"[AGENT-{self.agent_id}] Detected similar H1 title, truncating"
                )
                return raw_report[:match.start()].strip()
    
    # LAYER 4: Content after word count + header
    if word_count_matches:
        wc_end = word_count_matches[0].end()
        remaining = raw_report[wc_end:]
        header_after = re.search(r'^\s*(#{1,3}\s+|\*\*)[A-Z]', remaining, re.MULTILINE)
        if header_after:
            logger.warning(
                f"[AGENT-{self.agent_id}] Detected header after word count, truncating"
            )
            return raw_report[:wc_end].strip()
    
    return raw_report
```

## Testing

### Test Case 1: Multiple Word Count Markers
```
Input:
# Report Title
## Executive Summary
...content...
Word count: 1028

# Report Title
## Executive Summary
...duplicate content...
Word count: 912

Expected: Truncate after "Word count: 1028"
```

### Test Case 2: Case Variations
```
Input:
...content...
word count: 500
...more content...
Word Count: 450

Expected: Keep only up to "word count: 500"
```

### Test Case 3: Similar Titles
```
Input:
# AI Market Analysis Report
...content...
Word count: 800

# AI Market Analysis Report: Extended
...duplicate...

Expected: Truncate at second title (similarity > 70%)
```

## Acceptance Criteria

- [ ] Multiple "Word count:" markers detected and truncated
- [ ] Case-insensitive word count matching works
- [ ] Fuzzy title matching catches near-duplicates
- [ ] In-stream detection stops streaming early
- [ ] Logs show which layer caught the duplicate

## Effort Estimate

- **Implementation**: 30 minutes
- **Testing**: 30 minutes
- **Total**: 1 hour

## Relationship to DRV3-011

This ticket (DRV3-011a) is a **defensive measure**. Even after implementing DRV3-011 (proper `submit_report` usage), we should keep this enhanced deduplication as a safety net for:
- Models that don't follow function calling instructions
- Edge cases in the fallback path
- Future model changes

## Rollback Plan

If regex causes issues:
1. Revert to original DRV3-010 implementation
2. The duplicates will appear in output but won't break functionality
3. Focus on getting DRV3-011 (submit_report prompt) working instead
