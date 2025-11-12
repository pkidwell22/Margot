# 00-backend-003: Firecrawl MCP Server - CLAUDE CODE IMPLEMENTATION GUIDE

**Status**: 🟡 READY TO START  
**Phase**: 00 - Foundation  
**Priority**: P0 - Critical for web search  
**Estimated Effort**: 10-16 hours  
**Assigned to**: Claude Code

---

## 🎯 MISSION

Build a Firecrawl MCP server that gives Margot web search and scraping capabilities. After completion, users should be able to ask "Search for X" and get web results.

---

## ⚠️ CRITICAL: Use OpenRouter NOT LiteLLM

**IMPORTANT:** The backend uses OpenRouter directly via the OpenAI SDK, NOT LiteLLM. 

**Current Architecture:**
```
User → Tauri UI → FastAPI Backend → OpenRouter API → gpt-oss-120b
                    ↓
                  Firecrawl MCP (this ticket)
```

---

## ✅ PRE-FLIGHT CHECKLIST

Before starting, verify:
- [ ] Backend running on port 8000
- [ ] OpenRouter integration working (test with curl)
- [ ] Python virtual environment at: `/Users/patrickkidwell/Desktop/Margot/margot-backend/venv`
- [ ] Firecrawl API key obtained (sign up at https://firecrawl.dev)

**Activate venv:**
```bash
cd /Users/patrickkidwell/Desktop/Margot/margot-backend
source venv/bin/activate
```

---

## 📋 STEP-BY-STEP IMPLEMENTATION

### STEP 1: Get Firecrawl API Key (5 minutes)

1. Go to https://firecrawl.dev
2. Sign up for free account (500 scrapes/month)
3. Navigate to Settings → API Keys
4. Create new API key
5. Copy the key (starts with `fc-`)

**Add to .env:**
```bash
cd /Users/patrickkidwell/Desktop/Margot/margot-backend
echo "FIRECRAWL_API_KEY=fc-your-key-here" >> .env
```

**Verification:**
```bash
grep FIRECRAWL_API_KEY .env
# Should output: FIRECRAWL_API_KEY=fc-...
```

---

### STEP 2: Install Dependencies (5 minutes)

**Update requirements.txt:**
```bash
cd /Users/patrickkidwell/Desktop/Margot/margot-backend
echo "fastmcp==2.0.0" >> requirements.txt
echo "tenacity==8.2.3" >> requirements.txt
pip install -r requirements.txt
```

**Verification:**
```bash
python -c "import fastmcp; import tenacity; print('✅ Dependencies installed')"
```

---

### STEP 3: Create MCP Directory Structure (2 minutes)

```bash
cd /Users/patrickkidwell/Desktop/Margot/margot-backend
mkdir -p app/mcp
touch app/mcp/__init__.py
```

**Expected structure:**
```
margot-backend/
└── app/
    ├── mcp/              ← NEW
    │   └── __init__.py   ← NEW
    ├── routers/
    ├── services/
    └── models/
```

---

### STEP 4: Create Firecrawl Client (30 minutes)

**File:** `/Users/patrickkidwell/Desktop/Margot/margot-backend/app/mcp/firecrawl_client.py`

```python
"""Async client for Firecrawl API"""
import httpx
from typing import Dict, Any
from tenacity import retry, stop_after_attempt, wait_exponential


class FirecrawlClient:
    """Firecrawl API client with retry logic and error handling"""
    
    def __init__(self, api_key: str):
        if not api_key or not api_key.startswith('fc-'):
            raise ValueError("Invalid Firecrawl API key")
        
        self.api_key = api_key
        self.base_url = "https://api.firecrawl.dev/v1"
        self.headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json"
        }
    
    @retry(stop=stop_after_attempt(3), wait=wait_exponential(min=2, max=10))
    async def search(
        self,
        query: str,
        num_results: int = 10,
    ) -> Dict[str, Any]:
        """
        Search the web using Firecrawl
        
        Returns:
            {"success": bool, "data": list, "error": str}
        """
        async with httpx.AsyncClient(timeout=30.0) as client:
            try:
                response = await client.post(
                    f"{self.base_url}/search",
                    headers=self.headers,
                    json={
                        "query": query,
                        "limit": min(num_results, 20),
                        "country": "us",
                        "lang": "en",
                    }
                )
                
                if response.status_code == 200:
                    data = response.json()
                    return {
                        "success": True,
                        "data": data.get("data", []),
                        "query": query,
                    }
                elif response.status_code == 429:
                    return {
                        "success": False,
                        "error": "Rate limited. Try again in 60 seconds.",
                        "retry_after": 60,
                    }
                elif response.status_code == 401:
                    return {
                        "success": False,
                        "error": "Invalid API key",
                    }
                else:
                    return {
                        "success": False,
                        "error": f"API error: {response.status_code}",
                    }
                    
            except httpx.TimeoutException:
                return {"success": False, "error": "Search timeout"}
            except Exception as e:
                return {"success": False, "error": str(e)}
    
    @retry(stop=stop_after_attempt(3), wait=wait_exponential(min=2, max=10))
    async def scrape(self, url: str) -> Dict[str, Any]:
        """
        Scrape a URL and return markdown
        
        Returns:
            {"success": bool, "data": dict, "error": str}
        """
        async with httpx.AsyncClient(timeout=60.0) as client:
            try:
                response = await client.post(
                    f"{self.base_url}/scrape",
                    headers=self.headers,
                    json={
                        "url": url,
                        "formats": ["markdown"],
                        "onlyMainContent": True,
                    }
                )
                
                if response.status_code == 200:
                    data = response.json()
                    return {
                        "success": True,
                        "data": data.get("data", {}),
                        "url": url,
                    }
                elif response.status_code == 429:
                    return {"success": False, "error": "Rate limited"}
                else:
                    return {"success": False, "error": f"Scrape failed: {response.status_code}"}
                    
            except httpx.TimeoutException:
                return {"success": False, "error": "Scrape timeout"}
            except Exception as e:
                return {"success": False, "error": str(e)}
```

**Test it:**
```bash
cd /Users/patrickkidwell/Desktop/Margot/margot-backend
source venv/bin/activate
python -c "from app.mcp.firecrawl_client import FirecrawlClient; print('✅ Client imported')"
```

---

### STEP 5: Create Firecrawl Service (45 minutes)

**File:** `/Users/patrickkidwell/Desktop/Margot/margot-backend/app/services/firecrawl_service.py`

```python
"""Firecrawl service for web search and scraping"""
from app.mcp.firecrawl_client import FirecrawlClient
from app.config import settings
from typing import Dict, Any, List
import logging

logger = logging.getLogger(__name__)


class FirecrawlService:
    """Service layer for Firecrawl operations"""
    
    def __init__(self):
        self.client = FirecrawlClient(settings.firecrawl_api_key)
    
    async def search_web(
        self,
        query: str,
        num_results: int = 10,
    ) -> Dict[str, Any]:
        """
        Search the web and return formatted results
        
        Args:
            query: Search query
            num_results: Number of results (1-20)
            
        Returns:
            {
                "success": bool,
                "results": [{"title": str, "url": str, "snippet": str}],
                "query": str,
                "error": str
            }
        """
        logger.info(f"Web search: {query} (limit: {num_results})")
        
        result = await self.client.search(query, num_results)
        
        if result["success"]:
            # Format results for LLM consumption
            formatted_results = []
            for item in result["data"]:
                formatted_results.append({
                    "title": item.get("title", "No title"),
                    "url": item.get("url", ""),
                    "snippet": item.get("description", "No description"),
                })
            
            logger.info(f"Search successful: {len(formatted_results)} results")
            return {
                "success": True,
                "results": formatted_results,
                "query": query,
                "num_results": len(formatted_results),
            }
        else:
            logger.error(f"Search failed: {result.get('error')}")
            return {
                "success": False,
                "error": result.get("error", "Unknown error"),
                "retry_after": result.get("retry_after"),
            }
    
    async def scrape_url(self, url: str) -> Dict[str, Any]:
        """
        Scrape a URL and return markdown content
        
        Args:
            url: URL to scrape
            
        Returns:
            {
                "success": bool,
                "title": str,
                "markdown": str,
                "url": str,
                "error": str
            }
        """
        logger.info(f"Scraping URL: {url}")
        
        result = await self.client.scrape(url)
        
        if result["success"]:
            data = result["data"]
            markdown = data.get("markdown", "")
            
            logger.info(f"Scrape successful: {len(markdown)} characters")
            return {
                "success": True,
                "title": data.get("metadata", {}).get("title", ""),
                "markdown": markdown,
                "url": url,
            }
        else:
            logger.error(f"Scrape failed: {result.get('error')}")
            return {
                "success": False,
                "error": result.get("error", "Unknown error"),
            }
```

---

### STEP 6: Add Config for Firecrawl (5 minutes)

**Edit:** `/Users/patrickkidwell/Desktop/Margot/margot-backend/app/config.py`

**Add this after openrouter_api_key:**
```python
    # Firecrawl Configuration
    firecrawl_api_key: str = ""
```

**Update .env:**
Already done in Step 1, but verify:
```bash
grep FIRECRAWL_API_KEY /Users/patrickkidwell/Desktop/Margot/margot-backend/.env
```

---

### STEP 7: Create Firecrawl Router (30 minutes)

**File:** `/Users/patrickkidwell/Desktop/Margot/margot-backend/app/routers/search.py`

```python
"""Search endpoints using Firecrawl"""
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from app.services.firecrawl_service import FirecrawlService
from typing import Optional

router = APIRouter(prefix="/search", tags=["search"])
firecrawl_service = FirecrawlService()


class SearchRequest(BaseModel):
    """Web search request"""
    query: str
    num_results: Optional[int] = 10


class ScrapeRequest(BaseModel):
    """URL scrape request"""
    url: str


@router.post("/web")
async def search_web(request: SearchRequest):
    """
    Search the web for information
    
    Example:
        POST /api/search/web
        {"query": "MCP servers", "num_results": 5}
    """
    result = await firecrawl_service.search_web(
        query=request.query,
        num_results=request.num_results
    )
    
    if result["success"]:
        return result
    else:
        raise HTTPException(
            status_code=500,
            detail=result.get("error", "Search failed")
        )


@router.post("/scrape")
async def scrape_url(request: ScrapeRequest):
    """
    Scrape content from a URL
    
    Example:
        POST /api/search/scrape
        {"url": "https://example.com"}
    """
    result = await firecrawl_service.scrape_url(request.url)
    
    if result["success"]:
        return result
    else:
        raise HTTPException(
            status_code=500,
            detail=result.get("error", "Scrape failed")
        )
```

---

### STEP 8: Register Search Router (5 minutes)

**Edit:** `/Users/patrickkidwell/Desktop/Margot/margot-backend/app/main.py`

**Add import:**
```python
from app.routers import health, chat, search  # Add 'search'
```

**Add router registration (after chat router):**
```python
app.include_router(search.router, prefix="/api", tags=["search"])
```

---

### STEP 9: Test Everything (20 minutes)

**Start backend:**
```bash
cd /Users/patrickkidwell/Desktop/Margot/margot-backend
source venv/bin/activate
python3 -m uvicorn app.main:app --reload
```

**Test search endpoint:**
```bash
curl -X POST http://localhost:8000/api/search/web \
  -H "Content-Type: application/json" \
  -d '{"query": "MCP Model Context Protocol", "num_results": 5}'
```

**Expected response:**
```json
{
  "success": true,
  "results": [
    {
      "title": "Model Context Protocol...",
      "url": "https://...",
      "snippet": "..."
    }
  ],
  "query": "MCP Model Context Protocol",
  "num_results": 5
}
```

**Test scrape endpoint:**
```bash
curl -X POST http://localhost:8000/api/search/scrape \
  -H "Content-Type: application/json" \
  -d '{"url": "https://www.anthropic.com"}'
```

**Check logs:**
Look for:
```
INFO: Web search: MCP Model Context Protocol (limit: 5)
INFO: Search successful: 5 results
```

---

## ✅ SUCCESS CRITERIA

- [ ] Firecrawl client can make API calls
- [ ] Search endpoint returns formatted results
- [ ] Scrape endpoint extracts markdown
- [ ] Error handling for rate limits
- [ ] Retry logic with exponential backoff
- [ ] Logging shows operations
- [ ] Tests pass with curl

---

## 🐛 TROUBLESHOOTING

### Issue: "Invalid API key"
**Fix:** Check `.env` has `FIRECRAWL_API_KEY=fc-...`
```bash
cat /Users/patrickkidwell/Desktop/Margot/margot-backend/.env | grep FIRECRAWL
```

### Issue: "Rate limited"
**Fix:** Firecrawl free tier: 500 scrapes/month, 60 req/min. Wait or upgrade.

### Issue: "Module not found: fastmcp"
**Fix:** 
```bash
source venv/bin/activate
pip install fastmcp==2.0.0 tenacity==8.2.3
```

### Issue: "Connection timeout"
**Fix:** Firecrawl might be slow. Increase timeout in client (already 30s for search, 60s for scrape).

---

## 📊 TESTING CHECKLIST

```bash
# 1. Test imports
python -c "from app.mcp.firecrawl_client import FirecrawlClient; print('✅')"
python -c "from app.services.firecrawl_service import FirecrawlService; print('✅')"

# 2. Test health endpoint (should still work)
curl http://localhost:8000/api/health

# 3. Test search
curl -X POST http://localhost:8000/api/search/web \
  -H "Content-Type: application/json" \
  -d '{"query": "AI assistants", "num_results": 3}'

# 4. Test scrape
curl -X POST http://localhost:8000/api/search/scrape \
  -H "Content-Type: application/json" \
  -d '{"url": "https://example.com"}'

# 5. Check logs show operations
# Should see: INFO: Web search: ... INFO: Search successful: ...
```

---

## 📝 COMPLETION CHECKLIST

When done, verify:
- [ ] All files created in correct locations
- [ ] Dependencies installed
- [ ] API key configured in .env
- [ ] Backend starts without errors
- [ ] Search endpoint works (curl test passes)
- [ ] Scrape endpoint works (curl test passes)
- [ ] Logs show successful operations
- [ ] No import errors
- [ ] Router registered in main.py

---

## 🎯 WHAT THIS ENABLES

After completion, Margot can:
- ✅ Search the web for current information
- ✅ Scrape and read webpage content
- ✅ Answer questions with up-to-date data
- ✅ Research topics beyond training data

**Next:** Frontend integration (Cursor ticket) to expose search in UI

---

## 📚 REFERENCES

- Firecrawl API: https://docs.firecrawl.dev/
- FastMCP: https://github.com/jlowin/fastmcp
- Tenacity: https://tenacity.readthedocs.io/
