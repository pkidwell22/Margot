#!/usr/bin/env python3
"""Quick test to verify Qwen model is loaded and can make tool calls."""
import asyncio
import sys
from app.config import settings
from app.services.llm_service import LLMService


async def test_model_config():
    """Test 1: Verify model configuration"""
    print("=" * 60)
    print("TEST 1: Model Configuration Check")
    print("=" * 60)
    print(f"✓ Coordinator Model: {settings.coordinator_model}")
    print(f"  Expected: qwen/qwen3-235b-a22b-2507")

    if "qwen3-235b" in settings.coordinator_model:
        print("  ✅ Model successfully switched to Qwen!")
    else:
        print(f"  ❌ Model is still: {settings.coordinator_model}")
        return False

    print(f"\n✓ Temperature: {settings.default_temperature}")
    print(f"✓ Max Tokens: {settings.default_max_tokens}")
    return True


async def test_basic_completion():
    """Test 2: Basic completion without tools"""
    print("\n" + "=" * 60)
    print("TEST 2: Basic Completion (No Tools)")
    print("=" * 60)

    llm = LLMService()
    messages = [
        {"role": "user", "content": "Say 'Hello from Qwen!' and nothing else."}
    ]

    try:
        response = await llm.get_completion(messages=messages)
        print(f"✓ Response: {response['content'][:100]}")
        print(f"✓ Model used: {response['model']}")
        print(f"✓ Tokens: {response['usage']['total_tokens']}")
        print("  ✅ Basic completion works!")
        return True
    except Exception as e:
        print(f"  ❌ Error: {e}")
        return False


async def test_tool_calling():
    """Test 3: Tool calling capability"""
    print("\n" + "=" * 60)
    print("TEST 3: Tool Calling Test")
    print("=" * 60)

    llm = LLMService()

    # Define a simple test tool
    tools = [
        {
            "type": "function",
            "function": {
                "name": "get_weather",
                "description": "Get the current weather for a location",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "location": {
                            "type": "string",
                            "description": "The city name, e.g., San Francisco"
                        },
                        "unit": {
                            "type": "string",
                            "enum": ["celsius", "fahrenheit"],
                            "description": "Temperature unit"
                        }
                    },
                    "required": ["location"]
                }
            }
        }
    ]

    messages = [
        {
            "role": "user",
            "content": "What's the weather in San Francisco? Use celsius."
        }
    ]

    try:
        response = await llm.get_completion(
            messages=messages,
            tools=tools,
            tool_choice="auto"
        )

        print(f"✓ Response content: {response.get('content', 'None')}")
        print(f"✓ Model used: {response['model']}")

        if "tool_calls" in response:
            print(f"✓ Tool calls made: {len(response['tool_calls'])}")
            for i, tool_call in enumerate(response['tool_calls']):
                print(f"\n  Tool Call {i+1}:")
                print(f"    Function: {tool_call.function.name}")
                print(f"    Arguments: {tool_call.function.arguments}")
            print("\n  ✅ Tool calling works! Model made appropriate tool call.")
            return True
        else:
            print("  ⚠️  No tool calls made - model may have hallucinated answer")
            print("  This is the issue we're trying to fix!")
            return False

    except Exception as e:
        print(f"  ❌ Error: {e}")
        import traceback
        traceback.print_exc()
        return False


async def main():
    """Run all tests"""
    print("\n🔬 QWEN MODEL VERIFICATION TESTS\n")

    results = []

    # Test 1: Config
    results.append(await test_model_config())

    # Test 2: Basic completion
    results.append(await test_basic_completion())

    # Test 3: Tool calling
    results.append(await test_tool_calling())

    # Summary
    print("\n" + "=" * 60)
    print("TEST SUMMARY")
    print("=" * 60)
    passed = sum(results)
    total = len(results)
    print(f"Passed: {passed}/{total}")

    if passed == total:
        print("\n✅ ALL TESTS PASSED! Qwen model is working correctly.")
        return 0
    else:
        print(f"\n⚠️  {total - passed} test(s) failed. Review output above.")
        return 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
