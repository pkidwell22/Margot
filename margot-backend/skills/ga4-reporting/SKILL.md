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

## Common Dimensions

- `date` - For time-series data
- `country` - Geographic breakdown
- `deviceCategory` - Desktop/mobile/tablet
- `sessionDefaultChannelGroup` - Traffic source (Organic, Direct, Referral, etc.)
- `pagePath` - Individual page performance
- `landingPage` - Entry pages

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
