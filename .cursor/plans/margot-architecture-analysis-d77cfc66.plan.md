<!-- d77cfc66-59d7-41e0-a562-4c1cce29e3a5 2ad6e89f-a75e-4351-95b7-0c2b50441ffd -->
# 01-memory-005: Semantic Memory Implementation Plan

## Current Status

The `SemanticMemory` class is already implemented in `app/services/memory/semantic.py` with:

- ✅ Core methods: `upsert()`, `retrieve()`, `update()`, `delete()`
- ✅ Deduplication via `_find_similar_memory()` with 0.95 similarity threshold
- ✅ Vector similarity search using pgvector
- ✅ Category and confidence filtering in `retrieve()`
- ⚠️ Uses `str` for category instead of `MemoryCategory` enum
- ❌ Missing comprehensive tests

## Implementation Tasks

### 1. Update to Use MemoryCategory Enum

**File**: `app/services/memory/semantic.py`

**Changes**:

- Import `MemoryCategory` from `app.services.memory.types`
- Update `upsert()` method signature to accept `MemoryCategory` instead of `str`
- Update `get_by_category()` to accept `MemoryCategory`
- Add validation to ensure category values are valid enum members
- Update type hints throughout

**Code locations**:

- Line 45: `category: str = "fact"` → `category: MemoryCategory = MemoryCategory.FACT`
- Line 322: `category: str` → `category: MemoryCategory`

### 2. Add Comprehensive Tests

**File**: `margot-backend/tests/test_semantic_memory.py` (new file)

**Test Cases**:

1. **Memory Creation with Embeddings**

   - Test `upsert()` creates new memory with embedding
   - Verify embedding is generated and stored
   - Verify category is stored correctly
   - Verify confidence score defaults to 1.0

2. **Retrieval Tests**

   - Test `retrieve()` with various queries
   - Verify similarity scores are returned
   - Test with different `top_k` values
   - Verify results are ranked by similarity

3. **Deduplication Tests**

   - Test adding similar fact (>0.95 similarity) updates existing
   - Test adding different fact creates new memory
   - Verify confidence is updated (max of old and new)
   - Test deduplication across different categories

4. **Category Filtering**

   - Test filtering by `MemoryCategory.PREFERENCE`
   - Test filtering by `MemoryCategory.FACT`
   - Test filtering by `MemoryCategory.CONTEXT`
   - Test filtering by `MemoryCategory.ENTITY`
   - Verify only matching category results returned

5. **Confidence Filtering**

   - Test `min_confidence` filter in `retrieve()`
   - Verify only memories above threshold returned
   - Test with various confidence values (0.3, 0.5, 0.7, 0.9)

6. **Update and Delete**

   - Test `update()` modifies content and regenerates embedding
   - Test `update()` modifies confidence without regenerating embedding
   - Test `delete()` removes memory
   - Test `delete()` returns False for non-existent memory

7. **Edge Cases**

   - Test empty query handling
   - Test invalid category handling
   - Test very low similarity threshold
   - Test user_id isolation (memories from different users don't interfere)

### 3. Verify Method Signatures Match Ticket

**Current vs Ticket**:

| Method | Ticket Signature | Current Implementation | Action |

|--------|-----------------|------------------------|--------|

| `upsert` | `category: MemoryCategory` | `category: str = "fact"` | ✅ Update to enum |

| `upsert` | Returns `uuid.UUID` | Returns `str` | ⚠️ Keep as `str` (consistent with codebase) |

| `retrieve` | `category_filter: MemoryCategory` | `filters: Dict` | ✅ Add convenience parameter |

| `retrieve` | `min_confidence: float` | `filters: Dict` | ✅ Already supported via filters |

| `update_memory` | `memory_id: uuid.UUID` | `memory_id: str` | ⚠️ Keep as `str` (consistent) |

**Decision**: Keep return types as `str` for consistency with existing codebase patterns.

### 4. Enhance retrieve() Method

**File**: `app/services/memory/semantic.py`

Add convenience parameters to match ticket signature more closely:

```python
async def retrieve(
    self,
    query: str,
    db: AsyncSession,
    top_k: int = 5,
    category_filter: Optional[MemoryCategory] = None,  # NEW
    min_confidence: float = 0.5,  # NEW
    filters: Optional[Dict[str, Any]] = None  # Keep for backward compatibility
) -> List[Dict[str, Any]]:
```

### 5. Add Integration with MemoryManager

**File**: `app/services/memory/memory_manager.py`

Verify `MemoryManager.get_context()` properly uses semantic memory:

- Line 154: Already calls `self.semantic.retrieve()`
- Ensure it passes correct parameters
- Verify results are formatted correctly

### 6. Database Index Verification

**File**: `app/models/memory.py`

Verify indexes are properly created:

- ✅ HNSW index on embedding (line 77-83)
- ✅ Index on category (line 75)
- ✅ Index on user_id (line 74)

**Action**: Verify indexes exist in database migration.

## Testing Strategy

### Unit Tests

- Test each method in isolation
- Mock database session where possible
- Test edge cases and error handling

### Integration Tests

- Test with real database (use test database)
- Test vector similarity search performance
- Test deduplication accuracy

### Performance Tests

- Verify retrieval <100ms (p95) as per target
- Test with large datasets (1000+ memories)
- Verify HNSW index is being used

## Success Criteria

- [ ] SemanticMemory uses MemoryCategory enum
- [ ] All core methods implemented and tested
- [ ] Deduplication prevents redundant facts (>0.95 similarity)
- [ ] Category filtering works for all categories
- [ ] Confidence filtering works correctly
- [ ] Memory extraction from conversations works (basic implementation)
- [ ] Source conversation tracking implemented
- [ ] Batch upsert operations tested and working
- [ ] Error handling tested (embedding failures, DB errors)
- [ ] Metadata filtering works correctly
- [ ] Memory statistics method implemented
- [ ] All tests passing (unit + integration)
- [ ] Performance targets met (<100ms retrieval)
- [ ] Database indexes verified and optimized
- [ ] Documentation updated with usage examples
- [ ] Code follows existing patterns and style

## Files to Modify

1. `app/services/memory/semantic.py` - Update to use enum, enhance retrieve()
2. `margot-backend/tests/test_semantic_memory.py` - Create comprehensive tests
3. `app/services/memory/types.py` - Verify MemoryCategory enum is complete

## Estimated Effort

- Enum updates: 30 minutes
- Test implementation: 2-3 hours
- Integration testing: 1 hour
- Performance verification: 30 minutes
- **Total: 4-5 hours** (matches ticket estimate)