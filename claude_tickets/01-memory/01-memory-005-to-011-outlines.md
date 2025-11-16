# Memory Implementation Tickets 005-011: Outlines

This document contains detailed outlines for the remaining memory implementation tickets. Each outline provides enough detail for Cursor to implement the full ticket.

---

## 01-memory-005: Semantic Memory Implementation

**Phase**: 02 - Memory Layers  
**Priority**: P1  
**Estimated Effort**: 4-5 hours

### Description
Implement semantic memory layer for storing facts, preferences, and user context with vector embeddings for semantic search.

### Key Components

1. **SemanticMemory Class** (`app/services/memory/semantic.py`)
   - Inherits from BaseMemory
   - Stores facts categorized by type (preference, fact, context, entity)
   - Each memory has embedding for similarity search
   - Confidence scores for fuzzy information

2. **Core Methods**
   ```python
   async def upsert(
       content: str,
       category: MemoryCategory,
       confidence: float = 1.0,
       metadata: Dict = None
   ) -> uuid.UUID:
       """Add or update semantic memory with deduplication"""
       # Check for similar existing memories (cosine similarity >0.95)
       # If exists: update confidence/content
       # If new: create with embedding
   
   async def retrieve(
       query: str,
       top_k: int = 5,
       category_filter: MemoryCategory = None,
       min_confidence: float = 0.5
   ) -> List[MemorySearchResult]:
       """Hybrid search: vector similarity + metadata filters"""
       # Generate query embedding
       # Run vector similarity search
       # Apply category and confidence filters
       # Return ranked results
   
   async def update_memory(
       memory_id: uuid.UUID,
       content: str = None,
       confidence: float = None
   ) -> bool:
       """Update existing memory and regenerate embedding if content changed"""
   
   async def delete_memory(memory_id: uuid.UUID) -> bool:
       """Soft delete or hard delete memory"""
   ```

3. **Deduplication Strategy**
   - Before adding, search for similar memories (>0.95 similarity)
   - If found: merge/update instead of creating duplicate
   - Track update frequency for confidence adjustment

4. **Testing**
   - Test memory creation with embeddings
   - Test retrieval with various queries
   - Test deduplication (adding similar facts)
   - Test category filtering
   - Test confidence-based filtering

### Success Criteria
- [ ] SemanticMemory class complete
- [ ] Vector similarity search working
- [ ] Deduplication preventing redundant facts
- [ ] Category and confidence filtering
- [ ] All tests passing

---

## 01-memory-006: Episodic Memory Implementation

**Phase**: 02 - Memory Layers  
**Priority**: P1  
**Estimated Effort**: 3-4 hours

### Description
Implement episodic memory layer for storing summaries of past conversations with temporal and semantic retrieval.

### Key Components

1. **EpisodicMemory Class** (`app/services/memory/episodic.py`)
   - Stores conversation summaries
   - Extracts key topics
   - Importance scoring (0-1 scale)
   - Vector embeddings for semantic search

2. **Core Methods**
   ```python
   async def create_summary(
       conversation_id: uuid.UUID,
       summary: str,
       key_topics: List[str],
       importance_score: float = 0.5
   ) -> uuid.UUID:
       """Create episodic memory from conversation"""
       # Generate embedding for summary
       # Store with topics and importance
       # Link to conversation_id
   
   async def retrieve(
       query: str,
       top_k: int = 3,
       time_filter: Dict = None,  # {"after": date, "before": date}
       min_importance: float = 0.3
   ) -> List[MemorySearchResult]:
       """Retrieve relevant past conversations"""
       # Generate query embedding
       # Hybrid search: temporal + semantic
       # Filter by importance threshold
       # Return ranked summaries
   
   async def retrieve_by_topic(
       topic: str,
       limit: int = 5
   ) -> List[Dict]:
       """Find conversations by topic tag"""
       # Search in key_topics array
       # Order by recency or importance
   
   async def update_importance(
       memory_id: uuid.UUID,
       new_importance: float
   ) -> bool:
       """Update importance score based on usage/relevance"""
   ```

3. **Importance Scoring**
   - Initial: 0.5 (default)
   - Boost: User references past conversation (+0.2)
   - Decay: Unused for long period (-0.1 per month)
   - Range: 0.1 to 1.0

4. **Testing**
   - Test summary creation
   - Test semantic retrieval
   - Test temporal filtering
   - Test topic-based search
   - Test importance-based ranking

### Success Criteria
- [ ] EpisodicMemory class complete
- [ ] Temporal + semantic search working
- [ ] Topic tagging functional
- [ ] Importance scoring implemented
- [ ] All tests passing

---

## 01-memory-007: Procedural Memory Implementation

**Phase**: 02 - Memory Layers  
**Priority**: P2 (lower priority)  
**Estimated Effort**: 2-3 hours

### Description
Implement procedural memory layer for storing learned workflows and skills that can be reused.

### Key Components

1. **ProceduralMemory Class** (`app/services/memory/procedural.py`)
   - Stores workflow templates
   - Tags for categorization
   - Usage tracking and success metrics
   - Versioning for workflow evolution

2. **Core Methods**
   ```python
   async def create_workflow(
       name: str,
       description: str,
       workflow_template: Dict[str, Any],
       tags: List[str] = None
   ) -> uuid.UUID:
       """Store new workflow"""
       # Generate embedding for semantic search
       # Store with tags
       # Initialize usage_count=0, success_rate=1.0
   
   async def retrieve_by_tags(
       tags: List[str],
       match_all: bool = False
   ) -> List[Dict]:
       """Find workflows by tags"""
       # Search using GIN index on tags
       # match_all=True: AND logic
       # match_all=False: OR logic
   
   async def retrieve_by_query(
       query: str,
       top_k: int = 2
   ) -> List[MemorySearchResult]:
       """Semantic search for workflows"""
       # Use embedding similarity
       # Rank by success_rate and usage_count
   
   async def record_usage(
       memory_id: uuid.UUID,
       success: bool
   ) -> bool:
       """Track workflow usage and success"""
       # Increment usage_count
       # Update success_rate (running average)
   
   async def update_workflow(
       memory_id: uuid.UUID,
       workflow_template: Dict = None,
       increment_version: bool = True
   ) -> bool:
       """Update workflow and version"""
       # Update template
       # Increment version if requested
       # Regenerate embedding
   ```

3. **Workflow Template Format**
   ```python
   {
       "steps": [
           {
               "action": "tool_call",
               "tool": "web_search",
               "parameters": {"query": "{user_query}"}
           },
           {
               "action": "analyze",
               "description": "Extract key facts"
           },
           {
               "action": "respond",
               "format": "markdown_report"
           }
       ],
       "variables": ["user_query"],
       "expected_duration": "30s"
   }
   ```

4. **Testing**
   - Test workflow creation
   - Test tag-based retrieval
   - Test semantic search
   - Test usage tracking
   - Test versioning

### Success Criteria
- [ ] ProceduralMemory class complete
- [ ] Tag-based search working
- [ ] Usage tracking functional
- [ ] Versioning implemented
- [ ] All tests passing

---

## 01-memory-008: Memory Manager Orchestration

**Phase**: 03 - Intelligence  
**Priority**: P1  
**Estimated Effort**: 4-5 hours

### Description
Implement MemoryManager that orchestrates all memory layers and provides unified interface for memory operations.

### Key Components

1. **MemoryManager Class** (`app/services/memory/memory_manager.py`)
   - Coordinates all four memory types
   - Provides unified interface
   - Implements smart context assembly
   - Background memory extraction

2. **Core Methods**
   ```python
   def __init__(user_id: str, db_pool: Pool):
       self.user_id = user_id
       self.short_term = ShortTermMemory(db_pool)
       self.semantic = SemanticMemory(user_id, db_pool)
       self.episodic = EpisodicMemory(user_id, db_pool)
       self.procedural = ProceduralMemory(user_id, db_pool)
   
   async def get_context(
       conversation_id: uuid.UUID,
       current_query: str,
       max_short_term: int = 20
   ) -> Dict[str, Any]:
       """Assemble comprehensive context for LLM"""
       # Get recent conversation (short-term)
       recent_messages = await self.short_term.get_recent_messages(
           conversation_id, limit=max_short_term
       )
       
       # Get relevant facts (semantic)
       semantic_memories = await self.semantic.retrieve(
           query=current_query, top_k=5
       )
       
       # Get related past conversations (episodic)
       episodic_memories = await self.episodic.retrieve(
           query=current_query, top_k=3
       )
       
       # Get applicable workflows (procedural)
       procedural_memories = await self.procedural.retrieve_by_query(
           query=current_query, top_k=2
       )
       
       return {
           "short_term": recent_messages,
           "semantic": semantic_memories,
           "episodic": episodic_memories,
           "procedural": procedural_memories,
           "total_context_items": len(...)
       }
   
   async def format_context_for_llm(
       context: Dict[str, Any]
   ) -> str:
       """Format context as prompt for LLM"""
       # Format short-term as conversation history
       # Format semantic as bullet points of facts
       # Format episodic as summaries of past conversations
       # Format procedural as available workflows
       
       # Return formatted string ready for system prompt
   ```

3. **Context Assembly Strategy**
   - Always include: Recent conversation (short-term)
   - Conditionally include based on relevance:
     - Top 5 semantic memories (>0.7 similarity)
     - Top 3 episodic memories (>0.6 similarity)
     - Top 2 procedural memories (if workflow-related query)

4. **Testing**
   - Test context assembly with all layers
   - Test relevance filtering
   - Test formatting for LLM consumption
   - Test with empty memory layers
   - Integration test with full conversation

### Success Criteria
- [ ] MemoryManager orchestrates all layers
- [ ] Context assembly working
- [ ] LLM formatting functional
- [ ] Relevance filtering effective
- [ ] All tests passing

---

## 01-memory-009: Memory Extraction Pipeline

**Phase**: 03 - Intelligence  
**Priority**: P1  
**Estimated Effort**: 4-5 hours

### Description
Implement LLM-based memory extraction that analyzes conversations and automatically extracts semantic memories, creates episodic summaries, and identifies procedural patterns.

### Key Components

1. **MemoryExtractor Class** (`app/services/memory/extractor.py`)
   - Uses Qwen3-235B for extraction
   - Mem0-style two-phase pipeline
   - Background async processing

2. **Extraction Methods**
   ```python
   async def extract_semantic_memories(
       messages: List[Dict[str, Any]]
   ) -> List[Dict[str, Any]]:
       """Extract facts, preferences, and context"""
       
       extraction_prompt = f"""
       Analyze this conversation and extract memories:
       
       Conversation:
       {format_messages(messages)}
       
       Extract structured memories as JSON:
       {{
           "semantic_memories": [
               {{
                   "content": "User prefers FastAPI for backend",
                   "category": "preference",
                   "confidence": 0.95
               }},
               {{
                   "content": "User is building Margot AI assistant",
                   "category": "context",
                   "confidence": 1.0
               }}
           ]
       }}
       
       Categories: preference, fact, context, entity
       Only extract clear, verifiable memories.
       Avoid redundant or obvious information.
       """
       
       # Use Qwen3-235B to analyze
       response = await llm_completion(extraction_prompt)
       memories = parse_json_response(response)
       
       return memories
   
   async def create_episodic_summary(
       conversation_id: uuid.UUID,
       messages: List[Dict[str, Any]]
   ) -> Dict[str, Any]:
       """Generate conversation summary"""
       
       summary_prompt = f"""
       Summarize this conversation in 2-3 sentences:
       
       {format_messages(messages)}
       
       Return JSON:
       {{
           "summary": "User and assistant discussed...",
           "key_topics": ["memory_architecture", "postgresql", "embeddings"],
           "importance": 0.7
       }}
       
       Importance scale:
       - 0.3: Casual chat
       - 0.5: Standard conversation
       - 0.7: Important technical discussion
       - 0.9: Critical decision or breakthrough
       """
       
       response = await llm_completion(summary_prompt)
       summary = parse_json_response(response)
       
       return summary
   
   async def identify_workflow_patterns(
       messages: List[Dict[str, Any]]
   ) -> Optional[Dict[str, Any]]:
       """Detect repeatable workflows"""
       
       # Only extract if clear pattern with tool usage
       if not has_tool_calls(messages):
           return None
       
       pattern_prompt = f"""
       Identify any repeatable workflow in this conversation:
       
       {format_messages_with_tools(messages)}
       
       If there's a clear workflow pattern, return JSON:
       {{
           "name": "Google Analytics Analysis",
           "description": "Analyze GA4 data and create report",
           "workflow_template": {{
               "steps": [
                   {{"action": "fetch_ga4_data", "parameters": ["property_id", "date_range"]}},
                   {{"action": "analyze_metrics", "focus": ["revenue", "conversions"]}},
                   {{"action": "generate_report", "format": "markdown"}}
               ]
           }},
           "tags": ["analytics", "reporting", "ga4"]
       }}
       
       Return null if no clear workflow pattern.
       """
       
       response = await llm_completion(pattern_prompt)
       workflow = parse_json_response(response)
       
       return workflow
   ```

3. **Integration with MemoryManager**
   ```python
   # In MemoryManager
   async def process_conversation(
       conversation_id: uuid.UUID
   ):
       """Background task to extract memories after conversation"""
       # Get messages
       messages = await self.short_term.get_recent_messages(
           conversation_id, limit=100
       )
       
       # Extract semantic memories
       semantic_memories = await extractor.extract_semantic_memories(messages)
       for memory in semantic_memories:
           await self.semantic.upsert(
               content=memory["content"],
               category=memory["category"],
               confidence=memory["confidence"]
           )
       
       # Create episodic summary
       if len(messages) >= 5:  # Only for substantial conversations
           summary = await extractor.create_episodic_summary(
               conversation_id, messages
           )
           await self.episodic.create_summary(
               conversation_id=conversation_id,
               summary=summary["summary"],
               key_topics=summary["key_topics"],
               importance_score=summary["importance"]
           )
       
       # Identify workflow patterns
       workflow = await extractor.identify_workflow_patterns(messages)
       if workflow:
           await self.procedural.create_workflow(
               name=workflow["name"],
               description=workflow["description"],
               workflow_template=workflow["workflow_template"],
               tags=workflow["tags"]
           )
   ```

4. **Background Processing**
   - Run after conversation ends
   - Don't block user responses
   - Use FastAPI BackgroundTasks

5. **Testing**
   - Test semantic extraction accuracy
   - Test episodic summary quality
   - Test workflow pattern detection
   - Test with various conversation types
   - Test error handling for malformed LLM responses

### Success Criteria
- [ ] Semantic memory extraction working
- [ ] Episodic summary generation working
- [ ] Workflow pattern detection functional
- [ ] Background processing integrated
- [ ] Quality validation tests passing

---

## 01-memory-010: Chat Integration

**Phase**: 04 - Integration  
**Priority**: P1  
**Estimated Effort**: 4-5 hours

### Description
Integrate memory system with existing chat endpoint. Add context injection, background memory extraction, and conversation management.

### Key Components

1. **Update Chat Endpoint** (`app/routers/chat.py`)
   ```python
   from app.services.memory.memory_manager import MemoryManager
   
   @router.post("/chat")
   async def chat_endpoint(
       request: ChatRequest,
       background_tasks: BackgroundTasks
   ):
       # Initialize memory manager for user
       memory_manager = MemoryManager(
           user_id=request.user_id,
           db_pool=db.pool
       )
       
       # Get or create conversation
       if request.conversation_id:
           conversation_id = request.conversation_id
       else:
           conversation_id = await memory_manager.short_term.create_conversation(
               user_id=request.user_id
           )
       
       # Add user message to short-term memory
       await memory_manager.short_term.add_message(
           conversation_id=conversation_id,
           role="user",
           content=request.message
       )
       
       # Get comprehensive context
       context = await memory_manager.get_context(
           conversation_id=conversation_id,
           current_query=request.message
       )
       
       # Format context for LLM
       context_prompt = memory_manager.format_context_for_llm(context)
       
       # Build messages for LLM with context
       messages = [
           {"role": "system", "content": context_prompt},
           *context["short_term"]  # Recent conversation
       ]
       
       # Stream response from Qwen3-235B
       async for chunk in orchestrator.stream_completion(messages):
           # Store assistant response chunks
           # Yield to client
           yield chunk
       
       # After streaming complete, store assistant response
       await memory_manager.short_term.add_message(
           conversation_id=conversation_id,
           role="assistant",
           content=full_response,
           metadata={
               "model": "qwen3-235b",
               "tokens": token_count
           }
       )
       
       # Background: Extract memories after conversation
       background_tasks.add_task(
           memory_manager.process_conversation,
           conversation_id
       )
       
       return {"conversation_id": str(conversation_id)}
   ```

2. **Conversation Endpoints**
   ```python
   @router.get("/conversations")
   async def list_conversations(user_id: str):
       """List user's conversations"""
       memory_manager = MemoryManager(user_id, db.pool)
       conversations = await memory_manager.short_term.get_user_conversations(
           user_id=user_id
       )
       return conversations
   
   @router.get("/conversations/{conversation_id}")
   async def get_conversation(conversation_id: str, user_id: str):
       """Get conversation details and messages"""
       memory_manager = MemoryManager(user_id, db.pool)
       
       summary = await memory_manager.short_term.get_conversation_summary(
           uuid.UUID(conversation_id)
       )
       
       messages = await memory_manager.short_term.get_recent_messages(
           uuid.UUID(conversation_id),
           limit=100
       )
       
       return {
           "conversation": summary,
           "messages": messages
       }
   
   @router.delete("/conversations/{conversation_id}")
   async def delete_conversation(conversation_id: str, user_id: str):
       """Delete conversation"""
       memory_manager = MemoryManager(user_id, db.pool)
       deleted = await memory_manager.short_term.delete_conversation(
           uuid.UUID(conversation_id)
       )
       return {"deleted": deleted}
   ```

3. **Memory Management Endpoints**
   ```python
   @router.get("/memory/semantic")
   async def get_semantic_memories(
       user_id: str,
       category: Optional[str] = None
   ):
       """View user's semantic memories"""
       memory_manager = MemoryManager(user_id, db.pool)
       # Implement retrieval and formatting
   
   @router.delete("/memory/semantic/{memory_id}")
   async def delete_semantic_memory(memory_id: str, user_id: str):
       """Delete specific semantic memory"""
       memory_manager = MemoryManager(user_id, db.pool)
       # Implement deletion
   ```

4. **Testing**
   - Integration test: Complete chat flow with memory
   - Test conversation creation and retrieval
   - Test context injection in prompts
   - Test background memory extraction
   - Test conversation management endpoints

### Success Criteria
- [ ] Memory integrated with chat endpoint
- [ ] Context injection working
- [ ] Background extraction running
- [ ] Conversation management working
- [ ] All integration tests passing

---

## 01-memory-011: Testing & Validation

**Phase**: 04 - Integration  
**Priority**: P1  
**Estimated Effort**: 2-3 hours

### Description
Comprehensive testing suite and validation of the entire memory system.

### Testing Levels

1. **Unit Tests** (already created in previous tickets)
   - Each memory layer tested independently
   - Database operations tested
   - Embedding generation tested

2. **Integration Tests**
   ```python
   # tests/test_memory_integration.py
   
   async def test_full_conversation_flow():
       """Test complete conversation with memory"""
       # Create conversation
       # Add messages
       # Get context
       # Verify semantic memories extracted
       # Verify episodic summary created
       # Verify procedural patterns detected
   
   async def test_context_assembly():
       """Test context assembly from all layers"""
       # Populate all memory layers with test data
       # Request context
       # Verify correct items retrieved
       # Verify proper ranking/filtering
   
   async def test_memory_extraction_quality():
       """Test extraction produces quality memories"""
       # Use sample conversations
       # Extract memories
       # Validate against expected results
       # Check for no duplicates
       # Check confidence scores reasonable
   ```

3. **Performance Tests**
   ```python
   async def test_retrieval_latency():
       """Test memory retrieval meets performance targets"""
       # Create 10K semantic memories
       # Measure retrieval time
       # Assert < 100ms (p95)
   
   async def test_embedding_generation():
       """Test embedding generation speed"""
       # Generate 100 embeddings
       # Measure time
       # Assert < 200ms average
   
   async def test_context_assembly_speed():
       """Test full context assembly"""
       # Populate all layers
       # Measure context assembly
       # Assert < 150ms (p95)
   ```

4. **Load Tests**
   - Test with 1000+ conversations
   - Test with 10K+ semantic memories
   - Test concurrent user sessions

5. **Quality Validation**
   - Manual review of extracted memories
   - Check for duplicate prevention
   - Verify episodic summaries accurate
   - Validate workflow detection

### Success Criteria
- [ ] All unit tests passing (from previous tickets)
- [ ] Integration tests passing
- [ ] Performance targets met:
  - [ ] Memory retrieval < 100ms (p95)
  - [ ] Embedding generation < 200ms
  - [ ] Context assembly < 150ms
- [ ] Load tests passing (1000+ conversations)
- [ ] Quality validation completed

---

## Final Notes

### Implementation Order (CRITICAL)
1. Complete tickets 002-003 (foundation)
2. Complete tickets 004-007 (memory layers)
3. Complete ticket 008 (orchestration)
4. Complete ticket 009 (extraction)
5. Complete ticket 010 (integration)
6. Complete ticket 011 (testing)

### Blockers Between Tickets
- 004, 005, 006, 007 all depend on 002, 003
- 008 depends on 004-007
- 009 depends on 008
- 010 depends on 008-009
- 011 depends on all previous

### Integration with Research Agent
After memory is complete, the research agent can:
- Store research findings in semantic memory
- Create episodic summaries of research sessions
- Learn procedural patterns for research workflows
- Use memory for context in future research
