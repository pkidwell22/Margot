---
name: client-gate-depot
description: Client information and context for Gate Depot e-commerce business
agent_types:
  - coordinator
triggers:
  - Gate Depot
  - gatedepot.com
  - gate depot
  - GateDepot
tags:
  - client
  - gate-depot
  - ecommerce
max_context_tokens: 1000
slash_commands:
  - client-gate-depot

---

# Gate Depot Client Profile

## Business Overview

**Gate Depot** is an e-commerce business selling gates, fencing, and related hardware.

- **Website**: gatedepot.com
- **Industry**: E-commerce / Home Improvement
- **Focus**: Gates, fencing, hardware

## Google Analytics

- **GA4 Property ID**: `[CLIENT_PROPERTY_ID]`
- **Account**: Gate Depot Marketing ([REDACTED_EMAIL])

Use this property ID when the user asks about Gate Depot traffic, analytics, or performance.

## Google Merchant Center

Gate Depot products are managed through Google Merchant Center for Shopping campaigns.

Use the GMC tools when the user asks about:
- Product feed status
- Disapproved products
- Shopping campaign performance
- Product issues

## Google Search Console

GSC data is available for SEO analysis:
- Search performance
- Query rankings
- Indexing status
- Core Web Vitals

## Common Tasks

1. **Traffic Reports**: Use GA4 with property `[CLIENT_PROPERTY_ID]`
2. **Product Issues**: Use GMC tools to check product status
3. **SEO Performance**: Use GSC tools for search analytics
4. **Marketing Performance**: Combine GA4 channel reports with campaign data

## Notes

- Gate Depot is the default property for analytics queries when no specific client is mentioned
- Marketing account handles all Google marketing tools (GA4, GMC, GSC)
