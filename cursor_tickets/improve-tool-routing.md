# Improve Tool Routing Logic with LLM-Based Meta-Router

## Priority: P2 - Architecture Improvement
**Time Estimate:** 2-3 hours  
**Complexity:** Medium - Replace pattern matching with LLM routing

---

## Problem Statement

Current tool routing uses **fragile pattern matching**:
```python
# Current approach - brittle!
if 'search for' in query or 'look up' in query or 'you can search' in query:
    return True
```

**Issues:**
- ❌ Breaks with paraphrasing ("find information about" won't match)
- ❌ Maintenance burden (every new pattern = code change)
- ❌ Can't learn or adapt
- ❌ Binary decision (all tools or no tools)

---

## Solution: LLM-Based Meta-Router

Use **Polaris Alpha itself** to decide which tools to provide. Fast, smart, flexible.

### Architecture

```
User Query
    ↓
1. Meta-Router (LLM)
   "Which tools does this query need?"
    ↓
2. Filtered Tool Set
   [search_web, read_file]
    ↓
3. Main Completion (LLM)
   With only relevant tools
    ↓
Response
```

**Benefits:**
- ✅ Understands paraphrasing naturally
- ✅ No hardcoded patterns
- ✅ Adapts via prompt engineering
- ✅ Can provide specific tool subsets
- ✅ One more LLM call (~200ms) is acceptable for quality

---

## Implementation

### Step 1: Create Meta-Router Service (30 min)

**File:** `app/services/meta_router.py`

```python
"""Meta-router service for intelligent tool selection."""
import logging
from typing import List, Dict, Any
from app.services.llm_service import LLMService

logger = logging.getLogger(__name__)

META_ROUTER_PROMPT = """You are a tool selection specialist. Given a user query and conversation context, determine which tools are needed.

Available tool categories:
- WEB_SEARCH: For current events, news, prices, anything after April 2024
- FILE_SYSTEM: For local files, code analysis, file operations, terminal commands
- NONE: For general knowledge, math, casual conversation

Rules:
1. WEB_SEARCH if:
   - Query mentions dates (2024, 2025, "latest", "recent")
   - Query asks about events, elections, sports results, news
   - Query asks for current prices, stocks, weather
   - User explicitly requests search ("search for", "look up", "find out")

2. FILE_SYSTEM if:
   - Query contains file paths (/Users/..., ~/..., C:\\...)
   - Query mentions "my files", "my code", "my project", "my desktop"
   - Query says "read", "list", "analyze", "look at" + files/code
   - Query asks to run commands or scripts

3. NONE if:
   - General knowledge (capitals, history, science)
   - Math calculations
   - Casual conversation
   - Explanations of concepts

You can select multiple categories if needed (e.g., WEB_SEARCH + FILE_SYSTEM).

Respond with ONLY a JSON object:
{
  "tools": ["WEB_SEARCH", "FILE_SYSTEM"],  // or ["NONE"]
  "confidence": 0.95,  // 0-1 how certain you are
  "reasoning": "User explicitly asked to search, and mentions recent events"
}
"""


class MetaRouter:
    """Intelligent tool selection using LLM reasoning."""
    
    def __init__(self):
        self.llm = LLMService()
    
    async def select_tools(
        self,
        query: str,
        conversation_history: List[Dict[str, str]] = None
    ) -> Dict[str, Any]:
        """
        Use LLM to intelligently select which tools are needed.
        
        Returns:
            {
                "tools": ["WEB_SEARCH", "FILE_SYSTEM"],
                "confidence": 0.95,
                "reasoning": "explanation"
            }
        """
        # Build context from recent conversation
        context = ""
        if conversation_history and len(conversation_history) > 0:
            recent = conversation_history[-3:]  # Last 3 messages
            context = "\n".join([
                f"{msg['role']}: {msg['content'][:200]}"
                for msg in recent
            ])
        
        # Construct prompt
        messages = [
            {"role": "system", "content": META_ROUTER_PROMPT},
            {"role": "user", "content": f"""
Conversation context:
{context if context else "No prior context"}

Current query: {query}

Which tools are needed?"""}
        ]
        
        try:
            # Get routing decision from LLM
            response = await self.llm.get_completion(
                messages=messages,
                model="openrouter/polaris-alpha",  # Fast, cheap routing model
                temperature=0.1,  # Low temp for consistent routing
                max_tokens=200,
            )
            
            # Parse JSON response
            import json
            content = response.get("content", "{}")
            
            # Strip markdown code blocks if present
            if "```json" in content:
                content = content.split("```json")[1].split("```")[0].strip()
            elif "```" in content:
                content = content.split("```")[1].split("```")[0].strip()
            
            decision = json.loads(content)
            
            logger.info(f"🧠 Meta-router decision: {decision['tools']} (confidence: {decision['confidence']:.2f})")
            logger.info(f"   └─ Reasoning: {decision['reasoning']}")
            
            return decision
            
        except Exception as e:
            logger.error(f"Meta-router failed: {e}, falling back to pattern matching")
            # Fallback to simple heuristics if meta-router fails
            return self._fallback_routing(query)
    
    def _fallback_routing(self, query: str) -> Dict[str, Any]:
        """Fallback to simple pattern matching if LLM routing fails."""
        query_lower = query.lower()
        tools = []
        
        # Check for web search indicators
        web_patterns = ['2024', '2025', 'latest', 'recent', 'search', 'look up', 'find out']
        if any(p in query_lower for p in web_patterns):
            tools.append("WEB_SEARCH")
        
        # Check for file system indicators
        file_patterns = ['/users/', '~/', 'c:\\', 'my file', 'my code', 'my project']
        if any(p in query_lower for p in file_patterns):
            tools.append("FILE_SYSTEM")
        
        if not tools:
            tools = ["NONE"]
        
        return {
            "tools": tools,
            "confidence": 0.5,
            "reasoning": "Fallback pattern matching (meta-router failed)"
        }
```

---

### Step 2: Update Chat Router (45 min)

**File:** `app/routers/chat.py`

Replace the `should_force_search()` and `calculate_search_confidence()` functions with:

```python
from app.services.meta_router import MetaRouter

# Initialize meta-router
meta_router = MetaRouter()

async def get_tools_for_query(
    query: str,
    conversation_history: List[Dict[str, str]]
) -> tuple[List[Dict], str]:
    """
    Use meta-router to intelligently select tools.
    
    Returns:
        (tools_list, tool_choice_param)
    """
    # Get routing decision from LLM
    decision = await meta_router.select_tools(query, conversation_history)
    
    tools = []
    tool_categories = decision["tools"]
    confidence = decision["confidence"]
    
    # Load requested tool categories
    if "WEB_SEARCH" in tool_categories:
        tools.append(SEARCH_TOOL)
    
    if "FILE_SYSTEM" in tool_categories:
        try:
            dc_client = await get_desktop_commander_client()
            dc_tools = dc_client.get_tools_for_llm()
            tools.extend(dc_tools)
            logger.info(f"Loaded {len(dc_tools)} Desktop Commander tools")
        except Exception as e:
            logger.warning(f"Could not load Desktop Commander tools: {e}")
    
    # Determine tool_choice based on confidence
    if "NONE" in tool_categories:
        tool_choice = None
    elif confidence > 0.8:
        tool_choice = "required"  # Force tool use
    elif confidence > 0.5:
        tool_choice = "auto"  # Let model decide
    else:
        tool_choice = "auto"
    
    logger.info(f"🎯 Tools selected: {len(tools)} | tool_choice: {tool_choice}")
    
    return tools, tool_choice
```

**Then replace tool selection logic in both streaming and non-streaming paths:**

```python
async def stream_with_tool_calling(
    messages: list[dict],
    model: Optional[str],
    temperature: float,
    max_tokens: int,
):
    """Stream response with intelligent tool routing."""
    try:
        user_query = messages[-1]["content"] if messages else ""
        conversation_history = messages[:-1]  # All except current query
        
        # Use meta-router to select tools
        tools_to_use, tool_choice_param = await get_tools_for_query(
            user_query,
            conversation_history
        )
        
        logger.info(f"🚀 Starting stream | Tools: {len(tools_to_use)} | tool_choice: {tool_choice_param}")
        
        # ... rest of streaming logic stays the same
```

---

### Step 3: Add Configuration (15 min)

**File:** `app/config.py`

```python
class Settings:
    # ... existing settings
    
    # Meta-router settings
    USE_META_ROUTER: bool = True  # Toggle for A/B testing
    META_ROUTER_MODEL: str = "openrouter/polaris-alpha"
    META_ROUTER_TEMPERATURE: float = 0.1
    META_ROUTER_TIMEOUT: int = 5  # seconds
    
    # Fallback to pattern matching if meta-router is disabled
    PATTERN_MATCHING_FALLBACK: bool = True

settings = Settings()
```

---

### Step 4: Add Caching (Optional, 30 min)

Cache routing decisions for identical queries:

```python
from functools import lru_cache
import hashlib

class MetaRouter:
    def __init__(self):
        self.llm = LLMService()
        self._cache = {}  # Simple in-memory cache
    
    async def select_tools(self, query: str, conversation_history=None):
        # Create cache key from query + recent context
        cache_key = hashlib.md5(
            f"{query}_{str(conversation_history[-1:] if conversation_history else '')}".encode()
        ).hexdigest()
        
        # Check cache first
        if cache_key in self._cache:
            logger.info(f"🎯 Meta-router cache hit for query: {query[:50]}")
            return self._cache[cache_key]
        
        # Get fresh decision
        decision = await self._get_routing_decision(query, conversation_history)
        
        # Cache for future
        self._cache[cache_key] = decision
        
        return decision
```

---

## Testing Procedure

### Test Cases

**Test 1: Explicit Search Request**
```
User: "You can search the web for more information"
Expected: tools=["WEB_SEARCH"], confidence > 0.9
```

**Test 2: File Path**
```
User: "Look at /Users/patrick/Desktop/file.txt"
Expected: tools=["FILE_SYSTEM"], confidence > 0.9
```

**Test 3: Combined Request**
```
User: "Search for Python best practices, then check my code"
Expected: tools=["WEB_SEARCH", "FILE_SYSTEM"], confidence > 0.8
```

**Test 4: General Knowledge**
```
User: "What is the capital of France?"
Expected: tools=["NONE"], confidence > 0.9
```

**Test 5: Paraphrased Search**
```
User: "Could you please find some information about that?"
Expected: tools=["WEB_SEARCH"], confidence > 0.7
```

**Test 6: Implicit File Reference**
```
User: "What's in my backend code?"
Expected: tools=["FILE_SYSTEM"], confidence > 0.8
```

---

## Performance Considerations

**Latency:**
- Meta-router call: ~200-500ms
- Worth it for better accuracy
- Can cache common patterns

**Cost:**
- ~100 tokens per routing decision
- Negligible cost with Polaris Alpha
- Much cheaper than wrong tool selection

**Fallback:**
- Keep pattern matching as fallback
- Gracefully degrade if meta-router fails
- Monitor success rate

---

## Migration Strategy

1. **Phase 1: Add meta-router alongside existing logic**
   - Both systems run in parallel
   - Log decisions from both
   - Compare accuracy

2. **Phase 2: A/B test**
   - 50% of requests use meta-router
   - 50% use pattern matching
   - Measure success rate

3. **Phase 3: Full migration**
   - Switch to meta-router by default
   - Keep pattern matching as fallback
   - Monitor for regressions

---

## Success Criteria

- [ ] Meta-router service created and tested
- [ ] Chat router updated to use meta-router
- [ ] All test cases pass
- [ ] Fallback pattern matching works
- [ ] Logging shows routing decisions
- [ ] No increase in latency > 500ms
- [ ] Tool selection accuracy > 95%

---

## Alternative Approaches (If LLM Routing Not Preferred)

### Option 2: Embedding-Based Similarity

Use embeddings to match queries to tool descriptions:

```python
from sentence_transformers import SentenceTransformer

class EmbeddingRouter:
    def __init__(self):
        self.model = SentenceTransformer('all-MiniLM-L6-v2')  # Fast, small
        self.tool_embeddings = self._embed_tool_descriptions()
    
    def _embed_tool_descriptions(self):
        tools = [
            ("WEB_SEARCH", "Search the web for current events, news, prices, recent information"),
            ("FILE_SYSTEM", "Read, write, analyze local files and code on the computer"),
        ]
        return {name: self.model.encode(desc) for name, desc in tools}
    
    def select_tools(self, query: str) -> List[str]:
        query_embedding = self.model.encode(query)
        
        # Calculate cosine similarity
        from sklearn.metrics.pairwise import cosine_similarity
        similarities = {
            name: cosine_similarity([query_embedding], [emb])[0][0]
            for name, emb in self.tool_embeddings.items()
        }
        
        # Select tools above threshold
        return [name for name, score in similarities.items() if score > 0.5]
```

**Pros:**
- Fast (no LLM call)
- Handles paraphrasing well
- Offline inference

**Cons:**
- Requires model download
- Less flexible than LLM
- Needs threshold tuning

---

### Option 3: Just Give All Tools Every Time

Simplest approach - let the model decide:

```python
async def get_tools_for_query(query: str):
    # Always return all tools
    all_tools = await get_all_available_tools()
    return all_tools, "auto"  # Let model decide
```

**Pros:**
- ✅ Zero routing logic
- ✅ Maximum flexibility
- ✅ No latency overhead

**Cons:**
- ❌ Model sees too many tools (slower inference)
- ❌ May confuse model with irrelevant tools
- ❌ Higher token usage

---

## Recommendation

**Use Option 1 (LLM Meta-Router):**
- Most flexible and accurate
- Easy to update via prompt engineering
- Worth the ~200ms latency
- Can cache common patterns
- Fallback to pattern matching if needed

Start with this implementation, then optimize if latency becomes an issue.
