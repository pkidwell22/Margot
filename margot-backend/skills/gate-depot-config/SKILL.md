---
name: gate-depot-config
description: Configuration for Gate Depot website audits. Contains GA4 property, spreadsheet, and contact information for gatedepot.com.
---

# Gate Depot Configuration

Client configuration for Gate Depot website audits.

## Client Information

| Field | Value |
|-------|-------|
| Client Name | Gate Depot |
| Website | https://gatedepot.com |
| Industry | E-commerce (Gates & Fencing) |

## Google Analytics

| Field | Value |
|-------|-------|
| GA4 Property ID | [CLIENT_PROPERTY_ID] |
| Property Format | properties/[CLIENT_PROPERTY_ID] |

## Google Merchant Center

| Field | Value |
|-------|-------|
| Merchant ID | 5397681596 |

## Task Tracking

| Field | Value |
|-------|-------|
| Spreadsheet ID | 1QY1jpRyD0UypdjgHLM4ubwVVIk7s8OD0tmC9p89hrXk |
| Tab Naming | YYYY-MM Audit |

## Report Storage

| Field | Value |
|-------|-------|
| Google Drive Folder ID | 12ucvIGXipEjExRzaUUjwtySRQBKoKFF0 |
| Report Naming | Gate Depot Website Audit - {Month} {Year} |

## Email Configuration

| Field | Value |
|-------|-------|
| Primary Recipient | [REDACTED_EMAIL] |
| CC Recipients | (none) |
| Email Subject | Gate Depot Monthly Website Audit - {Month} {Year} |

## Audit Preferences

| Setting | Value |
|---------|-------|
| Max Pages | 10 |
| Strategies | mobile, desktop |
| Categories | PERFORMANCE, ACCESSIBILITY, BEST_PRACTICES, SEO |

## Page Exclusions

Standard exclusions apply plus:
- (no additional exclusions for Gate Depot)

## OAuth Connection

Use: **Productivity** connection (Mountain Meadow Systems account)

This connection has access to:
- Gmail (for sending reports)
- Google Drive (for storing reports)
- Google Sheets (for task tracking)

For GA4 data, use the **Marketing** connection which has access to:
- GA4 Analytics
- Google Search Console
- Google Merchant Center

## Notes

- Gate Depot is an e-commerce site selling gates, fencing, and accessories
- High traffic on product pages and collection pages
- Focus on mobile performance (primary traffic source)
- Monthly audits scheduled for first week of each month
