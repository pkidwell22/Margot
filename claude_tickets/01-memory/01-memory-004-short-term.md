# 01-memory-004: Short-Term Memory Implementation

**Status**: 🟡 READY  
**Phase**: 02 - Memory Layers  
**Priority**: P1  
**Estimated Effort**: 3-4 hours

## Description

Implement short-term (working) memory that stores the current conversation's messages. This is the simplest memory layer - it's essentially a conversation history manager that stores user/assistant/system messages with tool call support.

## Objectives

1. Implement ShortTermMemory class
2. Store conversation messages with roles
3. Support tool calls and results
4. Retrieve recent message history
5. Handle conversation lifecycle (create, continue, end)
6. Efficient message retrieval with pagination

## Implementation

Create `app/services/memory/short_term.py`:

```python
from typing import List, Dict, Any, Optional
from asyncpg import Pool
import uuid
from datetime import datetime

from app.services.memory.base import BaseMemory
from app.services.memory.types import MemoryType, MemoryOperation

class ShortTermMemory(BaseMemory):
    """
    Short-term (working) memory for current conversation
    
    Stores messages in the active conversation including:
    - User messages
    - Assistant responses
    - System prompts
    - Tool calls and results
    """
    
    def __init__(self, db_pool: Pool):
        super().__init__(db_pool)
        self.memory_type = MemoryType.SHORT_TERM
    
    async def create_conversation(
        self,
        user_id: str,
        title: Optional[str] = None,
        metadata: Dict[str, Any] = None
    ) -> uuid.UUID:
        """
        Create new conversation
        
        Returns:
            Conversation ID
        """
        async with self.db_pool.acquire() as conn:
            conversation_id = await conn.fetchval("""
                INSERT INTO conversations (user_id, title, metadata)
                VALUES ($1, $2, $3)
                RETURNING id
            """, user_id, title, metadata or {})
            
            await self.log_operation(
                operation=MemoryOperation.ADD,
                memory_id=conversation_id,
                user_id=user_id,
                metadata={"action": "create_conversation"}
            )
            
            return conversation_id
    
    async def add_message(
        self,
        conversation_id: uuid.UUID,
        role: str,  # 'user', 'assistant', 'system', 'tool'
        content: str,
        metadata: Dict[str, Any] = None,
        tool_calls: List[Dict] = None,
        tool_results: List[Dict] = None
    ) -> uuid.UUID:
        """
        Add message to conversation
        
        Args:
            conversation_id: ID of conversation
            role: Message role (user/assistant/system/tool)
            content: Message content
            metadata: Optional metadata (model used, tokens, etc.)
            tool_calls: Optional tool calls made by assistant
            tool_results: Optional tool execution results
        
        Returns:
            Message ID
        """
        async with self.db_pool.acquire() as conn:
            # Insert message
            message_id = await conn.fetchval("""
                INSERT INTO messages (
                    conversation_id,
                    role,
                    content,
                    metadata,
                    tool_calls,
                    tool_results
                )
                VALUES ($1, $2, $3, $4, $5, $6)
                RETURNING id
            """, conversation_id, role, content, metadata or {}, tool_calls, tool_results)
            
            # Update conversation timestamp
            await conn.execute("""
                UPDATE conversations
                SET updated_at = NOW()
                WHERE id = $1
            """, conversation_id)
            
            return message_id
    
    async def get_recent_messages(
        self,
        conversation_id: uuid.UUID,
        limit: int = 20,
        offset: int = 0
    ) -> List[Dict[str, Any]]:
        """
        Get recent messages from conversation
        
        Args:
            conversation_id: Conversation to fetch from
            limit: Max number of messages (default 20)
            offset: Skip this many messages (for pagination)
        
        Returns:
            List of messages ordered by creation time (oldest first)
        """
        async with self.db_pool.acquire() as conn:
            rows = await conn.fetch("""
                SELECT 
                    id,
                    role,
                    content,
                    created_at,
                    metadata,
                    tool_calls,
                    tool_results
                FROM messages
                WHERE conversation_id = $1
                ORDER BY created_at DESC
                LIMIT $2 OFFSET $3
            """, conversation_id, limit, offset)
            
            # Reverse to get chronological order (oldest first)
            messages = [dict(row) for row in reversed(rows)]
            
            return messages
    
    async def get_conversation_summary(
        self,
        conversation_id: uuid.UUID
    ) -> Dict[str, Any]:
        """
        Get conversation metadata and summary stats
        """
        async with self.db_pool.acquire() as conn:
            # Get conversation metadata
            conversation = await conn.fetchrow("""
                SELECT 
                    id,
                    user_id,
                    title,
                    created_at,
                    updated_at,
                    metadata
                FROM conversations
                WHERE id = $1
            """, conversation_id)
            
            if not conversation:
                return None
            
            # Get message counts by role
            message_stats = await conn.fetch("""
                SELECT role, COUNT(*) as count
                FROM messages
                WHERE conversation_id = $1
                GROUP BY role
            """, conversation_id)
            
            return {
                **dict(conversation),
                "message_counts": {row['role']: row['count'] for row in message_stats}
            }
    
    async def delete_conversation(
        self,
        conversation_id: uuid.UUID
    ) -> bool:
        """
        Delete conversation and all its messages (CASCADE)
        
        Returns:
            True if deleted, False if not found
        """
        async with self.db_pool.acquire() as conn:
            result = await conn.execute("""
                DELETE FROM conversations
                WHERE id = $1
            """, conversation_id)
            
            # Check if any rows were affected
            deleted = result.split()[-1] == "1"
            
            if deleted:
                await self.log_operation(
                    operation=MemoryOperation.DELETE,
                    memory_id=conversation_id,
                    user_id="unknown",  # Can't get user_id after deletion
                    metadata={"action": "delete_conversation"}
                )
            
            return deleted
    
    async def get_user_conversations(
        self,
        user_id: str,
        limit: int = 50,
        offset: int = 0
    ) -> List[Dict[str, Any]]:
        """
        Get all conversations for a user
        
        Returns conversations ordered by most recently updated first
        """
        async with self.db_pool.acquire() as conn:
            rows = await conn.fetch("""
                SELECT 
                    c.id,
                    c.title,
                    c.created_at,
                    c.updated_at,
                    c.metadata,
                    COUNT(m.id) as message_count
                FROM conversations c
                LEFT JOIN messages m ON c.id = m.conversation_id
                WHERE c.user_id = $1
                GROUP BY c.id
                ORDER BY c.updated_at DESC
                LIMIT $2 OFFSET $3
            """, user_id, limit, offset)
            
            return [dict(row) for row in rows]
    
    # Required by BaseMemory interface (not really used for short-term)
    async def add(self, content: str, metadata: Dict = None) -> str:
        raise NotImplementedError("Use add_message() for short-term memory")
    
    async def retrieve(self, query: str, top_k: int = 5, filters: Dict = None) -> List:
        raise NotImplementedError("Use get_recent_messages() for short-term memory")
    
    async def update(self, memory_id: str, content: str = None, metadata: Dict = None) -> bool:
        # Could implement message editing if needed
        raise NotImplementedError("Message editing not implemented")
    
    async def delete(self, memory_id: str) -> bool:
        # Could implement message deletion if needed
        raise NotImplementedError("Use delete_conversation() for short-term memory")
```

## Usage Example

```python
from app.database import db
from app.services.memory.short_term import ShortTermMemory

# Initialize
short_term = ShortTermMemory(db.pool)

# Create conversation
conversation_id = await short_term.create_conversation(
    user_id="user_123",
    title="Discussing memory architecture"
)

# Add user message
await short_term.add_message(
    conversation_id=conversation_id,
    role="user",
    content="How does Margot's memory system work?"
)

# Add assistant message
await short_term.add_message(
    conversation_id=conversation_id,
    role="assistant",
    content="Margot uses a multi-layered memory system...",
    metadata={
        "model": "qwen3-235b",
        "tokens": 150
    }
)

# Add assistant message with tool call
await short_term.add_message(
    conversation_id=conversation_id,
    role="assistant",
    content="Let me search the web for more information.",
    tool_calls=[
        {
            "id": "call_123",
            "type": "function",
            "function": {
                "name": "web_search",
                "arguments": "{\"query\": \"Margot AI memory\"}"
            }
        }
    ]
)

# Add tool result
await short_term.add_message(
    conversation_id=conversation_id,
    role="tool",
    content="Search results: ...",
    tool_results=[
        {
            "tool_call_id": "call_123",
            "output": "Found 10 results..."
        }
    ]
)

# Get conversation history
messages = await short_term.get_recent_messages(
    conversation_id=conversation_id,
    limit=20
)

# Get conversation summary
summary = await short_term.get_conversation_summary(conversation_id)

# List user's conversations
conversations = await short_term.get_user_conversations(user_id="user_123")
```

## Testing

Create `tests/test_short_term_memory.py`:

```python
import pytest
from app.database import db
from app.services.memory.short_term import ShortTermMemory
import uuid

@pytest.fixture
async def short_term():
    await db.connect()
    yield ShortTermMemory(db.pool)
    await db.disconnect()

@pytest.mark.asyncio
async def test_create_conversation(short_term):
    """Test creating a new conversation"""
    conversation_id = await short_term.create_conversation(
        user_id="test_user",
        title="Test Conversation"
    )
    
    assert isinstance(conversation_id, uuid.UUID)

@pytest.mark.asyncio
async def test_add_and_retrieve_messages(short_term):
    """Test adding messages and retrieving them"""
    # Create conversation
    conversation_id = await short_term.create_conversation(
        user_id="test_user"
    )
    
    # Add messages
    await short_term.add_message(
        conversation_id=conversation_id,
        role="user",
        content="Hello Margot!"
    )
    
    await short_term.add_message(
        conversation_id=conversation_id,
        role="assistant",
        content="Hello! How can I help?"
    )
    
    # Retrieve messages
    messages = await short_term.get_recent_messages(conversation_id)
    
    assert len(messages) == 2
    assert messages[0]["role"] == "user"
    assert messages[0]["content"] == "Hello Margot!"
    assert messages[1]["role"] == "assistant"

@pytest.mark.asyncio
async def test_tool_call_storage(short_term):
    """Test storing messages with tool calls"""
    conversation_id = await short_term.create_conversation(
        user_id="test_user"
    )
    
    # Assistant makes tool call
    await short_term.add_message(
        conversation_id=conversation_id,
        role="assistant",
        content="Let me search for that.",
        tool_calls=[
            {
                "id": "call_123",
                "type": "function",
                "function": {
                    "name": "web_search",
                    "arguments": "{\"query\": \"test\"}"
                }
            }
        ]
    )
    
    messages = await short_term.get_recent_messages(conversation_id)
    assert messages[0]["tool_calls"] is not None
    assert len(messages[0]["tool_calls"]) == 1

@pytest.mark.asyncio
async def test_conversation_pagination(short_term):
    """Test paginated message retrieval"""
    conversation_id = await short_term.create_conversation(
        user_id="test_user"
    )
    
    # Add 30 messages
    for i in range(30):
        await short_term.add_message(
            conversation_id=conversation_id,
            role="user" if i % 2 == 0 else "assistant",
            content=f"Message {i}"
        )
    
    # Get first page (most recent 20)
    page1 = await short_term.get_recent_messages(
        conversation_id=conversation_id,
        limit=20,
        offset=0
    )
    assert len(page1) == 20
    
    # Get second page (next 10)
    page2 = await short_term.get_recent_messages(
        conversation_id=conversation_id,
        limit=20,
        offset=20
    )
    assert len(page2) == 10

@pytest.mark.asyncio
async def test_delete_conversation(short_term):
    """Test conversation deletion"""
    conversation_id = await short_term.create_conversation(
        user_id="test_user"
    )
    
    await short_term.add_message(
        conversation_id=conversation_id,
        role="user",
        content="Test"
    )
    
    # Delete conversation
    deleted = await short_term.delete_conversation(conversation_id)
    assert deleted is True
    
    # Try to get messages (should be empty due to CASCADE)
    messages = await short_term.get_recent_messages(conversation_id)
    assert len(messages) == 0
```

## Success Criteria

- [ ] ShortTermMemory class implemented
- [ ] Can create conversations
- [ ] Can add messages with all roles
- [ ] Tool calls and results stored correctly
- [ ] Message retrieval working (with pagination)
- [ ] Conversation summary working
- [ ] User conversations list working
- [ ] Conversation deletion working (CASCADE)
- [ ] All tests passing

## Integration Points

- **Previous**: `01-memory-003` - Uses base class
- **Next**: Used by chat endpoint for storing conversation history
- **Blocks**: `01-memory-008` (MemoryManager needs this)

## Performance Notes

- Fast retrieval: Direct ID lookup + time-ordered
- No embeddings needed (no semantic search)
- Pagination prevents loading huge histories

## References

- OpenAI Chat format: https://platform.openai.com/docs/api-reference/chat
- Tool calling: https://platform.openai.com/docs/guides/function-calling
