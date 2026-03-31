---
name: pdf-generation
description: Saving web pages as PDF, print-to-PDF workflows, handling print dialogs, and capturing page content for offline use
homepage:
primary_env:
requires:
  env: []
  bins: []
  any_bins: []
  os: []
  connections: []
install: []
agent_types: [browser]
triggers:
  - save as pdf
  - print page
  - download pdf
  - export page
  - print to pdf
  - save page
domains: []
url_patterns: []
tags:
  - pdf
  - print
  - export
  - save
  - document
max_context_tokens: 900
allowed_tools:
  - browser_navigate
  - browser_snapshot
  - browser_click
  - browser_press_key
  - browser_take_screenshot
  - browser_wait_for
  - browser_pdf
force_inject: false
available_only: false
slash_commands:
  - pdf-generation

---

# PDF Generation

## Methods for Saving Pages as PDF

### Browser Print-to-PDF (Cmd/Ctrl+P)

The standard method available on any page:

1. Ensure the page is fully loaded (all content, images, dynamic elements)
2. If the page has lazy-loaded content, scroll to the bottom first to trigger all loading
3. Press Cmd+P (macOS) or Ctrl+P (Windows/Linux) to open the print dialog
4. In the print dialog, select "Save as PDF" as the destination (instead of a physical printer)
5. Configure options: page size (Letter, A4), orientation (Portrait, Landscape), margins
6. Optionally toggle "Background graphics" to include colors and images
7. Click "Save" and specify the output location

### Direct PDF Export (`browser_pdf`)

If the browser tool supports direct PDF generation:
1. Navigate to the target page
2. Wait for full page load
3. Use the `browser_pdf` tool with the output path
4. Options may include: full page (including off-screen content), paper size, margins, scale
5. This bypasses the print dialog entirely — more reliable for automation

### Site-Provided Export

Many web applications offer their own PDF/print export:
- Look for "Export", "Download", "Print", or a printer/PDF icon in the page toolbar
- These often produce better-formatted PDFs than browser print because they use server-side rendering
- Common locations: report pages, invoice views, analytics dashboards, article pages

## Preparing the Page Before PDF

### Expand All Content
- Click "Show more" / "Read more" buttons to reveal hidden content
- Expand all collapsed sections, accordions, and "See all" links
- If the page has tabs, note that only the active tab's content will appear in the PDF

### Trigger Lazy Loading
- Scroll slowly from top to bottom to ensure all lazy-loaded images and content render
- Wait for each section to load as you scroll past it
- Return to the top before generating the PDF

### Dismiss Overlays
- Close any cookie consent banners, notification popups, or chat widgets
- Dismiss sticky headers/footers if they'll interfere with the PDF layout
- Close any open modals or sidebars

### Handle Print Stylesheets
- Many sites have `@media print` CSS that changes the layout for printing:
  - Hides navigation, headers, footers, and sidebars
  - Removes background colors and images
  - Adjusts font sizes and margins
- This is generally desirable — the print layout is usually cleaner
- If important content disappears in print view, the site's print stylesheet may be overly aggressive

## Common PDF Configuration

### Page Size
- **A4** (210 × 297 mm): International standard, good for most documents
- **Letter** (8.5 × 11 in): US standard
- **Legal** (8.5 × 14 in): Longer documents, legal papers
- Match the page size to the user's region or stated preference

### Orientation
- **Portrait**: Default, suitable for most text-heavy pages
- **Landscape**: Better for wide tables, dashboards, and chart-heavy pages

### Margins
- Standard margins are fine for most cases
- Narrow margins capture more content per page
- Some content may be cut off at edges — increase margins if needed

### Scale
- 100% (default) preserves the original page size
- Reduce scale to fit wide content on a single page width
- Increase scale for readability of small text

### Background Graphics
- Disabled by default in most print dialogs
- Enable to preserve background colors, images, and decorative elements
- Disable for a cleaner, more printer-friendly output

## Gotchas

- **Infinite scroll pages**: Pages with infinite scroll (social feeds, search results) will only capture what's currently loaded — scroll and load all desired content first
- **Fixed/sticky elements**: Sticky headers and footers may repeat on every PDF page — dismiss them before generating
- **Web fonts**: Some web fonts may not embed in the PDF — the output may use fallback fonts
- **Interactive elements**: Buttons, dropdowns, and other interactive elements appear as static in PDFs — ensure the page shows the desired state before generating
- **Canvas/WebGL content**: Charts and graphics rendered on `<canvas>` may or may not appear in PDF depending on the rendering method
- **Very long pages**: Extremely long pages may produce PDFs with dozens of pages — consider capturing only the relevant section if possible
- **Authentication-required pages**: The PDF is generated from the browser's current state — you must be logged in if the content requires authentication

## Tips

- Check if the site offers its own export/download feature before using browser print-to-PDF — site-provided exports are usually better formatted
- For reports and dashboards, landscape orientation with narrow margins often captures the most content
- If the PDF output looks wrong, try taking a screenshot first to see what the browser is actually rendering
- For multi-section pages where you only need part of the content, consider using screenshots of specific sections instead of a full-page PDF
- Always verify the PDF output — open it to confirm all expected content is present and readable
