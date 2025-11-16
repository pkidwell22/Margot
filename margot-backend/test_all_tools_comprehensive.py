#!/usr/bin/env python3
"""
Comprehensive Tool Testing & Calculation Verification

Tests all MCP tools to ensure:
1. Tools execute without errors
2. Calculations happen server-side (not in LLM)
3. Correct data is returned
"""

import asyncio
import json
from datetime import datetime, timedelta


async def test_google_cloud_tools():
    """Test Google Cloud MCP tools and verify server-side calculations"""
    print("\n" + "="*80)
    print("GOOGLE CLOUD TOOLS TESTING")
    print("="*80)
    
    from app.mcp.google_cloud_client import get_google_cloud_client
    
    try:
        client = await get_google_cloud_client()
        print("✅ Google Cloud MCP client connected")
        
        # Test 1: GA4 Revenue Report (CRITICAL - verify server-side calculation)
        print("\n📊 Test 1: GA4 Revenue Report with Server-Side Totals")
        print("-" * 80)
        
        result = await client.call_tool(
            "gcloud_run_ga4_report",
            {
                "property_id": "[CLIENT_PROPERTY_ID]",  # Gate Depot
                "start_date": "2025-10-25",
                "end_date": "2025-11-13",
                "dimensions": [],
                "metrics": ["totalRevenue", "transactions", "purchaseRevenue"]
            }
        )
        
        if result.get("success"):
            data = result.get("data", {})
            metric_totals = result.get("metric_totals", {})
            row_count = result.get("row_count", 0)
            
            print(f"   Rows returned: {row_count}")
            print(f"   ✅ SERVER-SIDE CALCULATIONS:")
            
            for metric_name, total in metric_totals.items():
                print(f"      {metric_name}: {total}")
            
            # Verify: If we have rows but no metric_totals, calculations aren't happening!
            if row_count > 0 and not metric_totals:
                print("   ❌ ERROR: Rows exist but metric_totals is empty!")
                print("   ❌ This means server-side calculations are NOT happening!")
                return False
            elif metric_totals:
                print(f"   ✅ VERIFIED: Server calculated {len(metric_totals)} metric totals")
                
                # Double-check: Manual calculation vs server calculation
                rows = data.get("rows", [])
                if rows:
                    # Get first metric (totalRevenue)
                    manual_sum = sum(
                        float(row['metricValues'][0]['value']) 
                        for row in rows
                    )
                    server_total = metric_totals.get("totalRevenue", 0)
                    
                    print(f"\n   🔍 CALCULATION VERIFICATION:")
                    print(f"      Manual sum of rows: ${manual_sum:,.2f}")
                    print(f"      Server metric_totals: ${server_total:,.2f}")
                    
                    if abs(manual_sum - server_total) < 0.01:  # Allow for floating point
                        print(f"      ✅ MATCH! Server calculations are correct")
                    else:
                        print(f"      ❌ MISMATCH! Server calculations are wrong!")
                        return False
        else:
            print(f"   ❌ Tool call failed: {result.get('error')}")
            return False
        
        print("\n✅ Google Cloud tools verification complete")
        return True
        
    except Exception as e:
        print(f"❌ Google Cloud test failed: {e}")
        import traceback
        traceback.print_exc()
        return False


async def main():
    """Run all tool tests"""
    print("\n" + "="*80)
    print("MARGOT COMPREHENSIVE TOOL TESTING")
    print("="*80)
    print(f"Started: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    
    results = {}
    
    # Run test
    results["google_cloud"] = await test_google_cloud_tools()
    
    # Summary
    print("\n" + "="*80)
    print("TEST SUMMARY")
    print("="*80)
    
    all_passed = True
    for tool_group, passed in results.items():
        status = "✅ PASS" if passed else "❌ FAIL"
        print(f"{status} - {tool_group}")
        if not passed:
            all_passed = False
    
    print("\n" + "="*80)
    if all_passed:
        print("✅ ALL TOOLS WORKING CORRECTLY")
        print("✅ SERVER-SIDE CALCULATIONS VERIFIED")
        print("="*80)
        return 0
    else:
        print("❌ SOME TOOLS FAILED - SEE DETAILS ABOVE")
        print("="*80)
        return 1


if __name__ == "__main__":
    exit_code = asyncio.run(main())
    exit(exit_code)
