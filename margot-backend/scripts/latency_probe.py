#!/usr/bin/env python3
"""Direct OpenRouter latency probe — bypasses Margot entirely.

Measures raw provider TTFT (time to first token) for comparison against
the full coordinator path.

Usage:
    ./venv/bin/python scripts/latency_probe.py --model moonshotai/kimi-k2.5 --runs 3
    ./venv/bin/python scripts/latency_probe.py --all --runs 3
    ./venv/bin/python scripts/latency_probe.py --all --runs 3 --with-tools
"""

import argparse
import asyncio
import csv
import os
import sys
import time

from openai import AsyncOpenAI

# Load .env from the margot-backend directory
BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ENV_PATH = os.path.join(BACKEND_DIR, ".env")


def _load_env(path: str) -> dict[str, str]:
    """Minimal .env loader — no dependency on pydantic/dotenv."""
    env = {}
    if not os.path.exists(path):
        return env
    with open(path) as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, _, value = line.partition("=")
            # Strip surrounding quotes
            value = value.strip().strip("'\"")
            env[key] = value
    return env


# --- Constants ---

PROMPT = "What are the top 3 considerations when choosing a CMS for a small business?"

MODELS = [
    "x-ai/grok-4.1-fast",
    "anthropic/claude-sonnet-4.6",
    "moonshotai/kimi-k2.5",
    "minimax/minimax-m2.5",
    "minimax/minimax-m2.7",
    "z-ai/glm-5",
    "xiaomi/mimo-v2-pro",
    "xiaomi/mimo-v2-omni",
]

# Representative tool schema (mirrors structure the coordinator sends).
# Kept minimal but realistic — 5 tools with parameters.
SAMPLE_TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "web_search",
            "description": "Search the web for current information using Firecrawl.",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "Search query"},
                    "num_results": {"type": "integer", "description": "Number of results", "default": 5},
                },
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "read_file",
            "description": "Read the contents of a file from the filesystem.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "Absolute file path"},
                },
                "required": ["path"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "write_file",
            "description": "Write content to a file.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "Absolute file path"},
                    "content": {"type": "string", "description": "File content"},
                },
                "required": ["path", "content"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "run_ga4_report",
            "description": "Run a Google Analytics 4 report with dimensions and metrics.",
            "parameters": {
                "type": "object",
                "properties": {
                    "property_id": {"type": "string", "description": "GA4 property ID"},
                    "date_range": {"type": "string", "description": "Date range like 'last_7_days'"},
                    "dimensions": {"type": "array", "items": {"type": "string"}, "description": "Dimensions"},
                    "metrics": {"type": "array", "items": {"type": "string"}, "description": "Metrics"},
                },
                "required": ["property_id", "metrics"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "gmail_send",
            "description": "Send an email via Gmail.",
            "parameters": {
                "type": "object",
                "properties": {
                    "to": {"type": "string", "description": "Recipient email"},
                    "subject": {"type": "string", "description": "Email subject"},
                    "body": {"type": "string", "description": "Email body (plain text or HTML)"},
                },
                "required": ["to", "subject", "body"],
            },
        },
    },
]


async def probe_model(
    client: AsyncOpenAI,
    model: str,
    run: int,
    with_tools: bool = False,
) -> dict:
    """Run a single latency probe against a model.

    Returns dict with timing metrics and provider metadata.
    """
    messages = [{"role": "user", "content": PROMPT}]
    params = {
        "model": model,
        "messages": messages,
        "temperature": 0.3,
        "max_tokens": 256,
        "stream": True,
    }
    if with_tools:
        params["tools"] = SAMPLE_TOOLS
        params["tool_choice"] = "auto"

    result = {
        "model": model,
        "run": run,
        "request_start_ms": 0.0,
        "first_chunk_ms": 0.0,
        "total_ttft_ms": 0.0,
        "served_model": "",
        "provider": "",
        "with_tools": with_tools,
        "error": "",
    }

    try:
        t0 = time.time()
        stream = await client.chat.completions.create(**params)
        t1 = time.time()
        result["request_start_ms"] = round((t1 - t0) * 1000, 1)

        first_chunk_seen = False
        async for chunk in stream:
            if not first_chunk_seen:
                t2 = time.time()
                result["first_chunk_ms"] = round((t2 - t1) * 1000, 1)
                result["total_ttft_ms"] = round((t2 - t0) * 1000, 1)
                first_chunk_seen = True

            # Extract provider metadata
            if hasattr(chunk, "model") and chunk.model:
                result["served_model"] = chunk.model

            # Try to extract x_openrouter provider info (can be dict or object)
            xor = getattr(chunk, "x_openrouter", None)
            if xor is not None:
                if isinstance(xor, dict):
                    if xor.get("model"):
                        result["served_model"] = xor["model"]
                    if xor.get("provider"):
                        result["provider"] = xor["provider"]
                else:
                    if getattr(xor, "model", None):
                        result["served_model"] = xor.model
                    if getattr(xor, "provider", None):
                        result["provider"] = xor.provider

        if not first_chunk_seen:
            result["error"] = "no_chunks_received"

    except Exception as e:
        result["error"] = f"{type(e).__name__}: {str(e)[:200]}"

    return result


async def main():
    parser = argparse.ArgumentParser(description="OpenRouter latency probe")
    parser.add_argument("--model", type=str, help="Single model to probe")
    parser.add_argument("--all", action="store_true", help="Probe all 6 models")
    parser.add_argument("--runs", type=int, default=3, help="Runs per model (default: 3)")
    parser.add_argument("--with-tools", action="store_true", help="Include tool schema in request")
    args = parser.parse_args()

    if not args.model and not args.all:
        parser.error("Specify --model MODEL or --all")

    models = MODELS if args.all else [args.model]

    # Load API key
    env = _load_env(ENV_PATH)
    api_key = env.get("OPENROUTER_API_KEY") or os.environ.get("OPENROUTER_API_KEY")
    if not api_key:
        print("ERROR: OPENROUTER_API_KEY not found in .env or environment", file=sys.stderr)
        sys.exit(1)

    client = AsyncOpenAI(
        base_url="https://openrouter.ai/api/v1",
        api_key=api_key,
        default_headers={
            "HTTP-Referer": "https://margot.app",
            "X-Title": "Margot Latency Probe",
        },
    )

    # CSV output
    fieldnames = [
        "model", "run", "request_start_ms", "first_chunk_ms",
        "total_ttft_ms", "served_model", "provider", "with_tools", "error",
    ]
    writer = csv.DictWriter(sys.stdout, fieldnames=fieldnames)
    writer.writeheader()

    for model in models:
        for run in range(1, args.runs + 1):
            label = f"{model} run={run} tools={'yes' if args.with_tools else 'no'}"
            print(f"  probing {label}...", file=sys.stderr, flush=True)
            result = await probe_model(client, model, run, with_tools=args.with_tools)
            writer.writerow(result)
            sys.stdout.flush()

            # Small delay between runs to avoid rate limiting
            if run < args.runs or model != models[-1]:
                await asyncio.sleep(1.0)


if __name__ == "__main__":
    asyncio.run(main())
