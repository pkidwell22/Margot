# 00-backend-009: Bulletproof Tool Calling Logic

**Status**: 🟡 READY TO START  
**Phase**: 00 - Foundation  
**Priority**: P0 - CRITICAL  
**Estimated Effort**: 30 minutes  
**Assigned to**: Claude Code

---

## 🎯 MISSION

Upgrade tool calling from "good" to "bulletproof" with:
1. Smarter pattern detection
2. Context-aware decisions
3. Confidence scoring
4. Fallback strategies

**Current:** 100% accuracy with basic patterns  
**Goal:** 100% accuracy with edge cases handled

---

## 📋 IMPROVEMENTS

### Improvement 1: Enhanced Pattern Detection (15 min)

**Add these pattern categories:**

```python
def should_force_search(query: str, context: list = None) -> tuple[bool, str]:
    """
    Enhanced pattern detection with confidence scoring.
    Returns: (should_force: bool, reason: str)
    """
    query_lower = query.lower()
    
    # Category 1: Temporal indicators (HIGH confidence)
    temporal_patterns = {
        'explicit_dates': ['2024', '2025', '2026'],
        'recent': ['latest', 'recent', 'current', 'now', 'today', 'yesterday', 'this week', 'this month', 'this year'],
        'future': ['upcoming', 'next', 'will be', 'going to'],
    }
    
    # Category 2: Event indicators (HIGH confidence)
    event_patterns = {
        'results': ['who won', 'winner', 'result', 'score', 'outcome'],
        'elections': ['election', 'vote', 'ballot', 'elected', 'won the'],
        'sports': ['game', 'match', 'championship', 'playoffs', 'season'],
        'news': ['news', 'announcement', 'breaking', 'update', 'report'],
    }
    
    # Category 3: Market/Real-time data (HIGH confidence)
    market_patterns = {
        'prices': ['price', 'cost', 'worth', 'value', 'trading at'],
        'stocks': ['stock', 'share', 'market', 'ticker', 'nasdaq', 'dow'],
        'crypto': ['bitcoin', 'crypto', 'ethereum', 'btc', 'eth'],
        'rates': ['interest rate', 'exchange rate', 'mortgage rate'],
    }
    
    # Category 4: Comparative queries (MEDIUM confidence)
    comparative_patterns = ['vs', 'versus', 'compared to', 'difference between', 'better than']
    
    # Category 5: Verification queries (MEDIUM confidence)
    verification_patterns = ['did', 'has', 'have', 'is it true', 'verify', 'confirm', 'check']
    
    # Check each category
    for category, patterns in temporal_patterns.items():
        for pattern in patterns:
            if pattern in query_lower:
                return True, f"Temporal indicator: '{pattern}' ({category})"
    
    for category, patterns in event_patterns.items():
        for pattern in patterns:
            if pattern in query_lower:
                return True, f"Event indicator: '{pattern}' ({category})"
    
    for category, patterns in market_patterns.items():
        for pattern in patterns:
            if pattern in query_lower:
                return True, f"Market indicator: '{pattern}' ({category})"
    
    # Comparative queries + any temporal word = force search
    if any(p in query_lower for p in comparative_patterns):
        if any(p in query_lower for p in temporal_patterns['recent']):
            return True, "Comparative + temporal indicator"
    
    # Verification queries about recent events = force search
    if any(p in query_lower for p in verification_patterns):
        if any(p in query_lower for p in event_patterns['elections'] + event_patterns['sports']):
            return True, "Verification query about events"
    
    return False, "No search patterns detected"
```

---

### Improvement 2: Context-Aware Detection (10 min)

**Look at conversation history:**

```python
def analyze_context(messages: list[dict]) -> dict:
    """
    Analyze recent conversation for context clues.
    Returns indicators that might influence search decision.
    """
    if not messages or len(messages) < 2:
        return {'needs_search': False, 'reason': 'No context'}
    
    # Check if previous message was a search result
    prev_message = messages[-2] if len(messages) >= 2 else None
    
    context = {
        'previous_was_search': False,
        'discussing_current_events': False,
        'follow_up_question': False,
    }
    
    if prev_message and prev_message.get('role') == 'assistant':
        content = prev_message.get('content', '')
        
        # Was previous response from search?
        if 'Search results for' in content or "I'll look that up" in content:
            context['previous_was_search'] = True
        
        # Is conversation about current events?
        if any(word in content.lower() for word in ['2024', '2025', 'recent', 'latest', 'election', 'news']):
            context['discussing_current_events'] = True
    
    # Check if current query is a follow-up
    current_query = messages[-1].get('content', '').lower()
    follow_up_indicators = ['what about', 'how about', 'and', 'also', 'too', 'what were', 'who else']
    
    if any(indicator in current_query for indicator in follow_up_indicators):
        context['follow_up_question'] = True
    
    return context
```

**Update main function:**

```python
# In stream_with_tool_calling(), before tool choice:

# Get context analysis
context = analyze_context(messages[:-1])  # All messages except current

# Determine if we should force tool use
user_query = messages[-1]["content"] if messages else ""
force_search, reason = should_force_search(user_query, context)

# Context overrides for follow-up questions
if context['follow_up_question'] and context['discussing_current_events']:
    force_search = True
    reason = "Follow-up question about current events"

choice = "required" if force_search else "auto"

logger.info(f"🎯 Search decision: {choice} | Reason: {reason}")
if context['previous_was_search']:
    logger.info(f"   └─ Context: Previous message was search result")
```

---

### Improvement 3: Confidence Scoring (5 min)

**Add scoring system:**

```python
def calculate_search_confidence(query: str, context: dict) -> float:
    """
    Calculate 0-1 confidence that search is needed.
    >0.7 = force search
    0.3-0.7 = let model decide (auto)
    <0.3 = skip search
    """
    score = 0.0
    
    # Strong temporal indicators (+0.5)
    if any(year in query.lower() for year in ['2024', '2025', '2026']):
        score += 0.5
    elif any(word in query.lower() for word in ['latest', 'recent', 'current', 'today']):
        score += 0.4
    
    # Event indicators (+0.3)
    if any(word in query.lower() for word in ['election', 'vote', 'winner', 'who won']):
        score += 0.3
    
    # Market indicators (+0.3)
    if any(word in query.lower() for word in ['price', 'stock', 'cost', 'trading']):
        score += 0.3
    
    # Context bonuses
    if context.get('previous_was_search'):
        score += 0.2  # Likely follow-up
    
    if context.get('discussing_current_events'):
        score += 0.15
    
    return min(score, 1.0)  # Cap at 1.0

# Usage:
confidence = calculate_search_confidence(user_query, context)
if confidence > 0.7:
    choice = "required"
elif confidence > 0.3:
    choice = "auto"
else:
    choice = None  # Don't pass tools at all
```

---

## 🧪 TESTING

**Test these edge cases:**

```bash
# Edge Case 1: Follow-up without temporal words
# First: "Who won the 2025 election?"
# Then: "What were the margins?"
# Expected: Both search (second is follow-up about current event)

# Edge Case 2: Verification query
# "Did Musk buy Twitter?" (old news, shouldn't search)
# "Did Musk buy CNN?" (recent speculation, should search)
# Expected: Context-aware decision

# Edge Case 3: Comparative with no temporal
# "Python vs JavaScript performance"
# Expected: Don't search (general knowledge)
# "Python vs JavaScript in 2025"
# Expected: Search (temporal indicator)

# Edge Case 4: Price query
# "How much does a Tesla cost?"
# Expected: Search (prices change)
# "How much did a Model T cost?"
# Expected: Don't search (historical)

# Edge Case 5: Low confidence
# "What is machine learning?"
# Expected: Don't pass tools at all (saves tokens)
```

---

## ✅ SUCCESS CRITERIA

- [ ] Enhanced pattern detection with categories
- [ ] Context-aware decisions (follow-up questions)
- [ ] Confidence scoring (0-1 scale)
- [ ] Edge cases handled correctly
- [ ] Logging shows reasoning for each decision
- [ ] All 5 test cases pass

---

## 📊 EXPECTED IMPROVEMENTS

| Scenario | Before | After |
|----------|--------|-------|
| "What were the margins?" (follow-up) | ❌ Doesn't search | ✅ Searches |
| "How much does RAM cost?" | ✅ Searches | ✅ Searches (higher confidence) |
| "What is Python?" | ⚠️ Might search unnecessarily | ✅ Skips search (low confidence) |
| "Did X vote for Y?" | ⚠️ 50/50 | ✅ Searches (verification + event) |

---

## 🚀 IMPLEMENTATION TIME

| Task | Time |
|------|------|
| Enhanced patterns | 10 min |
| Context awareness | 10 min |
| Confidence scoring | 5 min |
| Testing | 5 min |
| **Total** | **30 min** |

---

## 📝 FILES TO MODIFY

**File:** `/Users/patrickkidwell/Desktop/Margot/margot-backend/app/routers/chat.py`

**Changes:**
1. Replace `should_force_search()` with enhanced version
2. Add `analyze_context()` function
3. Add `calculate_search_confidence()` function
4. Update logging to show reasoning

---

**This makes tool calling production-grade with sophisticated pattern matching!** 🚀
