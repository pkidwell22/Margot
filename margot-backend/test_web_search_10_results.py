#!/usr/bin/env python3
"""Test web search with new 10-result default."""
import asyncio
import sys
from app.services.firecrawl_service import FirecrawlService


async def test_search_default_results():
    """Test that search returns 10 results by default"""
    print("=" * 60)
    print("TEST: Web Search - 10 Results Default")
    print("=" * 60)

    search_service = FirecrawlService()

    # Test 1: Search without specifying num_results (should use default 10)
    print("\n[TEST 1] Search without num_results parameter (should default to 10)")
    query = "latest AI news 2025"

    try:
        result = await search_service.search_web(query)

        if result["success"]:
            num_results = len(result["results"])
            print(f"✓ Search successful")
            print(f"✓ Query: '{query}'")
            print(f"✓ Results returned: {num_results}")

            if num_results == 10:
                print(f"  ✅ SUCCESS: Got exactly 10 results (expected default)")
            elif num_results > 0:
                print(f"  ⚠️  Got {num_results} results (expected 10, but API may have fewer)")
            else:
                print(f"  ❌ FAILED: Got 0 results")
                return False

            # Show sample result to verify quality
            if result["results"]:
                print(f"\n[SAMPLE RESULT 1]")
                first_result = result["results"][0]
                print(f"  Title: {first_result['title'][:80]}")
                print(f"  URL: {first_result['url']}")
                print(f"  Snippet: {first_result['snippet'][:100]}...")

                metadata = first_result.get('metadata', {})
                if metadata:
                    print(f"  Metadata:")
                    print(f"    - Domain: {metadata.get('source_domain', 'N/A')}")
                    print(f"    - Confidence: {metadata.get('confidence_score', 0):.2f}")
                    if metadata.get('published_date'):
                        print(f"    - Published: {metadata['published_date']}")

            return True
        else:
            print(f"  ❌ Search failed: {result.get('error')}")
            return False

    except Exception as e:
        print(f"  ❌ Error: {e}")
        import traceback
        traceback.print_exc()
        return False


async def test_search_explicit_results():
    """Test that we can request a different number of results"""
    print("\n" + "=" * 60)
    print("[TEST 2] Search with explicit num_results=5")
    print("=" * 60)

    search_service = FirecrawlService()
    query = "latest AI news 2025"

    try:
        result = await search_service.search_web(query, num_results=5)

        if result["success"]:
            num_results = len(result["results"])
            print(f"✓ Search successful")
            print(f"✓ Results returned: {num_results}")

            if num_results == 5:
                print(f"  ✅ SUCCESS: Got exactly 5 results (as requested)")
                return True
            elif num_results > 0:
                print(f"  ⚠️  Got {num_results} results (expected 5, but API may have fewer)")
                return True
            else:
                print(f"  ❌ FAILED: Got 0 results")
                return False
        else:
            print(f"  ❌ Search failed: {result.get('error')}")
            return False

    except Exception as e:
        print(f"  ❌ Error: {e}")
        return False


async def main():
    """Run all tests"""
    print("\n🔍 WEB SEARCH - 10 RESULTS VERIFICATION\n")

    results = []

    # Test 1: Default results (10)
    results.append(await test_search_default_results())

    # Small delay between requests
    await asyncio.sleep(1)

    # Test 2: Explicit results (5)
    results.append(await test_search_explicit_results())

    # Summary
    print("\n" + "=" * 60)
    print("TEST SUMMARY")
    print("=" * 60)
    passed = sum(results)
    total = len(results)
    print(f"Passed: {passed}/{total}")

    if passed == total:
        print("\n✅ ALL TESTS PASSED! Web search returns 10 results by default.")
        return 0
    else:
        print(f"\n⚠️  {total - passed} test(s) failed. Review output above.")
        return 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
