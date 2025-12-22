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

---

## How to Use This Template

1. Copy this directory to `skills/{client-name}-config/`
2. Rename the skill in frontmatter: `name: {client-name}-config`
3. Update the description
4. Fill in all {placeholder} values with actual client data
5. Run `refresh_skills()` to discover the new skill
6. Test with `load_skill("{client-name}-config")`
