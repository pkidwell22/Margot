# Margot Backend

AI Desktop Assistant Backend using FastAPI and OpenRouter.

## Setup

```bash
# Create virtual environment
python3.11 -m venv venv
source venv/bin/activate

# Install dependencies
pip install -r requirements.txt

# Copy environment template
cp .env.example .env
# Edit .env and add your OPENROUTER_API_KEY

# Run server
uvicorn app.main:app --reload
```

## API Endpoints

- `GET /health` - Health check
- `POST /api/chat/completions` - Chat completions (streaming or non-streaming)

## Environment Variables

- `OPENROUTER_API_KEY` - Your OpenRouter API key
- `COORDINATOR_MODEL` - Model for orchestration (default: openai/gpt-4o-mini)
- `DEBUG` - Enable debug mode (default: false)
