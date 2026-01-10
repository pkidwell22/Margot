"""
Search Quality Test Suite
Tests various temporal query patterns to establish baseline accuracy
"""

import asyncio
import json
import sys
import os
from datetime import datetime
from pathlib import Path

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from app.services.meta_router import MetaRouter

# Test cases with expected behaviors
TEST_CASES = {
    "sports_events_high_confidence": {
        "description": "Sports events (high confidence - should always search)",
        "queries": [
            "Who won the NFL game last night?",
            "What happened in the NBA playoffs yesterday?",
            "Did the Lakers win their game tonight?",
            "Tell me about Monday Night Football this week",
            "Who won the Eagles game?",
        ],
        "expected_search": True,
        "expected_min_confidence": 0.7
    },

    "current_events_high_confidence": {
        "description": "Current events (high confidence)",
        "queries": [
            "What's happening in the news today?",
            "Latest updates on the stock market",
            "Current weather in San Francisco",
            "Breaking news right now",
            "What's trending on Twitter today?",
        ],
        "expected_search": True,
        "expected_min_confidence": 0.7
    },

    "recent_with_timeframes": {
        "description": "Recent events with specific timeframes",
        "queries": [
            "What happened in tech news this week?",
            "Show me cryptocurrency prices from yesterday",
            "Election results from last Tuesday",
            "Latest AI developments this month",
            "Recent Supreme Court decisions",
        ],
        "expected_search": True,
        "expected_min_confidence": 0.6
    },

    "explicit_search_requests": {
        "description": "Explicit search requests",
        "queries": [
            "Search for recent AI news",
            "Look up the latest Bitcoin price",
            "Find out what happened in the election",
            "Can you search for NFL scores?",
        ],
        "expected_search": True,
        "expected_min_confidence": 0.8
    },

    "historical_no_search": {
        "description": "Historical events (should NOT trigger search)",
        "queries": [
            "Tell me about the Super Bowl of 2020",
            "Who won World War II?",
            "When did the Revolutionary War start?",
            "Explain the history of the Roman Empire",
        ],
        "expected_search": False,
        "expected_max_confidence": 0.3
    },

    "general_knowledge_no_search": {
        "description": "General knowledge (should NOT trigger search)",
        "queries": [
            "Explain how football works",
            "What is quantum physics?",
            "How do you make pizza?",
            "Tell me about photosynthesis",
            "Define artificial intelligence",
        ],
        "expected_search": False,
        "expected_max_confidence": 0.3
    },

    "pattern_questions_no_search": {
        "description": "General pattern questions (should NOT trigger search)",
        "queries": [
            "Who typically wins the World Series?",
            "What teams are usually good at basketball?",
            "How often do underdogs win?",
        ],
        "expected_search": False,
        "expected_max_confidence": 0.4
    },

    "file_operations": {
        "description": "File operations (should trigger FILE_SYSTEM tools)",
        "queries": [
            "List files on my Desktop",
            "Read the file at /Users/patrick/document.txt",
            "What's in my Downloads folder?",
            "Analyze the CSV file in my project",
        ],
        "expected_search": False,
        "expected_tools": ["FILE_SYSTEM"],
        "expected_min_confidence": 0.7
    }
}


async def test_search_triggers():
    """Test which queries trigger searches and with what confidence"""

    print("\n" + "="*80)
    print("SEARCH QUALITY TEST SUITE")
    print("="*80)

    router = MetaRouter()
    all_results = []
    category_stats = {}

    for category, test_data in TEST_CASES.items():
        print(f"\n\n{'='*80}")
        print(f"Category: {test_data['description']}")
        print(f"{'='*80}\n")

        category_results = []
        correct_predictions = 0

        for query in test_data['queries']:
            print(f"\nTesting: {query}")

            try:
                # Call meta-router
                decision = await router.select_tools(query, [])

                tools = decision['tools']
                confidence = decision['confidence']
                reasoning = decision['reasoning']

                triggered_search = "WEB_SEARCH" in tools
                triggered_file = "FILE_SYSTEM" in tools

                # Check if prediction matches expectation
                expected_search = test_data.get('expected_search', False)
                expected_tools = test_data.get('expected_tools', [])

                if expected_tools:
                    # Check for specific tools
                    is_correct = all(tool in tools for tool in expected_tools)
                else:
                    # Check for search yes/no
                    is_correct = (triggered_search == expected_search)

                if is_correct:
                    correct_predictions += 1

                # Check confidence bounds
                if 'expected_min_confidence' in test_data:
                    meets_min = confidence >= test_data['expected_min_confidence']
                elif 'expected_max_confidence' in test_data:
                    meets_min = confidence <= test_data['expected_max_confidence']
                else:
                    meets_min = None

                result = {
                    "category": category,
                    "query": query,
                    "tools": tools,
                    "triggered_search": triggered_search,
                    "triggered_file": triggered_file,
                    "confidence": confidence,
                    "reasoning": reasoning,
                    "timestamp": datetime.now().isoformat(),
                    "prediction_correct": is_correct,
                    "confidence_appropriate": meets_min
                }

                category_results.append(result)
                all_results.append(result)

                # Print results
                status = "[OK]" if is_correct else "[FAIL]"
                print(f"  {status} Tools: {tools}")
                print(f"      Confidence: {confidence:.2f}")
                print(f"      Reasoning: {reasoning[:100]}...")

            except Exception as e:
                print(f"  [ERROR] Failed: {e}")
                import traceback
                traceback.print_exc()

        # Category summary
        accuracy = (correct_predictions / len(test_data['queries'])) * 100
        category_stats[category] = {
            "total": len(test_data['queries']),
            "correct": correct_predictions,
            "accuracy": accuracy,
            "results": category_results
        }

        print(f"\n  Category Accuracy: {accuracy:.1f}% ({correct_predictions}/{len(test_data['queries'])})")

    # Overall summary
    print("\n\n" + "="*80)
    print("OVERALL SUMMARY")
    print("="*80 + "\n")

    total_queries = len(all_results)
    total_correct = sum(r['prediction_correct'] for r in all_results)
    overall_accuracy = (total_correct / total_queries) * 100 if total_queries > 0 else 0

    print(f"Total Queries Tested: {total_queries}")
    print(f"Correct Predictions: {total_correct}")
    print(f"Overall Accuracy: {overall_accuracy:.1f}%\n")

    # Calculate false positives and negatives
    false_positives = [
        r for r in all_results
        if r['triggered_search'] and not r.get('category', '').startswith('sports')
        and not r.get('category', '').startswith('current')
        and not r.get('category', '').startswith('recent')
        and not r.get('category', '').startswith('explicit')
    ]

    false_negatives = [
        r for r in all_results
        if not r['triggered_search'] and (
            r.get('category', '').startswith('sports') or
            r.get('category', '').startswith('current') or
            r.get('category', '').startswith('recent') or
            r.get('category', '').startswith('explicit')
        )
    ]

    print(f"False Positives (searched when shouldn't): {len(false_positives)}")
    print(f"False Negatives (didn't search when should): {len(false_negatives)}")

    if false_positives:
        print("\nFalse Positives:")
        for fp in false_positives:
            print(f"  - {fp['query']} (confidence: {fp['confidence']:.2f})")

    if false_negatives:
        print("\nFalse Negatives:")
        for fn in false_negatives:
            print(f"  - {fn['query']} (confidence: {fn['confidence']:.2f})")

    # Confidence distribution
    confidences = [r['confidence'] for r in all_results]
    print(f"\nConfidence Statistics:")
    print(f"  Average: {sum(confidences)/len(confidences):.2f}")
    print(f"  Min: {min(confidences):.2f}")
    print(f"  Max: {max(confidences):.2f}")

    # Save results
    output_file = Path(__file__).parent / "search_trigger_results.json"
    with open(output_file, 'w') as f:
        json.dump({
            "timestamp": datetime.now().isoformat(),
            "overall_stats": {
                "total_queries": total_queries,
                "correct_predictions": total_correct,
                "accuracy": overall_accuracy,
                "false_positives": len(false_positives),
                "false_negatives": len(false_negatives),
            },
            "category_stats": category_stats,
            "all_results": all_results
        }, f, indent=2)

    print(f"\n\nResults saved to: {output_file}")
    print("="*80 + "\n")

    return all_results


if __name__ == "__main__":
    asyncio.run(test_search_triggers())
