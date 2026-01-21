# Margot

**Intelligent AI Desktop Assistant** - A multi-agent system with advanced memory, tool calling, and creative generation capabilities.

## Overview

Margot is a sophisticated AI assistant built on a multi-agent architecture with a Mem0-inspired memory system. It combines the power of multiple AI models with local file operations, web search, Google Cloud integrations, and creative generation capabilities.

```
┌─────────────────────────────────────────────────────────────┐
│                    Coordinator Agent                         │
│              (Grok 4.1 Fast via OpenRouter)                  │
│                                                              │
│  • ReAct loop orchestration (max 15 iterations)              │
│  • Tool routing and execution                                │
│  • Context assembly from memory layers                       │
│  • 2M token context window                                   │
└──────────────────┬──────────────────────────────────────────┘
                   │
       ┌───────────┼───────────────────────────────────┐
       │           │                                   │
┌──────▼─────┐ ┌───▼────────────┐ ┌────────────────────▼─────┐
│  Memory    │ │ Tool Services  │ │  Specialized Subagents   │
│  Manager   │ │                │ │                          │
│            │ │ • Web Search   │ │  • Light Research V2     │
│ • Short    │ │ • File Ops     │ │  • Deep Research V2      │
│ • Semantic │ │ • GitHub       │ │  • Nano Banana (Images)  │
│ • Episodic │ │ • Google Cloud │ │  • Veo 3.1 (Video)       │
│ • Procedur │ │ • Voice TTS    │ │  • Freya (Coding)        │
└────────────┘ └────────────────┘ └──────────────────────────┘
```

## Features

### Core Capabilities
- **Multi-Agent Architecture** - Coordinator agent orchestrates specialized subagents
- **Advanced Memory System** - 4-layer memory (short-term, semantic, episodic, procedural)
- **Tool Calling** - 30+ tools including web search, file operations, and cloud integrations
- **Parallel Execution** - Concurrent tool calls for 30-50% faster responses

### Creative Generation
- **Nano Banana** - AI image generation, editing, and blending (Gemini 3 Pro)
- **Veo 3.1** - AI video generation with native audio (Google Veo 3.1)
  - Text-to-video (up to 1080p, 8 seconds)
  - Image-to-video animation
  - Frame interpolation

### Integrations
- **Web Search** - Real-time information via Firecrawl
- **Desktop Commander** - Local file system operations
- **GitHub** - Repository operations via MCP
- **Google Cloud** - GA4, Search Console, Gmail, Drive, Sheets
- **Voice** - Text-to-speech via ElevenLabs

### Research Tiers
Two research modes for different needs:

**Light Research V2** (~$0.01/query, 30-90s)
- Subtopic-based pipeline: Planning → Research → Synthesis
- Query decomposition into 2-4 focused subtopics
- Parallel research with granular progress events
- Automatic report formatting via `to_markdown()`

**Deep Research V2** (~$0.016/query, 90-180s)
- 4 independent researchers with dynamic angle assignment
- Qualifying questions for ambiguous queries
- Cross-pollination between agents
- Required criticism searches and source credibility assessment

```
Light Research V2:
Query → Planning → [Subtopic 1] → Synthesis → Cited Report
                   [Subtopic 2]
                   [Subtopic N]

Deep Research V2:
Query → Qualifying Qs → [Researcher 1] → Cross-Pollination → Synthesis
                        [Researcher 2]
                        [Researcher 3]
                        [Researcher 4]
```

### Coding Assistant
- **Freya** - Specialized coding subagent with RAG-enhanced best practices
- Code generation, refactoring, debugging, and test writing
- Powered by MiniMax-M2 (128K context)

## Tech Stack

### Backend
- **Framework**: FastAPI (Python 3.9+)
- **Database**: PostgreSQL with pgvector
- **AI Models**:
  - Grok 4.1 Fast (Coordinator) - FREE via OpenRouter
  - Gemini 3 Pro Image (Nano Banana)
  - Veo 3.1 (Video Generation)
  - MiniMax-M2 (Freya Coding)
- **Embeddings**: OpenAI text-embedding-3-small

### Frontend
- **Framework**: React 18 + TypeScript
- **Build**: Vite
- **Desktop**: Tauri (Rust-based)
- **Styling**: CSS with custom design system
- **Icons**: Lucide React

## Getting Started

### Prerequisites
- Python 3.9+
- Node.js 18+
- PostgreSQL 15+ with pgvector extension
- Rust (for Tauri desktop builds)

### Backend Setup

```bash
cd margot-backend

# Create virtual environment
python -m venv venv
source venv/bin/activate  # or `venv\Scripts\activate` on Windows

# Install dependencies
pip install -r requirements.txt

# Set up environment variables
cp .env.example .env
# Edit .env with your API keys

# Run database migrations
alembic upgrade head

# Start server
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

### Frontend Setup

```bash
cd margot-ui

# Install dependencies
npm install

# Start development server
npm run dev

# Or build for production
npm run build
```

### Desktop App (Tauri)

```bash
cd margot-ui

# Development
npm run tauri dev

# Build
npm run tauri build
```

## Configuration

Create a `.env` file in `margot-backend/` with:

```bash
# Required
OPENROUTER_API_KEY=your_openrouter_key
GOOGLE_AI_STUDIO_API_KEY=your_google_ai_key
DATABASE_URL=postgresql://user:pass@localhost:5432/margot

# Optional - Additional Features
ELEVENLABS_API_KEY=your_elevenlabs_key
FIRECRAWL_API_KEY=your_firecrawl_key
GITHUB_TOKEN=your_github_token
```

## Project Structure

```
Margot/
├── margot-backend/          # FastAPI backend
│   ├── app/
│   │   ├── routers/         # API endpoints
│   │   ├── services/        # Business logic
│   │   │   ├── memory/      # Memory system
│   │   │   ├── light_research/  # Light Research V2
│   │   │   ├── deep_research/   # Deep Research V2
│   │   │   ├── image_service.py
│   │   │   └── video_service.py
│   │   ├── mcp/             # MCP tool clients
│   │   └── models/          # Data models
│   ├── prompts/             # System prompts
│   ├── alembic/             # Database migrations
│   └── tests/
│
├── margot-ui/               # React + Tauri frontend
│   ├── src/
│   │   ├── components/      # React components
│   │   ├── hooks/           # Custom hooks
│   │   └── types.ts         # TypeScript types
│   └── src-tauri/           # Tauri (Rust) code
│
├── agents.md                # Detailed architecture docs
└── README.md
```

## API Endpoints

### Chat
- `POST /api/chat/completions` - Main chat endpoint (SSE streaming)
- `POST /api/chat/coding` - Freya coding mode

### Images (Nano Banana)
- `POST /api/images/generate` - Generate images
- `POST /api/images/edit` - Edit existing images
- `POST /api/images/blend` - Blend multiple images

### Conversations
- `GET /api/chat/conversations` - List conversations
- `GET /api/chat/conversations/{id}` - Get conversation details

### Health
- `GET /api/health` - Health check

## Memory System

Margot uses a 4-layer memory architecture inspired by Mem0:

| Layer | Purpose | Storage | Retention |
|-------|---------|---------|-----------|
| **Short-Term** | Current conversation | PostgreSQL | Session |
| **Semantic** | Facts & preferences | PostgreSQL + pgvector | Persistent |
| **Episodic** | Conversation summaries | PostgreSQL + pgvector | Persistent |
| **Procedural** | Workflows & patterns | PostgreSQL + pgvector | Persistent |

## Models & Pricing

| Model | Use Case | Cost |
|-------|----------|------|
| Grok 4.1 Fast | Coordinator | FREE |
| Gemini 3 Pro Image | Image Generation | $0.139-0.240/image |
| Veo 3.1 | Video Generation | $0.35-0.50/video |
| MiniMax-M2 | Coding (Freya) | ~$0.003/task |
| text-embedding-3-small | Embeddings | $0.02/1M tokens |

## Documentation

- **[agents.md](./agents.md)** - Complete architecture documentation
- **[deep-research/README.md](./deep-research/README.md)** - Deep Research system documentation
- **[margot-backend/MODEL_CONFIGURATION.md](./margot-backend/MODEL_CONFIGURATION.md)** - Model configuration guide

## License

Private project - All rights reserved.

---

Built with Claude Code
