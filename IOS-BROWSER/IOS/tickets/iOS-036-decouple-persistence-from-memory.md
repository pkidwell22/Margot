# iOS-036: Decouple Conversation Persistence from Memory Toggle

## Priority: MEDIUM

## Status: APPROVED - Option A Selected

## Problem

The "Memory" toggle in iOS settings (`enableMemory`) controls **both**:
1. Memory extraction and retrieval (semantic, episodic, procedural memories)
2. **Conversation persistence** (saving messages to database)

When a user turns off Memory, they lose ALL conversation history sync - not just the AI memory features.

### Current Behavior

**Backend** (`chat.py` line 2275):
```python
if request.enable_memory and request.user_id:
    # Creates conversation
    # Stores messages
    # Extracts memories
```

**User expectation**: "I don't want Claude to remember facts about me"  
**Actual behavior**: "Your conversations won't be saved at all"

## Solution: Always Persist, Toggle Only Controls Memory Features

Conversations are always saved when `user_id` is provided. The `enable_memory` flag only controls:
- Memory context injection into prompts
- Memory extraction after conversations
- Semantic/episodic/procedural memory operations

## Implementation

### Phase 1: Backend Changes

#### File: `margot-backend/app/routers/chat.py`

**Main chat endpoint** (around line 2275):

```python
# BEFORE
if request.enable_memory and request.user_id:
    try:
        memory_manager = MemoryManager(user_id=request.user_id)
        # ... creates conversation, stores messages, extracts memories

# AFTER
if request.user_id:
    try:
        memory_manager = MemoryManager(user_id=request.user_id)
        logger.info(f"[CHAT] Persistence enabled for user {request.user_id}")
        
        async with get_db_session() as db:
            # ALWAYS create/get conversation
            if request.conversation_id:
                try:
                    conv_id = await memory_manager.create_conversation(
                        db,
                        title=generated_title,
                        conversation_type="chat",
                        conversation_id=request.conversation_id
                    )
                except Exception:
                    conv_id = request.conversation_id
            else:
                conv_id = await memory_manager.create_conversation(
                    db,
                    title=generated_title,
                    conversation_type="chat"
                )
            
            # ALWAYS store user message
            await memory_manager.add_message(
                db,
                conv_id,
                role="user",
                content=user_message,
                metadata=message_metadata
            )
            
            # ONLY get memory context if enabled
            if request.enable_memory:
                memory_context = await memory_manager.get_context(db, user_message)
                logger.info(f"[CHAT] Memory context retrieved: {len(memory_context.get('items', []))} items")
            else:
                memory_context = None
                logger.info("[CHAT] Memory disabled - skipping context retrieval")
```

**After response completion** (memory extraction):

```python
# BEFORE
if request.enable_memory and memory_manager:
    await memory_manager.extract_and_store_memories(db, conv_id)

# AFTER  
if request.enable_memory and memory_manager:
    # Only extract memories if toggle is on
    await memory_manager.extract_and_store_memories(db, conv_id)
    logger.info(f"[CHAT] Memories extracted for conversation {conv_id}")
else:
    logger.info("[CHAT] Memory disabled - skipping extraction")

# ALWAYS store assistant message (regardless of memory toggle)
if memory_manager and conv_id:
    await memory_manager.add_message(
        db,
        conv_id,
        role="assistant",
        content=full_response,
        metadata=response_metadata
    )
```

#### Apply Same Pattern To:

1. **Nano Banana endpoint** (line ~2275) - image generation
2. **Veo endpoint** (line ~2350) - video generation  
3. **Sora endpoint** (line ~2450) - video generation
4. **Light Research endpoint** - research mode
5. **Deep Research V2 endpoint** - research mode

Each should follow the pattern:
- Always persist if `user_id` provided
- Only inject/extract memories if `enable_memory` is true

### Phase 2: iOS Changes

#### File: `Views/SettingsView.swift`

Update the toggle label and description:

```swift
Section {
    Toggle("AI Memory", isOn: $appSettings.enableMemory)
        .tint(.brandGreen)
    
    Text("When enabled, Margot learns your preferences and recalls information from past conversations.")
        .font(.caption)
        .foregroundStyle(.secondary)
        .padding(.top, 2)
}
```

#### File: `ViewModels/AppSettings.swift`

Optionally rename the property for clarity (breaking change, optional):

```swift
// Current
@AppStorage("enableMemory") var enableMemory = true

// Could rename to be clearer (optional, requires migration)
@AppStorage("enableAIMemory") var enableAIMemory = true
```

### Phase 3: Verify Other Clients

Check desktop app (`margot-desktop/`) uses same pattern - likely already correct since it shares backend.

## Testing

### Backend Tests

1. **Memory OFF, persistence ON**
   ```bash
   curl -X POST http://localhost:8000/chat \
     -H "Content-Type: application/json" \
     -d '{
       "messages": [{"role": "user", "content": "Hello"}],
       "user_id": "test-user",
       "enable_memory": false
     }'
   ```
   - Expected: Conversation created in DB
   - Expected: No memory context in prompt
   - Expected: No memory extraction after

2. **Memory ON, full experience**
   - Expected: Conversation created
   - Expected: Memory context injected
   - Expected: Memories extracted

3. **Verify DB directly**
   ```sql
   SELECT * FROM conversations WHERE user_id = 'test-user' ORDER BY created_at DESC LIMIT 5;
   SELECT * FROM messages WHERE conversation_id = '<id>' ORDER BY created_at;
   ```

### iOS Tests

1. **Toggle OFF, send message**
   - Disable "AI Memory" toggle
   - Send a message
   - Close app, reopen
   - Expected: Conversation in sidebar

2. **Toggle OFF, no memory recall**
   - Prior conversations exist with facts mentioned
   - Disable memory
   - Ask "What's my favorite color?"
   - Expected: Margot doesn't recall (no memory injection)

3. **Cross-device sync**
   - Send message on iOS with Memory OFF
   - Check desktop or API
   - Expected: Conversation visible

## Acceptance Criteria

- [ ] Conversations persist when `enable_memory=false` and `user_id` provided
- [ ] Memory context NOT injected when `enable_memory=false`
- [ ] Memory extraction NOT performed when `enable_memory=false`
- [ ] Messages always stored (user and assistant)
- [ ] iOS toggle renamed to "AI Memory" with clear description
- [ ] All specialized endpoints updated (Nano Banana, Veo, Sora, Research)
- [ ] Existing conversations unaffected

## Rollout Plan

1. **Backend first**: Deploy backend changes
2. **Test**: Verify with curl/Postman
3. **iOS update**: Update toggle UI
4. **Release**: iOS app update

## Effort Estimate

- **Backend**: 2-3 hours (multiple endpoints to update)
- **iOS**: 30 minutes (UI text changes)
- **Testing**: 1 hour
- **Total**: 3-4 hours

## Risk Assessment

- **Risk**: Low
- **Rollback**: Revert backend, behavior returns to current
- **Data impact**: None - only changes when persistence happens, not data format
