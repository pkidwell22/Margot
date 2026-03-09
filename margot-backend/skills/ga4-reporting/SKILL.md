---
name: ga4-reporting
description: Guidelines for running Google Analytics 4 reports and interpreting traffic data
requires:
  connections:
    - marketing
agent_types:
  - coordinator
triggers:
  - GA4 report
  - analytics report
  - traffic report
  - show traffic
  - website traffic
  - product sales
  - top products
  - best selling products
  - items purchased
  - page views
  - bounce rate
  - revenue
  - sales data
  - ecommerce
tags:
  - analytics
  - ga4
  - traffic
  - reporting
max_context_tokens: 1200
force_inject: true
slash_commands:
  - ga4-reporting

---

# GA4 Reporting Guidelines

## Overview

When the user asks about website traffic, analytics, or GA4 reports, use the Google Cloud tools to fetch and present the data.

## Property Selection

- **Gate Depot**: Property ID `[CLIENT_PROPERTY_ID]` - Default for Gate Depot queries
- **Light Exports**: Property ID `346108691` - For Light Exports queries
- **Mountain Meadow**: Property ID `388485174` - For Mountain Meadow queries

If the user doesn't specify which property, ask for clarification or use Gate Depot as the default.

## Common Metrics

| Metric | Description |
|--------|-------------|
| `sessions` | Total visits to the site |
| `totalUsers` | Unique visitors |
| `newUsers` | First-time visitors |
| `bounceRate` | Single-page sessions percentage |
| `averageSessionDuration` | Average time on site |
| `screenPageViews` | Total page views |
| `engagementRate` | Engaged sessions percentage |
| `conversions` | Total conversion events |
| `itemRevenue` | Revenue attributed to individual products |
| `itemsPurchased` | Quantity of products purchased |

## Common Dimensions

- `date` - For time-series data
- `country` - Geographic breakdown
- `deviceCategory` - Desktop/mobile/tablet
- `sessionDefaultChannelGroup` - Traffic source (Organic, Direct, Referral, etc.)
- `pagePath` - Individual page performance
- `landingPage` - Entry pages
- `itemName` - Product-level sales detail
- `itemId` - SKU/product ID detail
- `itemCategory` - Product category performance
- `yearMonth` - Monthly product/revenue rollups

## Date Ranges

- Use `7daysAgo` for weekly reports
- Use `30daysAgo` for monthly reports
- Use `yesterday` for previous day only
- Use specific dates in `YYYY-MM-DD` format for custom ranges

## Best Practices

1. **Always include totals**: When showing breakdowns, also show the total for context
2. **Format numbers**: Use commas for thousands (1,234 not 1234)
3. **Show trends**: Compare to previous period when useful
4. **Highlight key insights**: Call out notable changes or patterns
5. **Keep it concise**: Summarize key metrics, don't overwhelm with data

## Enhanced Conversions + Product-Level Reporting

If the user asks about product sales, top sellers, or monthly product revenue,
default to ecommerce-level GA4 analysis (not only sitewide traffic metrics).

### Query Pattern for Monthly Product Sales

- Use dimensions: `yearMonth`, `itemName`
- Use metrics: `itemRevenue`, `itemsPurchased`
- Use a monthly range by default (last 3-12 months based on user request)

### Response Expectations

1. Show product-level rows by month
2. Include monthly totals (revenue + quantity)
3. Call out top products and notable month-over-month movement
4. If item-level metrics are empty, explicitly state ecommerce item events may
   not be present for that period and recommend verifying GA4 purchase/item
   tagging
