#!/usr/bin/env python3
"""
Test script for Firecrawl search optimization

Note: The query classification is for analytics only.
Firecrawl API does not support tbs or sources parameters.
We classify queries to understand user intent but don't send these params to the API.
"""
import sys
sys.path.insert(0, '/Users/patrickkidwell/Desktop/Margot/margot-backend')

from app.services.firecrawl_service import classify_search_query


def test_query_classification():
    """
    Test the classify_search_query function

    This classification is used for analytics and logging only.
    The tbs/sources parameters are NOT sent to Firecrawl.
    """

    test_cases = [
        {
            "query": "Who won the NFL game last night?",
            "expected": {
                "use_news": True,
                "time_filter": "qdr:d",
            },
            "description": "Temporal query with 'last night' and 'who won'"
        },
        {
            "query": "Latest AI news",
            "expected": {
                "use_news": True,
                "time_filter": "qdr:w",
            },
            "description": "Recent news query with 'latest'"
        },
        {
            "query": "How does photosynthesis work?",
            "expected": {
                "use_news": False,
                "time_filter": None,
            },
            "description": "General knowledge query (no filters)"
        },
        {
            "query": "Who won Super Bowl 2020?",
            "expected": {
                "use_news": True,
                "time_filter": None,
            },
            "description": "Historical query with 'who won' but no time filter"
        },
        {
            "query": "What happened yesterday in the stock market?",
            "expected": {
                "use_news": True,
                "time_filter": "qdr:d",
            },
            "description": "Temporal query with 'yesterday' and 'what happened'"
        },
        {
            "query": "Breaking news about Tesla",
            "expected": {
                "use_news": True,
                "time_filter": None,
            },
            "description": "News query with 'breaking'"
        },
        {
            "query": "Current weather in San Francisco",
            "expected": {
                "use_news": False,
                "time_filter": "qdr:d",
            },
            "description": "Current query with time filter but not news"
        },
    ]

    print("=" * 80)
    print("Testing Firecrawl Query Classification")
    print("=" * 80)
    print()

    passed = 0
    failed = 0

    for i, test in enumerate(test_cases, 1):
        query = test["query"]
        expected = test["expected"]
        description = test["description"]

        result = classify_search_query(query)

        # Check if results match
        use_news_match = result["use_news"] == expected["use_news"]
        time_filter_match = result["time_filter"] == expected["time_filter"]

        success = use_news_match and time_filter_match

        status = "✓ PASS" if success else "✗ FAIL"
        passed += 1 if success else 0
        failed += 0 if success else 1

        print(f"Test {i}: {status}")
        print(f"  Query: \"{query}\"")
        print(f"  Description: {description}")
        print(f"  Expected: use_news={expected['use_news']}, time_filter={expected['time_filter']}")
        print(f"  Got:      use_news={result['use_news']}, time_filter={result['time_filter']}")

        if not success:
            if not use_news_match:
                print(f"  ⚠ use_news mismatch!")
            if not time_filter_match:
                print(f"  ⚠ time_filter mismatch!")

        print()

    print("=" * 80)
    print(f"Results: {passed} passed, {failed} failed out of {len(test_cases)} tests")
    print("=" * 80)

    return failed == 0


if __name__ == "__main__":
    success = test_query_classification()
    sys.exit(0 if success else 1)
