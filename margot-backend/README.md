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

# Run server (recommended: watch app/ only, avoids reload on traces/artifacts)
python run_dev.py

# Alternative direct uvicorn command (same watch exclusions)
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload --reload-dir app --reload-exclude "generated_skills/**" --reload-exclude "test-artifacts/**" --reload-exclude "browser_traces/**" --reload-exclude "terminal_logs/**" --reload-exclude "data/recording_sessions/**" --reload-exclude "app/services/browser_control/skills/**"
```

## API Endpoints

- `GET /health` - Health check
- `POST /api/chat/completions` - Chat completions (streaming or non-streaming)

## Environment Variables

- `OPENROUTER_API_KEY` - Your OpenRouter API key
- `COORDINATOR_MODEL` - Model for orchestration (default: openai/gpt-4o-mini)
- `DEBUG` - Enable debug mode (default: false)

## LOBSTER2 Quality Gates

Run eval scenarios and enforce stage-specific quality thresholds.

```bash
# Run evals for a stage
python scripts/run_lobster2_evals.py --stage-gate stage2 --seed 42

# Evaluate quality gate against the report
python scripts/run_lobster2_gates.py --stage stage2 --report test-artifacts/lobster2/evals/latest.json
```

### Gate Stages

| Stage | Packs | Key Thresholds |
|-------|-------|----------------|
| `stage1` | A, B | Pack A green, Pack B >= 70% task success |
| `stage2` | A, B, C, E | + Pack C graceful >= 99%, Pack E green |
| `production` | A-F | + Pack F green, 2 consecutive passes, enforce-mode evidence |

### Exit Codes

| Code | Meaning |
|------|---------|
| `0` | Gate passed |
| `1` | Gate failed (thresholds not met) |
| `2` | Invalid input (bad report, missing file) |

### Stdout Contract

The CLI emits a minimal JSON object to stdout with exactly 4 keys:

```json
{"stage": "...", "passed": true, "failed_checks": [], "report_path": "..."}
```

Rich metadata is written to gate artifacts at `test-artifacts/lobster2/gates/`.
