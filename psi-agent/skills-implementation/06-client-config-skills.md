# Ticket 06: Client Config Skills

## Summary

Create client-specific configuration skills for Gate Depot and Light Exports. These skills contain all client-specific settings (URLs, IDs, contacts) that the Scout audit workflow needs.

## Problem

Client configuration is currently hardcoded in `GATE_DEPOT_CONFIG` and similar constants. Different clients may need:
- Different GA4 properties
- Different spreadsheet/folder IDs
- Different email recipients
- Different audit preferences (max pages, categories)

Externalizing to skills enables:
- Easy client onboarding (create new skill)
- Quick config changes without code deployment
- Client-specific customizations

## Solution

Create per-client config skills:
- `skills/gate-depot-config/SKILL.md`
- `skills/light-exports-config/SKILL.md`

Each contains all settings needed to run an audit for that client.

## Implementation

### File: `skills/gate-depot-config/SKILL.md`

```markdown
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
```

### File: `skills/light-exports-config/SKILL.md`

```markdown
---
name: light-exports-config
description: Configuration for Light Exports website audits. Contains GA4 property, spreadsheet, and contact information for lightexports.com.
---

# Light Exports Configuration

Client configuration for Light Exports website audits.

## Client Information

| Field | Value |
|-------|-------|
| Client Name | Light Exports |
| Website | https://lightexports.com |
| Industry | E-commerce (Lighting) |

## Google Analytics

| Field | Value |
|-------|-------|
| GA4 Property ID | 344682311 |
| Property Format | properties/344682311 |

## Google Search Console

| Field | Value |
|-------|-------|
| Site URL | sc-domain:lightexports.com |

## Task Tracking

| Field | Value |
|-------|-------|
| Spreadsheet ID | {TBD - create spreadsheet} |
| Tab Naming | YYYY-MM Audit |

## Report Storage

| Field | Value |
|-------|-------|
| Google Drive Folder ID | {TBD - create folder} |
| Report Naming | Light Exports Website Audit - {Month} {Year} |

## Email Configuration

| Field | Value |
|-------|-------|
| Primary Recipient | [REDACTED_EMAIL] |
| CC Recipients | (none) |
| Email Subject | Light Exports Monthly Website Audit - {Month} {Year} |

## Audit Preferences

| Setting | Value |
|---------|-------|
| Max Pages | 10 |
| Strategies | mobile, desktop |
| Categories | PERFORMANCE, ACCESSIBILITY, BEST_PRACTICES, SEO |

## Page Exclusions

Standard exclusions apply plus:
- /wholesale — B2B portal
- /dealer-login — Dealer access

## OAuth Connection

Use: **Productivity** connection (Mountain Meadow Systems account)

For GA4/GSC data, use the **Marketing** connection.

## Notes

- Light Exports is an e-commerce site for lighting products
- Mix of B2C and B2B traffic
- International customers (consider hreflang audits)
- Monthly audits scheduled for second week of each month
```

### Template for New Clients

Create `skills/client-config-template/SKILL.md`:

```markdown
---
name: client-config-template
description: Template for creating new client configuration skills. Copy this skill and customize for new clients.
---

# {Client Name} Configuration

Client configuration for {Client Name} website audits.

## Client Information

| Field | Value |
|-------|-------|
| Client Name | {Client Name} |
| Website | https://{domain} |
| Industry | {Industry} |

## Google Analytics

| Field | Value |
|-------|-------|
| GA4 Property ID | {property_id} |
| Property Format | properties/{property_id} |

## Task Tracking

| Field | Value |
|-------|-------|
| Spreadsheet ID | {spreadsheet_id} |
| Tab Naming | YYYY-MM Audit |

## Report Storage

| Field | Value |
|-------|-------|
| Google Drive Folder ID | {folder_id} |
| Report Naming | {Client Name} Website Audit - {Month} {Year} |

## Email Configuration

| Field | Value |
|-------|-------|
| Primary Recipient | {email} |
| CC Recipients | {cc_emails or "(none)"} |
| Email Subject | {Client Name} Monthly Website Audit - {Month} {Year} |

## Audit Preferences

| Setting | Value |
|---------|-------|
| Max Pages | 10 |
| Strategies | mobile, desktop |
| Categories | PERFORMANCE, ACCESSIBILITY, BEST_PRACTICES, SEO |

## Page Exclusions

Standard exclusions apply plus:
- {any client-specific exclusions}

## OAuth Connection

Use: **Productivity** connection for Sheets/Drive/Gmail
Use: **Marketing** connection for GA4/GSC

## Notes

{Any client-specific notes}
```

## Testing

### Verification Steps

1. Create skill directories
2. Run discovery: `refresh_skills()`
3. Verify both configs appear in skill list
4. Load Gate Depot config: `load_skill("gate-depot-config")`
5. Verify all IDs are present and correct
6. Test Scout audit with Gate Depot config

### Config Validation

```python
# Quick validation that configs have required fields
required_fields = [
    "GA4 Property ID",
    "Spreadsheet ID", 
    "Google Drive Folder ID",
    "Primary Recipient"
]

for field in required_fields:
    assert field in skill_content, f"Missing: {field}"
```

## Acceptance Criteria

- [ ] `gate-depot-config` skill with all production values
- [ ] `light-exports-config` skill with known values (TBD for others)
- [ ] Template skill for onboarding new clients
- [ ] All IDs verified against actual resources
- [ ] OAuth connection instructions clear
- [ ] Skills load and parse correctly

## Dependencies

- Ticket 01: Skills Manager Core

## Estimated Effort

2 hours
