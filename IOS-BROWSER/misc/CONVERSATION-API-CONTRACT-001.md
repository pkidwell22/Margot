# Ticket: Conversation List API Contract (Desktop + iOS)

**Status**: Shipped (core list + pin reorder + bulk contract implemented across backend/desktop/iOS)  
**Priority**: High  
**Estimated Time**: 2-3 hours  
**Assignee**: TBD  
**Depends On**: None

---

## Problem

Conversation-list features are being implemented across desktop and iOS in parallel (pagination, preview snippets, pin reorder, bulk operations). Without a strict API contract, clients will drift and subtle bugs appear (ordering mismatch, missing fields, pagination edge-case behavior differences).

## Solution

Define and enforce a single conversation-list contract used by all clients and all pagination modes (offset and cursor). Treat this as a prerequisite contract ticket for conversation history work.

---

## Contract Requirements

### Response Shape (minimum fields)

Each conversation item must include:
- `id`
- `title`
- `created_at`
- `last_message_at`
- `message_count`
- `is_pinned`
- `pin_order` (nullable integer)
- `preview_text` (nullable sanitized string)

### Deterministic Ordering

- Primary sort: `last_message_at DESC`
- Tie-breaker: `id DESC` (stable ordering when timestamps match)
- Pinned sort (when rendered as pinned section): `pin_order ASC NULLS LAST`, then `last_message_at DESC`, then `id DESC`

### Pagination Contract

Keep backward compatibility while both modes exist:
- Offset mode fields: `page`, `limit`, `has_more`
- Cursor mode fields: `next_cursor`, `has_more`
- If `cursor` is provided, `page` is ignored
- `next_cursor` must be deterministic for identical result sets

### Sanitization Contract

- `preview_text` is already sanitized server-side
- Strip markdown, code fences, HTML tags, and tool-call noise
- Collapse whitespace
- Truncate to agreed max length (for example 100 chars)

### Bulk Operations Contract (Slice K)

- `DELETE /api/conversations/bulk`
  - request: `{ ids: UUID[] }`
  - constraints: non-empty, max `50`, no duplicates
  - safety: rejects unknown IDs and rejects pinned IDs for delete
  - response: `{ deleted_ids: UUID[], deleted_count: number }`
- `POST /api/conversations/bulk-export`
  - request: `{ ids: UUID[], format: "json" | "markdown" }`
  - constraints: non-empty, max `50`, no duplicates
  - behavior: rejects unknown IDs, returns `application/zip` attachment
  - determinism: archive entry ordering follows requested ID order

---

## Implementation Notes

- Add/confirm Pydantic response schemas for all required fields.
- Add API docs/examples for both pagination modes.
- Add a single integration test that validates deterministic ordering and required fields for both desktop and iOS consumers.

---

## Testing Checklist

- [x] Required fields present in all list responses (`id`, `title`, `created_at`, `last_message_at`, `message_count`, `is_pinned`, `pin_order`, `conversation_type`)
- [x] Deterministic ordering with same input data across repeated requests
- [x] Cursor mode and offset mode both return consistent item shape
- [x] `next_cursor` null when no more results
- [x] `preview_text` is sanitized server-side and returned consistently to both clients
- [x] Bulk delete contract enforces max/duplicate/pinned safety and returns deterministic `deleted_ids`
- [x] Bulk export contract returns deterministic zip attachment and desktop consumes download flow
- [x] iOS API client + view-model + sidebar selection UI consume bulk endpoints against the same contract

## Success Criteria

- [x] Desktop and iOS consume identical list contract
- [x] Ordering bugs from field/sort mismatch are eliminated
- [x] Pagination migration can proceed without client contract churn

---

## Related Tickets

- `CONVERSATION-PAGINATION-001.md`
- `CONVERSATION-CURSOR-PAGINATION-001.md`
- `CONVERSATION-PREVIEW-001.md`
- `CONVERSATION-PIN-REORDER-001.md`
- `CONVERSATION-PAGINATION-MIGRATION-001.md`
