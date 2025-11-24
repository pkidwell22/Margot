# Ticket 005: Best Practices Corpus Ingestion

**Status**: 🟡 Not Started  
**Priority**: P2 - Medium  
**Effort**: 3-4 days  
**Dependencies**: Ticket 001 (RAG Foundation)  
**Updated**: 2025-11-23

---

## Objective

Populate the RAG system with a comprehensive corpus of coding best practices, patterns, and domain knowledge that will inform the Coding Subagent's code generation.

---

## Business Value

- **Quality Baseline**: Ensure consistent, high-quality code from day one
- **Knowledge Codification**: Capture Margot's existing patterns and standards
- **Continuous Learning**: Foundation for extracting patterns from successful tasks
- **Customization**: User-specific practices evolve over time
- **Reusability**: Practices benefit all future coding tasks

---

## Corpus Sources

### 1. Curated Best Practices (Manual)

**Priority**: P0 (Must have)

Create markdown documents in structured directories:

```
margot-backend/best-practices/
├── software-engineering/
│   ├── solid-principles.md
│   ├── dry-kiss.md
│   ├── error-handling.md
│   ├── logging.md
│   └── code-organization.md
├── frontend/
│   ├── react-patterns.md
│   ├── hooks-best-practices.md
│   ├── state-management.md
│   ├── component-design.md
│   ├── accessibility.md
│   └── tailwind-patterns.md
├── backend/
│   ├── fastapi-patterns.md
│   ├── async-programming.md
│   ├── database-operations.md
│   ├── api-design.md
│   └── authentication.md
├── testing/
│   ├── unit-testing.md
│   ├── integration-testing.md
│   ├── test-organization.md
│   └── mocking.md
├── security/
│   ├── owasp-top-10.md
│   ├── input-validation.md
│   ├── authentication-security.md
│   └── secure-coding.md
└── performance/
    ├── caching.md
    ├── optimization.md
    ├── profiling.md
    └── database-performance.md
```

**Example Document** (`react-patterns.md`):

```markdown
---
title: React Component Patterns
category: react_patterns
language: typescript
framework: react
confidence: 1.0
---

# React Component Patterns

## Custom Hooks for Logic Separation

Extract complex component logic into reusable custom hooks.

**Benefits**:
- Cleaner components (presentation focus)
- Testable logic in isolation
- Reusable across components

**Pattern**:
```typescript
// Custom hook
function useUserData(userId: string) {
  const [user, setUser] = useState(null);
  const [loading, setLoading] = useState(true);
  
  useEffect(() => {
    fetchUser(userId).then(setUser).finally(() => setLoading(false));
  }, [userId]);
  
  return { user, loading };
}

// Component usage
function UserProfile({ userId }: Props) {
  const { user, loading } = useUserData(userId);
  
  if (loading) return <Spinner />;
  return <div>{user.name}</div>;
}
```

**When to Use**:
- Complex state management
- Side effects (API calls, subscriptions)
- Reusable logic across components

## Component Composition over Prop Drilling

Use composition and context for deeply nested data.

**Anti-Pattern** (Prop Drilling):
```typescript
function App() {
  const user = useAuth();
  return <Layout user={user}><Page user={user} /></Layout>;
}
```

**Better** (Context):
```typescript
function App() {
  const user = useAuth();
  return (
    <UserContext.Provider value={user}>
      <Layout><Page /></Layout>
    </UserContext.Provider>
  );
}
```

## Controlled Components for Forms

Always use controlled components for form inputs.

**Pattern**:
```typescript
function LoginForm() {
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  
  return (
    <form onSubmit={handleSubmit}>
      <input 
        value={email} 
        onChange={(e) => setEmail(e.target.value)}
      />
      <input 
        type="password"
        value={password}
        onChange={(e) => setPassword(e.target.value)}
      />
    </form>
  );
}
```

**Benefits**:
- Single source of truth
- Easy validation
- Predictable behavior
```

### 2. Extract from Margot Codebase

**Priority**: P1 (Should have)

Analyze existing Margot code to extract proven patterns:

**Targets**:
- `margot-backend/app/services/` - Service patterns
- `margot-backend/app/routers/` - API endpoint patterns
- `margot-backend/app/models/` - Pydantic model patterns
- `margot-ui/src/components/` - React component patterns
- `margot-ui/src/hooks/` - Custom hooks patterns

**Extraction Script**:

```python
# File: scripts/extract_patterns.py

import os
import ast
from pathlib import Path
from typing import List, Dict
import asyncpg

async def extract_function_patterns(file_path: str) -> List[Dict]:
    """Extract function patterns from Python file"""
    patterns = []
    
    with open(file_path) as f:
        tree = ast.parse(f.read())
    
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef):
            # Extract function signature, docstring, decorators
            pattern = {
                'name': node.name,
                'file': file_path,
                'docstring': ast.get_docstring(node),
                'decorators': [d.id for d in node.decorator_list 
                              if isinstance(d, ast.Name)],
                'is_async': isinstance(node, ast.AsyncFunctionDef)
            }
            
            # Identify patterns
            if 'async' in pattern['decorators'] or pattern['is_async']:
                pattern['category'] = 'async_patterns'
            elif any('test' in d for d in pattern['decorators']):
                pattern['category'] = 'testing'
            elif 'router' in file_path:
                pattern['category'] = 'fastapi_patterns'
            
            patterns.append(pattern)
    
    return patterns

async def extract_react_patterns(file_path: str) -> List[Dict]:
    """Extract React component patterns from TypeScript"""
    # Simple regex-based extraction (or use TypeScript parser)
    patterns = []
    
    with open(file_path) as f:
        content = f.read()
    
    # Extract custom hooks
    if 'use' in content and 'useState' in content:
        patterns.append({
            'file': file_path,
            'category': 'react_patterns',
            'type': 'custom_hook',
            'language': 'typescript',
            'framework': 'react'
        })
    
    return patterns

async def ingest_extracted_patterns(db: asyncpg.Connection):
    """
    Extract patterns from Margot codebase and ingest into RAG.
    """
    from app.services.coding_rag import CodingRAGSystem
    from app.models.coding_practice import CodingPracticeCreate, PracticeCategory
    
    rag = CodingRAGSystem()
    
    # Python backend patterns
    backend_dir = Path('margot-backend/app')
    python_files = list(backend_dir.rglob('*.py'))
    
    for file_path in python_files:
        patterns = await extract_function_patterns(str(file_path))
        
        for pattern in patterns:
            if not pattern.get('docstring'):
                continue
            
            practice = CodingPracticeCreate(
                user_id=None,  # Global
                category=PracticeCategory(pattern.get('category', 'backend_patterns')),
                title=f"Pattern: {pattern['name']}",
                content=f"From {pattern['file']}\n\n{pattern['docstring']}",
                language='python',
                framework='fastapi',
                confidence=0.8,
                metadata={
                    'source': 'margot_codebase',
                    'file': pattern['file'],
                    'extracted_at': datetime.now().isoformat()
                }
            )
            
            await rag.upsert_practice(db, practice)
    
    # TypeScript frontend patterns
    frontend_dir = Path('margot-ui/src')
    ts_files = list(frontend_dir.rglob('*.tsx')) + list(frontend_dir.rglob('*.ts'))
    
    for file_path in ts_files:
        patterns = await extract_react_patterns(str(file_path))
        
        for pattern in patterns:
            # Create practice from pattern
            # Similar to Python above
            pass
    
    print(f"Extracted and ingested patterns from Margot codebase")
```

### 3. LLM-Generated Practices

**Priority**: P2 (Nice to have)

Use Grok 4.1 Fast to generate comprehensive best practices:

```python
# File: scripts/generate_practices.py

async def generate_practice_from_topic(
    topic: str,
    category: PracticeCategory,
    language: str,
    framework: Optional[str] = None
) -> str:
    """
    Use LLM to generate comprehensive best practice document.
    """
    from app.services.llm_service import LLMService
    
    llm = LLMService()
    
    prompt = f"""Generate a comprehensive best practices guide for: {topic}

Context:
- Category: {category}
- Language: {language}
- Framework: {framework or 'N/A'}

Structure:
1. Overview (what is this pattern/practice)
2. Benefits (why use it)
3. Code Examples (2-3 concrete examples)
4. When to Use (specific scenarios)
5. Common Pitfalls (what to avoid)
6. Related Patterns (connections to other practices)

Format: Markdown with code blocks.
Style: Concise, practical, with real examples.
Length: 300-500 words."""
    
    response = await llm.get_completion(
        messages=[{"role": "user", "content": prompt}],
        model="x-ai/grok-4.1-fast",
        temperature=0.7,
        max_tokens=2000
    )
    
    return response.choices[0].message.content

# Topics to generate
TOPICS = [
    ("Error Handling in FastAPI", PracticeCategory.ERROR_HANDLING, "python", "fastapi"),
    ("React Performance Optimization", PracticeCategory.PERFORMANCE, "typescript", "react"),
    ("SQL Query Optimization", PracticeCategory.DATABASE_PATTERNS, "sql", None),
    # ... 50+ more topics
]

async def generate_all_practices(db: asyncpg.Connection):
    """Generate practices for all topics"""
    from app.services.coding_rag import CodingRAGSystem
    from app.models.coding_practice import CodingPracticeCreate
    
    rag = CodingRAGSystem()
    
    for topic, category, language, framework in TOPICS:
        print(f"Generating practice: {topic}")
        
        content = await generate_practice_from_topic(topic, category, language, framework)
        
        practice = CodingPracticeCreate(
            user_id=None,
            category=category,
            title=topic,
            content=content,
            language=language,
            framework=framework,
            confidence=0.9,
            metadata={
                'source': 'llm_generated',
                'model': 'grok-4.1-fast',
                'generated_at': datetime.now().isoformat()
            }
        )
        
        await rag.upsert_practice(db, practice)
        
        # Rate limit
        await asyncio.sleep(1)
```

---

## Implementation Steps

### Phase 1: Create Directory Structure

```bash
cd margot-backend
mkdir -p best-practices/{software-engineering,frontend,backend,testing,security,performance}
```

### Phase 2: Write Initial Practices (Manual)

**Priority Order** (write 20-30 documents):

1. **React Patterns** (5 docs):
   - Custom hooks
   - Component composition
   - State management (Zustand)
   - Performance optimization
   - Error boundaries

2. **FastAPI Patterns** (5 docs):
   - Async operations
   - Dependency injection
   - Error handling
   - Pydantic models
   - API versioning

3. **Testing** (4 docs):
   - Unit testing (pytest)
   - Integration testing
   - Mocking strategies
   - Test organization

4. **Database** (3 docs):
   - asyncpg patterns
   - Query optimization
   - Migration best practices

5. **Security** (3 docs):
   - Input validation
   - Authentication patterns
   - SQL injection prevention

### Phase 3: Ingestion Script

**File**: `scripts/ingest_practices.py`

```python
import asyncio
import asyncpg
from pathlib import Path
import yaml
import logging
from app.services.coding_rag import CodingRAGSystem
from app.models.coding_practice import CodingPracticeCreate, PracticeCategory
from app.config import settings

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

async def parse_practice_file(file_path: Path) -> CodingPracticeCreate:
    """
    Parse markdown file with YAML frontmatter.
    
    Format:
    ---
    title: Practice Title
    category: react_patterns
    language: typescript
    framework: react
    confidence: 1.0
    ---
    
    # Practice content...
    """
    with open(file_path) as f:
        content = f.read()
    
    # Split frontmatter and content
    parts = content.split('---\n', 2)
    if len(parts) < 3:
        raise ValueError(f"Invalid format: {file_path}")
    
    frontmatter = yaml.safe_load(parts[1])
    body = parts[2].strip()
    
    return CodingPracticeCreate(
        user_id=None,  # Global practice
        category=PracticeCategory(frontmatter['category']),
        title=frontmatter['title'],
        content=body,
        language=frontmatter.get('language'),
        framework=frontmatter.get('framework'),
        confidence=frontmatter.get('confidence', 1.0),
        metadata={
            'source': 'manual_curation',
            'file': str(file_path),
            'ingested_at': datetime.now().isoformat()
        }
    )

async def ingest_all_practices():
    """Ingest all practice files into database"""
    
    # Connect to database
    db = await asyncpg.connect(settings.database_url)
    rag = CodingRAGSystem()
    
    try:
        # Find all markdown files
        practices_dir = Path('margot-backend/best-practices')
        md_files = list(practices_dir.rglob('*.md'))
        
        logger.info(f"Found {len(md_files)} practice files")
        
        ingested = 0
        skipped = 0
        
        for file_path in md_files:
            try:
                practice = await parse_practice_file(file_path)
                practice_id = await rag.upsert_practice(db, practice)
                
                logger.info(f"✓ Ingested: {practice.title} ({practice_id})")
                ingested += 1
            
            except Exception as e:
                logger.error(f"✗ Failed: {file_path} - {e}")
                skipped += 1
        
        logger.info(f"\nIngestion complete:")
        logger.info(f"  Ingested: {ingested}")
        logger.info(f"  Skipped: {skipped}")
    
    finally:
        await db.close()

if __name__ == "__main__":
    asyncio.run(ingest_all_practices())
```

### Phase 4: Run Ingestion

```bash
# Ingest manual practices
python scripts/ingest_practices.py

# (Optional) Extract from codebase
python scripts/extract_patterns.py

# (Optional) Generate with LLM
python scripts/generate_practices.py
```

### Phase 5: Validation

```python
# File: scripts/validate_practices.py

async def validate_rag_system():
    """Validate that RAG system is working correctly"""
    
    db = await asyncpg.connect(settings.database_url)
    rag = CodingRAGSystem()
    
    # Test queries
    test_queries = [
        ("React state management", "react_patterns", "typescript"),
        ("FastAPI error handling", "error_handling", "python"),
        ("SQL optimization", "database_patterns", "sql"),
        ("Unit testing patterns", "testing", "python")
    ]
    
    for query, expected_category, expected_language in test_queries:
        request = PracticeSearchRequest(
            query=query,
            top_k=3
        )
        
        response = await rag.retrieve(db, request)
        
        assert len(response.practices) > 0, f"No results for: {query}"
        
        # Verify relevance
        top_practice = response.practices[0]
        assert top_practice.category.value == expected_category
        assert top_practice.language == expected_language
        
        print(f"✓ Query: {query}")
        print(f"  Top Result: {top_practice.title} (similarity: {top_practice.similarity:.2f})")
    
    await db.close()
    print("\n✓ All validation tests passed!")

if __name__ == "__main__":
    asyncio.run(validate_rag_system())
```

---

## Initial Corpus Checklist

### Must-Have Practices (20 minimum)

**React/Frontend** (6):
- [ ] Custom Hooks Pattern
- [ ] Component Composition
- [ ] State Management with Zustand
- [ ] Error Boundaries
- [ ] Accessibility Basics
- [ ] Tailwind Design Patterns

**FastAPI/Backend** (6):
- [ ] Async Operations
- [ ] Dependency Injection
- [ ] Error Handling
- [ ] Pydantic Models
- [ ] API Endpoint Design
- [ ] Database Connection Patterns

**Testing** (4):
- [ ] pytest Basics
- [ ] Async Test Patterns
- [ ] Mocking with pytest-mock
- [ ] Integration Test Structure

**Security** (2):
- [ ] Input Validation
- [ ] Authentication Best Practices

**Database** (2):
- [ ] asyncpg Patterns
- [ ] Query Optimization

### Nice-to-Have Practices (10+)

- [ ] Performance Optimization
- [ ] Caching Strategies
- [ ] Logging Best Practices
- [ ] Git Workflow
- [ ] CI/CD Patterns
- [ ] Code Review Guidelines
- [ ] Documentation Standards
- [ ] SOLID Principles
- [ ] Design Patterns
- [ ] Microservices Communication

---

## Success Criteria

✅ **Corpus Size**:
- Minimum 20 practices ingested
- All major categories covered
- Mix of languages (Python, TypeScript, SQL)

✅ **Quality**:
- Each practice has clear examples
- Frontmatter metadata complete
- No parsing errors

✅ **RAG Functionality**:
- Semantic search returns relevant results
- Top result has >0.7 similarity for exact queries
- Category filters working
- Language filters working

✅ **Validation**:
- All test queries return results
- Results match expected categories
- Confidence scores reasonable

✅ **Documentation**:
- Ingestion script documented
- Practice format documented
- Example practices provided

---

## Maintenance Plan

### Weekly (Automated)
```bash
# Re-ingest practices (updates only)
python scripts/ingest_practices.py
```

### Monthly (Manual Review)
- Review practice usage metrics
- Identify gaps (unused categories)
- Update low-performing practices
- Add new practices based on feedback

### Continuous (Automated)
- Extract patterns from successful coding tasks
- Track practice effectiveness (success_rate)
- Decay unused practices (confidence)

---

## Example Practice Templates

Templates provided in:
- `best-practices/_templates/react-pattern-template.md`
- `best-practices/_templates/fastapi-pattern-template.md`
- `best-practices/_templates/testing-pattern-template.md`

---

## Rollback Plan

```bash
# Clear all practices
psql $DATABASE_URL -c "TRUNCATE TABLE coding_practices CASCADE;"

# Re-run ingestion with previous version
git checkout HEAD~1 -- best-practices/
python scripts/ingest_practices.py
```

---

## Next Steps

After completing this ticket:
- **Ticket 006**: End-to-end testing with real corpus
- Monitor which practices are most/least used
- Iterate on content based on usage patterns
- Add user-contributed practices (community feature)