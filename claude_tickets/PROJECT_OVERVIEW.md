# Margot: Project Overview and Roadmap

## Vision

Margot is a production-grade AI desktop assistant that goes beyond existing solutions by offering:

1. **Multi-Model Orchestration**: gpt-oss-120b as coordinator routing tasks to specialized models (Claude, Kimi, etc.)
2. **Cutting-Edge Memory**: Multi-layered memory system (short-term, semantic, episodic, procedural)
3. **Deep Integrations**: Custom MCP servers for Google Cloud, Firecrawl, and system operations
4. **Consistent Personality**: Same experience regardless of underlying model
5. **Intelligent Workflows**: Complex multi-step workflows with automatic planning and execution

## Architecture Overview

```
┌─────────────────────────────────────────────────────────────┐
│                     Desktop Application                      │
│                  (Tauri or Electron - TBD)                  │
│                                                               │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐      │
│  │   Chat UI    │  │   Settings   │  │   Workflows  │      │
│  └──────────────┘  └──────────────┘  └──────────────┘      │
└─────────────────────────────────────────────────────────────┘
                           │
                           │ SSE Streaming / REST
                           ▼
┌─────────────────────────────────────────────────────────────┐
│                      FastAPI Backend                         │
│                                                               │
│  ┌──────────────────────────────────────────────────────┐  │
│  │              Personality System                       │  │
│  │    (Consistent tone across all models)               │  │
│  └──────────────────────────────────────────────────────┘  │
│                           │                                  │
│  ┌──────────────────────────────────────────────────────┐  │
│  │          Workflow Orchestrator                        │  │
│  │    (gpt-oss-120b plans and coordinates)              │  │
│  └──────────────────────────────────────────────────────┘  │
│                           │                                  │
│         ┌─────────────────┼─────────────────┐              │
│         │                 │                 │              │
│  ┌──────▼──────┐   ┌──────▼──────┐   ┌──────▼──────┐      │
│  │   LiteLLM   │   │   Memory    │   │  MCP Manager│      │
│  │  Provider   │   │   Manager   │   │   (Tools)   │      │
│  │  Abstraction│   │             │   │             │      │
│  └──────┬──────┘   └──────┬──────┘   └──────┬──────┘      │
│         │                 │                 │              │
└─────────┼─────────────────┼─────────────────┼──────────────┘
          │                 │                 │
          ▼                 ▼                 ▼
    ┌─────────┐      ┌──────────┐      ┌──────────┐
    │ Models  │      │PostgreSQL│      │   MCP    │
    │GPT-4/   │      │+pgvector │      │ Servers  │
    │Claude/  │      │          │      │          │
    │gpt-oss/ │      │ChromaDB  │      │Firecrawl │
    │Kimi     │      │          │      │Google    │
    └─────────┘      └──────────┘      │Cloud     │
                                        └──────────┘
```

## Technology Stack

### Frontend (Desktop App) - **DECISION: Tauri 2.0** ✅
- **Framework**: Tauri 2.0 (with Claude Code for Rust implementation)
- **UI**: React + TypeScript
- **Styling**: Tailwind CSS
- **State**: Zustand
- **Streaming**: EventSource (SSE)
- **Rationale**: 2MB bundle vs 85MB, 40MB memory vs 200MB, Claude Code eliminates Rust complexity

### Backend (API Server)
- **Framework**: FastAPI (Python 3.11+)
- **LLM Provider**: OpenRouter (400+ models via single API key)
- **Memory**: PostgreSQL + pgvector, ChromaDB for prototyping
- **Caching**: Redis (distributed rate limiting, semantic caching)
- **Tools**: FastMCP 2.0 for custom MCP servers
- **Rationale**: OpenRouter simpler than LiteLLM, focuses effort on orchestration logic

### Infrastructure
- **Streaming**: Server-Sent Events (SSE)
- **Observability**: Prometheus + Grafana, OpenTelemetry
- **Deployment**: Docker + Kubernetes for backend, notarization for desktop
- **CI/CD**: GitHub Actions with automated testing and deployment

## Development Phases

### Phase 0: Foundation (PRIORITY: P0)
**Goal**: Get core app running with basic functionality

**Tickets**:
- 00-arch-001: Choose Desktop Framework - ✅ COMPLETE (Decision: Tauri 2.0)
- 00-ui-001: Tauri Desktop Application Setup - 🟡 READY
- 00-backend-001: FastAPI Backend Setup with SSE - 🟡 READY
- 00-backend-002: OpenRouter Integration - 🔴 BLOCKED (needs backend-001)
- 00-backend-003: Firecrawl MCP Server - 🔴 BLOCKED (needs backend-001, backend-002)

**Deliverables**:
- Tauri desktop app with React UI (2MB bundle, <0.5s startup)
- FastAPI backend streaming responses via SSE
- OpenRouter integration with gpt-oss-120b, Claude, Kimi, etc.
- Web search capability via Firecrawl MCP server

**Success Criteria**:
- User can open Margot (Tauri app)
- User can send message and get streaming response
- Backend can switch between models via OpenRouter
- Web search works via Firecrawl

**Timeline**: 2-3 weeks (with Claude Code handling Rust complexity)

---

### Phase 1: Memory Systems (PRIORITY: P1)
**Goal**: Implement multi-layered memory architecture

**Tickets**:
- 01-memory-001: Multi-Layered Memory Architecture Design - 🟡 READY
- 01-memory-002: Semantic Memory Extraction (LLM-based)
- 01-memory-003: Episodic Summarization
- 01-memory-004: Procedural Workflow Learning

**Deliverables**:
- PostgreSQL schema with pgvector
- Short-term memory (conversation context)
- Semantic memory (facts, preferences)
- Episodic memory (conversation summaries)
- Procedural memory (skills, workflows)

**Success Criteria**:
- Margot remembers facts across conversations
- Relevant memories retrieved for context
- Past conversations searchable
- Workflows can be saved and reused

**Timeline**: 3-4 weeks

---

### Phase 2: MCP Integration (PRIORITY: P1)
**Goal**: Deep integrations with external services

**Tickets**:
- 02-mcp-001: MCP Manager (stdio/HTTP transport)
- 02-mcp-002: Google Cloud MCP Server - 🟡 READY
- 02-mcp-003: System Tools MCP Server (filesystem, scripts)
- 02-mcp-004: Apple Music MCP Server (optional)

**Deliverables**:
- Google Analytics integration
- Google Search Console integration
- Google Merchant Center integration
- System automation capabilities
- Optional: Apple Music playlist management

**Success Criteria**:
- Can analyze website performance
- Can check SEO rankings
- Can execute system commands
- Tools integrated with LLM

**Timeline**: 3-4 weeks

---

### Phase 3: Personality System (PRIORITY: P1)
**Goal**: Consistent personality across all models

**Tickets**:
- 03-personality-001: Consistent Personality System - 🔴 BLOCKED
- 03-personality-002: User Style Adaptation
- 03-personality-003: Personality Configuration UI

**Deliverables**:
- System prompt builder with personality
- Response post-processor for consistency
- Model-specific adapters
- User style learning

**Success Criteria**:
- Margot feels like "Margot" on all models
- Tone consistent across conversations
- Adapts to user communication style
- Personality configurable

**Timeline**: 2-3 weeks

---

### Phase 4: Intelligent Workflows (PRIORITY: P2)
**Goal**: Complex multi-step workflow orchestration

**Tickets**:
- 04-workflows-001: Intelligent Workflow Orchestration - 🔴 BLOCKED
- 04-workflows-002: Common Workflow Templates
- 04-workflows-003: Workflow Persistence & History
- 04-workflows-004: Visual Workflow Builder (optional)

**Deliverables**:
- Workflow planning with gpt-oss-120b
- Model routing to specialists
- Dependency resolution
- Pre-built workflow templates
- Workflow execution history

**Success Criteria**:
- Can execute multi-step research workflows
- Can analyze and report on website performance
- Can create content with research → draft → edit
- Workflows saved for reuse

**Timeline**: 3-4 weeks

---

### Phase 5: UI/UX Polish (PRIORITY: P2)
**Goal**: Production-quality user experience

**Tickets**:
- 05-ui-001: Glass Effects and Native Integration
- 05-ui-002: Dark Mode and Theme System
- 05-ui-003: Menu Bar Integration
- 05-ui-004: Keyboard Shortcuts
- 05-ui-005: Settings and Configuration UI
- 05-ui-006: Workflow Monitoring Dashboard

**Deliverables**:
- Native macOS look and feel
- Glass/vibrancy effects
- Dark mode support
- Menu bar quick access
- Comprehensive settings
- Real-time workflow progress

**Success Criteria**:
- App feels native on macOS
- Keyboard shortcuts work
- Settings easy to configure
- Beautiful, polished UI

**Timeline**: 2-3 weeks

---

### Phase 6: Production Readiness (PRIORITY: P2)
**Goal**: Production deployment and monitoring

**Tickets**:
- 06-prod-001: Comprehensive Observability
- 06-prod-002: Error Handling and Recovery
- 06-prod-003: Cost Monitoring and Optimization
- 06-prod-004: Security Hardening
- 06-prod-005: Automated Testing Suite
- 06-prod-006: Documentation and User Guides
- 06-prod-007: Notarization and Distribution

**Deliverables**:
- Prometheus + Grafana dashboards
- Cost tracking per user/model
- Security best practices implemented
- Comprehensive test suite
- User documentation
- Notarized .dmg for distribution

**Success Criteria**:
- Full observability stack
- Cost under control
- Security audit passed
- 80%+ test coverage
- Ready for users

**Timeline**: 3-4 weeks

## Immediate Next Steps (Week 1)

### Day 1: Framework & Project Setup
- [x] **Framework Decision** (00-arch-001): **Tauri 2.0** ✅
- [ ] **Tauri Setup**: Use Claude Code to generate Tauri project
  ```
  "Create a Tauri 2.0 project called Margot with React, TypeScript, 
   Tailwind, Zustand, and basic chat interface"
  ```
- [ ] **Ticket**: 00-ui-001 (4-6 hours with Claude Code)

### Day 2-3: Backend Foundation
- [ ] Set up FastAPI project structure
- [ ] Implement SSE streaming endpoint
- [ ] Configure CORS and middleware
- [ ] Test streaming with curl
- [ ] **Ticket**: 00-backend-001 (6-8 hours)

### Day 4-5: LLM Integration
- [ ] Sign up for OpenRouter API key
- [ ] Configure OpenRouter in FastAPI
- [ ] Test streaming with gpt-4o-mini (fast/cheap)
- [ ] Test with Claude 3.5 Sonnet
- [ ] Verify model switching works
- [ ] **Ticket**: 00-backend-002 (4-6 hours)

### Day 6-7: Web Search
- [ ] Sign up for Firecrawl API
- [ ] Build FastMCP server with search/scrape tools
- [ ] Integrate with main backend
- [ ] Test tool calling with LLM
- [ ] **Ticket**: 00-backend-003 (10-16 hours)

### Week 2: Integration & Polish
- [ ] Connect Tauri frontend to FastAPI backend
- [ ] End-to-end testing: UI → Backend → LLM → Tools
- [ ] Menu bar integration
- [ ] Glass effects on macOS
- [ ] Basic error handling

## Key Design Decisions

### 1. Desktop Framework: Tauri 2.0 ✅
**Decision**: Use Tauri 2.0 with Claude Code for Rust implementation.

**Rationale**:
- Claude Code eliminates Rust learning curve (AI writes the Rust)
- 40x smaller bundle: 2MB vs 85MB
- 6x better memory: 40MB vs 200MB  
- 2-4x faster startup: <0.5s vs 1-2s
- Superior security model with compile-time capabilities
- Direct distribution strategy - no App Store constraints

**Alternative Considered**: Electron (rejected due to bundle size, memory usage)

### 2. LLM Provider: OpenRouter ✅
**Decision**: Use OpenRouter instead of LiteLLM for provider abstraction.

**Rationale**:
- Single API key (vs managing OpenAI, Anthropic, Google, custom endpoints)
- Simpler than LiteLLM (uses OpenAI SDK directly)
- 400+ models including gpt-oss-120b, Kimi, Claude, GPT-4
- Managed infrastructure (they handle fallbacks, rate limits)
- ~15ms routing overhead (negligible)
- One invoice, simpler billing
- No YC startup dependency

**Alternative Considered**: LiteLLM (rejected due to added complexity)

### 3. Model Orchestration Strategy
**Decision**: Use gpt-oss-120b as coordinator for planning and routing, not for all tasks.

**Rationale**: 
- gpt-oss-120b excels at reasoning and planning
- Claude better for creative writing
- Kimi specialized for certain tasks
- Cost optimization by using appropriate model for task

### 4. Memory Architecture
**Decision**: Multi-layered (short-term, semantic, episodic, procedural) inspired by Mem0.

**Rationale**:
- 26% accuracy improvement over simple memory
- 91% lower latency vs OpenAI memory
- More sophisticated than append-only logs
- Better retrieval through vector embeddings

### 5. MCP Custom Servers
**Decision**: Build custom MCP servers wrapping APIs, not use pre-built ones.

**Rationale**:
- Direct control over API interactions
- Optimized for specific use cases
- Better error handling
- Custom authentication patterns

### 6. Streaming Protocol
**Decision**: Server-Sent Events (SSE) over WebSockets.

**Rationale**:
- Simpler than WebSockets
- Native browser support
- Better for one-way streaming
- Easier load balancing

## Success Metrics

### Technical Metrics
- **TTFT**: \u003c500ms (time to first token)
- **TPS**: \u003e20 tokens/second
- **Memory Retrieval**: \u003c100ms (p95)
- **Workflow Planning**: \u003c5 seconds
- **Test Coverage**: \u003e80%

### User Experience Metrics
- **Startup Time**: \u003c1 second
- **Memory Usage**: \u003c100MB idle
- **Response Quality**: \u003e85% user satisfaction
- **Personality Consistency**: \u003c10% variation across models

### Business Metrics
- **Cost per Request**: Target \u003c$0.05 average
- **Cache Hit Rate**: \u003e60%
- **Error Rate**: \u003c1%
- **User Retention**: \u003e70% weekly active

## Risk Mitigation

### Technical Risks
1. **Model API Reliability**: 
   - Mitigation: Fallback chains, circuit breakers, retries
   
2. **Cost Overruns**:
   - Mitigation: Request batching, caching, cheap models for simple tasks
   
3. **Memory System Complexity**:
   - Mitigation: Incremental rollout, extensive testing, fallback to simple memory
   
4. **MCP Server Stability**:
   - Mitigation: Error handling, timeouts, health checks

### Development Risks
1. **Rust Learning Curve** (if Tauri):
   - Mitigation: Start with Electron, migrate later OR invest in Rust training
   
2. **Scope Creep**:
   - Mitigation: Strict phase-by-phase approach, MVP first
   
3. **Integration Complexity**:
   - Mitigation: Comprehensive testing, staged rollout

## Resources Required

### Development Team
- 1-2 Backend Engineers (Python, FastAPI)
- 1 Frontend Engineer (React, TypeScript, optionally Rust)
- 0.5 DevOps/Infrastructure (Docker, K8s, monitoring)
- 0.5 UI/UX Designer (macOS design patterns)

### External Services
- OpenAI API (GPT-4, embeddings)
- Anthropic API (Claude)
- Google Cloud Platform (APIs, compute)
- Firecrawl API
- Database hosting (PostgreSQL, Redis)
- Monitoring (Datadog or Grafana Cloud)

### Estimated Costs (Monthly)
- LLM API calls: $500-2000 (depends on usage)
- Firecrawl: $50-200
- Google Cloud: $100-500
- Database hosting: $50-100
- Monitoring: $50-100
- **Total**: $750-2900/month

## Next Actions

1. **Read architectural guide** thoroughly (completed)
2. **Review all Phase 0 tickets** to understand immediate work
3. **Set up development environment**
   - Python 3.11+ with FastAPI
   - Node.js for frontend
   - PostgreSQL + Redis locally
   - API keys for LLM providers
4. **Start with 00-arch-001**: Framework decision
5. **Begin daily standups** to track progress

## Questions to Resolve

1. **Desktop Framework**: Tauri or Electron? (Ticket 00-arch-001)
2. **Initial Model Mix**: Which models to integrate first?
3. **Deployment Strategy**: Self-hosted or cloud-hosted backend?
4. **Monetization**: Free, freemium, or paid?
5. **Beta Testing**: When and with whom?

---

*Last Updated: 2025-11-09*  
*Project Start Date: TBD*  
*Estimated MVP Completion: 12-16 weeks*
