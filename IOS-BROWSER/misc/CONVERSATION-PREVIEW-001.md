# Ticket: Add Conversation Preview Snippets to Sidebar

**Status**: Ready for Implementation  
**Priority**: High  
**Estimated Time**: 1.5-2 hours  
**Assignee**: TBD  
**Depends On**: CONVERSATION-API-CONTRACT-001 (field naming and sanitization contract)

---

## Problem

Sidebar conversation items currently show only the title. When scanning a list of 50-100+ conversations — especially inside collapsed accordion month groups — titles alone are often insufficient to identify a conversation. Users frequently open and close conversations trying to find the one they want.

Adding a single-line preview of the last message dramatically improves scannability and reduces time-to-find for any conversation.

## Solution

Display a truncated one-line preview of the last message beneath each conversation title in the sidebar. This requires a minor backend change (return preview text in the list response) and a frontend rendering update.

---

## Codebase Audit

### Backend

**`margot-backend/app/routers/conversations.py`** — List endpoint:
- Returns `ConversationListResponse` with array of conversation objects
- Currently returns: `id`, `title`, `created_at`, `last_message_at`, `is_pinned`, `message_count`
- Does NOT return any message content — would need to join or subquery to get last message

**`margot-backend/app/models/conversation.py`** — Conversation model:
- Has relationship to messages table
- `last_message_at` is already tracked (timestamp only, not content)

**`margot-backend/app/services/conversation_service.py`** — Service layer:
- `list_conversations()` fetches conversations with pagination
- Would need to add a subquery or join to get last message preview

### Frontend

**`margot-ui/src/types.ts`** — Conversation type:
- Current fields: `id`, `title`, `created_at`, `last_message_at`, `is_pinned`, `message_count`
- Needs: `last_message_preview?: string`

**`margot-ui/src/components/ConversationItem.tsx`** (or equivalent):
- Currently renders title + metadata
- Needs additional line for preview text

---

## Implementation

### Phase 1: Backend — Add Preview to List Response

**File**: `margot-backend/app/services/conversation_service.py`

Add a subquery to fetch the last user or assistant message content, truncated to 100 characters:

```python
from sqlalchemy import func, select

# In list_conversations(), add subquery:
last_message_subq = (
    select(
        Message.conversation_id,
        func.left(Message.content, 100).label('preview')
    )
    .where(Message.role.in_(['user', 'assistant']))
    .order_by(Message.created_at.desc())
    .distinct(Message.conversation_id)
    .subquery()
)

# Join or correlate with main query
```

**Alternative (simpler)**: Add a `last_message_preview` column to the conversations table, updated via trigger or application logic whenever a message is added. This avoids the join cost on every list fetch.

**Recommendation**: Start with the subquery approach. If performance becomes an issue with 500+ conversations, migrate to the denormalized column.

**File**: `margot-backend/app/schemas/conversation.py`

Add to response schema:
```python
last_message_preview: Optional[str] = None  # First 100 chars of last message
```

### Phase 2: Frontend — Update Type

**File**: `margot-ui/src/types.ts`

```typescript
export interface Conversation {
  // ... existing fields ...
  last_message_preview?: string;  // NEW: truncated last message
}
```

### Phase 3: Frontend — Render Preview

**File**: `margot-ui/src/components/ConversationItem.tsx` (or wherever conversation items render)

Add preview line below title:

```typescript
<div className="conversation-item-content">
  <span className="conversation-item-title">{conversation.title}</span>
  {conversation.last_message_preview && (
    <span className="conversation-item-preview">
      {conversation.last_message_preview}
    </span>
  )}
</div>
```

CSS:
```css
.conversation-item-preview {
  display: block;
  font-size: 12px;
  color: rgba(255, 255, 255, 0.35);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  margin-top: 2px;
  line-height: 1.3;
}
```

### Phase 4: iOS — Update Model and View

**File**: Conversation model in SwiftUI app

Add `lastMessagePreview` field to the `Conversation` codable struct.

**File**: Conversation row view

Add a secondary `Text()` line below the title with `.lineLimit(1)` and `.foregroundColor(.secondary)`.

---

## Design Specification

```
┌──────────────────────────────────────────┐
│  Architecture reference             📌   │
│  The coordinator agent uses a ReAct l…   │  ← preview line
│  Dec 19 · 24 messages                    │  ← existing metadata
├──────────────────────────────────────────┤
│  Code review for Deep Research V2        │
│  Can you check the cross-pollination…   │
│  Dec 18 · 12 messages                    │
└──────────────────────────────────────────┘
```

Preview line is:
- Single line, truncated with ellipsis
- Lighter color than title (0.35 opacity vs 0.85)
- 12px font (vs 14px title)
- Strips markdown formatting, code blocks, and excessive whitespace before display

---

## Content Sanitization

The preview should strip:
- Markdown syntax (`#`, `**`, `*`, `` ` ``, `[]()`)
- Code blocks (``` and indented blocks)
- HTML tags
- Excessive whitespace / newlines (collapse to single space)
- Tool call syntax if present

This can be done backend-side (preferred, once) or frontend-side (simpler initial implementation).

### Cross-Cutting Guardrails

- `last_message_preview` field name, shape, and truncation must follow `CONVERSATION-API-CONTRACT-001.md`
- Validate desktop+iOS consistency with shared integration matrix coverage

Simple regex approach:
```python
import re

def sanitize_preview(content: str, max_length: int = 100) -> str:
    # Strip code blocks
    text = re.sub(r'```[\s\S]*?```', '', content)
    # Strip inline code
    text = re.sub(r'`[^`]+`', '', text)
    # Strip markdown links
    text = re.sub(r'\[([^\]]+)\]\([^)]+\)', r'\1', text)
    # Strip markdown formatting
    text = re.sub(r'[*_#>~]', '', text)
    # Collapse whitespace
    text = re.sub(r'\s+', ' ', text).strip()
    return text[:max_length]
```

---

## Testing Checklist

- [ ] Preview appears below title in sidebar
- [ ] Preview truncates with ellipsis (no wrapping)
- [ ] Preview stripped of markdown formatting
- [ ] Preview shows last assistant message (not tool calls or system messages)
- [ ] Empty conversations show no preview line (graceful absence)
- [ ] Long conversations (100+ messages) still return preview quickly
- [ ] Preview updates when new message arrives in a conversation
- [ ] iOS app shows preview correctly
- [ ] Desktop and iOS previews match
- [ ] No layout shift when previews load

## Success Criteria

- [ ] Every conversation with messages shows a one-line preview
- [ ] Preview is readable and stripped of formatting artifacts
- [ ] List fetch performance not degraded (< 50ms additional)
- [ ] Works on both desktop and iOS
- [ ] Scannability of conversation list noticeably improved

---

## Related Tickets

- `CONVERSATION-ACCORDION-001.md` — Accordion groups benefit greatly from previews for scanning collapsed sections
- `iOS-048-conversation-pagination.md` — iOS-side pagination
- `CONVERSATION-API-CONTRACT-001.md`
- `CONVERSATION-INTEGRATION-TEST-MATRIX-001.md`
- `CONVERSATION-DONE-AUDIT-001.md`
