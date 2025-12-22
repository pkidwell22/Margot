# Ticket 05: Audit Mappings Skill

## Summary

Create the `audit-mappings` skill containing the mapping of PageSpeed Insights audit IDs to human-readable task descriptions. This is the most frequently tuned skill—allowing adjustments to task names, categories, and which audits to track without code changes.

## Problem

The `AUDIT_TASK_MAP` in `scout_service.py` is hardcoded. When we discover:
- A new PSI audit that should generate a task
- A task name that needs clarification
- An audit that shouldn't generate tasks

...we currently need code changes. This skill externalizes that mapping for easy modification.

## Solution

Create `skills/audit-mappings/SKILL.md` with:
- Complete mapping of audit IDs → tasks
- Category assignments
- Savings inclusion flags
- Easy-to-edit JSON format in references

## Implementation

### Directory Structure

```
skills/
└── audit-mappings/
    ├── SKILL.md
    └── references/
        ├── performance_audits.json
        ├── accessibility_audits.json
        ├── seo_audits.json
        └── best_practices_audits.json
```

### File: `skills/audit-mappings/SKILL.md`

```markdown
---
name: audit-mappings
description: PSI audit to task mappings. Use when generating tasks from PageSpeed Insights audit results. Contains the mapping of audit IDs to human-readable task descriptions.
---

# Audit Mappings Skill

Maps PageSpeed Insights audit IDs to actionable task descriptions.

## When This Skill Applies

- Generating tasks from PSI audit results
- Need to check what task corresponds to an audit
- Adjusting task descriptions or categories

## Mapping Format

Each audit mapping contains:

```json
{
  "audit_id": {
    "task": "Human-readable task description",
    "category": "PERFORMANCE|ACCESSIBILITY|SEO|BEST_PRACTICES",
    "include_savings": true|false
  }
}
```

## Usage

When processing PSI results:

1. For each failed audit (score < 1.0), look up the audit_id in the mappings
2. If found, create a task with the mapped description
3. If `include_savings: true`, append savings estimate to task name
4. If not found, log for potential addition to mappings

## Reference Files

Load the appropriate reference file based on the category:

- `references/performance_audits.json` — Performance audits
- `references/accessibility_audits.json` — Accessibility audits
- `references/seo_audits.json` — SEO audits
- `references/best_practices_audits.json` — Best practices audits

Or load all mappings at once from the combined sections below.

## Complete Mappings

### Performance Audits

| Audit ID | Task Description | Include Savings |
|----------|------------------|-----------------|
| render-blocking-resources | Remove render-blocking CSS/JS resources | No |
| unused-css-rules | Remove unused CSS rules | Yes |
| unused-javascript | Remove unused JavaScript | Yes |
| uses-webp-images | Convert images to WebP format | Yes |
| uses-optimized-images | Optimize image compression | Yes |
| uses-responsive-images | Implement responsive images with srcset | No |
| offscreen-images | Implement lazy loading for offscreen images | Yes |
| unminified-css | Minify CSS files | Yes |
| unminified-javascript | Minify JavaScript files | Yes |
| uses-text-compression | Enable text compression (gzip/brotli) | Yes |
| uses-long-cache-ttl | Implement efficient cache policy for static assets | No |
| total-byte-weight | Reduce total page weight | Yes |
| dom-size | Reduce DOM size | No |
| bootup-time | Reduce JavaScript execution time | No |
| mainthread-work-breakdown | Minimize main thread work | No |
| third-party-summary | Reduce impact of third-party code | No |
| largest-contentful-paint-element | Optimize LCP element | No |
| layout-shift-elements | Fix CLS issues | No |
| long-tasks | Break up long JavaScript tasks | No |
| uses-rel-preconnect | Add preconnect hints for required origins | No |
| uses-rel-preload | Preload key requests | No |
| font-display | Use font-display: swap for web fonts | No |
| server-response-time | Reduce server response time (TTFB) | No |
| redirects | Eliminate redirect chains | No |
| efficient-animated-content | Use video formats for animated content | No |
| duplicated-javascript | Remove duplicate JavaScript modules | No |
| legacy-javascript | Avoid legacy JavaScript for modern browsers | No |

### Accessibility Audits

| Audit ID | Task Description |
|----------|------------------|
| color-contrast | Fix color contrast accessibility issues |
| image-alt | Add alt text to images |
| link-name | Add descriptive text to links |
| button-name | Add accessible names to buttons |
| html-has-lang | Add lang attribute to html element |
| document-title | Add document title |
| meta-viewport | Fix viewport meta tag for accessibility |
| heading-order | Fix heading hierarchy order |
| label | Add labels to form elements |
| tabindex | Fix tabindex values for keyboard navigation |
| aria-roles | Fix invalid ARIA roles |
| aria-required-attr | Add required ARIA attributes |

### SEO Audits

| Audit ID | Task Description |
|----------|------------------|
| meta-description | Add/improve meta descriptions |
| crawlable-anchors | Fix non-crawlable links |
| hreflang | Implement hreflang for international pages |
| canonical | Add canonical URLs |
| robots-txt | Fix robots.txt issues |
| structured-data | Add/fix structured data markup |
| http-status-code | Fix HTTP status code issues |
| is-crawlable | Fix page crawlability issues |
| link-text | Use descriptive link text |
| plugins | Avoid browser plugins (Flash, etc.) |
| tap-targets | Fix tap target sizing for mobile |
| viewport | Configure viewport for mobile |

### Best Practices Audits

| Audit ID | Task Description |
|----------|------------------|
| is-on-https | Enable HTTPS |
| uses-http2 | Upgrade to HTTP/2 |
| uses-passive-event-listeners | Use passive event listeners for scroll |
| no-document-write | Remove document.write() calls |
| geolocation-on-start | Request geolocation on user gesture |
| notification-on-start | Request notification on user gesture |
| deprecations | Replace deprecated APIs |
| errors-in-console | Fix browser console errors |
| valid-source-maps | Fix invalid source maps |
| image-aspect-ratio | Fix image aspect ratio issues |
| image-size-responsive | Serve appropriately sized images |
| inspector-issues | Fix Chrome DevTools issues |
| csp-xss | Implement Content Security Policy |

## Adding New Mappings

To add a new audit mapping:

1. Identify the audit ID from PSI results
2. Determine the appropriate category
3. Write a clear, actionable task description
4. Decide if savings should be included
5. Add to the appropriate section above
6. Test with a real audit

## Audits to Skip

Some audits don't map well to actionable tasks:

- `network-requests` — Informational only
- `screenshot-thumbnails` — Visual reference
- `final-screenshot` — Visual reference
- `metrics` — Summary data
- `resource-summary` — Informational

If an audit appears in results but isn't mapped, it's intentionally excluded.
```

### File: `skills/audit-mappings/references/performance_audits.json`

```json
{
  "render-blocking-resources": {
    "task": "Remove render-blocking CSS/JS resources",
    "category": "PERFORMANCE",
    "include_savings": false
  },
  "unused-css-rules": {
    "task": "Remove unused CSS rules",
    "category": "PERFORMANCE",
    "include_savings": true
  },
  "unused-javascript": {
    "task": "Remove unused JavaScript",
    "category": "PERFORMANCE",
    "include_savings": true
  },
  "uses-webp-images": {
    "task": "Convert images to WebP format",
    "category": "PERFORMANCE",
    "include_savings": true
  },
  "uses-optimized-images": {
    "task": "Optimize image compression",
    "category": "PERFORMANCE",
    "include_savings": true
  },
  "uses-responsive-images": {
    "task": "Implement responsive images with srcset",
    "category": "PERFORMANCE",
    "include_savings": false
  },
  "offscreen-images": {
    "task": "Implement lazy loading for offscreen images",
    "category": "PERFORMANCE",
    "include_savings": true
  },
  "unminified-css": {
    "task": "Minify CSS files",
    "category": "PERFORMANCE",
    "include_savings": true
  },
  "unminified-javascript": {
    "task": "Minify JavaScript files",
    "category": "PERFORMANCE",
    "include_savings": true
  },
  "uses-text-compression": {
    "task": "Enable text compression (gzip/brotli)",
    "category": "PERFORMANCE",
    "include_savings": true
  },
  "uses-long-cache-ttl": {
    "task": "Implement efficient cache policy for static assets",
    "category": "PERFORMANCE",
    "include_savings": false
  },
  "total-byte-weight": {
    "task": "Reduce total page weight",
    "category": "PERFORMANCE",
    "include_savings": true
  },
  "dom-size": {
    "task": "Reduce DOM size",
    "category": "PERFORMANCE",
    "include_savings": false
  },
  "bootup-time": {
    "task": "Reduce JavaScript execution time",
    "category": "PERFORMANCE",
    "include_savings": false
  },
  "mainthread-work-breakdown": {
    "task": "Minimize main thread work",
    "category": "PERFORMANCE",
    "include_savings": false
  },
  "third-party-summary": {
    "task": "Reduce impact of third-party code",
    "category": "PERFORMANCE",
    "include_savings": false
  },
  "largest-contentful-paint-element": {
    "task": "Optimize LCP element",
    "category": "PERFORMANCE",
    "include_savings": false
  },
  "layout-shift-elements": {
    "task": "Fix CLS issues",
    "category": "PERFORMANCE",
    "include_savings": false
  },
  "long-tasks": {
    "task": "Break up long JavaScript tasks",
    "category": "PERFORMANCE",
    "include_savings": false
  },
  "uses-rel-preconnect": {
    "task": "Add preconnect hints for required origins",
    "category": "PERFORMANCE",
    "include_savings": false
  },
  "uses-rel-preload": {
    "task": "Preload key requests",
    "category": "PERFORMANCE",
    "include_savings": false
  },
  "font-display": {
    "task": "Use font-display: swap for web fonts",
    "category": "PERFORMANCE",
    "include_savings": false
  },
  "server-response-time": {
    "task": "Reduce server response time (TTFB)",
    "category": "PERFORMANCE",
    "include_savings": false
  },
  "redirects": {
    "task": "Eliminate redirect chains",
    "category": "PERFORMANCE",
    "include_savings": false
  },
  "efficient-animated-content": {
    "task": "Use video formats for animated content",
    "category": "PERFORMANCE",
    "include_savings": false
  },
  "duplicated-javascript": {
    "task": "Remove duplicate JavaScript modules",
    "category": "PERFORMANCE",
    "include_savings": false
  },
  "legacy-javascript": {
    "task": "Avoid legacy JavaScript for modern browsers",
    "category": "PERFORMANCE",
    "include_savings": false
  }
}
```

### File: `skills/audit-mappings/references/accessibility_audits.json`

```json
{
  "color-contrast": {
    "task": "Fix color contrast accessibility issues",
    "category": "ACCESSIBILITY",
    "include_savings": false
  },
  "image-alt": {
    "task": "Add alt text to images",
    "category": "ACCESSIBILITY",
    "include_savings": false
  },
  "link-name": {
    "task": "Add descriptive text to links",
    "category": "ACCESSIBILITY",
    "include_savings": false
  },
  "button-name": {
    "task": "Add accessible names to buttons",
    "category": "ACCESSIBILITY",
    "include_savings": false
  },
  "html-has-lang": {
    "task": "Add lang attribute to html element",
    "category": "ACCESSIBILITY",
    "include_savings": false
  },
  "document-title": {
    "task": "Add document title",
    "category": "ACCESSIBILITY",
    "include_savings": false
  },
  "meta-viewport": {
    "task": "Fix viewport meta tag for accessibility",
    "category": "ACCESSIBILITY",
    "include_savings": false
  },
  "heading-order": {
    "task": "Fix heading hierarchy order",
    "category": "ACCESSIBILITY",
    "include_savings": false
  },
  "label": {
    "task": "Add labels to form elements",
    "category": "ACCESSIBILITY",
    "include_savings": false
  },
  "tabindex": {
    "task": "Fix tabindex values for keyboard navigation",
    "category": "ACCESSIBILITY",
    "include_savings": false
  },
  "aria-roles": {
    "task": "Fix invalid ARIA roles",
    "category": "ACCESSIBILITY",
    "include_savings": false
  },
  "aria-required-attr": {
    "task": "Add required ARIA attributes",
    "category": "ACCESSIBILITY",
    "include_savings": false
  }
}
```

## Testing

1. Create skill directory and files
2. Load skill: `load_skill("audit-mappings", include_references=True)`
3. Verify JSON files parse correctly
4. Test with real PSI audit results

## Acceptance Criteria

- [ ] `SKILL.md` contains complete mapping documentation
- [ ] All 50+ audit mappings included
- [ ] JSON reference files are valid and parseable
- [ ] Clear instructions for adding new mappings
- [ ] Skip list for non-actionable audits
- [ ] Skill loads successfully

## Dependencies

- Ticket 01: Skills Manager Core

## Estimated Effort

2 hours
