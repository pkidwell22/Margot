---
name: file-upload-download
description: Handling file uploads, downloads, document viewing, and file management in web browsers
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
  - upload file
  - download file
  - attach file
  - save file
  - export data
  - download report
  - upload document
domains: []
url_patterns: []
tags:
  - file
  - upload
  - download
  - attachment
  - export
max_context_tokens: 1100
allowed_tools:
  - browser_click
  - browser_snapshot
  - browser_navigate
  - browser_wait_for
  - browser_press_key
force_inject: false
available_only: false
slash_commands:
  - file-upload-download

---

# File Upload & Download Handling

## File Downloads

### Triggering Downloads
- Click download buttons/links: "Download", "Export", "Save as", download icon (↓ arrow)
- Right-click → "Save link as" for direct file links
- Some downloads trigger automatically on page navigation (e.g., clicking a PDF link)

### Export Options
Many web apps offer data export in multiple formats:
- **CSV/Excel**: Look for "Export" or "Download" buttons on data tables and dashboards
- **PDF**: "Print to PDF", "Download PDF", or "Export as PDF" options
- **JSON**: Usually available via API or developer tools, sometimes as an export option

### Download Indicators
- Browser shows a download bar/notification at the bottom
- Some sites show a "Your download is ready" message with a link
- Large files may show a progress indicator

### Common Gotchas
- **Popup blocker**: Downloads that open in a new window may be blocked — look for popup notification
- **Login required**: Some downloads require authentication — ensure logged in first
- **Terms acceptance**: Some downloads require accepting terms/license before the file is served
- **Slow downloads**: Large files take time — don't navigate away from the page prematurely
- **Download location**: Files go to the browser's default download directory

## File Uploads

### Standard File Input (`<input type="file">`)
- Click the file input button or its label ("Choose file", "Browse", "Upload")
- This opens the native OS file picker dialog
- **Limitation**: Automated file selection in the native dialog is limited in browser automation contexts
- The file input may show the selected file name after picking

### Drag-and-Drop Upload Zones
- Areas that say "Drag files here" or "Drop files to upload"
- These typically also have a fallback "Browse" or "Click to upload" button — use the button instead of drag-and-drop
- Drag-and-drop is unreliable in automation

### Multi-File Upload
- Some upload zones accept multiple files — indicated by `multiple` attribute on the input
- Files may be selected one at a time or in a batch from the file picker
- Uploaded files usually appear as a list with individual remove buttons

### Upload Progress
- Look for progress bars, percentage indicators, or "Uploading..." text
- Wait for upload to complete before proceeding — look for success checkmarks or "Upload complete" messages

### Upload Gotchas
- **File size limits**: Sites often have maximum file sizes — check for error messages after attempting upload
- **File type restrictions**: Some uploads only accept specific formats (e.g., images only: .jpg, .png, .gif)
- **Processing time**: After upload, the server may process the file (resize images, parse documents) — wait for processing to complete
- **Multiple upload steps**: Some sites require clicking "Upload" after selecting files, while others start uploading immediately
- **Resume/retry**: Large file uploads may fail — look for retry options

## Document Viewing in Browser

- **PDF viewer**: Browser's built-in PDF viewer or a library like PDF.js. Download button is usually in the PDF toolbar
- **Image viewer**: Lightbox/gallery overlays. Look for download, close, and navigation buttons
- **Document previews** (Google Docs, Office Online): May have limited interaction — look for "Open in..." or "Download" options

## Tips

- For downloads, always verify the file name and size before and after download
- If a direct download link is available, use `browser_navigate` to trigger the download
- For uploads, the fallback "Browse" button is always more reliable than drag-and-drop
- Check for "Terms of Service" checkboxes that must be checked before download links activate
- Some export features are behind dropdown menus: click "File" → "Download" → format choice
