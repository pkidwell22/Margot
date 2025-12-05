Deep Research V2: Knowledge Sources Integration
Ticket ID: deep-research-v2-knowledge-sources
Priority: High
Estimated Effort: 2-3 days
Dependencies: Deep Research V2 operational (✅ complete)

Overview
Expand Deep Research V2's source diversity by integrating 6 authoritative knowledge APIs. This gives researcher agents access to encyclopedic facts, academic preprints, medical literature, technical Q&A, current news, and computational knowledge—dramatically improving research quality and source credibility.
Current State

Deep Research V2 uses: web_search (Firecrawl), Scholar Gateway (peer-reviewed papers)
Limited to general web results + academic papers
No encyclopedic baseline, no technical community knowledge, no computational verification

Target State

6 new knowledge sources integrated as tools for researcher agents
Smart source routing based on query characteristics
Unified response format for seamless agent consumption
Source credibility tiers mapped to existing 4-tier system


API Specifications
1. Wikipedia API
Purpose: Encyclopedic background, established facts, definitions, context
Endpoints:
# Search for articles
GET https://en.wikipedia.org/w/rest.php/v1/search/page?q={query}&limit={n}

# Get article summary (intro paragraph)
GET https://en.wikipedia.org/api/rest_v1/page/summary/{title}

# Get full article extract
GET https://en.wikipedia.org/w/api.php?action=query&format=json&prop=extracts&titles={title}&explaintext=1
Requirements:

User-Agent header required (e.g., Margot/1.0 ([REDACTED_EMAIL]))
Rate limit: 200 req/s (extremely generous)
No authentication needed

Response Schema (summary endpoint):
json{
  "title": "Quantum computing",
  "extract": "A quantum computer is a computer that exploits quantum mechanical phenomena...",
  "description": "Computation using quantum phenomena",
  "content_urls": {
    "desktop": "https://en.wikipedia.org/wiki/Quantum_computing"
  }
}
```

**Credibility Tier**: 2 (Reputable secondary source)

---

### 2. arXiv API

**Purpose**: CS/Physics/Math/Quantitative Biology preprints, cutting-edge research

**Endpoint**:
```
GET http://export.arxiv.org/api/query?search_query={query}&start=0&max_results={n}
```

**Query Syntax**:
```
# Search by title
search_query=ti:quantum+computing

# Search by abstract
search_query=abs:machine+learning

# Search by author
search_query=au:hinton

# Combined (AND)
search_query=ti:transformer+AND+abs:attention

# Category filter
search_query=cat:cs.AI+AND+ti:language+models
Categories (relevant subset):

cs.AI - Artificial Intelligence
cs.LG - Machine Learning
cs.CL - Computation and Language
cs.CV - Computer Vision
physics.* - Physics (all)
math.* - Mathematics (all)
q-bio.* - Quantitative Biology
stat.ML - Machine Learning (Statistics)

Requirements:

Rate limit: 1 request per 3 seconds (strict!)
Response format: Atom XML (requires parsing)
No authentication needed

Response Schema (parsed):
json{
  "id": "http://arxiv.org/abs/2301.00001v1",
  "title": "Attention Is All You Need",
  "authors": ["Ashish Vaswani", "Noam Shazeer", "..."],
  "summary": "The dominant sequence transduction models...",
  "published": "2017-06-12T17:57:34Z",
  "pdf_url": "http://arxiv.org/pdf/2301.00001v1",
  "categories": ["cs.CL", "cs.LG"]
}
```

**Credibility Tier**: 1 (Primary research, though not peer-reviewed)

---

### 3. PubMed API (E-utilities)

**Purpose**: Medical, biomedical, life sciences research (peer-reviewed)

**Endpoints**:
```
# Search for article IDs
GET https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi?db=pubmed&term={query}&retmax={n}&retmode=json

# Fetch article details
GET https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi?db=pubmed&id={ids}&retmode=xml

# Get summaries (faster, less detail)
GET https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esummary.fcgi?db=pubmed&id={ids}&retmode=json
```

**Query Syntax**:
```
# Basic search
term=covid+vaccine+efficacy

# Field-specific
term=cancer[Title]+AND+immunotherapy[Abstract]

# Date range
term=diabetes&mindate=2023/01/01&maxdate=2024/12/31

# MeSH terms (controlled vocabulary)
term="Machine Learning"[MeSH]
Requirements:

Rate limit: 3 req/s without API key, 10 req/s with key
API key: Free from NCBI (recommended)
Environment variable: NCBI_API_KEY

Response Schema (esummary):
json{
  "result": {
    "12345678": {
      "uid": "12345678",
      "pubdate": "2024 Jan",
      "title": "Efficacy of mRNA vaccines...",
      "authors": [{"name": "Smith J"}, {"name": "Jones A"}],
      "source": "Nature Medicine",
      "doi": "10.1038/s41591-024-00001-1"
    }
  }
}
```

**Credibility Tier**: 1 (Primary peer-reviewed source)

---

### 4. Stack Exchange API

**Purpose**: Technical Q&A, programming solutions, expert community answers

**Endpoints**:
```
# Search questions
GET https://api.stackexchange.com/2.3/search/advanced?site={site}&q={query}&pagesize={n}&filter=withbody

# Get answers for a question
GET https://api.stackexchange.com/2.3/questions/{ids}/answers?site={site}&order=desc&sort=votes&filter=withbody
Sites (relevant):

stackoverflow - Programming
serverfault - System administration
superuser - General computing
askubuntu - Ubuntu/Linux
dba.stackexchange - Databases
security.stackexchange - InfoSec
stats.stackexchange - Statistics/ML

Requirements:

Rate limit: 300 requests/day without key, 10,000/day with key
API key: Free registration at https://stackapps.com/
Environment variable: STACKEXCHANGE_API_KEY
Responses are gzip compressed by default

Response Schema:
json{
  "items": [
    {
      "question_id": 12345,
      "title": "How to implement attention mechanism in PyTorch?",
      "body": "<p>I'm trying to implement...</p>",
      "score": 156,
      "answer_count": 8,
      "accepted_answer_id": 12346,
      "tags": ["python", "pytorch", "deep-learning"],
      "link": "https://stackoverflow.com/questions/12345"
    }
  ],
  "quota_remaining": 298
}
```

**Credibility Tier**: 3 (Community source, but with voting/reputation system)

---

### 5. NewsAPI

**Purpose**: Current events, breaking news, recent developments

**Endpoint**:
```
# Search everything
GET https://newsapi.org/v2/everything?q={query}&from={date}&sortBy=relevancy&pageSize={n}&apiKey={key}

# Top headlines
GET https://newsapi.org/v2/top-headlines?q={query}&country=us&apiKey={key}
Parameters:

q: Keywords (supports AND/OR/NOT, phrases in quotes)
from/to: Date range (ISO 8601)
sortBy: relevancy, popularity, publishedAt
language: en, es, fr, etc.
domains: Limit to specific sources (comma-separated)

Requirements:

Rate limit: 100 requests/day (free tier)
API key: Required (free at https://newsapi.org/)
Environment variable: NEWSAPI_KEY
Free tier: 1 month historical data only

Response Schema:
json{
  "status": "ok",
  "totalResults": 254,
  "articles": [
    {
      "source": {"id": "bbc-news", "name": "BBC News"},
      "author": "Jane Smith",
      "title": "Major breakthrough in quantum computing",
      "description": "Scientists announce...",
      "url": "https://bbc.com/news/...",
      "publishedAt": "2024-11-20T10:30:00Z",
      "content": "Full article text (truncated to 200 chars on free tier)..."
    }
  ]
}
```

**Credibility Tier**: 2 (Reputable news, varies by source)

---

### 6. Wolfram Alpha API

**Purpose**: Computational facts, calculations, data lookups, unit conversions

**Endpoints**:
```
# Short answers (simple facts)
GET https://api.wolframalpha.com/v1/result?appid={key}&i={query}

# Full results (structured data)
GET https://api.wolframalpha.com/v2/query?appid={key}&input={query}&format=plaintext&output=json
```

**Query Examples**:
```
# Mathematical
i=integral of sin(x)

# Factual
i=population of France

# Computational
i=convert 100 USD to EUR

# Scientific
i=atomic weight of carbon

# Statistical
i=average height of adult male
Requirements:

Rate limit: 2,000 requests/month (free tier)
API key: Required (free at https://products.wolframalpha.com/api/)
Environment variable: WOLFRAM_ALPHA_APP_ID

Response Schema (full query):
json{
  "queryresult": {
    "success": true,
    "pods": [
      {
        "title": "Result",
        "subpods": [
          {
            "plaintext": "42",
            "img": {"src": "...", "alt": "42"}
          }
        ]
      },
      {
        "title": "Number name",
        "subpods": [{"plaintext": "forty-two"}]
      }
    ]
  }
}
```

**Credibility Tier**: 1 (Computational/factual primary source)

---

## Architecture Design

### Directory Structure
```
app/services/deep_research_v2/
├── knowledge_sources/
│   ├── __init__.py           # Exports all clients
│   ├── base.py               # Abstract base class
│   ├── wikipedia.py          # Wikipedia client
│   ├── arxiv.py              # arXiv client
│   ├── pubmed.py             # PubMed client
│   ├── stackexchange.py      # Stack Exchange client
│   ├── newsapi.py            # NewsAPI client
│   ├── wolfram.py            # Wolfram Alpha client
│   └── router.py             # Smart source selection
Base Class
python# app/services/deep_research_v2/knowledge_sources/base.py

from abc import ABC, abstractmethod
from typing import Optional
from pydantic import BaseModel
from enum import Enum

class CredibilityTier(Enum):
    PRIMARY = 1        # Official docs, research papers, computational facts
    REPUTABLE = 2      # Expert blogs, reputable news, Wikipedia
    COMMUNITY = 3      # Forums, Stack Exchange, user content
    UNRELIABLE = 4     # Unknown sources, suspected bias

class KnowledgeResult(BaseModel):
    """Unified result format for all knowledge sources"""
    source: str                    # "wikipedia", "arxiv", etc.
    title: str
    content: str                   # Main text/summary
    url: str
    credibility_tier: CredibilityTier
    published_date: Optional[str] = None
    authors: Optional[list[str]] = None
    metadata: dict = {}            # Source-specific extra data

class KnowledgeSource(ABC):
    """Abstract base class for knowledge source clients"""
    
    name: str
    credibility_tier: CredibilityTier
    rate_limit_delay: float = 0.0  # Seconds between requests
    
    @abstractmethod
    async def search(self, query: str, max_results: int = 5) -> list[KnowledgeResult]:
        """Search for relevant content"""
        pass
    
    @abstractmethod
    async def get_article(self, identifier: str) -> Optional[KnowledgeResult]:
        """Get specific article by ID/title"""
        pass
    
    async def _respect_rate_limit(self):
        """Sleep if rate limiting required"""
        if self.rate_limit_delay > 0:
            await asyncio.sleep(self.rate_limit_delay)
Source Router
python# app/services/deep_research_v2/knowledge_sources/router.py

from typing import Optional
from .base import KnowledgeSource, KnowledgeResult

class KnowledgeSourceRouter:
    """Intelligently routes queries to appropriate knowledge sources"""
    
    def __init__(self):
        self.sources: dict[str, KnowledgeSource] = {}
        self._register_sources()
    
    def _register_sources(self):
        """Initialize all available sources"""
        from .wikipedia import WikipediaSource
        from .arxiv import ArxivSource
        from .pubmed import PubMedSource
        from .stackexchange import StackExchangeSource
        from .newsapi import NewsAPISource
        from .wolfram import WolframAlphaSource
        
        self.sources = {
            "wikipedia": WikipediaSource(),
            "arxiv": ArxivSource(),
            "pubmed": PubMedSource(),
            "stackexchange": StackExchangeSource(),
            "newsapi": NewsAPISource(),
            "wolfram": WolframAlphaSource(),
        }
    
    def select_sources(self, query: str, angle: str) -> list[str]:
        """Select appropriate sources based on query characteristics"""
        selected = []
        query_lower = query.lower()
        angle_lower = angle.lower()
        
        # Wikipedia: Almost always useful for background
        selected.append("wikipedia")
        
        # arXiv: Technical/scientific/CS topics
        if any(kw in query_lower for kw in [
            "algorithm", "neural", "machine learning", "ai", "quantum",
            "physics", "mathematics", "model", "architecture", "transformer",
            "optimization", "theory", "proof", "computational"
        ]):
            selected.append("arxiv")
        
        # PubMed: Medical/health/biology topics
        if any(kw in query_lower for kw in [
            "medical", "health", "disease", "drug", "treatment", "clinical",
            "patient", "cancer", "therapy", "vaccine", "symptom", "diagnosis",
            "biology", "genetic", "protein", "cell"
        ]):
            selected.append("pubmed")
        
        # Stack Exchange: Programming/technical how-to
        if any(kw in query_lower for kw in [
            "how to", "implement", "code", "programming", "error", "bug",
            "python", "javascript", "database", "api", "framework", "library",
            "best practice", "performance", "optimize"
        ]):
            selected.append("stackexchange")
        
        # NewsAPI: Current events, recent developments
        if any(kw in query_lower for kw in [
            "latest", "recent", "news", "announced", "launched", "update",
            "2024", "2025", "today", "yesterday", "this week", "breaking"
        ]) or "current" in angle_lower:
            selected.append("newsapi")
        
        # Wolfram Alpha: Facts, calculations, data lookups
        if any(kw in query_lower for kw in [
            "calculate", "convert", "population", "distance", "formula",
            "how many", "how much", "what is the", "average", "statistics",
            "percentage", "ratio", "unit"
        ]):
            selected.append("wolfram")
        
        return selected
    
    async def query_sources(
        self, 
        query: str, 
        sources: list[str],
        max_results_per_source: int = 3
    ) -> list[KnowledgeResult]:
        """Query multiple sources and aggregate results"""
        results = []
        
        for source_name in sources:
            if source_name not in self.sources:
                continue
            
            source = self.sources[source_name]
            try:
                source_results = await source.search(query, max_results_per_source)
                results.extend(source_results)
            except Exception as e:
                logger.warning(f"[KNOWLEDGE] {source_name} query failed: {e}")
        
        return results
Tool Integration
Add new tools to researcher agents in researcher_agent.py:
python# New tools for researcher agents

KNOWLEDGE_TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "lookup_wikipedia",
            "description": "Search Wikipedia for encyclopedic background, definitions, and established facts. Best for: general knowledge, historical context, concept explanations.",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "Search query or article title"
                    },
                    "max_results": {
                        "type": "integer",
                        "description": "Maximum results to return (1-5)",
                        "default": 3
                    }
                },
                "required": ["query"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "search_arxiv",
            "description": "Search arXiv for academic preprints in CS, physics, math, and quantitative sciences. Best for: cutting-edge research, technical papers, algorithms.",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "Search query (supports ti:, abs:, au: prefixes)"
                    },
                    "category": {
                        "type": "string",
                        "description": "arXiv category filter (e.g., cs.AI, cs.LG, physics.gen-ph)",
                        "default": None
                    },
                    "max_results": {
                        "type": "integer",
                        "description": "Maximum results (1-10)",
                        "default": 5
                    }
                },
                "required": ["query"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "search_pubmed",
            "description": "Search PubMed for peer-reviewed medical and biomedical research. Best for: health topics, clinical studies, drug research, biology.",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "Search query (supports [Title], [Abstract], [MeSH] field tags)"
                    },
                    "max_results": {
                        "type": "integer",
                        "description": "Maximum results (1-10)",
                        "default": 5
                    }
                },
                "required": ["query"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "search_stackexchange",
            "description": "Search Stack Exchange network for technical Q&A and programming solutions. Best for: code examples, debugging, best practices, how-to guides.",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "Search query"
                    },
                    "site": {
                        "type": "string",
                        "description": "Stack Exchange site (stackoverflow, serverfault, stats.stackexchange, etc.)",
                        "default": "stackoverflow"
                    },
                    "max_results": {
                        "type": "integer",
                        "description": "Maximum results (1-10)",
                        "default": 5
                    }
                },
                "required": ["query"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "search_news",
            "description": "Search NewsAPI for current events and recent news articles. Best for: breaking news, recent developments, current affairs.",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "Search query (supports AND/OR/NOT, phrases in quotes)"
                    },
                    "days_back": {
                        "type": "integer",
                        "description": "How many days back to search (max 30 on free tier)",
                        "default": 7
                    },
                    "max_results": {
                        "type": "integer",
                        "description": "Maximum results (1-10)",
                        "default": 5
                    }
                },
                "required": ["query"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "query_wolfram",
            "description": "Query Wolfram Alpha for computational facts, calculations, and data lookups. Best for: math, statistics, unit conversions, factual data.",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "Natural language query or calculation"
                    }
                },
                "required": ["query"]
            }
        }
    }
]

Environment Variables
Add to .env:
bash# Knowledge Source API Keys
NCBI_API_KEY=your_ncbi_api_key_here          # PubMed (free from NCBI)
STACKEXCHANGE_API_KEY=your_key_here          # Stack Exchange (free from stackapps.com)
NEWSAPI_KEY=your_newsapi_key_here            # NewsAPI (free tier)
WOLFRAM_ALPHA_APP_ID=your_app_id_here        # Wolfram Alpha (free tier)

# Optional: Rate limiting overrides
ARXIV_RATE_LIMIT_SECONDS=3.0                 # Default: 3 seconds between requests
Add to app/config.py:
python# Knowledge Source Configuration
ncbi_api_key: Optional[str] = None
stackexchange_api_key: Optional[str] = None
newsapi_key: Optional[str] = None
wolfram_alpha_app_id: Optional[str] = None
arxiv_rate_limit: float = 3.0

Implementation Phases
Phase 1: Foundation (Day 1)

Create base classes (base.py)

KnowledgeResult Pydantic model
CredibilityTier enum
KnowledgeSource abstract base class


Implement Wikipedia client (wikipedia.py)

Search endpoint
Summary endpoint
No auth required, easiest to test


Implement arXiv client (arxiv.py)

XML parsing with feedparser or xml.etree
Rate limiting (3 second delay)
Category filtering


Basic router (router.py)

Source registration
Simple keyword-based selection



Phase 2: Medical & Technical (Day 1-2)

Implement PubMed client (pubmed.py)

Two-step: esearch → efetch/esummary
API key handling
XML response parsing


Implement Stack Exchange client (stackexchange.py)

Search with body filter
Multi-site support
Gzip response handling
HTML stripping from body



Phase 3: News & Computational (Day 2)

Implement NewsAPI client (newsapi.py)

Date range handling
Source filtering
Graceful handling of 100/day limit


Implement Wolfram Alpha client (wolfram.py)

Short answer endpoint (quick facts)
Full query endpoint (detailed results)
Pod parsing



Phase 4: Integration (Day 2-3)

Update researcher_agent.py

Add 6 new tool definitions
Implement tool execution handlers
Update system prompt with source guidance


Update source_assessor.py

Add credibility mappings for new sources
Update tier assignment logic


Update config.py

Add new environment variables
Add source enable/disable flags



Phase 5: Testing & Refinement (Day 3)

Unit tests for each client

Mock API responses
Rate limiting verification
Error handling


Integration tests

Full research flow with new sources
Source selection accuracy
Credibility tier assignment


Manual validation

Test queries across all domains
Verify source diversity in reports
Check citation formatting




Success Criteria

All 6 sources operational: Each client successfully retrieves and parses results
Smart routing works: Technical queries use Stack Exchange/arXiv, medical queries use PubMed, etc.
Rate limits respected: arXiv 3s delay, NewsAPI 100/day tracking
Credibility properly assigned: Tier 1 for arXiv/PubMed/Wolfram, Tier 2 for Wikipedia/News, Tier 3 for Stack Exchange
Graceful degradation: Missing API keys or failed sources don't crash research
Unified format: All results follow KnowledgeResult schema
Performance maintained: Total research time still within 90-180 seconds


Testing Queries
QueryExpected Sources"What is quantum computing?"Wikipedia, arXiv"COVID-19 vaccine efficacy studies"Wikipedia, PubMed, NewsAPI"How to implement attention mechanism in PyTorch"Wikipedia, arXiv, Stack Exchange"Latest developments in AI regulation 2024"Wikipedia, NewsAPI"Population of Japan vs China"Wikipedia, Wolfram Alpha"Best practices for PostgreSQL indexing"Wikipedia, Stack Exchange"mRNA vaccine mechanism of action"Wikipedia, PubMed

Rollback Plan
If issues arise:

Each source can be individually disabled via config flag
Researcher agents fall back to web_search + Scholar Gateway
No database changes required (stateless clients)


Files to Create/Modify
New Files:

app/services/deep_research_v2/knowledge_sources/__init__.py
app/services/deep_research_v2/knowledge_sources/base.py
app/services/deep_research_v2/knowledge_sources/wikipedia.py
app/services/deep_research_v2/knowledge_sources/arxiv.py
app/services/deep_research_v2/knowledge_sources/pubmed.py
app/services/deep_research_v2/knowledge_sources/stackexchange.py
app/services/deep_research_v2/knowledge_sources/newsapi.py
app/services/deep_research_v2/knowledge_sources/wolfram.py
app/services/deep_research_v2/knowledge_sources/router.py
tests/test_knowledge_sources.py

Modified Files:

app/services/deep_research_v2/researcher_agent.py - Add tools
app/services/deep_research_v2/source_assessor.py - Add credibility mappings
app/services/deep_research_v2/config.py - Add source configs
app/config.py - Add API key configs
.env - Add API keys
requirements.txt - Add feedparser for arXiv XML