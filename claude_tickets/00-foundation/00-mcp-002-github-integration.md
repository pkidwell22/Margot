# 00-mcp-002: GitHub MCP Integration

**Status:** 🟡 READY  
**Priority:** HIGH  
**Effort:** 8-12 hours  
**Dependencies:** 00-backend-001 (FastAPI), 00-backend-002 (OpenRouter), 00-mcp-001 (Desktop Commander)

---

## Overview

Integrate GitHub MCP server to give Margot access to GitHub repositories - both your own and external repos. This enables Margot to analyze codebases, search for solutions to development problems, read documentation from repos, check issues/PRs, and learn from how others have solved similar problems.

**This turns Margot into a development research assistant** - combining Desktop Commander (local) with GitHub MCP (external) for comprehensive code intelligence.

---

## Why GitHub MCP?

**Without GitHub MCP:**
- Can only analyze local code (Desktop Commander)
- Can't search for solutions in other repos
- Can't check how popular libraries implement features
- Manual GitHub browsing for code examples

**With GitHub MCP:**
- ✅ Analyze any public GitHub repo
- ✅ Search for solutions across repos
- ✅ Read files from external repos
- ✅ Check issues/PRs for known problems
- ✅ Learn from how others solved similar problems
- ✅ Compare your approach to best practices

---

## Key Use Cases

### 1. Finding Solutions to Development Problems
```
User: "How do other projects handle MCP server reconnection logic?"

Margot workflow:
├─ GitHub MCP: search_repositories(query="MCP server reconnection")
├─ Find relevant repos (FastMCP, anthropic mcp servers)
├─ GitHub MCP: search_code(repo="...", query="reconnect")
├─ read_file for relevant implementations
├─ gpt-oss-120b analyzes approaches
└─ Summarize best practices with code examples
```

### 2. Analyzing Your Own Repos
```
User: "Analyze the Margot repo and suggest architectural improvements"

Margot workflow:
├─ GitHub MCP: get_file_contents(
│   repo="patrickkidwell/margot",
│   path="",  # root
│   recursive=true
│  )
├─ Build repo structure map
├─ gpt-oss-120b reviews architecture
├─ Compare to similar projects (Claude Desktop, etc.)
├─ Generate improvement recommendations
└─ Optionally apply via Desktop Commander edit_block
```

### 3. Documentation Deep-Dive
```
User: "Explain how FastMCP handles streaming responses"

Margot workflow:
├─ GitHub MCP: get_repo_contents("jlowin/fastmcp")
├─ Find relevant source files
├─ GitHub MCP: read_file for implementation
├─ GitHub MCP: read_file for docs/examples
├─ Claude generates comprehensive explanation
└─ Show code examples from the actual repo
```

### 4. Issue/PR Research
```
User: "Are there known issues with OpenRouter and tool calling?"

Margot workflow:
├─ GitHub MCP: search_issues(
│   query="openrouter tool calling",
│   state="all"
│  )
├─ Read relevant issues
├─ Check PR solutions
├─ gpt-oss-120b summarizes findings
└─ Suggest workarounds or alternative approaches
```

### 5. Comparative Analysis
```
User: "Compare our memory implementation to Mem0's approach"

Margot workflow:
├─ Desktop Commander: read Margot's memory code (local)
├─ GitHub MCP: read Mem0's implementation (external)
├─ gpt-oss-120b compares approaches
├─ Identify differences, pros/cons
└─ Suggest improvements
```

---

## Architecture

### GitHub MCP Server

**Official GitHub MCP Server** (TypeScript):
- Created by GitHub
- Full GitHub API coverage
- Supports OAuth for private repos
- Repository operations, file reading, search, issues, PRs

```
┌─────────────────────────────────────┐
│   Margot Backend (FastAPI)          │
│   - MCP Manager                     │
│   - Tool Registry                   │
└─────────────────────────────────────┘
            │
            │ stdio (JSON-RPC)
            ▼
┌─────────────────────────────────────┐
│   GitHub MCP Server (Node.js)       │
│   - GitHub API wrapper              │
│   - Repository operations           │
│   - File/directory reading          │
│   - Search across repos/code        │
│   - Issues/PRs                      │
└─────────────────────────────────────┘
            │
            │ HTTPS (GitHub API)
            ▼
┌─────────────────────────────────────┐
│   GitHub API                        │
└─────────────────────────────────────┘
```

---

## Available Tools

### Repository Operations
- `create_or_update_file` - Create/update files in repos
- `search_repositories` - Search for repos by query
- `create_repository` - Create new repos
- `get_file_contents` - Read file(s) from repo
- `push_files` - Batch file updates

### Code Search
- `search_code` - Search code across repos
- `search_issues` - Find issues by query
- `search_users` - Find users/organizations

### Repository Information
- `list_commits` - Get commit history
- `create_issue` - Create new issues
- `create_pull_request` - Create PRs
- `fork_repository` - Fork repos
- `create_branch` - Create branches

---

## Implementation

### 1. Install GitHub MCP Server

```bash
# Install GitHub's official MCP server
npm install -g @modelcontextprotocol/server-github

# Or install locally in your project
npm install @modelcontextprotocol/server-github
```

### 2. Configuration

```json
// github-mcp-config.json
{
  "mcpServers": {
    "github": {
      "command": "npx",
      "args": ["-y", "@modelcontextprotocol/server-github"],
      "env": {
        "GITHUB_PERSONAL_ACCESS_TOKEN": "${GITHUB_TOKEN}"
      }
    }
  }
}
```

**GitHub Token Setup:**
1. Go to GitHub Settings → Developer Settings → Personal Access Tokens
2. Generate token with scopes:
   - `repo` (for private repo access)
   - `public_repo` (for public repos)
   - `read:user` (for user info)
3. Store in environment: `export GITHUB_TOKEN=ghp_...`

### 3. Connect to GitHub MCP

```python
# app/services/mcp_manager.py

class MCPManager:
    async def connect_github(self):
        """Connect to GitHub MCP server"""
        
        process = await asyncio.create_subprocess_exec(
            'npx',
            '-y',
            '@modelcontextprotocol/server-github',
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            env={
                **os.environ,
                'GITHUB_PERSONAL_ACCESS_TOKEN': os.getenv('GITHUB_TOKEN')
            }
        )
        
        server = MCPServer(
            name="github",
            process=process,
            transport="stdio"
        )
        
        self.servers["github"] = server
        await self._initialize_server(server)
        return server
```

### 4. Tool Wrappers

```python
# app/services/github_service.py

class GitHubService:
    def __init__(self, mcp_manager: MCPManager):
        self.mcp = mcp_manager
    
    async def search_repos(
        self, 
        query: str, 
        limit: int = 10
    ) -> List[Dict]:
        """Search for repositories"""
        
        result = await self.mcp.call_tool(
            "github",
            "search_repositories",
            {
                "query": query,
                "page": 1,
                "perPage": limit
            }
        )
        
        return result.get("repositories", [])
    
    async def read_file(
        self,
        repo: str,  # "owner/repo"
        path: str,
        ref: str = "main"
    ) -> str:
        """Read a file from a repository"""
        
        result = await self.mcp.call_tool(
            "github",
            "get_file_contents",
            {
                "owner": repo.split("/")[0],
                "repo": repo.split("/")[1],
                "path": path,
                "ref": ref
            }
        )
        
        return result.get("content", "")
    
    async def search_code(
        self,
        query: str,
        repo: Optional[str] = None,
        language: Optional[str] = None,
        limit: int = 10
    ) -> List[Dict]:
        """Search code across repositories"""
        
        # Build GitHub search query
        search_parts = [query]
        if repo:
            search_parts.append(f"repo:{repo}")
        if language:
            search_parts.append(f"language:{language}")
        
        full_query = " ".join(search_parts)
        
        result = await self.mcp.call_tool(
            "github",
            "search_code",
            {
                "query": full_query,
                "page": 1,
                "perPage": limit
            }
        )
        
        return result.get("items", [])
    
    async def search_issues(
        self,
        query: str,
        repo: Optional[str] = None,
        state: str = "open",
        limit: int = 10
    ) -> List[Dict]:
        """Search issues/PRs"""
        
        search_parts = [query]
        if repo:
            search_parts.append(f"repo:{repo}")
        search_parts.append(f"state:{state}")
        
        full_query = " ".join(search_parts)
        
        result = await self.mcp.call_tool(
            "github",
            "search_issues",
            {
                "query": full_query,
                "page": 1,
                "perPage": limit
            }
        )
        
        return result.get("items", [])
    
    async def get_repo_structure(
        self,
        repo: str,
        ref: str = "main"
    ) -> Dict:
        """Get full repository structure"""
        
        result = await self.mcp.call_tool(
            "github",
            "get_file_contents",
            {
                "owner": repo.split("/")[0],
                "repo": repo.split("/")[1],
                "path": "",  # root
                "ref": ref
            }
        )
        
        return result
```

### 5. Orchestration Workflows

```python
# app/workflows/development_research.py

async def find_implementation_examples(
    feature: str,
    language: str = "python"
) -> Dict:
    """Find how others implemented a feature"""
    
    # 1. Search for relevant repos
    repos = await github_service.search_repos(
        query=f"{feature} {language}",
        limit=5
    )
    
    # 2. Search code in top repos
    code_examples = []
    for repo in repos[:3]:  # Top 3 repos
        results = await github_service.search_code(
            query=feature,
            repo=f"{repo['owner']}/{repo['name']}",
            language=language,
            limit=5
        )
        code_examples.extend(results)
    
    # 3. Read actual implementation files
    implementations = []
    for example in code_examples[:5]:  # Top 5 examples
        content = await github_service.read_file(
            repo=example["repository"]["full_name"],
            path=example["path"]
        )
        implementations.append({
            "repo": example["repository"]["full_name"],
            "path": example["path"],
            "code": content,
            "url": example["html_url"]
        })
    
    # 4. Analyze with gpt-oss-120b
    analysis = await llm_service.complete(
        model="openai/gpt-oss-120b",
        messages=[
            {
                "role": "system",
                "content": "Analyze these implementations and identify best practices."
            },
            {
                "role": "user",
                "content": f"Feature: {feature}\n\nImplementations:\n{json.dumps(implementations, indent=2)}"
            }
        ]
    )
    
    return {
        "repos_searched": len(repos),
        "examples_found": len(implementations),
        "implementations": implementations,
        "analysis": analysis["content"],
        "recommendations": "..."  # Extract from analysis
    }

async def compare_to_best_practices(
    local_file_path: str,
    feature_description: str
) -> Dict:
    """Compare local implementation to GitHub best practices"""
    
    # 1. Read local implementation (Desktop Commander)
    local_code = await desktop_commander.read_file(local_file_path)
    
    # 2. Find similar implementations on GitHub
    examples = await find_implementation_examples(
        feature=feature_description
    )
    
    # 3. Compare with Claude
    comparison = await llm_service.complete(
        model="anthropic/claude-3-5-sonnet",
        messages=[
            {
                "role": "system",
                "content": "Compare implementations and suggest improvements."
            },
            {
                "role": "user",
                "content": f"""
                Local Implementation:
                {local_code}
                
                Best Practices from GitHub:
                {json.dumps(examples['implementations'], indent=2)}
                
                Analyze and suggest improvements.
                """
            }
        ]
    )
    
    return {
        "local_file": local_file_path,
        "github_examples": examples,
        "comparison": comparison["content"],
        "suggested_improvements": "..."
    }

async def research_issue(
    problem_description: str,
    context: Optional[str] = None
) -> Dict:
    """Research a development problem across GitHub"""
    
    # 1. Search for related issues
    issues = await github_service.search_issues(
        query=problem_description,
        state="all",  # Include closed (solved) issues
        limit=10
    )
    
    # 2. Search for code solutions
    code_solutions = await github_service.search_code(
        query=problem_description,
        limit=10
    )
    
    # 3. Let gpt-oss-120b synthesize findings
    synthesis = await llm_service.complete(
        model="openai/gpt-oss-120b",
        messages=[
            {
                "role": "system",
                "content": "Synthesize solutions from GitHub issues and code."
            },
            {
                "role": "user",
                "content": f"""
                Problem: {problem_description}
                Context: {context or 'None'}
                
                Related Issues:
                {json.dumps(issues[:5], indent=2)}
                
                Code Solutions:
                {json.dumps(code_solutions[:5], indent=2)}
                
                Provide a comprehensive solution.
                """
            }
        ]
    )
    
    return {
        "problem": problem_description,
        "issues_found": len(issues),
        "code_examples_found": len(code_solutions),
        "synthesis": synthesis["content"],
        "relevant_links": [issue["html_url"] for issue in issues[:3]]
    }
```

---

## Example Margot Interactions

### Example 1: Finding Implementation Pattern
```
User: "How should I handle WebSocket reconnection in FastAPI?"

Margot (gpt-oss-120b coordinator):
├─ Plans: Search GitHub for FastAPI WebSocket examples
├─ GitHub MCP: search_code("websocket reconnection", language="python")
├─ GitHub MCP: read_file from top 3 repos
├─ Analyzes patterns across implementations
├─ Claude: Generates explanation + code example
└─ Response: "Here are 3 common patterns, with pros/cons..."
```

### Example 2: Debugging with Issues
```
User: "Getting weird behavior with OpenRouter streaming"

Margot:
├─ GitHub MCP: search_issues("openrouter streaming", state="all")
├─ Finds: 2 closed issues with solutions
├─ GitHub MCP: read issue comments for solutions
├─ Synthesizes the fix
└─ Response: "This is a known issue. Here's the workaround..."
```

### Example 3: Learning from Examples
```
User: "Show me examples of MCP servers with error handling"

Margot:
├─ GitHub MCP: search_repositories("MCP server")
├─ Identifies: FastMCP, Anthropic examples, community servers
├─ GitHub MCP: search_code("try except", repo="jlowin/fastmcp")
├─ Reads error handling code from multiple repos
├─ gpt-oss-120b: Analyzes patterns
└─ Response: "Here are 4 error handling patterns used in production MCP servers..."
```

---

## Testing Strategy

### Unit Tests
```python
@pytest.mark.asyncio
async def test_github_connection():
    """Test GitHub MCP connection"""
    manager = MCPManager()
    server = await manager.connect_github()
    
    assert server.name == "github"
    assert len(server.tools) > 0

@pytest.mark.asyncio
async def test_search_repos():
    """Test repository search"""
    result = await github_service.search_repos(
        query="fastapi websocket",
        limit=5
    )
    
    assert len(result) > 0
    assert "name" in result[0]
    assert "owner" in result[0]

@pytest.mark.asyncio
async def test_read_file():
    """Test reading file from repo"""
    content = await github_service.read_file(
        repo="tiangolo/fastapi",
        path="README.md"
    )
    
    assert "FastAPI" in content
```

### Integration Tests
```python
@pytest.mark.asyncio
async def test_find_implementation_workflow():
    """Test full implementation finding workflow"""
    
    result = await find_implementation_examples(
        feature="websocket reconnection",
        language="python"
    )
    
    assert result["repos_searched"] > 0
    assert result["examples_found"] > 0
    assert "analysis" in result
```

---

## Success Criteria

- [ ] GitHub MCP server connects successfully
- [ ] Can search for repositories
- [ ] Can read files from public repos
- [ ] Can search code across repos
- [ ] Can search issues/PRs
- [ ] Can read private repos (with token)
- [ ] Tools available to LLM via function calling
- [ ] End-to-end: Find implementation examples works
- [ ] End-to-end: Compare local vs GitHub best practices works
- [ ] End-to-end: Research development problem works

---

## Rate Limits & Considerations

**GitHub API Rate Limits:**
- Unauthenticated: 60 requests/hour
- Authenticated: 5,000 requests/hour
- Search API: 30 requests/minute

**Strategies:**
- Use authenticated requests (Personal Access Token)
- Cache repo structures and common queries
- Batch operations where possible
- Monitor rate limit headers
- Implement exponential backoff

**Privacy Considerations:**
- Token stored securely in environment
- Don't log token values
- Respect private repo access
- Be mindful of organization policies

---

## Future Enhancements

- [ ] GitHub GraphQL API for advanced queries
- [ ] PR/Issue creation via Margot
- [ ] Code review assistance
- [ ] Commit history analysis
- [ ] Dependency analysis across repos
- [ ] Automated PR suggestions
- [ ] GitHub Actions integration
- [ ] Gist integration for code snippets

---

## References

- GitHub MCP Server: https://github.com/modelcontextprotocol/servers/tree/main/src/github
- GitHub REST API: https://docs.github.com/en/rest
- MCP Protocol: https://spec.modelcontextprotocol.io/
- GitHub Token Setup: https://github.com/settings/tokens
