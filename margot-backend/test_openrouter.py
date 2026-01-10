#!/usr/bin/env python3
"""Quick test of OpenRouter connection"""
import os
import sys
from openai import OpenAI

# Load from .env manually
from dotenv import load_dotenv
load_dotenv()

api_key = os.getenv("OPENROUTER_API_KEY")

if not api_key:
    print("❌ ERROR: OPENROUTER_API_KEY not found in .env file")
    sys.exit(1)

print(f"✅ API Key loaded: {api_key[:10]}...{api_key[-10:]}")

client = OpenAI(
    base_url="https://openrouter.ai/api/v1",
    api_key=api_key,
    default_headers={
        "HTTP-Referer": "https://margot.app",
        "X-Title": "Margot Test"
    }
)

# Test different model name formats
models_to_test = [
    "gpt-oss-120b",  # Without prefix
    "openai/gpt-oss-120b",  # With openai prefix
    "deepinfra/gpt-oss-120b",  # With deepinfra prefix (correct provider)
    "openai/gpt-4o-mini",  # Known working model for comparison
]

for model_name in models_to_test:
    try:
        print(f"\n🔍 Testing model: {model_name}")
        response = client.chat.completions.create(
            model=model_name,
            messages=[{"role": "user", "content": "Say OK"}],
            max_tokens=10
        )
        result = response.choices[0].message.content
        print(f"   ✅ SUCCESS: {result}")
        print(f"   Model used: {response.model}")

    except Exception as e:
        error_msg = str(e)
        error_type = type(e).__name__
        print(f"   ❌ FAILED: {error_type}")
        print(f"   Error: {error_msg[:200]}")

print("\n" + "=" * 80)
print("RECOMMENDATION:")
print("Use the model name that succeeded above in your .env file")
print("=" * 80)
